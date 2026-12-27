from .SpecialCard import SpecialCard
from typing import TYPE_CHECKING
from ....userIo.interface import IOType
if TYPE_CHECKING:
    from ....userIo.interface import UserIO
    from ...Game import Game
    from ...Player import Player
    from ..Card import Card
class Chance(SpecialCard):
    def can_be_played(self, player: "Player", game: "Game") -> tuple[bool, str]:
        if len(game.deck) == 0:
            return False, "il n'y a pas de cartes dans la pioche"
        return super().can_be_played(player, game)
    
    def get_name(self) -> str:
        return "Chance"
    
    def apply_card_effect(self, game: "Game", current_player: "Player") -> bool:
        interface = current_player.get_interface()
        available_cards = []
        for _ in range(3):
            card = game.take_card_from_deck()
            if card is not None:
                available_cards.append(card)
        if not available_cards:
            return False
        selected_card: "Card | None" = interface.ask_card(prompt=f"Selection de la carte a piocher", cards=available_cards, kind=IOType.CARD_PICKER)
        if not selected_card or selected_card not in available_cards:
            for card in available_cards:
                game.add_card_to_discard(card)
            return False
        for card in available_cards:
            if card is selected_card:
                continue
            game.add_card_to_discard(card)
        current_player.add_card_to_hand(selected_card)
        from ...Game import GameStateKey
        game.game_state[GameStateKey.CHANCE] = game.game_state.get(GameStateKey.CHANCE, 0) + 1
        return super().apply_card_effect(game, current_player)
    
    def get_card_rule(self) -> str:
        return """La carte chance permet de piocher 3 cartes, en choisir 1 parmis les 3 et défausser les 2 autres. Ensuite il continue son tour"""+ "\n"+ "="*10+ "\n" + super().get_card_rule()