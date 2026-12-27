import logging
from backend.core.Power import Power
from .HardshipCard import Hardship
from typing import TYPE_CHECKING
logger = logging.getLogger(__name__)

if TYPE_CHECKING:

    from backend.core.Game import Game
    from backend.core.Player import Player
    from backend.userIo.interface import UserIO


class BurnOut(Hardship):
    def can_be_targeted(self, player: "Player", game: "Game") -> bool:
        if not super().can_be_targeted(player, game):
            return False
        # Vérifie si le joueur est immunisé (prime sur CAN_BE_BURN_OUT)
        logger.debug(f"pouvoir du joueur '{player.name}': {player.get_power()}")
        powers = player.get_power()
        if Power.NO_BURNOUT in powers:
            return False
        # Le joueur doit avoir un métier, sauf si CAN_BE_BURN_OUT le permet
        if not player.get_job() and Power.CAN_BE_BURN_OUT not in powers:
            return False
        return True

    def hardship_effect(self, game: "Game", target: "Player") -> bool:
        """effectue simplement l'effet de la carte"""
        powers = target.get_power()
        if Power.BIS_REPETITAS in powers:
            target.add_skip_turn(1)
        target.add_skip_turn(1)
        return super().hardship_effect(game, target)

    def apply_card_effect(self, game: "Game", current_player: "Player") -> bool:
        success = super().apply_card_effect(game, current_player)
        if not success:
            return False
        if self.target_player is None:
            return False
        return self.hardship_effect(game, self.target_player)

    def get_name(self) -> str:
        return "Burn Out"

    def get_card_rule(self) -> str:
        return """Le Burn Out fait passé 1 tour à sa cible. Sa cible doit avoir un métier pour pouvoir subir un burn out."""+ "\n"+ "="*10+ "\n" + super().get_card_rule()