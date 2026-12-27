"""
Blueprint Flask /game
"""
import logging
from flask import Blueprint, request, redirect, url_for, session, render_template, jsonify, abort
from backend.core.Game import Game, TurnState
from backend.game import (
    start_game, get_game
)
from backend.hub import set_preset
from flask_socketio import join_room
from backend.webSocket import broadcast_game
import gevent
import time


# Parties dont l'ordonnanceur de bots est déjà actif (anti-doublon)
logger = logging.getLogger(__name__)

_scheduled_bot_games: set[str] = set()

# Borne de sécurité : nombre maximum de tours de bots enchaînés par greenlet
_MAX_BOT_TURNS = 50

game_bp = Blueprint(
    "game",
    __name__,
    template_folder="templates",
    url_prefix="/game",
)


# ── Helpers ────────────────────────────────────────────────────────────────────

def _pseudo() -> str | None:
    return session.get("pseudo")

def _require_pseudo():
    pseudo = _pseudo()
    if not pseudo:
        abort(401, "Non connecté.")
    return pseudo

def _observer_readonly(game) -> bool:
    """Session observatrice de cette partie précise : lecture seule."""
    return session.get("observing_game_id") == game.id


def _is_participant(game) -> bool:
    """Session correspondant à un joueur de la partie."""
    pseudo = session.get("pseudo")
    return bool(pseudo) and any(p.name == pseudo for p in game.players)


def _observer_readonly_response():
    return jsonify({"ok": False, "error": "Mode observateur : lecture seule."}), 403


def _finished_response():
    return jsonify({"ok": False, "error": "La partie est terminée."}), 400


def _close_learning_episodes(game) -> None:
    """Clôt l'épisode d'apprentissage de chaque interface IA (une seule fois)."""
    if game is None:
        return
    closed = getattr(game, "_closed_learning_interfaces", None)
    if closed is None:
        closed = set()
        setattr(game, "_closed_learning_interfaces", closed)
    for player in game.players:
        interface = player.get_interface()
        finish_episode = getattr(interface, "finish_episode", None)
        if not callable(finish_episode):
            continue
        key = id(interface)
        if key in closed:
            continue
        closed.add(key)
        try:
            finish_episode(player, game)
        except Exception as exc:
            logger.warning(
                f"[bots] hook finish_episode ignoré pour {player.name} ({game.id}) : {exc}"
            )


def _card_id_from_body() -> tuple[int | None, str]:
    """Permet de récupérer l'Id de la carte depuis le body de la requete"""
    data = request.get_json(silent=True) or {}
    raw = data.get("card_id")
    if raw is None:
        return None, "card_id manquant."
    try:
        return int(raw), ""
    except (TypeError, ValueError):
        return None, "card_id invalide."



def _schedule_bots(game_id: str) -> None:
    """Démarre (si nécessaire) l'ordonnanceur de bots en arrière-plan."""
    if game_id in _scheduled_bot_games:
        return
    game = get_game(game_id)
    if not game:
        return
    if getattr(game, "finished", False):
        return
    if not getattr(game.get_current_player(), "is_bot", False):
        return
    _scheduled_bot_games.add(game_id)
    gevent.spawn(_run_bot_turns, game_id)


def _run_bot_turns(game_id: str) -> None:
    """Greenlet qui joue les tours des bots consécutifs de la partie."""
    try:
        for _ in range(_MAX_BOT_TURNS):
            game = get_game(game_id)
            if not game:
                break
            if getattr(game, "finished", False):
                _close_learning_episodes(game)
                break
            player = game.get_current_player()
            if not getattr(player, "is_bot", False):
                break
            if not game.deck and game.turn_state == TurnState.PIOCHE and player.skip_turn <= 0:
                game.end_game()
                broadcast_game(game)
                _close_learning_episodes(game)
                break
            broadcast_game(game)
            gevent.sleep(0.5)

            # Re-vérification après la pause (la partie a pu être supprimée ou terminée)
            game = get_game(game_id)
            if not game:
                break
            if getattr(game, "finished", False):
                _close_learning_episodes(game)
                break
            player = game.get_current_player()
            if not getattr(player, "is_bot", False):
                break
            if not game.deck and game.turn_state == TurnState.PIOCHE and player.skip_turn <= 0:
                game.end_game()
                broadcast_game(game)
                _close_learning_episodes(game)
                break
            try:
                player.get_interface().play_turn(player, game)
            except Exception as exc:
                logger.error(f"[bots] erreur pendant le tour de {player.name} ({game_id}) : {exc}")
                break

            # Hook d'apprentissage de tour (duck typing) : ne casse jamais la boucle.
            interface = player.get_interface()
            observe_turn_end = getattr(interface, "observe_turn_end", None)
            if callable(observe_turn_end):
                try:
                    observe_turn_end(player, game)
                except Exception as exc:
                    logger.warning(
                        f"[bots] hook apprentissage ignoré pendant le tour de "
                        f"{player.name} ({game_id}) : {exc}"
                    )

            broadcast_game(game)

            # La partie a pu se terminer pendant le tour du bot (pioche vide).
            if getattr(game, "finished", False):
                _close_learning_episodes(game)
                break
    finally:
        game = get_game(game_id)
        if game and getattr(game, "finished", False):
            _close_learning_episodes(game)
        _scheduled_bot_games.discard(game_id)


