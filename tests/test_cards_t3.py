"""Régressions T3 : cartes corrigées et absence de contournements legacy."""
from __future__ import annotations

from tests.helpers import (
    FailingCard,
    all_locations,
    assert_unique,
    make_card_game,
)

from backend.core.Game import GameStateKey, TurnState
from backend.core.Power import Power
from backend.core.PlayerCardGroup import PlayedCardGroup
from backend.core.cards.LoaderCard import build_card
from backend.core.cards.specials.Chance import Chance


def test_etoile_filante_no_duplicate_no_loss():
    # Succès : défausse -> main -> posée immédiatement, une seule copie.
    game, (p0, p1), (io0, _) = make_card_game()
    etoile = build_card("etoile_filante")
    chosen = build_card("study__1")
    other = build_card("arc_en_ciel")
    p0.add_card_to_hand(etoile)
    game.discard = [chosen, other]
    io0.card_queue = [chosen]
    etoile.play_card(game, p0)
    assert etoile in p0.cards.values() and etoile not in p0.hand
    assert chosen in p0.cards.values() and chosen not in p0.hand
    assert chosen not in game.discard
    assert other in game.discard
    locations = all_locations(game, [p0, p1])
    assert_unique(chosen, locations)
    assert_unique(etoile, locations)
    assert game.discard.count(chosen) == 0

    # Annulation : rien de perdu, Étoile Filante non posée.
    game, (p0, p1), (io0, _) = make_card_game()
    etoile = build_card("etoile_filante")
    chosen = build_card("study__1")
    p0.add_card_to_hand(etoile)
    game.discard = [chosen]
    io0.card_queue = [None]
    etoile.play_card(game, p0)
    assert etoile in p0.hand and etoile not in p0.cards.values()
    assert chosen in game.discard and chosen not in p0.hand

    # Carte choisie impossible à jouer : retour défausse, pas dans la main.
    game, (p0, p1), (io0, _) = make_card_game()
    etoile = build_card("etoile_filante")
    failing = FailingCard()
    p0.add_card_to_hand(etoile)
    game.discard = [failing]
    io0.card_queue = [failing]
    etoile.play_card(game, p0)
    assert etoile in p0.hand
    assert failing in game.discard
    assert failing not in p0.hand and failing not in p0.cards.values()
    assert_unique(failing, all_locations(game, [p0, p1]))

    # Défausse vide : effet impossible.
    game, (p0, p1), _ = make_card_game()
    etoile = build_card("etoile_filante")
    p0.add_card_to_hand(etoile)
    assert etoile.apply_card_effect(game, p0) is False


def test_medium_shows_real_top_cards():
    game, (p0, _), (io0, _) = make_card_game()
    medium = build_card("medium")
    cards = [build_card("study__1") for _ in range(15)]
    game.deck = list(cards)
    assert medium.apply_card_effect(game, p0) is True
    shown = io0.shown[-1][2]
    assert shown == list(reversed(cards[-13:]))  # 13 premières, sommet en tête
    assert len(shown) == 13
    assert game.deck == cards  # pioche inchangée

    # Pioche plus courte que 13.
    game.deck = cards[:5]
    assert medium.apply_card_effect(game, p0) is True
    assert io0.shown[-1][2] == list(reversed(cards[:5]))

    # Pioche vide.
    game.deck = []
    assert medium.apply_card_effect(game, p0) is True
    assert io0.shown[-1][2] == []


