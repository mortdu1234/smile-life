"""Régressions : prise des métiers Bandit et Gourou (joueur courant évalué)."""
from __future__ import annotations

import pytest
from tests.helpers import make_card_game

from backend.core.Game import TurnState
from backend.core.Power import Power
from backend.core.cards.LoaderCard import build_card

CARD_IDS = ["bandit", "bandit_f", "gourou", "gourou_f"]
BLOCK_REASON = {
    "bandit": "Il y a une personne qui bloque les bandits",
    "bandit_f": "Il y a une personne qui bloque les bandits",
    "gourou": "Il y a une personne qui bloque les gourous",
    "gourou_f": "Il y a une personne qui bloque les gourous",
}
JOB_ALREADY_TAKEN_REASON = "Vous avez déja un métier"


def _assert_bandit_flag(card_id, player):
    expected = card_id.startswith("bandit")
    assert (Power.HAS_BEEN_BANDIT in player.get_power()) is expected


@pytest.mark.parametrize("card_id", CARD_IDS)
def test_bandit_gourou_played_when_last_player_has_job(card_id):
    game, (p0, p1, p2), _ = make_card_game(3)
    ecrivain = build_card("ecrivain")
    p2.add_card_to_played(ecrivain)
    card = build_card(card_id)
    p0.add_card_to_hand(card)
    game.player_turn = 0
    game.turn_state = TurnState.POSE

    assert card.can_be_played(p0, game) == (True, "")

    ok, reason = game.place_card(p0.id, card.id)
    assert ok is True and reason == ""
    assert p0.get_job() is card
    assert p2.get_job() is ecrivain
    assert card in p0.cards.values()
    assert card not in p0.hand
    _assert_bandit_flag(card_id, p0)
    assert Power.HAS_BEEN_BANDIT not in p2.get_power()


@pytest.mark.parametrize("card_id", CARD_IDS)
def test_bandit_gourou_refused_when_current_player_has_job(card_id):
    game, (p0, p1, p2), _ = make_card_game(3)
    ecrivain = build_card("ecrivain")
    p0.add_card_to_played(ecrivain)
    card = build_card(card_id)
    p0.add_card_to_hand(card)
    game.player_turn = 0
    game.turn_state = TurnState.POSE

    assert card.can_be_played(p0, game) == (False, JOB_ALREADY_TAKEN_REASON)

    ok, reason = game.place_card(p0.id, card.id)
    assert ok is False and reason == JOB_ALREADY_TAKEN_REASON
    assert card in p0.hand
    assert card not in p0.cards.values()
    assert p0.get_job() is ecrivain
    assert p2.get_job() is None
    assert game.player_turn == 0
    assert game.turn_state == TurnState.POSE


@pytest.mark.parametrize("card_id", CARD_IDS)
@pytest.mark.parametrize("blocker_index", (1, 2))
def test_bandit_gourou_blocked_by_policier(card_id, blocker_index):
    game, players, _ = make_card_game(3)
    p0, p1, p2 = players
    if blocker_index == 1:
        p2.add_card_to_played(build_card("ecrivain"))
    players[blocker_index].add_card_to_played(build_card("policier"))
    card = build_card(card_id)
    p0.add_card_to_hand(card)
    game.player_turn = 0
    game.turn_state = TurnState.POSE

    assert card.can_be_played(p0, game) == (False, BLOCK_REASON[card_id])

    ok, reason = game.place_card(p0.id, card.id)
    assert ok is False and reason == BLOCK_REASON[card_id]
    assert card in p0.hand
    assert p0.get_job() is None


@pytest.mark.parametrize("card_id", CARD_IDS)
def test_bandit_gourou_taken_from_discard_when_last_player_has_job(card_id):
    game, (p0, p1, p2), _ = make_card_game(3)
    ecrivain = build_card("ecrivain")
    p2.add_card_to_played(ecrivain)
    card = build_card(card_id)
    game.deck = [build_card("study__1") for _ in range(2)]
    game.discard = [card]
    game.player_turn = 0
    game.turn_state = TurnState.PIOCHE

    ok, reason = game.draw_card_from_discard(p0.id)
    assert ok is True and reason == ""
    assert p0.get_job() is card
    assert p2.get_job() is ecrivain
    assert card in p0.cards.values()
    assert card not in p0.hand
    assert game.discard == []
    _assert_bandit_flag(card_id, p0)
    assert Power.HAS_BEEN_BANDIT not in p2.get_power()


@pytest.mark.parametrize("card_id", CARD_IDS)
@pytest.mark.parametrize(
    "limit, study, reason",
    [
        (
            Power.JOB_MAX_STUDY_4,
            5,
            "Vous ne pouvez pas poser un métier avec plus de 4 d'étude",
        ),
        (
            Power.JOB_MAX_STUDY_5,
            6,
            "Vous ne pouvez pas poser un métier avec plus de 5 d'étude",
        ),
    ],
)
def test_job_study_limit_checked_on_current_player_only(card_id, limit, study, reason):
    # Limite portée par le dernier joueur (avec Écrivain) : p0 reste autorisé.
    game, (p0, p1, p2), _ = make_card_game(3)
    p2.add_card_to_played(build_card("ecrivain"))
    p2.add_power(limit)
    for _ in range(study):
        p0.add_card_to_played(build_card("study__1"))
    card = build_card(card_id)
    card.study = study
    assert card.can_be_played(p0, game) == (True, "")

    # Limite portée par p0 (sans métier) : p0 est bloqué par la limite.
    game, (p0, p1, p2), _ = make_card_game(3)
    p2.add_card_to_played(build_card("ecrivain"))
    for _ in range(study):
        p0.add_card_to_played(build_card("study__1"))
    p0.add_power(limit)
    card = build_card(card_id)
    card.study = study
    assert card.can_be_played(p0, game) == (False, reason)


@pytest.mark.parametrize("card_id", CARD_IDS)
def test_job_study_requirement_checked_on_current_player_only(card_id):
    # p2 a des études mais p0 n'en a pas : c'est le niveau de p0 qui décide.
    game, (p0, p1, p2), _ = make_card_game(3)
    p2.add_card_to_played(build_card("ecrivain"))
    for _ in range(5):
        p2.add_card_to_played(build_card("study__1"))
    card = build_card(card_id)
    card.study = 1
    assert card.can_be_played(p0, game) == (False, "Pas assez d'étude, 0<1")

    # Inversement, p0 avec l'étude requise peut poser malgré p2 sans étude.
    game, (p0, p1, p2), _ = make_card_game(3)
    p2.add_card_to_played(build_card("ecrivain"))
    p0.add_card_to_played(build_card("study__1"))
    card = build_card(card_id)
    card.study = 1
    assert card.can_be_played(p0, game) == (True, "")