def _action_response(success: bool, reason: str, game_id: str):
    game = get_game(game_id)
    if success:
        if game:
            broadcast_game(game)
            if getattr(game, "finished", False):
                _close_learning_episodes(game)
            else:
                _schedule_bots(game_id)
        pseudo = session.get("pseudo")
        state = game.to_dict(viewer=pseudo) if game else None
        return jsonify({"ok": True, "state": state})
    if game and getattr(game, "finished", False):
        broadcast_game(game)
        _close_learning_episodes(game)
        pseudo = session.get("pseudo")
        state = game.to_dict(viewer=pseudo)
        return jsonify({"ok": False, "error": reason or "Action impossible.", "state": state}), 400
    return jsonify({"ok": False, "error": reason or "Action impossible."}), 400


# ── Handlers WebSocket — enregistrés APRÈS init via register_socket_events ────

def register_socket_events(sio):
    @sio.on('connect')
    def on_connect():
        logger.info(f"[WS] ⚡ connecté: {request.sid}")

    @sio.on('disconnect')
    def on_disconnect():
        logger.info(f"[WS] déconnecté: {request.sid}")

    @sio.on('join')
    def on_join(data):
        data = data if isinstance(data, dict) else {}
        game_id = data.get('game_id')
        pseudo  = data.get('pseudo')
        if not isinstance(game_id, str) or not isinstance(pseudo, str):
            logger.warning(f"[WS] join ignoré : payload invalide ({data!r})")
            return
        game_id = game_id.strip()
        pseudo  = pseudo.strip()
        game = get_game(game_id)
        
        if not game:
            return

        # Autorise uniquement un participant avec sa propre session, ou une
        # session observatrice de cette partie pour un joueur existant.
        player_names = [p.name for p in game.players]
        session_pseudo = session.get("pseudo")
        observing = session.get("observing_game_id") == game.id
        if pseudo not in player_names or not (
            observing or session_pseudo == pseudo
        ):
            logger.warning(
                f"[WS] join refusé pour {pseudo!r} sur {game.id} "
                f"(session={session_pseudo!r}, observing={observing})"
            )
            return
            
        join_room(f"player_{pseudo}_{game.id}") # Utile pour voir la main du joueur switché
        join_room(game.id)                      # Utile pour les événements globaux
        
        logger.info(f"[WS] 👁 {pseudo} observe la partie {game.id}")
        # Une session observatrice ne doit jamais recevoir de main ; un
        # participant authentique reçoit la sienne.
        viewer = None if observing else pseudo
        sio.emit('game_update', game.to_dict(viewer=viewer), room=request.sid)

# ── Lancer la partie ───────────────────────────────────────────────────────────

@game_bp.route("/start", methods=["POST"])
def start():
    pseudo = _pseudo()
    if not pseudo:
        return redirect(url_for("hub.index"))

    game_id   = request.form.get("game_id", "").strip().upper()
    preset_id = request.form.get("preset_id", "").strip()

    if not game_id:
        abort(400, "game_id est requis.")

    if preset_id:
        _, error = set_preset(game_id, pseudo, preset_id)
        if error:
            return redirect(url_for("hub.lobby", game_id=game_id, error=error))

    game, error = start_game(game_id, pseudo)
    if error:
        return redirect(url_for("hub.lobby", game_id=game_id, error=error))

    _schedule_bots(game_id)
    return redirect(url_for("game.play", game_id=game_id))


# ── Vue principale ─────────────────────────────────────────────────────────────

