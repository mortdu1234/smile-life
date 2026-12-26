"""
bots.py
-------
Lance une partie complète entre deux bots aléatoires et affiche le résultat.

Usage (depuis la racine du projet) :
    python bots.py
    python bots.py --games 3
    python bots.py --games 5 --bot1 learning_expert --bot2 random --seed 42 \
        --model /tmp/model.json --epsilon-start 0.4 --epsilon-end 0.1 --save-every 2
"""

import argparse
import json
import random

# ── Imports du projet ─────────────────────────────────────────────────────────
from backend.core.BotPlayer import BotPlayer
from backend.core.Game import Game, TurnState
from backend.game import BOT_INTERFACES, DEFAULT_BOT_TYPE, _build_cards
from backend.userIo.learningBotIO import LearningBotIO
from backend.userIo.learningModel import get_shared_model

# ── Paramètres de simulation ──────────────────────────────────────────────────
MAX_TURNS    = 300   # sécurité anti-boucle infinie
MAX_STALLS   = 3     # tours consécutifs sans progression tolérés
MAX_ERRORS   = 20    # erreurs moteur préexistantes tolérées avant arrêt
DEFAULT_GAMES = 1    # nombre de parties lancées par défaut
DEFAULT_SAVE_EVERY = 10
PRESET_PATH  = "preset/standard.json"


# ─────────────────────────────────────────────────────────────────────────────
#  Construction du deck
# ─────────────────────────────────────────────────────────────────────────────

def build_deck() -> tuple[list, list]:
    """Construit un deck mélangé et les rôles disponibles à partir du preset."""
    with open(PRESET_PATH, "r", encoding="utf-8") as f:
        preset = json.load(f)
    deck, availables_roles = _build_cards(preset)
    random.shuffle(deck)
    return deck, availables_roles


# ─────────────────────────────────────────────────────────────────────────────
#  Contournement d'un bug préexistant (hors périmètre de bots.py)
# ─────────────────────────────────────────────────────────────────────────────

def _apply_vengeance_workaround() -> None:
    """Rend le nom `Hardship` visible dans Vengeance.py sans modifier ce fichier.

    Bug préexistant : Vengeance.select_harship utilise `Hardship` alors que
    l'import est placé sous TYPE_CHECKING. On expose le symbole au module au
    runtime pour que la simulation puisse continuer, en le signalant.
    """
    import importlib
    from backend.core.cards.hardships.HardshipCard import Hardship

    module = importlib.import_module("backend.core.cards.specials.Vengeance")
    if not hasattr(module, "Hardship"):
        module.Hardship = Hardship
        print("[ATTENTION] Bug préexistant Vengeance (Hardship non importé) : "
              "contourné au runtime dans la simulation uniquement.")


# ─────────────────────────────────────────────────────────────────────────────
#  Détection de blocage
# ─────────────────────────────────────────────────────────────────────────────

def _state_signature(game: Game) -> tuple:
    """Empreinte compacte de l'état pour détecter un tour sans progression."""
    return (
        game.player_turn,
        game.turn_state,
        len(game.deck),
        len(game.discard),
        len(game.center_cards_played),
        tuple(len(p.get_hand()) for p in game.players),
        tuple(len(p.cards) for p in game.players),
        tuple(p.skip_turn for p in game.players),
        len(game.historique),
        tuple(sorted((str(k), v) for k, v in game.game_state.items())),
    )


# ─────────────────────────────────────────────────────────────────────────────
#  Helpers CLI / apprentissage
# ─────────────────────────────────────────────────────────────────────────────

def _positive_int(value: str) -> int:
    """Type argparse : entier strictement positif."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError(f"entier attendu : {value!r}")
    if number <= 0:
        raise argparse.ArgumentTypeError("doit être strictement positif")
    return number


def _is_learning_interface(interface) -> bool:
    return isinstance(interface, LearningBotIO) or hasattr(interface, "finish_episode")


def _create_bot_interface(bot_type: str):
    factory = BOT_INTERFACES.get(bot_type)
    if factory is None:
        choices = ", ".join(sorted(BOT_INTERFACES))
        raise ValueError(f"Type de bot inconnu : {bot_type!r} (choix : {choices})")
    return factory()


def _epsilon_for_game(
    epsilon_start: float | None,
    epsilon_end: float | None,
    index: int,
    total_games: int,
) -> float | None:
    """Décroissance linéaire de l'exploration entre le 1er et le dernier match."""
    if epsilon_start is None and epsilon_end is None:
        return None
    start = epsilon_end if epsilon_start is None else epsilon_start
    end = epsilon_start if epsilon_end is None else epsilon_end
    try:
        start = float(start)
        end = float(end)
    except (TypeError, ValueError):
        return None
    if total_games <= 1:
        value = start
    else:
        ratio = max(0.0, min(1.0, index / (total_games - 1)))
        value = start + (end - start) * ratio
    return max(0.0, min(1.0, value))


