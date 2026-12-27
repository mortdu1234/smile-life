from ...Game import Game
from ...Player import Player

from .JobCard import JobCard
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ....userIo.interface import UserIO
    from ..Card import Card

    from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from backend.core.cards.CardAttributes import Extention

class Medium(JobCard):
    def __init__(self, id: int, image_path: str, extention: "Extention"):
        super().__init__(id, image_path, extention)
        self.study = 0
        self.salary = 1
    def get_name(self) -> str:
        return "Médium"
    def apply_card_effect(self, game: Game, current_player: Player) -> bool:
        """Permet de voir les 13 prochaines cartes du jeu"""
        max_cards = min(13, len(game.deck))
        next_cards: list["Card"] = [game.deck[-i] for i in range(1, max_cards + 1)]
        interface = current_player.get_interface()
        interface.show_cards(
            title="Médiums",
            prompt="Voici les 13 prochaines cartes",
            cards=next_cards
        )
        return super().apply_card_effect(game, current_player)
    def get_card_rule(self) -> str:
        return """Peremt de voir les 13 prochaines cartes de la pioche au moment ou le métier est posé"""+ "\n"+ "="*10+ "\n" + super().get_card_rule()