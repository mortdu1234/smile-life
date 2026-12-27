import logging
from typing import TYPE_CHECKING

from backend.core.cards.acquisitions.Acquisition import Acquisition
from backend.userIo.interface import IOType
from ..PlayerCardGroup import PlayedCardGroup as groupe

from backend.core.cards.CardAttributes import CanBeUseOnAcquisition, Extention
from .PlayerRole import PlayerRole
from ..Power import Power
logger = logging.getLogger(__name__)

if TYPE_CHECKING:

    from ..Game import Game
    from ..Player import Player
    from ..cards.Card import Card

class Demon(PlayerRole):
    def __init__(self, img_path: str, extention: "Extention") -> None:
        super().__init__(img_path, extention)
        self.powers = [Power.NO_MALEFICES_EFFECT]
        self._acquisition = Acquisition(-1, "", 0, 0, Extention.BASE)

    def can_use_instant_power(self, game: "Game", owner: "Player") -> "tuple[bool, str]":
        """vérifie si le joueur peut jouer son pouvoir de role"""
        from ..cards.ephemerides.LuneRouge import LuneRouge
        ephemeride = game.get_ephemeride()
        if not isinstance(ephemeride, LuneRouge):
            return False, "Ce n'est pas le bon ephemeride"
        return super().can_use_instant_power(game, owner)   


     
    def apply_instant_power(self, game: "Game", owner: "Player"):
        """applique le pouvoir instantannée du role"""
        from backend.core.cards.professionnals.SalaryCard import SalaryCard
        interface = owner.get_interface()
        for player in game.players:
            if player== owner:
                continue

            # récupération des cartes achetables
            ##############""
            available_cards = []
            card_value = {i : [] for i in range(0, 10)}
            played_cards = player.get_card_from_group(groupe.ACQUISITIONS)
            played_cards += player.get_card_from_group(groupe.ANIMALS)
            played_cards += player.get_card_from_group(groupe.CHILDREN)
            played_cards += player.get_card_from_group(groupe.OTHER)
            played_cards += player.get_card_from_group(groupe.SALARIES)
            played_cards += player.get_card_from_group(groupe.VIE_PERSONNELLE)
            played_cards += player.get_card_from_group(groupe.VIE_PROFESSIONNELLE)
            played_cards += player.get_card_from_group(groupe.SPECIAL)
            for card in played_cards:
                if isinstance(card, Acquisition):
                    card.original_price += card.smiles
                success, reason = card.can_be_played(owner, game)

                if isinstance(card, Acquisition):
                    card.original_price -= card.smiles
                if success:
                    card_value[card.smiles].append(card)

            # récupération des salaires
            salaries = owner.get_available_salaries()

            card_value[0] = []
            for value in card_value:
                can_place = self._acquisition._has_exact_salary_combination(salaries, value)
                if can_place:
                    available_cards.extend(card_value[value])

            if len(available_cards) == 0:
                continue
            ####################""
            # selectionner la carte
            selected_card = interface.ask_card(
                prompt=f"Selectionner la carte a acheter au joueur {player.name}",
                cards = available_cards, 
                kind=IOType.CARD_PICKER
            )
            assert selected_card is not None, "aucune cartes choisie"


            cost = selected_card.smiles
            while True:
                selected_salaries: "list[CanBeUseOnAcquisition]" = interface.ask_salaries(selected_card, salaries, cost) # pyright: ignore[reportArgumentType]
                selected_sum = sum(card.get_value() for card in selected_salaries)
                if selected_sum == cost:
                    break
                logger.error(f"[ERROR] Demon : le joueur doit payer exactement {cost}, mais a sélectionné un total de {selected_sum}")

            for card in selected_salaries:
               assert isinstance(card, Card)
               card.set_protected()
               success = card.on_use_card(game, owner)
                               
               if not success:
                   logger.error("[ERROR] déplace de carte échouée")
                   return 

            # poser la carte acheter
            player.remove_card(selected_card, game)
            owner.add_card_to_hand(selected_card)
            selected_card.play_card(game, owner)
            return 




        return super().apply_instant_power(game, owner)
        
    def get_card_rule(self) -> str:
        return "PP : permet de rejouer apres avoir jouer un malus | PE (Lune Rouge) : permet d'acheter les cartes posés par les autres joueurs en respectant les règles du jeu de base, le prix est 1 liasse par smile, avec un maximum d'une carte par joueur et en mettant l'appoint a chaque fois (le prix exacte)"+ "\n"+ "="*10+ "\n" + super().get_card_rule()