def _save_shared_model(context: str = "") -> bool:
    try:
        model = get_shared_model()
        saved = bool(model.flush())
        suffix = f" ({context})" if context else ""
        print(f"[MODEL] Sauvegarde{suffix} : {model.path} — {'ok' if saved else 'échec'}")
        return saved
    except Exception as exc:
        print(f"[ATTENTION] Sauvegarde du modèle impossible : {exc}")
        return False


def _print_model_summary() -> None:
    try:
        model = get_shared_model()
    except Exception as exc:
        print(f"[ATTENTION] Modèle partagé indisponible : {exc}")
        return
    print(
        f"[MODEL] {model.path} : {len(model.weights)} poids, "
        f"episodes={model.episodes}, turns={model.turns}, updates={model.updates}"
    )


def _print_summary(aggregate: dict[str, dict], total_games: int) -> None:
    print("\n" + "=" * 60)
    print(f"  BILAN SUR {total_games} PARTIE(S)")
    print("=" * 60)
    for name, stats in aggregate.items():
        games = max(1, stats["games"])
        mean_smiles = stats["smiles_total"] / games
        print(
            f"  {name:<15} ({stats['bot_type']:<15}) : "
            f"{stats['wins']} victoire(s), {stats['ties']} égalité(s), "
            f"{stats['smiles_total']} smiles au total (moyenne {mean_smiles:.2f})"
        )


# ─────────────────────────────────────────────────────────────────────────────
#  Simulation d'une partie
# ─────────────────────────────────────────────────────────────────────────────

