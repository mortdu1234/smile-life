"""Régressions T4 : catalogue, registre, images, alias et presets."""
from __future__ import annotations

from tests.helpers import PROJECT_ROOT

from backend.core.cards.cardCatalog import CATALOG
from backend.core.cards.LoaderCard import (
    _REGISTRY,
    build_card,
    get_catalog_image_map,
    is_known_card_id,
)
from backend.game import _build_cards, load_preset, load_presets


def test_catalog_registry_and_images_are_consistent():
    assert len(CATALOG) == 213
    assert len(_REGISTRY) == 213
    image_map = get_catalog_image_map()
    assert len(image_map) == 213
    assert "malefice__cas_burnas" in image_map
    assert image_map["malefice__cas_burnas"].endswith("casburnas.png")
    assert image_map["roles_ange"] == "img/roles/ange.png"
    assert image_map["girl_power"] == "img/special_cards/girl_power.png"

    static = PROJECT_ROOT / "static"
    for entry in CATALOG:
        card_id = entry["id"]
        assert card_id in image_map, f"image manquante : {card_id}"
        assert (static / image_map[card_id]).is_file(), image_map[card_id]
        card = build_card(card_id)
        assert card is not None, f"build_card None : {card_id}"
        assert is_known_card_id(card_id), card_id
        if card_id.startswith("roles_"):
            assert getattr(card, "img_path", None), card_id


def test_aliases_are_bidirectional():
    assert type(build_card("roles_ange")).__name__ == "Ange"
    assert type(build_card("roles__ange")).__name__ == "Ange"
    assert type(build_card("girl_power")).__name__ == "GrilPower"
    assert type(build_card("gril_power")).__name__ == "GrilPower"
    assert build_card("inexistant__xyz") is None
    assert not is_known_card_id("inexistant__xyz")


def test_presets_counts_and_standard_description():
    standard = load_preset("standard")
    cards, roles = _build_cards(standard)
    assert len(cards) + len(roles) == 200

    girl_power = load_preset("girl-power")
    cards_gp, roles_gp = _build_cards(girl_power)
    assert len(cards_gp) + len(roles_gp) == 259

    metadata = {preset["id"]: preset for preset in load_presets()}
    assert metadata["standard"]["card_count"] == 200
    assert "spéciales" in metadata["standard"]["description"]
