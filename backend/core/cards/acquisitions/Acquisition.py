import logging
from typing import TYPE_CHECKING
from ...Power import Power


logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from ...Game import Game
    from ...Player import Player
    from ....userIo.interface import UserIO
    from ..CardAttributes import CanBeUseOnAcquisition
from ..Card import Card
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from backend.core.cards.CardAttributes import Extention

class Acquisition(Card):
    original_price: int
    def __init__(self, id: int, image_path: str, smiles: int, cost: int, extention: "Extention"):
        super().__init__(id, image_path, smiles, extention)
        self.original_price = cost

    def calcul_cost(self, player: "Player", game: "Game") -> int:
        """retourne le prix de l'acquisition"""
        if Power.RISTOURNELLE in player.get_power():
            return self.original_price - 1
        return self.original_price
        
    def _has_exact_salary_combination(self, salaries: "list[CanBeUseOnAcquisition]", cost: int) -> bool:
        """Vérifie s'il existe une combinaison de `salaries` dont la somme vaut exactement `cost`."""
        possible_sums = {0}
        for salary in salaries:
            possible_sums |= {total + salary.get_value() for total in possible_sums}
        return cost in possible_sums

    def can_be_played(self, player: "Player", game: "Game") -> tuple[bool, str]:
        salaries = player.get_available_salaries()
        cost = self.calcul_cost(player, game)
        if any(salary.makes_acquisition_free() for salary in salaries):
            # le joueur dispose d'une carte (ex: Amulette) qui rend l'acquisition
            # gratuite : ni le total des salaires, ni le paiement exact ne sont exigés
            return super().can_be_played(player, game)
        total = sum(salary.get_value() for salary in salaries)
        if total < cost:
            return False, "pas assez de salaire"
        if Power.SALRAPAS in player.get_power():
            if not self._has_exact_salary_combination(salaries, cost):
                return False, "impossible de payer exactement le prix de l'acquisition avec les salaires disponibles"
        return super().can_be_played(player, game)

    def apply_card_effect(self, game: "Game", current_player: "Player") -> bool:
        """effectue la selection des salaires pour l'acquisition"""
        available_salaries = current_player.get_available_salaries()
        interface = current_player.get_interface()
        cost = self.calcul_cost(current_player, game)
        must_pay_exact = Power.SALRAPAS in current_player.get_power()

        while True:
            selected_salaries: list[CanBeUseOnAcquisition] = interface.ask_salaries(self, available_salaries, cost)
            if any(card.makes_acquisition_free() for card in selected_salaries):
                logger.info("Une carte sélectionnée (ex: Amulette) rend l'acquisition gratuite")
                break
            if not must_pay_exact:
                logger.info("Le joueur n'as pas la necessité de payer le prix exacte")
                break
            selected_sum = sum(card.get_value() for card in selected_salaries)
            if selected_sum == cost:
                logger.info("Le joueur dois payer le prix exacte")
                break
            logger.error(f"[ERROR] Power.SALRAPAS : le joueur doit payer exactement {cost}, mais a sélectionné un total de {selected_sum}")

        # gestion de la dépense des salaires
        for card in selected_salaries:
            assert isinstance(card, Card)
            card.set_protected()
            success = card.on_use_card(game, current_player)
                            
            if not success:
                logger.error("[ERROR] déplace de carte échouée")
                return False
        return super().apply_card_effect(game, current_player)

    def get_card_rule(self) -> str:
        return """une acquisition peut etre achetée en dépensant un certain nombre MINIMUM de salaire. Les salaires disponibles pour etre utilisé dans une acquisition sont des salaires posé sur le terrain et dans la catégorie "Vie Professionnelle". Un salaire dépensé ne peux pas être dépensé a nouveau"""+ "\n"+ "="*10+ "\n" + super().get_card_rule()