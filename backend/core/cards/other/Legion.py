from ...Game import Game
from ...Player import Player
from ...Power import Power

from .OtherCard import OtherCard

class Legion(OtherCard):
    def can_be_played(self, player: Player, game: Game) -> tuple[bool, str]:
        powers = player.get_power()
        if Power.HAS_BEEN_BANDIT in powers:
            return False, "vous avez été bandit"
        if Power.HAS_DONE_ATTENTAT in powers:
            return False, "vous avez fait un attentat"
        return super().can_be_played(player, game)
    def get_name(self) -> str:
        return "Legion d'Honneur"
    def get_card_rule(self) -> str:
        return """La légion d'honneur donne simplement des smiles. Elle ne peut pas etre posé si le joueur a été bandit dans la partie"""+ "\n"+ "="*10+ "\n" + super().get_card_rule()