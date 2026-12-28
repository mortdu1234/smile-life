from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...Game import Game
    from ...Player import Player
    from ....userIo.interface import UserIO
from ...FlirtPlaces import FlirtPlaces
from ...PlayerCardGroup import PlayedCardGroup
from ...Power import Power
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from backend.core.cards.CardAttributes import Extention

from ..Card import Card

NOMBRE_MAX_FLIRT_PAR_JOUEUR = 5

class Flirt(Card):
    place: FlirtPlaces
    count: bool = True
    def __init__(self, id: int, image_path: str, smiles: int, place: FlirtPlaces, extention: "Extention"):
        super().__init__(id, image_path, smiles, extention)
        self.place = place
    def get_name(self) -> str:
        return f"Flirt - {self.place}"

    def get_smiles(self, owner: "Player") -> int:
        powers = owner.get_power()
        if Power.DOUBLE_FLIRT in powers:
            return 2*super().get_smiles(owner) 
        return super().get_smiles(owner)
    
    def count_number_flirt(self, player: 'Player'):
        """compte le nombre de flirts posé par le joueur"""
        number = 0
        cards = player.get_card_from_group(PlayedCardGroup.VIE_PERSONNELLE)
        for card in cards:
            if isinstance(card, Flirt) and card.count:
                number += 1
        return number

    def can_be_played(self, player: 'Player', game: 'Game') -> tuple[bool, str]:
        if player.is_wedding() and Power.CAN_FLIRT_WITH_WEDDING not in player.get_power():
            return False, "on ne peut pas flirter en couple"
        if self.count_number_flirt(player) == NOMBRE_MAX_FLIRT_PAR_JOUEUR and Power.INFINITE_FLIRT not in player.get_power() and not player.is_adultery():
            return False, "tu as déja ateint la limite"
        return super().can_be_played(player, game)

    def apply_card_effect(self, game: 'Game', current_player: 'Player') -> bool:
        """vole le dernier flirt de quelqu'un si ceux si sont les mêmes"""
        players = game.players
        for player in players:
            if player != current_player:
                last_flirt = player.get_last_stealable_flirt()
                if last_flirt and last_flirt.get_place() == self.place and not player.is_wedding():
                    player.remove_card(last_flirt, game)
                    current_player.add_card_to_played(last_flirt)
        return super().apply_card_effect(game, current_player)
    
    def get_place(self) -> FlirtPlaces:
        return self.place

    def get_card_rule(self) -> str:
        return """Les flirt permettent de pouvoir se marié. Il est possible de poser jusqu'a 5 flirts avant le marriage. Quand un joueur pose un flirt, il regarde tous les derniers flirts des autres joueurs qui ne sont pas mariés et vole ce dernier s'il est dans le meme lieu. Ce vol permet d'atteindre plus que 5 flirt avant le marriage"""+ "\n"+ "="*10+ "\n" + super().get_card_rule()
class FlirtWithChild(Flirt):
    used: bool = False
    def is_used(self) -> bool:
        return self.used
    def set_used(self) -> None:
        self.used = True
    def get_card_rule(self) -> str:
        return """Les Flirt avec enfant sont des flirts qui permettent de poser 1 enfant"""+ "\n"+ "="*10+ "\n" + super().get_card_rule()