@game_bp.route("/<game_id>")
def play(game_id):
    game = get_game(game_id)
    if not game:
        return redirect(url_for("hub.index"))

    # Retour sur la vue de jeu normale : ce n'est plus une session observatrice
    if session.get("observing_game_id") == game.id:
        session.pop("observing_game_id", None)

    pseudo = session.get("pseudo", "Invité")
    player_names = [p.name for p in game.players]
    if pseudo not in player_names:
        return redirect(url_for("hub.index"))

    current_player = game.get_current_player()
    my_player = next(p for p in game.players if p.name == pseudo)

    return render_template(
        "board.html",
        game=game,
        pseudo=pseudo,
        my_player=my_player,
        current_player=current_player,
        is_my_turn=(current_player.name == pseudo),
        deck_size=len(game.deck),
        discard_top=game.get_last_discard(),
    )

# ── OBSERVATEUR ───────────────────────────────────────────────────────────────────────


@game_bp.route("/<game_id>/observe/<player_name>")
def board_as(game_id, player_name):
    game = get_game(game_id)
    if not game:
        return redirect(url_for(
            "hub.index",
            error="Partie introuvable ou expirée.",
        ))

    player_names = [p.name for p in game.players]

    # Accès observateur réservé aux participants de la partie ou aux sessions
    # marquées observatrices par l'entrée hub (POST /hub/observe/<game_id>).
    if not (_is_participant(game) or _observer_readonly(game)):
        return redirect(url_for(
            "hub.index",
            error="Accès refusé : vue réservée aux joueurs et observateurs de la partie.",
        ))

    if player_name not in player_names:
        abort(404, "Joueur introuvable.")

    # Accès autorisé à la vue observateur : marque la session comme observatrice
    session["observing_game_id"] = game.id

    current_player = game.get_current_player()
    my_player = next(p for p in game.players if p.name == player_name)

    return render_template(
        "board-observer.html",
        game=game,
        pseudo=player_name,
        my_player=my_player,
        current_player=current_player,
        is_my_turn=False,
        deck_size=len(game.deck),
        last_discard=game.get_last_discard(),
    )
# ── État JSON ──────────────────────────────────────────────────────────────────

@game_bp.route("/<game_id>/state")
def state(game_id):
    game = get_game(game_id)
    if not game:
        return jsonify({"error": "Partie introuvable."}), 404
    if _observer_readonly(game):
        # Observateur : aucune main de joueur révélée.
        return jsonify(game.to_dict(viewer=None))
    if not _is_participant(game):
        return jsonify({"ok": False, "error": "Accès refusé."}), 403
    pseudo = session.get("pseudo")
    return jsonify(game.to_dict(viewer=pseudo))

# ── Pioche ─────────────────────────────────────────────────────────────────────

@game_bp.route("/<game_id>/draw", methods=["POST"])
def draw(game_id):
    game = get_game(game_id)
    if game:
        if _observer_readonly(game):
            return _observer_readonly_response()
        if game.finished:
            return _finished_response()
        player_id = game.get_current_player().get_id()
        success, reason = game.draw_card_from_deck(player_id)
        return _action_response(success, reason, game_id)
    return _action_response(False, "[ERROR] Game non trouvée", game_id)

@game_bp.route("/<game_id>/draw-discard", methods=["POST"])
def draw_discard(game_id):
    game = get_game(game_id)
    if game:
        if _observer_readonly(game):
            return _observer_readonly_response()
        if game.finished:
            return _finished_response()
        player_id = game.get_current_player().get_id()
        success, reason = game.draw_card_from_discard(player_id)
        return _action_response(success, reason, game_id)
    return _action_response(False, "[ERROR] Game non trouvée", game_id)


@game_bp.route("/<game_id>/draw-river", methods=["POST"])
def draw_river(game_id):
    game = get_game(game_id)
    if game:
        if _observer_readonly(game):
            return _observer_readonly_response()
        if game.finished:
            return _finished_response()
        card_id, reason = _card_id_from_body()
        if not card_id:
            return _action_response(False, reason, game_id)
        
        player_id = game.get_current_player().get_id()
        success, reason = game.draw_card_from_river(player_id, card_id)
        return _action_response(success, reason, game_id)
    return _action_response(False, "[ERROR] Game non trouvée", game_id)





# ── Pose / défausse depuis la main ─────────────────────────────────────────────

@game_bp.route("/<game_id>/place", methods=["POST"])
def place(game_id):
    game = get_game(game_id)
    if game:
        if _observer_readonly(game):
            return _observer_readonly_response()
        if game.finished:
            return _finished_response()
        player_id = game.get_current_player().get_id()
        card_id, reason = _card_id_from_body()
        if not card_id:
            return _action_response(False, reason, game_id)
        success, reason = game.place_card(player_id, card_id)
        return _action_response(success, reason, game_id)
    return _action_response(False, "[ERROR] Game non trouvée", game_id)