def test_divorce_only_removes_marriage():
    # Cas AVEC adultère : mariage, adultère et enfants partent en défausse.
    game, (p0, p1), _ = make_card_game()
    divorce = build_card("divorce")
    marriage = build_card("marriage__montcuq")
    adultery = build_card("adultery")
    child = build_card("diana")
    p1.add_card_to_played(marriage)
    p1.add_card_to_played(adultery)
    p1.add_card_to_played(child)
    assert divorce.can_be_targeted(p1, game) is True
    assert divorce.can_be_targeted(p0, game) is False
    assert divorce.hardship_effect(game, p1) is True
    assert p1.get_wedding() is None
    assert p1.get_adultery() is None
    for card in (marriage, adultery, child):
        assert card in game.discard and card not in p1.cards.values()
    assert child not in p1.get_card_from_group(PlayedCardGroup.CHILDREN)

    # Cas SANS adultère : seul le mariage est retiré, l'enfant reste devant p1.
    game, (p0, p1), _ = make_card_game()
    divorce = build_card("divorce")
    marriage = build_card("marriage__montcuq")
    child = build_card("diana")
    p1.add_card_to_played(marriage)
    p1.add_card_to_played(child)
    assert divorce.hardship_effect(game, p1) is True
    assert p1.get_wedding() is None
    assert marriage in game.discard and marriage not in p1.cards.values()
    assert child in p1.cards.values()
    assert child in p1.get_card_from_group(PlayedCardGroup.CHILDREN)
    assert child not in game.discard

    # Cible sans mariage : pas d'assertion, retour False.
    game, (p0, p1), _ = make_card_game()
    divorce = build_card("divorce")
    assert divorce.can_be_targeted(p1, game) is False
    assert divorce.hardship_effect(game, p1) is False

    # Cible immunisée.
    game, (p0, p1), _ = make_card_game()
    divorce = build_card("divorce")
    p1.add_card_to_played(build_card("marriage__montcuq"))
    p1.add_power(Power.NO_DIVORCE)
    assert divorce.can_be_targeted(p1, game) is False

    # Jeu complet avec sélection de cible.
    game, (p0, p1), (io0, _) = make_card_game()
    divorce = build_card("divorce")
    marriage = build_card("marriage__montcuq")
    p1.add_card_to_played(marriage)
    p0.add_card_to_hand(divorce)
    io0.player_queue = [p1]
    divorce.play_card(game, p0)
    assert divorce in p1.cards.values() and divorce not in p0.hand
    assert marriage in game.discard


def test_adultery_discard_any_phase():
    for phase in (
        TurnState.PIOCHE,
        TurnState.POSE,
        TurnState.IN_DISCARDING,
        TurnState.IN_PLACING,
    ):
        game, (p0, _), _ = make_card_game()
        adultery = build_card("adultery")
        p0.add_card_to_played(adultery)
        game.player_turn = 0
        game.turn_state = phase
        success, message = game.discard_adultery_card(p0.id, adultery.get_id())
        assert success is True, (phase, message)
        assert adultery in game.discard
        assert adultery not in p0.cards.values()
        assert adultery not in p0.get_card_from_group(PlayedCardGroup.VIE_PERSONNELLE)
        assert p0.get_adultery() is None
        assert game.player_turn == 0
        assert game.turn_state == phase


def test_flirt_adultery_ignores_limit_and_not_stealable():
    # a) Un joueur en adultère peut poser un 6e flirt, qui ne compte pas.
    game, (p0, _), _ = make_card_game()
    p0.add_card_to_played(build_card("marriage__montcuq"))
    for _ in range(5):
        p0.add_card_to_played(build_card("flirt__bar"))
    flirt_ref = build_card("flirt__bar")
    assert flirt_ref.count_number_flirt(p0) == 5
    p0.add_card_to_played(build_card("adultery"))
    sixth = build_card("flirt__parc")
    assert sixth.can_be_played(p0, game)[0] is True
    p0.add_card_to_played(sixth)
    assert sixth.count is False
    assert flirt_ref.count_number_flirt(p0) == 5

    # b) Un flirt posé sous adultère (count=False) n'est pas volable.
    game, (p0, p1), _ = make_card_game()
    p0.add_card_to_played(build_card("adultery"))
    p0_flirt = build_card("flirt__parc")
    p0.add_card_to_played(p0_flirt)
    assert p0_flirt.count is False
    p1_flirt = build_card("flirt__parc")
    p1.add_card_to_hand(p1_flirt)
    p1_flirt.play_card(game, p1)
    assert p0_flirt in p0.cards.values()
    assert p0_flirt not in p1.cards.values()
    assert p1_flirt in p1.cards.values()

    # b) Un dernier flirt volable (count=True) du même lieu est volé par p1.
    game, (p0, p1), _ = make_card_game()
    p0_flirt = build_card("flirt__parc")
    p0.add_card_to_played(p0_flirt)
    assert p0_flirt.count is True
    p1_flirt = build_card("flirt__parc")
    p1.add_card_to_hand(p1_flirt)
    p1_flirt.play_card(game, p1)
    assert p0_flirt in p1.cards.values()
    assert p0_flirt not in p0.cards.values()
    assert p1_flirt in p1.cards.values()

    # c) Un joueur en adultère vole quand même le flirt volable de p0 non marié.
    game, (p0, p1), _ = make_card_game()
    p0_flirt = build_card("flirt__parc")
    p0.add_card_to_played(p0_flirt)
    p1.add_card_to_played(build_card("marriage__montcuq"))
    p1.add_card_to_played(build_card("adultery"))
    p1_flirt = build_card("flirt__parc")
    p1.add_card_to_hand(p1_flirt)
    p1_flirt.play_card(game, p1)
    assert p0_flirt in p1.cards.values()
    assert p0_flirt not in p0.cards.values()
    assert p1_flirt in p1.cards.values()


