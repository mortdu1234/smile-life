"""Régressions T2 : fin de partie, classement, idempotence, to_dict."""
from __future__ import annotations

from tests.helpers import make_engine_game

from backend.core.Game import GameStateKey, TurnState
from backend.core.cards.LoaderCard import build_card


def test_empty_deck_ends_game_in_draw_phase_without_skip():
    game = make_engine_game(bot=True)
    game.players[0].add_card_to_played(build_card("salary__1"))
    game.players[1].add_card_to_played(build_card("salary__1"))

    assert game.finished is False
    state = game.to_dict()
    assert state["finished"] is False
    assert state["ranking"] == []
    assert state["winners"] == []

    # Pioche vide mais le joueur courant doit passer un tour : pas de fin.
    game.deck = []
    game.turn_state = TurnState.PIOCHE
    game.players[0].skip_turn = 1
    ok, _ = game.draw_card_from_deck(game.players[0].get_id())
    assert ok is False and game.finished is False
    ok, _ = game.skip_turn(game.players[0].get_id())
    assert ok is True
    assert game.get_current_player().name == "Bob"
    assert game.turn_state == TurnState.PIOCHE
    assert game.players[1].skip_turn == 0
    assert game.finished is False

    # Tour suivant sans skip : la pioche vide déclenche la fin.
    ok, message = game.draw_card_from_deck(game.players[1].get_id())
    assert ok is False and "Pioche vide" in message and "terminée" in message
    assert game.finished is True
    assert game.winners == ["Alice", "Bob"]
    assert [entry["name"] for entry in game.ranking] == ["Alice", "Bob"]
    assert all(entry["smiles"] == game.players[0].get_smiles() for entry in game.ranking)
    assert game.ranking[1]["is_bot"] is True
    assert game.ranking[1]["bot_type"] == "random"
    assert game.ranking[0]["is_bot"] is False
    assert game.historique[-1] == "Partie terminée : pioche vide"


def test_end_game_is_idempotent_and_serialized():
    game = make_engine_game(bot=True)
    game.players[0].add_card_to_played(build_card("salary__1"))
    game.players[1].add_card_to_played(build_card("salary__1"))
    game.deck = []
    game.draw_card_from_deck(game.players[0].get_id())
    assert game.finished is True

    history_len = len(game.historique)
    ranking_snapshot = [dict(entry) for entry in game.ranking]
    game.end_game()
    assert game.finished is True
    assert game.ranking == ranking_snapshot
    assert game.winners == ["Alice", "Bob"]
    assert len(game.historique) == history_len

    state = game.to_dict()
    for key in ("finished", "winners", "ranking"):
        assert key in state, key
    assert state["finished"] is True
    assert state["winners"] == ["Alice", "Bob"]
    assert state["ranking"] == ranking_snapshot


def test_ranking_sorted_and_single_winner():
    game = make_engine_game()
    game.players[0].add_card_to_played(build_card("salary__1"))
    game.players[1].add_card_to_played(build_card("salary__1"))
    game.players[1].add_card_to_played(build_card("salary__1"))
    game.end_game()
    assert game.ranking[0]["name"] == "Bob"
    assert game.ranking[0]["smiles"] > game.ranking[1]["smiles"]
    assert game.winners == ["Bob"]


def test_empty_deck_outside_draw_phase_does_not_finish():
    game = make_engine_game()
    game.deck = []
    game.turn_state = TurnState.POSE
    result = game.draw_card_from_deck(game.get_current_player().get_id())
    assert isinstance(result, tuple)
    assert game.finished is False


def test_empty_deck_during_distribution_does_not_crash():
    game = make_engine_game()
    game.deck = []
    game.take_card_from_deck_to_player_hand(game.players[0])
    game.game_state[GameStateKey.ARC_EN_CIEL] = 1
    game.next_turn()
    game.take_card_from_deck_to_player_hand(game.players[0])
    game.first_round()
    assert game.finished is False
