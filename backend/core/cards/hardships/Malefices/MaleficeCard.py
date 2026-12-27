import logging
from backend.core.Power import Power
from backend.core.Game import Game
from backend.core.Player import Player
from backend.core.cards.hardships.HardshipCard import Hardship


logger = logging.getLogger(__name__)


class MaleficeCard(Hardship):
    def can_be_targeted(self, player: "Player", game: "Game") -> bool:
        if Power.NO_MALEFICES_EFFECT in player.get_power():
            return False
        return super().can_be_targeted(player, game)

    def apply_malefice_effect(self, player: "Player", game: "Game") -> bool:        
        if self.target_player is None:
            logger.warning("[ATTENTION] Aucun joueur selectionné pour ce maléfice")
            return False
        powers = self.target_player.get_power()
        if Power.NO_MALEFICES_EFFECT in powers:
            return False
        return True
    
    def can_be_played(self, player: Player, game: Game) -> tuple[bool, str]:
        success, reason = super().can_be_played(player, game)
        if not success and reason == "aucune cibles possible":
            opponents = [p for p in game.players if p != game.get_current_player()]
            if opponents and all(Power.NO_MALEFICES_EFFECT in p.get_power() for p in opponents):
                return False, "Aucune cible valide : les adversaires sont immunisés aux maléfices."
        return success, reason

    def get_card_rule(self) -> str:
        return """applique un effet (souvent permanent) a un adversaire"""+ "\n"+ "="*10+ "\n" + super().get_card_rule()
