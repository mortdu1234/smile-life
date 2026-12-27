"""Régressions : Alcatras, immunité aux maléfices et Prison."""
from __future__ import annotations

from tests.helpers import make_card_game

from backend.core.Game import TurnState
from backend.core.PlayerCardGroup import PlayedCardGroup
from backend.core.Power import Power
from backend.core.cards.CardAttributes import Extention
from backend.core.cards.LoaderCard import build_card
from backend.core.roles.Ange import Ange

IMMUNE_REASON = "Aucune cible valide : les adversaires sont immunisés aux maléfices."


def _start_turn_p0(game):
    game.player_turn = 0
    game.turn_state = TurnState.POSE


def test_alcatras_grants_jail_and_prison_chain():
    game, (p0, p1), (io0, _) = make_card_game()
    alcatras = build_card("malefice__alcatras")
    p0.add_card_to_hand(alcatras)
    io0.player_queue = [p1]
    _start_turn_p0(game)

    assert alcatras.can_be_targeted(p1, game) is True
    ok, reason = game.place_card(p0.id, alcatras.id)
    assert ok is True and reason == ""
    assert Power.CAN_BE_JAILED in p1.get_power()
    assert alcatras in p1.cards.values()
    assert alcatras in p1.get_card_from_group(PlayedCardGroup.HARDSHIP)
    assert alcatras not in p0.hand and alcatras not in p0.cards.values()

    prison = build_card("prison")
    for _ in range(2):
        p1.add_card_to_hand(build_card("study__1"))
    deck_cards = [build_card("study__1") for _ in range(2)]
    game.deck = list(deck_cards)
    p0.add_card_to_hand(prison)
    io0.player_queue = [p1]
    _start_turn_p0(game)

    assert prison.can_be_targeted(p1, game) is True
    ok, reason = game.place_card(p0.id, prison.id)
    assert ok is True and reason == ""
    assert prison in p1.cards.values()
    assert prison in p1.get_card_from_group(PlayedCardGroup.HARDSHIP)
    assert prison not in p0.hand
    assert p1.skip_turn == 3
    assert len(p1.hand) == 2
    assert all(card in deck_cards for card in p1.hand)


def test_alcatras_refused_when_all_opponents_immune(caplog):
    for use_role in (True, False):
        game, (p0, p1), (io0, _) = make_card_game()
        if use_role:
            p1.set_role(Ange("img/roles/ange.png", Extention.FANTASTIQUE))
        else:
            p1.add_power(Power.NO_MALEFICES_EFFECT)
        alcatras = build_card("malefice__alcatras")
        p0.add_card_to_hand(alcatras)
        io0.player_queue = [p1]
        _start_turn_p0(game)

        assert alcatras.can_be_targeted(p1, game) is False
        assert alcatras._selection_cibles(game) == []
        assert alcatras.can_be_played(p0, game) == (False, IMMUNE_REASON)

        caplog.clear()
        with caplog.at_level("ERROR"):
            ok, reason = game.place_card(p0.id, alcatras.id)
        assert ok is False and reason == IMMUNE_REASON
        assert alcatras in p0.hand
        assert alcatras not in p1.cards.values()
        assert Power.CAN_BE_JAILED not in p1.get_power()
        assert game.player_turn == 0
        assert game.turn_state == TurnState.POSE
        assert "il y a une erreur lors du pouvoir" not in caplog.text

        # Défense en profondeur : l'immunité bloque aussi l'effet direct.
        alcatras.target_player = p1
        assert alcatras.apply_malefice_effect(p0, game) is False
        assert Power.CAN_BE_JAILED not in p1.get_power()


def test_alcatras_selection_skips_immune_opponents():
    game, (p0, p1, p2, p3), (io0, _, _, _) = make_card_game(4)
    p1.set_role(Ange("img/roles/ange.png", Extention.FANTASTIQUE))
    p3.add_power(Power.NO_MALEFICES_EFFECT)
    alcatras = build_card("malefice__alcatras")
    p0.add_card_to_hand(alcatras)
    io0.player_queue = [p2]

    asked = []
    original_ask_player = io0.ask_player

    def recording_ask_player(prompt, players, kind):
        asked.append(list(players))
        return original_ask_player(prompt, players, kind)

    io0.ask_player = recording_ask_player
    _start_turn_p0(game)

    assert alcatras._selection_cibles(game) == [p2]
    assert alcatras.can_be_played(p0, game) == (True, "")
    ok, reason = game.place_card(p0.id, alcatras.id)
    assert ok is True and reason == ""
    assert asked == [[p2]]
    assert Power.CAN_BE_JAILED in p2.get_power()
    assert Power.CAN_BE_JAILED not in p1.get_power()
    assert Power.CAN_BE_JAILED not in p3.get_power()
    assert alcatras in p2.cards.values()
    assert alcatras not in p1.cards.values() and alcatras not in p3.cards.values()


