"""Fonctions et doubles de test partagés par la suite pytest."""
from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

from backend.core.BotPlayer import BotPlayer
from backend.core.Game import Game, GameStateKey
from backend.core.Player import Player
from backend.core.cards.Card import Card
from backend.core.cards.CardAttributes import Extention
from backend.core.cards.LoaderCard import build_card
from backend.userIo.botIO import BotIO
from backend.userIo.web import WebIO


class ScriptedIO(BotIO):
    """BotIO scripté : les réponses sont fournies par des files d'attente."""

    def __init__(self):
        super().__init__()
        self.card_queue = []
        self.player_queue = []
        self.shown = []
        self.asked_cards = []

    def ask_card(self, prompt, cards, kind):
        self.asked_cards.append(list(cards))
        if self.card_queue:
            return self.card_queue.pop(0)
        return cards[0] if cards else None

    def ask_player(self, prompt, players, kind):
        if self.player_queue:
            return self.player_queue.pop(0)
        return players[0] if players else None

    def show_cards(self, title, prompt, cards):
        self.shown.append((title, prompt, list(cards)))


class FailingCard(Card):
    """Carte dont l'effet échoue (retourne False)."""

    def __init__(self):
        super().__init__(9001, "img/fallback.png", 0, Extention.BASE)

    def get_name(self):
        return "FailingCard"

    def apply_card_effect(self, game, current_player):
        return False


def make_card_game(n=2):
    """Partie minimaliste avec interfaces scriptées et pioche/défausse vides."""
    ios = [ScriptedIO() for _ in range(n)]
    players = [Player(f"P{i}", i, ios[i]) for i in range(n)]
    deck = [build_card("study__1") for _ in range(5 * n)]
    game = Game("TEST", players, deck, [])
    for player in players:
        player.hand.clear()
    game.deck = []
    game.discard = []
    game.cards_removed = []
    game.game_state = {key: 0 for key in GameStateKey}
    return game, players, ios


def all_locations(game, players):
    """Toutes les zones où une carte peut se trouver (hors centre/rivière)."""
    locations = []
    for player in players:
        locations += list(player.hand) + list(player.cards.values())
    locations += list(game.deck) + list(game.discard) + list(game.cards_removed)
    return locations


def assert_unique(card, locations, expected_count=1):
    count = sum(1 for candidate in locations if candidate is card)
    assert count == expected_count, (
        f"{card.get_name()} présent {count} fois, attendu {expected_count}"
    )


def make_engine_game(deck_id="salary__1", count=12, bot=False):
    """Partie à deux joueurs avec pioche contrôlée (pour fin de partie)."""
    players = [Player("Alice", 0, WebIO())]
    if bot:
        players.append(BotPlayer("Bob", 1, BotIO(), bot_type="random"))
    else:
        players.append(Player("Bob", 1, WebIO()))
    deck = [build_card(deck_id) for _ in range(count)]
    return Game("T2", players, deck, [])