def test_draw_discard_blocks_own_discard():
    # a) Le joueur courant ne peut pas reprendre sa propre défausse.
    game, (p0, p1), _ = make_card_game()
    game.deck = [build_card("study__1")]
    study = build_card("study__1")
    p0.add_card_to_hand(study)
    game.player_turn = 0
    game.turn_state = TurnState.POSE
    success, message = game.discard_card_from_hand(p0.id, study.get_id())
    assert success is True, message
    assert study in game.discard
    game.player_turn = 0
    game.turn_state = TurnState.PIOCHE
    success, message = game.draw_card_from_discard(p0.id)
    assert success is False
    assert message
    assert study in game.discard

    # b) Un autre joueur peut reprendre la carte défaussée par p0.
    game, (p0, p1), _ = make_card_game()
    game.deck = [build_card("study__1")]
    study = build_card("study__1")
    p0.add_card_to_hand(study)
    game.player_turn = 0
    game.turn_state = TurnState.POSE
    success, message = game.discard_card_from_hand(p0.id, study.get_id())
    assert success is True, message
    game.player_turn = 1
    game.turn_state = TurnState.PIOCHE
    success, message = game.draw_card_from_discard(p1.id)
    assert success is True, message
    assert study in p1.cards.values()
    assert study not in game.discard

    # c) Carte sans propriétaire enregistré : prenable par p0.
    game, (p0, _), _ = make_card_game()
    game.deck = [build_card("study__1")]
    study = build_card("study__1")
    game.discard.append(study)
    game.player_turn = 0
    game.turn_state = TurnState.PIOCHE
    success, message = game.draw_card_from_discard(p0.id)
    assert success is True, message
    assert study in p0.cards.values()
    assert study not in game.discard

    # d) add_card_to_discard enregistre le propriétaire et bloque sa reprise.
    game, (p0, _), _ = make_card_game()
    game.deck = [build_card("study__1")]
    study = build_card("study__1")
    game.add_card_to_discard(study, player_id=p0.id)
    game.player_turn = 0
    game.turn_state = TurnState.PIOCHE
    success, message = game.draw_card_from_discard(p0.id)
    assert success is False
    assert message
    assert study in game.discard


def test_burnout_immunity_and_bis_repetitas():
    game, (p0, p1), _ = make_card_game()
    burnout = build_card("burnout")
    assert burnout.can_be_targeted(p1, game) is False
    # CAN_BE_BURN_OUT autorise la cible sans métier.
    p1.add_power(Power.CAN_BE_BURN_OUT)
    assert burnout.can_be_targeted(p1, game) is True
    # L'immunité prime sur CAN_BE_BURN_OUT.
    p1.add_power(Power.NO_BURNOUT)
    assert burnout.can_be_targeted(p1, game) is False
    p1.remove_power(Power.NO_BURNOUT)

    # Avec un métier.
    p1.add_card_to_played(build_card("medium"))
    assert burnout.can_be_targeted(p1, game) is True
    p1.add_power(Power.NO_BURNOUT)
    assert burnout.can_be_targeted(p1, game) is False
    p1.add_power(Power.CAN_BE_BURN_OUT)
    assert burnout.can_be_targeted(p1, game) is False
    p1.remove_power(Power.NO_BURNOUT)

    # BIS_REPETITAS double la durée.
    p1.skip_turn = 0
    assert burnout.hardship_effect(game, p1) is True
    assert p1.skip_turn == 1
    p1.add_power(Power.BIS_REPETITAS)
    p1.skip_turn = 0
    assert burnout.hardship_effect(game, p1) is True
    assert p1.skip_turn == 2

    # Le joueur courant n'est jamais ciblé.
    p1.remove_power(Power.BIS_REPETITAS)
    p1.remove_power(Power.CAN_BE_BURN_OUT)
    assert burnout.can_be_targeted(p0, game) is False