def test_other_malefice_blocked_on_immune_target_only():
    expected_powers = {
        "malefice__cas_burnas": (Power.CAN_BE_BURN_OUT, Power.CAN_BE_TAXED),
        "malefice__bis_repetitas": (Power.BIS_REPETITAS,),
    }
    for card_id, powers in expected_powers.items():
        # Cible immunisée : refus en amont par MaleficeCard.
        game, (p0, p1), (io0, _) = make_card_game()
        if card_id == "malefice__cas_burnas":
            p1.set_role(Ange("img/roles/ange.png", Extention.FANTASTIQUE))
        else:
            p1.add_power(Power.NO_MALEFICES_EFFECT)
        malefice = build_card(card_id)
        p0.add_card_to_hand(malefice)
        io0.player_queue = [p1]
        _start_turn_p0(game)

        assert malefice.can_be_targeted(p1, game) is False
        assert malefice._selection_cibles(game) == []
        assert malefice.can_be_played(p0, game) == (False, IMMUNE_REASON)
        ok, reason = game.place_card(p0.id, malefice.id)
        assert ok is False and reason == IMMUNE_REASON
        assert malefice in p0.hand
        assert all(p not in p1.get_power() for p in powers)

        # Cible non immunisée : effet inchangé.
        game, (p0, p1), (io0, _) = make_card_game()
        malefice = build_card(card_id)
        p0.add_card_to_hand(malefice)
        io0.player_queue = [p1]
        _start_turn_p0(game)

        assert malefice.can_be_targeted(p1, game) is True
        ok, reason = game.place_card(p0.id, malefice.id)
        assert ok is True and reason == ""
        assert all(p in p1.get_power() for p in powers)
        assert malefice in p1.cards.values()
        assert malefice not in p0.hand


def test_malefice_cancelled_selection_leaves_card_in_hand():
    game, (p0, p1), (io0, _) = make_card_game()
    alcatras = build_card("malefice__alcatras")
    p0.add_card_to_hand(alcatras)
    io0.player_queue = [None]
    _start_turn_p0(game)

    alcatras.play_card(game, p0)
    assert alcatras in p0.hand
    assert alcatras not in p0.cards.values()
    assert alcatras not in p1.cards.values()
    assert alcatras not in game.discard
    assert alcatras.target_player is None
    assert Power.CAN_BE_JAILED not in p1.get_power()


def test_alcatras_discard_preserves_bandit_jail_power():
    game, (p0, p1), _ = make_card_game()
    bandit = build_card("bandit")
    p1.add_card_to_played(bandit)
    assert p1.get_job() is bandit
    assert Power.CAN_BE_JAILED in p1.get_power()

    alcatras = build_card("malefice__alcatras")
    p1.add_card_to_played(alcatras)
    alcatras.target_player = p1
    p1.add_power(Power.CAN_BE_JAILED)
    assert Power.CAN_BE_JAILED in p1.power

    alcatras.discard_card(game, p1)
    assert Power.CAN_BE_JAILED not in p1.power
    assert Power.CAN_BE_JAILED in p1.get_power()
    assert Power.CAN_BE_JAILED in p1.get_job().get_power(p1)

    # Défaussement répété sans crash, pouvoir de Bandit toujours présent.
    alcatras.discard_card(game, p1)
    assert Power.CAN_BE_JAILED in p1.get_power()

    # Sans Bandit, la défausse retire bien CAN_BE_JAILED.
    game, (p0, p2), _ = make_card_game()
    alcatras = build_card("malefice__alcatras")
    p2.add_card_to_played(alcatras)
    alcatras.target_player = p2
    p2.add_power(Power.CAN_BE_JAILED)
    alcatras.discard_card(game, p2)
    assert Power.CAN_BE_JAILED not in p2.get_power()


def test_prison_handles_empty_and_short_hands():
    for initial_count in (0, 1, 2):
        game, (p0, p1), _ = make_card_game()
        prison = build_card("prison")
        initial_hand = [build_card("study__1") for _ in range(initial_count)]
        for card in initial_hand:
            p1.add_card_to_hand(card)
        deck_cards = [build_card("study__1") for _ in range(2)]
        game.deck = list(deck_cards)

        assert prison.hardship_effect(game, p1) is True
        assert p1.skip_turn == 3
        assert len(game.discard) == initial_count
        assert all(card in game.discard for card in initial_hand)
        assert all(card not in p1.hand for card in initial_hand)
        assert len(p1.hand) == 2
        assert sorted(card.id for card in p1.hand) == sorted(
            card.id for card in deck_cards
        )
        assert game.deck == []
