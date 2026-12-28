from ...Game import Game
from ...Player import Player
from ...Power import Power
from .JobCard import JobCard
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from backend.core.cards.CardAttributes import Extention

class Gourou(JobCard):
    def __init__(self, id: int, image_path: str, extention: "Extention"):
        super().__init__(id, image_path, extention)
        self.study = 0
        self.salary = 3
    def get_name(self) -> str:
        return "Gourou"

    def can_be_played(self, player: Player, game: Game) -> tuple[bool, str]:
        for other_player in game.players:
            if Power.NO_GOUROU in other_player.get_power():
                return False, "Il y a une personne qui bloque les gourous"
        return super().can_be_played(player, game)
    def get_card_rule(self) -> str:
        return """ne peux pas etre poser si il y a un policier de posé"""+ "\n"+ "="*10+ "\n" + super().get_card_rule()