def test_chance_two_discarded_cancel_and_short_deck():
    # 3 piochées, 1 gardée en main, 2 défaussées.
    game, (p0, p1), (io0, _) = make_card_game()
    chance = build_card("chance")
    c1, c2, c3, c4 = [build_card("study__1") for _ in range(4)]
    game.deck = [c1, c2, c3, c4]  # sommet = c4
    p0.add_card_to_hand(chance)
    io0.card_queue = [c3]
    chance.play_card(game, p0)
    assert chance in p0.cards.values() and chance not in p0.hand
    assert c3 in p0.hand
    assert c4 in game.discard and c2 in game.discard
    assert c1 in game.deck and len(game.deck) == 1
    assert game.game_state[GameStateKey.CHANCE] == 1
    assert_unique(c3, all_locations(game, [p0, p1]))

    # Annulation : cartes piochées défaussées, compteur inchangé, carte en main.
    game, (p0, _), (io0, _) = make_card_game()
    chance = build_card("chance")
    drawn = [build_card("study__1") for _ in range(3)]
    game.deck = list(drawn)
    p0.add_card_to_hand(chance)
    io0.card_queue = [None]
    chance.play_card(game, p0)
    assert chance in p0.hand and chance not in p0.cards.values()
    assert len(game.deck) == 0
    assert all(card in game.discard for card in drawn)
    assert game.game_state[GameStateKey.CHANCE] == 0

    # Pioche de 1 ou 2 cartes.
    for count in (1, 2):
        game, (p0, _), (io0, _) = make_card_game()
        chance = build_card("chance")
        cards = [build_card("study__1") for _ in range(count)]
        game.deck = list(cards)
        io0.card_queue = [cards[0]]
        assert chance.can_be_played(p0, game)[0] is True
        assert chance.apply_card_effect(game, p0) is True
        assert cards[0] in p0.hand
        assert all(card in game.discard for card in cards[1:])
        assert game.game_state[GameStateKey.CHANCE] == 1

    # Pioche vide.
    game, (p0, _), _ = make_card_game()
    chance = build_card("chance")
    assert chance.can_be_played(p0, game)[0] is False
    assert chance.apply_card_effect(game, p0) is False
    assert game.game_state[GameStateKey.CHANCE] == 0
    assert not hasattr(Chance, "get_available_card")


def test_attentat_children_removed_and_legion_guard():
    game, (p0, p1, p2), _ = make_card_game(3)
    attentat = build_card("attentat")
    child_p0 = build_card("diana")
    child_p1 = build_card("harry")
    child_p1_protected = build_card("hermione")
    child_p1_protected.set_protected()
    child_p2 = build_card("lara")
    p0.add_card_to_played(child_p0)
    p1.add_card_to_played(child_p1)
    p1.add_card_to_played(child_p1_protected)
    p2.add_card_to_played(child_p2)
    p2.add_power(Power.CHILDREN_PROTECTED)
    p0.add_card_to_hand(attentat)
    attentat.play_card(game, p0)

    # Enfants non protégés supprimés définitivement.
    for player, child in ((p0, child_p0), (p1, child_p1)):
        assert child not in player.cards.values()
        assert child not in player.get_card_from_group(PlayedCardGroup.CHILDREN)
        assert child in game.cards_removed
        assert child not in game.discard
    # Enfant protégé et enfants d'un joueur protégé conservés.
    assert child_p1_protected in p1.cards.values()
    assert child_p2 in p2.cards.values() and child_p2 not in game.cards_removed
    # Attentat reste chez celui qui l'a posé.
    assert attentat in p0.cards.values()
    assert attentat in p0.get_card_from_group(PlayedCardGroup.HARDSHIP)
    assert attentat not in p0.hand
    assert attentat not in p1.cards.values()
    # HAS_DONE_ATTENTAT bloque Légion pour le poseur seulement.
    assert Power.HAS_DONE_ATTENTAT in p0.get_power()
    legion = build_card("legion")
    assert legion.can_be_played(p0, game)[0] is False
    assert legion.can_be_played(p1, game)[0] is True


def test_vengeance_without_import_workaround():
    import backend.core.cards.specials.Vengeance as vengeance_module

    assert not hasattr(vengeance_module, "Hardship")
    game, (p0, p1), (io0, _) = make_card_game()
    accident = build_card("accident")
    p0.add_card_to_played(accident)
    vengeance = build_card("vengeance")
    p0.add_card_to_hand(vengeance)
    io0.card_queue = [accident]
    io0.player_queue = [p1]
    vengeance.play_card(game, p0)
    assert vengeance in p0.cards.values() and vengeance not in p0.hand
    assert accident in p1.cards.values()
    assert p1.skip_turn == 1


def test_etoile_filante_has_no_sleep():
    from tests.helpers import PROJECT_ROOT

    source = (PROJECT_ROOT / "backend/core/cards/specials/EtoileFilante.py").read_text(
        encoding="utf-8"
    )
    assert "sleep" not in source
