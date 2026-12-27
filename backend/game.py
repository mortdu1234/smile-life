"""
Logique métier de la partie.
Responsabilités :
  - Charger les presets JSON
  - Construire le deck (liste de Card) via le registre de cartes
  - Instancier Game() et Player()
  - Exposer les actions de jeu (piocher, jouer une carte, passer le tour…)

Aucune dépendance Flask ici.
"""
from __future__ import annotations
import logging

import json
import random
from collections.abc import Callable
from pathlib import Path

from backend.core.BotPlayer import BotPlayer
from backend.core.roles.PlayerRole import PlayerRole

from .webSocket import broadcast_game
from .userIo.interface import UserIO
from .userIo.web import WebIO
from .userIo.botIO import BotIO
from .userIo.learningBotIO import LearningBotIO

from .core.Game import Game
from .core.Player import Player
from .core.cards.Card import Card

from .hub import get_room, mark_playing
from .store import game_save, game_get, game_delete
from .core.cards.LoaderCard import build_card


# ── Registre des interfaces de bots : bot_type -> factory UserIO ───────────────
# Point d'extension : ajouter une entrée ici pour un nouveau type de bot.
logger = logging.getLogger(__name__)

BOT_INTERFACES: dict[str, Callable[[], UserIO]] = {
    "random": BotIO,
    "learning_easy": lambda: LearningBotIO(epsilon=0.30, bot_type="learning_easy"),
    "learning_medium": lambda: LearningBotIO(epsilon=0.12, bot_type="learning_medium"),
    "learning_expert": lambda: LearningBotIO(epsilon=0.03, bot_type="learning_expert"),
}

DEFAULT_BOT_TYPE = "random"

BOT_TYPE_LABELS: list[dict] = [
    {"value": "random", "label": "Aléatoire", "level": None},
    {"value": "learning_easy", "label": "IA Facile", "level": "facile"},
    {"value": "learning_medium", "label": "IA Moyenne", "level": "moyen"},
    {"value": "learning_expert", "label": "IA Experte", "level": "expert"},
]


def get_bot_types() -> list[dict]:
    """Retourne les types de bots sélectionnables dans le lobby."""
    return [dict(entry) for entry in BOT_TYPE_LABELS]

# ── Presets ────────────────────────────────────────────────────────────────────

_ROOT = Path(__file__).parent.parent
PRESET_DIR = next(
    (p for p in [_ROOT / "preset", _ROOT / "presets"] if p.exists()),
    _ROOT / "presets",
)


def _card_count(deck_spec: dict) -> int:
    return sum(int(v) for v in deck_spec.values() if int(v) > 0)


def load_presets() -> list[dict]:
    """Retourne les métadonnées de tous les presets (triés par nom de fichier)."""
    if not PRESET_DIR.exists():
        return []
    result = []
    for path in sorted(PRESET_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            result.append({
                "id": data["id"],
                "label": data["label"],
                "description": data.get("description", ""),
                "card_count": _card_count(data.get("deck", {})),
            })
        except (KeyError, json.JSONDecodeError):
            continue
    return result


def load_preset(preset_id: str) -> dict | None:
    """Retourne le preset complet ou None."""
    if not PRESET_DIR.exists():
        return None
    for path in PRESET_DIR.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("id") == preset_id:
                return data
        except (KeyError, json.JSONDecodeError):
            continue
    return None


# ── Construction du deck ───────────────────────────────────────────────────────

def _build_cards(preset: dict) -> tuple[list[Card], list[PlayerRole]]:
    cards: list[Card] = []
    availables_roles: list[PlayerRole] = []
    skipped: list[str] = []

    for card_id, count in preset.get("deck", {}).items():
        count = int(count)
        if count == 0:
            continue
        for _ in range(count):
            card = build_card(card_id)
                
            if card is not None:
                if isinstance(card, PlayerRole):
                    availables_roles.append(card)
                else:
                    cards.append(card)
            else:

                if card_id not in skipped:
                    skipped.append(card_id)

    if skipped:
        logger.warning(f"[card_registry] card_id inconnus ignorés : {skipped}")

    random.shuffle(cards)
    return cards, availables_roles


# ── Cycle de vie de la partie ──────────────────────────────────────────────────

def start_game(game_id: str, host_pseudo: str) -> tuple[Game | None, str | None]:
    room = get_room(game_id)
    if not room:
        return None, "Partie introuvable."
    if room["host"] != host_pseudo:
        return None, "Seul l'hôte peut lancer la partie."
    if room["status"] != "waiting":
        return None, "La partie a déjà été lancée."

    # ── Résolution du deck : custom_deck > preset_id ───────────────────────────
    if room.get("custom_deck"):
        deck, availables_roles = _build_cards({"deck": room["custom_deck"]})
        if not deck:
            return None, "Le deck personnalisé ne contient aucune carte valide."

    elif room.get("preset_id"):
        preset = load_preset(room["preset_id"])
        if not preset:
            return None, f"Preset « {room['preset_id']} » introuvable."
        deck, availables_roles = _build_cards(preset)

    else:
        return None, "Aucun deck sélectionné."

    players = []
    for idx, entry in enumerate(room["players"]):
        if isinstance(entry, dict) and entry.get("is_bot"):
            bot_type = entry.get("bot_type")
            if not bot_type:
                bot_type = DEFAULT_BOT_TYPE
            io_factory = BOT_INTERFACES.get(bot_type)
            if io_factory is None:
                logger.warning(
                    f"[bots] bot_type inconnu « {bot_type} » pour {entry.get('name')} : "
                    f"repli sur {DEFAULT_BOT_TYPE}"
                )
                bot_type = DEFAULT_BOT_TYPE
                io_factory = BOT_INTERFACES[DEFAULT_BOT_TYPE]
            bot = BotPlayer(entry["name"], idx, io_factory(), bot_type=bot_type)
            players.append(bot)
        else:
            name = entry if isinstance(entry, str) else entry["name"]
            players.append(Player(name, idx, WebIO()))

    game = Game(id=game_id, players=players, deck=deck, availables_roles=availables_roles)
    game_save(game)
    mark_playing(game_id)
    game.first_round()

    return game, None


def get_game(game_id: str) -> Game | None:
    return game_get(game_id)


def end_game(game_id: str) -> None:
    game_delete(game_id)