@game_bp.route("/<game_id>/discard", methods=["POST"])
def discard(game_id):
    """discard une carte depuis la main"""
    game = get_game(game_id)
    if game:
        if _observer_readonly(game):
            return _observer_readonly_response()
        if game.finished:
            return _finished_response()
        player_id = game.get_current_player().get_id()
        card_id, reason = _card_id_from_body()
        if not card_id:
            return _action_response(False, reason, game_id)
        success, reason = game.discard_card_from_hand(player_id, card_id)
        return _action_response(success, reason, game_id)
    return _action_response(False, "[ERROR] Game non trouvée", game_id)



# ── Défausse de cartes posées ──────────────────────────────────────────────────

@game_bp.route("/<game_id>/discard-job", methods=["POST"])
def discard_job_route(game_id):
    """Permet d'effectuer une démission comme action"""
    game = get_game(game_id)
    if not game:
        logger.error("[ERROR] Game non trouvée")
        return _action_response(False, "[ERROR] Game non trouvée", game_id)    
    if _observer_readonly(game):
        return _observer_readonly_response()
    if game.finished:
        return _finished_response()
    player_id = game.get_current_player().get_id()
    card_id, reason = _card_id_from_body()
    if not card_id:
        logger.warning(reason)
        return _action_response(False, reason, game_id)
    success, reason = game.discard_job_card(player_id, card_id)
    return _action_response(success, reason, game_id)

@game_bp.route("/<game_id>/discard-wedding", methods=["POST"])
def discard_wedding_route(game_id):
    """Permet de divorcer volontairement"""
    game = get_game(game_id)
    if not game:
        logger.error("[ERROR] Game non trouvée")
        return _action_response(False, "[ERROR] Game non trouvée", game_id)    
    if _observer_readonly(game):
        return _observer_readonly_response()
    if game.finished:
        return _finished_response()
    player_id = game.get_current_player().get_id()
    card_id, reason = _card_id_from_body()
    if not card_id:
        logger.warning(reason)
        return _action_response(False, reason, game_id)
    success, reason = game.discard_wedding_card(player_id, card_id)
    return _action_response(success, reason, game_id)

@game_bp.route("/<game_id>/discard-adultery", methods=["POST"])
def discard_adultery_route(game_id):
    """Permet de supprimer volontairement son adultaire"""
    game = get_game(game_id)
    if not game:
        logger.error("[ERROR] Game non trouvée")
        return _action_response(False, "[ERROR] Game non trouvée", game_id)    
    if _observer_readonly(game):
        return _observer_readonly_response()
    if game.finished:
        return _finished_response()
    player_id = game.get_current_player().get_id()
    card_id, reason = _card_id_from_body()
    if not card_id:
        logger.warning(reason)
        return _action_response(False, reason, game_id)
    success, reason = game.discard_adultery_card(player_id, card_id)
    return _action_response(success, reason, game_id)


# ── Tour ───────────────────────────────────────────────────────────────────────

@game_bp.route("/<game_id>/skip", methods=["POST"])
def skip(game_id):
    game = get_game(game_id)
    if game:
        if _observer_readonly(game):
            return _observer_readonly_response()
        if game.finished:
            return _finished_response()
        player_id = game.get_current_player().get_id()
        success, reason = game.skip_turn(player_id)
        return _action_response(success, reason, game_id)
    return _action_response(False, "[ERROR] Game non trouvée", game_id)


@game_bp.route("/<game_id>/finish-turn", methods=["POST"])
def finish_turn(game_id):
    """Permet au joueur de mettre fin à son tour (phases IN_DISCARDING / IN_PLACING)"""
    game = get_game(game_id)
    if game:
        if _observer_readonly(game):
            return _observer_readonly_response()
        if game.finished:
            return _finished_response()
        player_id = game.get_current_player().get_id()
        success, reason = game.finish_turn(player_id)
        return _action_response(success, reason, game_id)
    return _action_response(False, "[ERROR] Game non trouvée", game_id)




# ── UserIO ───────────────────────────────────────────────────────────────────────

@game_bp.route("/<game_id>/pending")
def pending(game_id):
    game = get_game(game_id)
    if not game:
        return jsonify({"pending": None})
    if _observer_readonly(game):
        return jsonify({"pending": None})
    pseudo = session.get("pseudo")
    player = next((p for p in game.players if p.name == pseudo), None)
    if not player:
        return jsonify({"ok": False, "error": "Accès refusé."}), 403
    return jsonify({"pending": player.get_interface().pending}) # type: ignore


