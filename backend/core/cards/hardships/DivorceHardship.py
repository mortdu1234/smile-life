import logging
from backend.core.Power import Power
from backend.core.PlayerCardGroup import PlayedCardGroup
from .HardshipCard import Hardship
from typing import TYPE_CHECKING
logger = logging.getLogger(__name__)

if TYPE_CHECKING:

    from backend.core.Game import Game
    from backend.core.Player import Player
    from backend.userIo.interface import UserIO


class Divorce(Hardship):
    def can_be_targeted(self, player: "Player", game: "Game") -> bool:
        # Vérifie si le joueur est marié
        if not player.is_wedding():
            return False
        
        # Vérifie si le joueur est immunisé
        logger.debug(f"pouvoir du joueur '{player.name}': {player.get_power()}")
        if Power.NO_DIVORCE in player.get_power():
            return False
        
        return super().can_be_targeted(player, game)
    def get_name(self) -> str:
        return "Divorce"


    def hardship_effect(self, game: "Game", target: "Player") -> bool:
        """retire le mariage de la cible et le place en défausse"""
        wedding_card = target.get_wedding()
        if wedding_card is None:
            logger.error(f"[ERROR] {target.name} n'est pas marié, le divorce n'a pas d'effet")
            return False
        if target.get_adultery() is not None:
            for child in target.get_card_from_group(PlayedCardGroup.CHILDREN):
                target.remove_card(child, game)
                game.add_card_to_discard(child, player_id=target.id)
            adultery_card = target.get_adultery()
            if adultery_card is not None:
                target.remove_card(adultery_card, game)
                game.add_card_to_discard(adultery_card, player_id=target.id)
        target.remove_card(wedding_card, game)
        game.add_card_to_discard(wedding_card, player_id=target.id)
        return super().hardship_effect(game, target)
    
    def apply_card_effect(self, game: "Game", current_player: "Player") -> bool:
        success = super().apply_card_effect(game, current_player)
        if not success:
            return False
        if self.target_player is None:
            return False
        return self.hardship_effect(game, self.target_player)

    def get_card_rule(self) -> str:
        return """Le divorce fait perdre son marriage à sa cible. La cible doit etre mariée."""+ "\n"+ "="*10+ "\n" + super().get_card_rule()
