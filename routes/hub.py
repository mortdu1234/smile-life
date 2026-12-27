"""
Blueprint Flask /hub
Gère : index (liste des salles), création, rejoindre, lobby, preset,
       deck personnalisé, quitter.
Toute logique métier est déléguée à backend.hub.
"""
from flask import Blueprint, request, redirect, url_for, session, render_template, jsonify

from backend.hub import (
    create_room, get_room, get_open_rooms,
    join_room, leave_room, set_preset, set_custom_deck,
    room_save,
)
from backend.game import load_presets, get_bot_types, BOT_INTERFACES, get_game
from backend.core.cards.cardCatalog import get_catalog_nested, get_catalog_by_category, TYPE1_ORDER
from backend.core.cards.LoaderCard import get_catalog_image_map

hub_bp = Blueprint(
    "hub",
    __name__,
    template_folder="templates",
    url_prefix="/hub",
)


# ── Helpers ────────────────────────────────────────────────────────────────────

def _require_pseudo() -> tuple[str | None, str | None]:
    pseudo = request.form.get("pseudo", "").strip()
    if not pseudo:
        return None, "Veuillez entrer un pseudo."
    return pseudo, None


# ── Index ──────────────────────────────────────────────────────────────────────

@hub_bp.route("/", methods=["GET", "POST"])
def index():
    error = request.args.get("error")

    if request.method == "POST":
        action = request.form.get("action")
        pseudo, error = _require_pseudo()

        if not error:
            if action == "create":
                max_players = int(request.form.get("max_players", 4))
                room = create_room(pseudo, max_players)
                session["pseudo"] = pseudo
                session["game_id"] = room["id"]
                return redirect(url_for("hub.lobby", game_id=room["id"]))

            elif action == "join":
                game_id = request.form.get("game_id", "").strip().upper()
                room, error = join_room(game_id, pseudo)
                if not error:
                    session["pseudo"] = pseudo
                    session["game_id"] = room["id"]
                    if room["status"] == "playing":
                        if not get_game(room["id"]):
                            return redirect(url_for(
                                "hub.index",
                                error="Partie introuvable ou expirée.",
                            ))
                        return redirect(url_for("game.play", game_id=room["id"]))
                    return redirect(url_for("hub.lobby", game_id=room["id"]))

    return render_template("index.html", games=get_open_rooms(), error=error)

# ── Observer une partie en cours ───────────────────────────────────────────────

@hub_bp.route("/observe/<game_id>", methods=["POST"])
def observe(game_id):
    # Pseudo : formulaire, sinon session, sinon observateur anonyme
    pseudo = (
        request.form.get("pseudo", "").strip()
        or (session.get("pseudo") or "").strip()
        or "Observateur"
    )

    from backend.game import get_game
    game = get_game(game_id)
    if not game:
        return redirect(url_for(
            "hub.index",
            error="Partie introuvable ou expirée.",
        ))

    session["pseudo"] = pseudo
    session["observing_game_id"] = game.id
    # Redirige vers la vue observer en prenant la perspective du premier joueur par défaut
    first_player = game.players[0].name
    return redirect(url_for("game.board_as", game_id=game.id, player_name=first_player))


# ── Lobby ──────────────────────────────────────────────────────────────────────

@hub_bp.route("/lobby/<game_id>", methods=["GET"])
def lobby(game_id):
    room = get_room(game_id)
    if not room:
        return redirect(url_for("hub.index"))

    pseudo = session.get("pseudo", "Invité")
    error = request.args.get("error")
    is_host = (room["host"] == pseudo)

    # Si la partie a déjà démarré (ex: rechargement de page après lancement)
    if room["status"] == "playing":
        return redirect(url_for("game.play", game_id=game_id))

    # Calcul du total de cartes dans le deck perso (pour l'affichage)
    custom_deck = room.get("custom_deck") or {}
    custom_deck_total = sum(custom_deck.values()) if custom_deck else 0

    return render_template(
        "lobby.html",
        room=room,
        pseudo=pseudo,
        error=error,
        presets=load_presets(),
        is_host=is_host,
        catalog_nested=get_catalog_nested() if is_host else {},
        catalog_images=get_catalog_image_map() if is_host else {},
        type1_tabs=TYPE1_ORDER,          # ← importer aussi depuis cardCatalog
        custom_deck_total=custom_deck_total,
        bot_types=get_bot_types(),
        )

# Préfixe de nom par type de bot (le numéro est ajouté pour garantir l'unicité)
_BOT_NAME_PREFIXES = {
    "random": "Bot",
    "learning_easy": "Bot IA Facile",
    "learning_medium": "Bot IA Moyenne",
    "learning_expert": "Bot IA Experte",
}


