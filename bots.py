"""
bots.py
-------
Lance une partie complète entre deux bots aléatoires et affiche le résultat.

Usage (depuis la racine du projet) :
    python bots.py
    python bots.py --games 3
"""

import argparse
import json
import random

# ── Imports du projet ─────────────────────────────────────────────────────────
from backend.core.BotPlayer import BotPlayer
from backend.core.Game import Game, TurnState
from backend.game import _build_cards
from backend.userIo.botIO import BotIO

# ── Paramètres de simulation ──────────────────────────────────────────────────
MAX_TURNS    = 300   # sécurité anti-boucle infinie
MAX_STALLS   = 3     # tours consécutifs sans progression tolérés
MAX_ERRORS   = 20    # erreurs moteur préexistantes tolérées avant arrêt
DEFAULT_GAMES = 1    # nombre de parties lancées par défaut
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
#  Simulation d'une partie
# ─────────────────────────────────────────────────────────────────────────────

def simulate() -> None:
    print("=" * 60)
    print("       SIMULATION BOT vs BOT")
    print("=" * 60)

    # Création des bots
    bot1 = BotPlayer("Bot-Alpha", 0, BotIO())
    bot2 = BotPlayer("Bot-Beta",  1, BotIO())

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


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulation de parties bot vs bot.")
    parser.add_argument("--games", type=int, default=DEFAULT_GAMES,
                        help=f"nombre de parties à lancer (défaut : {DEFAULT_GAMES})")
    args = parser.parse_args()

    for _ in range(max(1, args.games)):
        simulate()


if __name__ == "__main__":
    main()
