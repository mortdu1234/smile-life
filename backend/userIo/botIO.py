from .interface import UserIO, IOType
from typing import TYPE_CHECKING, Sequence

if TYPE_CHECKING:
    from ..core.Player import Player
    from ..core.Game import Game
    from ..core.cards.Card import Card
    from ..core.cards.CardAttributes import CanBeUseOnAcquisition
    from ..core.cards.acquisitions.Acquisition import Acquisition
    from ..core.cards.personnals.Children import ChildCard
    from ..core.roles.PlayerRole import PlayerRole

import random

MAX_TURN_STEPS = 64
MAX_MULTI_ACTIONS = 3


class BotIO(UserIO):

    def __init__(self):
        self.pending = None

    # ── Boucle principale ──────────────────────────────────────────────────────

    def play_turn(self, player: "Player", game: "Game") -> None:
        """Joue le tour du bot jusqu'à ce qu'il ne soit plus le joueur courant.

        La boucle est bornée pour ne jamais bloquer, même dans un état de tour
        incohérent (pioche vide, main vide, action refusée, etc.).
        """
        from ..core.Game import TurnState

        pid = player.get_id()
        for _ in range(MAX_TURN_STEPS):
            if game.player_turn != pid:
                break

            state = game.turn_state
            if state == TurnState.PIOCHE:
                if player.skip_turn > 0:
                    ok, _ = game.skip_turn(pid)
                    if not ok:
                        break
                    continue
                if not self._do_draw(player, game):
                    break
                continue

            if state == TurnState.POSE:
                if not self._do_place_or_discard(player, game):
                    break
                continue

            if state in (TurnState.IN_PLACING, TurnState.IN_DISCARDING):
                self._do_multi(player, game)
                continue

            break

    def _do_draw(self, player: "Player", game: "Game") -> bool:
        """Effectue l'action de pioche appropriée. Retourne False si rien n'est possible."""
        from ..core.Game import GameModes

        pid = player.get_id()

        # Tentative de récupération de la dernière carte de la défausse si jouable.
        last_discard = game.get_last_discard()
        if last_discard is not None and random.random() < 0.3:
            can_play, _ = last_discard.can_be_played(player, game)
            if can_play:
                ok, _ = game.draw_card_from_discard(pid)
                if ok:
                    return True

        # En mode rivière, possibilité de piocher dans la rivière.
        if game.game_mode == GameModes.RIVER and game.river_deck and game.deck:
            if random.random() < 0.5:
                river_card = random.choice(game.river_deck)
                ok, _ = game.draw_card_from_river(pid, river_card.get_id())
                if ok:
                    return True

        # Pioche classique dans le deck : carte tirée au hasard.
        if not game.deck:
            return False
        if len(game.deck) > 1:
            idx = random.randrange(len(game.deck))
            game.deck[-1], game.deck[idx] = game.deck[idx], game.deck[-1]
        ok, _ = game.draw_card_from_deck(pid)
        return ok

    def _do_place_or_discard(self, player: "Player", game: "Game") -> bool:
        """Pose une carte jouable au hasard, sinon défausse une carte au hasard."""
        pid = player.get_id()
        hand = list(player.get_hand())  # copie pour éviter mutation pendant itération
        if not hand:
            return False

        random.shuffle(hand)
        for card in hand:
            ok, _ = card.can_be_played(player, game)
            if not ok:
                continue
            success, _ = game.place_card(pid, card.get_id())
            if success:
                return True
            # Repli : si la pose échoue, on défausse cette carte.
            success, _ = game.discard_card_from_hand(pid, card.get_id())
            return success

        # Aucune carte jouable → défausse aléatoire.
        card = random.choice(hand)
        success, _ = game.discard_card_from_hand(pid, card.get_id())
        return success

    def _do_multi(self, player: "Player", game: "Game") -> None:
        """Gère IN_PLACING / IN_DISCARDING de façon bornée puis termine la séquence."""
        from ..core.Game import TurnState

        pid = player.get_id()
        # Chaque action supplémentaire entraîne une pioche à la fin de la séquence
        # dans next_turn() : on borne aussi par la taille du deck restant.
        max_actions = min(MAX_MULTI_ACTIONS, len(game.deck))

        for _ in range(max_actions):
            if game.player_turn != pid or game.turn_state not in (
                TurnState.IN_PLACING,
                TurnState.IN_DISCARDING,
            ):
                break

            hand = player.get_hand()
            if not hand:
                break

            if game.turn_state == TurnState.IN_PLACING:
                random.shuffle(hand)
                placed = False
                for card in hand:
                    ok, _ = card.can_be_played(player, game)
                    if not ok:
                        continue
                    success, _ = game.place_card(pid, card.get_id())
                    if success:
                        placed = True
                        break
                if not placed:
                    break
            else:
                card = random.choice(hand)
                success, _ = game.discard_card_from_hand(pid, card.get_id())
                if not success:
                    break

            if random.random() < 0.5:
                break

        if game.player_turn == pid and game.turn_state in (
            TurnState.IN_PLACING,
            TurnState.IN_DISCARDING,
        ):
            game.finish_turn(pid)

    # ── Réponses aux questions ─────────────────────────────────────────────────

    def choice(self, prompt: str, choices: list) -> "object | None":
        """Retourne un élément aléatoire de la liste, ou None si elle est vide."""
        if not choices:
            return None
        return random.choice(choices)

    def reorder_hands(self, players: list["Player"], hands: "list[list[Card]]") -> "list[list[Card]]":
        """Redistribue aléatoirement toutes les cartes en conservant la taille des mains."""
        sizes = [len(hand) for hand in hands]
        pool = [card for hand in hands for card in hand]
        random.shuffle(pool)

        new_hands: "list[list[Card]]" = []
        offset = 0
        for size in sizes:
            new_hands.append(pool[offset:offset + size])
            offset += size
        return new_hands

    def ask_role(self, prompt: str, cards: "list[PlayerRole]", kind: IOType) -> "PlayerRole | None":
        """retourne un role aléatoire, ou None si la liste est vide"""
        if not cards:
            return None
        return random.choice(cards)

    def ask_cards(self, prompt: str, cards: "list[Card]", kind: IOType, nb: int) -> "list[Card]":
        """Sélectionne au hasard jusqu'à nb cartes parmi la liste."""
        if not cards:
            return []
        count = max(0, min(nb, len(cards)))
        if count == 0:
            return []
        return random.sample(cards, count)

    def ask_player(self, prompt: str, players: list["Player"], kind: IOType) -> "Player | None":
        """retourne un joueur aléatoire, ou None si la liste est vide"""
        if not players:
            return None
        return random.choice(players)

    def ask_card(self, prompt: str, cards: "list[Card]", kind: IOType) -> "Card | None":
        """retourne une carte aléatoire, ou None si la liste est vide"""
        if not cards:
            return None
        return random.choice(cards)

    def erreur_detiquetage_interface(
        self,
        owner: "Player",
        others: "list[Player]",
        children_owner: "list[ChildCard]",
        children_others: "list[list[ChildCard]]",
    ) -> "tuple[ChildCard, ChildCard, Player]":
        """effectue l'interface de l'erreur d'étiquetage, retourne 2 cartes et un joueur"""
        owner_card = random.choice(children_owner) if children_owner else None

        candidates = [
            (player, cards)
            for player, cards in zip(others, children_others)
            if cards
        ]
        if not candidates:
            return owner_card, None, None

        other_player, other_cards = random.choice(candidates)
        other_card = random.choice(other_cards)
        return owner_card, other_card, other_player

    def ask_troc(self, card: "Card") -> bool:
        """Retourne un choix de troc aléatoire."""
        return random.choice([True, False])

    def _pick_exact_salaries(
        self, salaries: "list[CanBeUseOnAcquisition]", cost: int
    ) -> "list[CanBeUseOnAcquisition] | None":
        """Cherche un sous-ensemble de salaires de somme exactement égale à cost."""
        if cost <= 0:
            return []
        order = list(range(len(salaries)))
        random.shuffle(order)
        reachable: dict[int, tuple[int, ...]] = {0: ()}
        for idx in order:
            try:
                value = int(salaries[idx].get_value())
            except (TypeError, ValueError, AttributeError):
                continue
            if value <= 0:
                continue
            additions: dict[int, tuple[int, ...]] = {}
            for current_sum, chosen in reachable.items():
                new_sum = current_sum + value
                if new_sum <= cost and new_sum not in reachable and new_sum not in additions:
                    additions[new_sum] = chosen + (idx,)
            reachable.update(additions)
            if cost in reachable:
                return [salaries[i] for i in reachable[cost]]
        return None

    def ask_salaries(
        self,
        acquisition: "Acquisition",
        salaries: "list[CanBeUseOnAcquisition]",
        cost: int,
    ) -> "list[CanBeUseOnAcquisition]":
        """Sélectionne des salaires pour payer une acquisition.

        - Si une carte rend l'acquisition gratuite, elle est retournée seule.
        - Sinon on privilégie un sous-ensemble de somme exactement égale au coût.
        - À défaut, on accumule un tirage aléatoire jusqu'à atteindre (ou dépasser) le coût.
        """
        salaries = list(salaries)
        for card in salaries:
            if card.makes_acquisition_free():
                return [card]

        exact = self._pick_exact_salaries(salaries, cost)
        if exact is not None:
            return exact

        random.shuffle(salaries)
        selected: "list[CanBeUseOnAcquisition]" = []
        total = 0
        for card in salaries:
            selected.append(card)
            total += card.get_value()
            if total >= cost:
                return selected
        return selected

    def show_cards(self, title: str, prompt: str, cards: Sequence["Card"]) -> None:
        """Affiche une liste de cartes en consultation (pas de sélection).
        Bloque jusqu'à ce que le joueur ferme l'overlay."""
        pass

    def show_players_hand(self, players_names: Sequence[str], players_hands: Sequence[Sequence["Card"]]):
        """Affiche la liste des cartes en main des joueurs"""
        pass

    def submit(self, index: int) -> None:
        """Appelé par la route Flask quand l'utilisateur choisit (choix simple)."""
        pass

    def submit_indices(self, indices: list[int]) -> None:
        """Appelé par la route Flask quand l'utilisateur valide une sélection multiple."""
        pass

    def submit_dismiss(self) -> None:
        """Appelé par la route Flask quand l'utilisateur ferme un overlay de consultation."""
        pass

    def submit_hands(self, hands: "list[list[dict]]") -> None:
        """Appelé par la route Flask quand l'utilisateur valide la réorganisation des mains."""
        pass
