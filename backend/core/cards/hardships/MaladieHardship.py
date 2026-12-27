import logging
from backend.core.Game import Game
from backend.core.Player import Player
from backend.core.Power import Power
from .HardshipCard import Hardship
from typing import TYPE_CHECKING
logger = logging.getLogger(__name__)

if TYPE_CHECKING:

    from backend.core.Game import Game
    from backend.core.Player import Player
    from backend.userIo.interface import UserIO


class Maladie(Hardship):
    def can_be_targeted(self, player: "Player", game: "Game") -> bool:
        # Vérifie si le joueur est immunisé
        logger.debug(f"pouvoir du joueur '{player.name}': {player.get_power()}")
        if Power.NO_MALADIE in player.get_power():
            return False
        return super().can_be_targeted(player, game)
    def get_name(self) -> str:
        return "Maladie"

    def hardship_effect(self, game: Game, target: Player) -> bool:
        powers = target.get_power()
        if Power.BIS_REPETITAS in powers:
            target.add_skip_turn(1)
        target.add_skip_turn(1)
        
        return super().hardship_effect(game, target)
    
    def apply_card_effect(self, game: "Game", current_player: "Player") -> bool:
        success = super().apply_card_effect(game, current_player)
        if not success:
            return False
        assert self.target_player is not None
        self.hardship_effect(game, self.target_player)
        return True

    def get_card_rule(self) -> str:
        return """la Maladie fait passé 1 tour à sa cible"""+ "\n"+ "="*10+ "\n" + super().get_card_rule()