@game_bp.route("/<game_id>/submit-indices", methods=["POST"])
def submit_indices(game_id):
    game = get_game(game_id)
    if not game:
        return jsonify({"ok": False, "error": "Partie introuvable."}), 404
    if _observer_readonly(game):
        return _observer_readonly_response()
    if game.finished:
        return _finished_response()
    pseudo = session.get("pseudo")
    player = next((p for p in game.players if p.name == pseudo), None)
    if not player:
        return jsonify({"ok": False, "error": "Joueur introuvable."}), 404
    indices = (request.get_json() or {}).get("indices")
    if not isinstance(indices, list):
        return jsonify({"ok": False, "error": "indices manquants."}), 400
    player.get_interface().submit_indices(indices)
    return jsonify({"ok": True})

@game_bp.route("/<game_id>/dismiss", methods=["POST"])
def dismiss(game_id):
    game = get_game(game_id)
    if not game:
        return jsonify({"ok": False, "error": "Partie introuvable."}), 404
    if _observer_readonly(game):
        return _observer_readonly_response()
    if game.finished:
        return _finished_response()
    pseudo = session.get("pseudo")
    player = next((p for p in game.players if p.name == pseudo), None)
    if not player:
        return jsonify({"ok": False, "error": "Joueur introuvable."}), 404
    player.get_interface().submit_dismiss()
    return jsonify({"ok": True})

@game_bp.route("/<game_id>/submit", methods=["POST"])
def submit(game_id):
    game = get_game(game_id)
    if not game:
        return jsonify({"ok": False, "error": "Partie introuvable."}), 404
    if _observer_readonly(game):
        return _observer_readonly_response()
    if game.finished:
        return _finished_response()
    pseudo = session.get("pseudo")
    player = next((p for p in game.players if p.name == pseudo), None)
    if not player:
        return jsonify({"ok": False, "error": "Joueur introuvable."}), 404
    index = (request.get_json() or {}).get("index")
    if index is None:
        return jsonify({"ok": False, "error": "index manquant."}), 400
    player.get_interface().submit(index)
    return jsonify({"ok": True})


@game_bp.route("/<game_id>/submit-hands", methods=["POST"])
def submit_hands(game_id):
    game = get_game(game_id)
    if not game:
        return jsonify({"ok": False, "error": "Partie introuvable."}), 404
    if _observer_readonly(game):
        return _observer_readonly_response()
    if game.finished:
        return _finished_response()
    pseudo = session.get("pseudo")
    player = next((p for p in game.players if p.name == pseudo), None)
    if not player:
        return jsonify({"ok": False, "error": "Joueur introuvable."}), 404
    new_hands = (request.get_json() or {}).get("hands")
    if not isinstance(new_hands, list):
        return jsonify({"ok": False, "error": "indices manquants."}), 400
    player.get_interface().submit_hands(new_hands)
    return jsonify({"ok": True})

# ── CARTES SPECIALES ───────────────────────────────────────────────────────────────────────


@game_bp.route("/<game_id>/stop-arc-en-ciel", methods=["POST"])
def stop_arc_en_ciel(game_id):
    game = get_game(game_id)
    if game:
        if _observer_readonly(game):
            return _observer_readonly_response()
        if game.finished:
            return _finished_response()
        player_id = game.get_current_player().get_id()
        success, reason = game.stop_arc_en_ciel(player_id)
        return _action_response(success, reason, game_id)
    return _action_response(False, "[ERROR] Game non trouvée", game_id)


@game_bp.route("/<game_id>/bet-on-casino", methods=["POST"])
def bet_on_casino(game_id):
    """Permet d'effectuer une mise au casino"""
    game = get_game(game_id)
    if not game:
        logger.error("[ERROR] Game non trouvée")
        return _action_response(False, "[ERROR] Game non trouvée", game_id)    
    if _observer_readonly(game):
        return _observer_readonly_response()
    if game.finished:
        return _finished_response()
    player_id = game.get_current_player().get_id()
    card_id, reason = _card_id_from_body()
    if not card_id:
        logger.warning(reason)
        return _action_response(False, reason, game_id)
    success, reason = game.bet_on_casino(player_id, card_id)
    return _action_response(success, reason, game_id)


@game_bp.route("/<game_id>/use-role-power", methods=["POST"])
def use_role_power(game_id):
    """Permet d'utiliser le pouvoir du role"""
    game = get_game(game_id)
    if not game:
        logger.error("[ERROR] Game non trouvée")
        return _action_response(False, "[ERROR] Game non trouvée", game_id)    
    if _observer_readonly(game):
        return _observer_readonly_response()
    if game.finished:
        return _finished_response()
    player_id = game.get_current_player().get_id()
    success, reason = game.use_role_power(player_id)
    return _action_response(success, reason, game_id)