@hub_bp.route('/lobby/<game_id>/add-bot', methods=['POST'])
def lobby_add_bot(game_id):
    room = get_room(game_id)
    if not room:
        return jsonify({"error": "Partie introuvable."}), 404
    if session.get("pseudo") != room["host"]:
        return jsonify({"error": "Seul l'hôte peut ajouter un bot."}), 403
    if room["status"] != "waiting":
        return jsonify({"error": "La partie a déjà commencé."}), 400
    if len(room["players"]) >= room["max_players"]:
        return jsonify({"error": "La partie est complète."}), 400

    data = request.get_json(silent=True) or {}
    bot_type = data.get("bot_type") or "random"
    if not isinstance(bot_type, str) or bot_type not in BOT_INTERFACES:
        return jsonify({"error": "Type de bot inconnu."}), 400

    existing_names = {
        p.get("name") if isinstance(p, dict) else p
        for p in room["players"]
    }
    prefix = _BOT_NAME_PREFIXES.get(bot_type, "Bot")
    bot_count = sum(
        1 for p in room["players"]
        if isinstance(p, dict) and p.get("is_bot")
        and (p.get("bot_type") or "random") == bot_type
    )
    n = bot_count + 1
    while f"{prefix} {n}" in existing_names:
        n += 1
    bot_name = f"{prefix} {n}"

    room['players'].append({'name': bot_name, 'is_bot': True, 'bot_type': bot_type})
    room_save(room)
    return jsonify({'players': room['players'], 'host': room['host']})


@hub_bp.route('/lobby/<game_id>/remove-bot', methods=['POST'])
def lobby_remove_bot(game_id):
    room = get_room(game_id)
    if not room:
        return jsonify({"error": "Partie introuvable."}), 404
    if session.get("pseudo") != room["host"]:
        return jsonify({"error": "Seul l'hôte peut retirer un bot."}), 403
    if room["status"] != "waiting":
        return jsonify({"error": "La partie a déjà commencé."}), 400

    data = request.get_json(silent=True) or {}
    name = data.get("name")
    if not name:
        return jsonify({"error": "Nom du bot manquant."}), 400

    room['players'] = [p for p in room['players']
                       if not (isinstance(p, dict) and p.get('name') == name and p.get('is_bot'))]
    room_save(room)
    return jsonify({'players': room['players'], 'host': room['host']})
# ── Statut JSON (polling des non-hôtes) ───────────────────────────────────────

@hub_bp.route("/lobby/<game_id>/status")
def room_status(game_id):
    room = get_room(game_id)
    if not room:
        return jsonify({"status": "not_found"}), 404
    return jsonify({
        "status": room["status"],
        "players": room["players"],
        "max_players": room["max_players"],
        "host": room["host"],
    })


# ── Sélection du preset (host uniquement) ─────────────────────────────────────

@hub_bp.route("/lobby/<game_id>/preset", methods=["POST"])
def choose_preset(game_id):
    pseudo = session.get("pseudo")
    preset_id = request.form.get("preset_id", "").strip()

    _, error = set_preset(game_id, pseudo, preset_id)
    if error:
        return redirect(url_for("hub.lobby", game_id=game_id, error=error))

    return redirect(url_for("hub.lobby", game_id=game_id))


# ── Deck personnalisé (host uniquement) ───────────────────────────────────────

@hub_bp.route("/lobby/<game_id>/custom-deck", methods=["POST"])
def custom_deck(game_id):
    """
    Reçoit un JSON { "deck": { card_id: count, ... } }
    et le stocke dans la room.
    """
    pseudo = session.get("pseudo")
    room = get_room(game_id)
    if not room:
        return jsonify({"error": "Partie introuvable."}), 404
    if pseudo != room["host"]:
        return jsonify({"error": "Seul l'hôte peut composer le deck."}), 403
    if room["status"] != "waiting":
        return jsonify({"error": "La partie a déjà commencé."}), 400

    data = request.get_json(silent=True)
    if not isinstance(data, dict) or "deck" not in data:
        return jsonify({"error": "Payload invalide."}), 400

    _, error = set_custom_deck(game_id, pseudo, data["deck"])
    if error:
        return jsonify({"error": error}), 400

    return jsonify({"ok": True})


# ── Quitter la salle ───────────────────────────────────────────────────────────

@hub_bp.route("/lobby/<game_id>/leave")
def leave(game_id):
    pseudo = session.pop("pseudo", None)
    session.pop("game_id", None)
    if pseudo:
        leave_room(game_id, pseudo)
    return redirect(url_for("hub.index"))