def simulate(
    bot_type1: str = DEFAULT_BOT_TYPE,
    bot_type2: str = DEFAULT_BOT_TYPE,
    *,
    model_path: str | None = None,
    epsilon_start: float | None = None,
    epsilon_end: float | None = None,
    game_index: int = 0,
    total_games: int = 1,
) -> dict:
    print("=" * 60)
    print("       SIMULATION BOT vs BOT")
    print("=" * 60)

    if model_path is not None:
        get_shared_model(model_path)

    # Création des bots via les factories du registre partagé
    interface1 = _create_bot_interface(bot_type1)
    interface2 = _create_bot_interface(bot_type2)

    epsilon = _epsilon_for_game(epsilon_start, epsilon_end, game_index, total_games)
    if epsilon is not None:
        for interface in (interface1, interface2):
            if _is_learning_interface(interface):
                interface.epsilon = epsilon

    bot1 = BotPlayer("Bot-Alpha", 0, interface1, bot_type=bot_type1)
    bot2 = BotPlayer("Bot-Beta",  1, interface2, bot_type=bot_type2)

    _apply_vengeance_workaround()

    # Deck + rôles
    deck, availables_roles = build_deck()
    print(f"[INIT] Deck construit : {len(deck)} cartes")
    print(f"[INIT] Rôles disponibles : {len(availables_roles)}")

    # Partie
    game = Game(id="SIM-001", players=[bot1, bot2], deck=deck, availables_roles=availables_roles)
    game.first_round()
    print("[INIT] Partie lancée —\n")

    turn = 0
    stalled = 0
    engine_errors: list[str] = []
    end_reason = "limite de tours atteinte"

    while turn < MAX_TURNS:
        current = game.get_current_player()

        # Pioche vide : plus rien à piocher sauf si le joueur doit simplement passer.
        if not game.deck and game.turn_state == TurnState.PIOCHE and current.skip_turn <= 0:
            end_reason = "pioche vide"
            print(f"[INFO] Tour {turn + 1} — Pioche vide, fin de partie !")
            break

        before = _state_signature(game)
        try:
            current.get_interface().play_turn(current, game)
        except Exception as exc:  # bug moteur préexistant : on continue proprement
            error = f"{type(exc).__name__}: {exc}"
            engine_errors.append(error)
            print(f"[ATTENTION] Tour {turn + 1} — erreur moteur préexistante ignorée : {error}")
        turn += 1

        if _state_signature(game) == before:
            stalled += 1
            if stalled >= MAX_STALLS:
                end_reason = (
                    f"blocage détecté après {stalled} tours sans progression "
                    f"(état={game.turn_state.value}, pioche={len(game.deck)})"
                )
                print(f"[ATTENTION] Le bot {current.name} n'a pas pu progresser — {end_reason}")
                break
        else:
            stalled = 0

        if len(engine_errors) >= MAX_ERRORS:
            end_reason = f"trop d'erreurs moteur préexistantes ({len(engine_errors)})"
            print(f"[ATTENTION] {end_reason}")
            break

    # ── Résultats ─────────────────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print(f"  FIN DE PARTIE après {turn} tour(s) — {end_reason}")
    if engine_errors:
        print(f"  Erreurs moteur préexistantes rencontrées (ignorées) : {len(engine_errors)}")
    print("=" * 60)

    results = [(p, p.get_smiles()) for p in game.players]
    for player, score in results:
        print(f"  {player.name:<15} : {score} smiles  ({len(player.cards)} cartes posées)")

    best_score = max(score for _, score in results)
    winners = [player for player, score in results if score == best_score]
    if len(winners) > 1:
        names = " et ".join(p.name for p in winners)
        print(f"\n🤝  ÉGALITÉ : {names} avec {best_score} smiles !")
    else:
        print(f"\n🏆  VAINQUEUR : {winners[0].name} avec {best_score} smiles !")

    print("\n── Historique des dernières actions ──")
    for line in game.historique:
        print(f"  • {line}")
    print("=" * 60)

    # ── Hooks d'apprentissage : fin d'épisode (une fois par interface IA) ────
    learning_players = [
        (player, player.get_interface())
        for player in game.players
        if _is_learning_interface(player.get_interface())
    ]
    for player, interface in learning_players:
        try:
            interface.finish_episode(player, game)
        except Exception as exc:
            print(f"[ATTENTION] Hook finish_episode ignoré pour {player.name} : {exc}")

    return {
        "tie": len(winners) > 1,
        "used_learning": bool(learning_players),
        "turns": turn,
        "end_reason": end_reason,
        "players": [
            {
                "name": player.name,
                "bot_type": getattr(player, "bot_type", DEFAULT_BOT_TYPE),
                "smiles": score,
                "is_winner": player in winners,
            }
            for player, score in results
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulation de parties bot vs bot.")
    parser.add_argument("--games", type=int, default=DEFAULT_GAMES,
                        help=f"nombre de parties à lancer (défaut : {DEFAULT_GAMES})")
    parser.add_argument("--bot1", choices=sorted(BOT_INTERFACES), default=DEFAULT_BOT_TYPE,
                        help=f"type du bot 1 (défaut : {DEFAULT_BOT_TYPE})")
    parser.add_argument("--bot2", choices=sorted(BOT_INTERFACES), default=DEFAULT_BOT_TYPE,
                        help=f"type du bot 2 (défaut : {DEFAULT_BOT_TYPE})")
    parser.add_argument("--seed", type=int, default=None,
                        help="graine aléatoire pour un run déterministe")
    parser.add_argument("--model", type=str, default=None,
                        help="chemin du modèle partagé (défaut : modèle partagé standard)")
    parser.add_argument("--epsilon-start", type=float, default=None,
                        help="exploration initiale des bots IA (décroissance linéaire)")
    parser.add_argument("--epsilon-end", type=float, default=None,
                        help="exploration finale des bots IA (décroissance linéaire)")
    parser.add_argument("--save-every", type=_positive_int, default=DEFAULT_SAVE_EVERY,
                        help=f"sauvegarde du modèle toutes les K parties (défaut : {DEFAULT_SAVE_EVERY})")
    args = parser.parse_args()

    if (args.epsilon_start is None) != (args.epsilon_end is None):
        parser.error("--epsilon-start et --epsilon-end doivent être fournis ensemble.")

    if args.seed is not None:
        random.seed(args.seed)

    total_games = max(1, args.games)
    aggregate: dict[str, dict] = {}
    model_active = args.model is not None

    for index in range(total_games):
        result = simulate(
            args.bot1,
            args.bot2,
            model_path=args.model,
            epsilon_start=args.epsilon_start,
            epsilon_end=args.epsilon_end,
            game_index=index,
            total_games=total_games,
        )
        if result["used_learning"]:
            model_active = True

        for entry in result["players"]:
            stats = aggregate.setdefault(entry["name"], {
                "bot_type": entry["bot_type"],
                "games": 0,
                "wins": 0,
                "ties": 0,
                "smiles_total": 0,
            })
            stats["bot_type"] = entry["bot_type"]
            stats["games"] += 1
            stats["smiles_total"] += entry["smiles"]
            if result["tie"]:
                stats["ties"] += 1
            elif entry["is_winner"]:
                stats["wins"] += 1

        if (
            model_active
            and (index + 1) % args.save_every == 0
            and (index + 1) < total_games
        ):
            _save_shared_model(f"toutes les {args.save_every} partie(s)")

    _print_summary(aggregate, total_games)
    if model_active:
        _save_shared_model("fin de run")
        _print_model_summary()


if __name__ == "__main__":
    main()
