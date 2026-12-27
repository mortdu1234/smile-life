"""Régressions T4 : validation des decks personnalisés (métier + route)."""
from __future__ import annotations

from backend.hub import (
    MAX_CUSTOM_DECK_CARDS,
    create_room,
    get_room,
    set_custom_deck,
)


def _set_session(client, pseudo, game_id=None):
    with client.session_transaction() as session:
        if pseudo is None:
            session.pop("pseudo", None)
        else:
            session["pseudo"] = pseudo
        if game_id is not None:
            session["game_id"] = game_id


def test_set_custom_deck_direct_validation():
    room = create_room("Host", 4)
    game_id = room["id"]

    saved, error = set_custom_deck(game_id, "Host", {"chien": 2, "roles_ange": 1})
    assert error is None and saved["custom_deck"] == {"chien": 2, "roles_ange": 1}
    assert saved["preset_id"] is None

    saved, error = set_custom_deck(game_id, "Host", {"chien": 2, "chat": -1, "lapin": 0})
    assert error is None and saved["custom_deck"] == {"chien": 2}

    saved, error = set_custom_deck(game_id, "Host", {"inconnu": 1})
    assert saved is None and "inconnue" in error

    for bad_count in ("abc", True, 1.5):
        saved, error = set_custom_deck(game_id, "Host", {"chien": bad_count})
        assert saved is None and "Quantité invalide" in error, bad_count

    saved, error = set_custom_deck(game_id, "Host", {"chien": 0})
    assert saved is None and "vide" in error
    saved, error = set_custom_deck(game_id, "Host", {})
    assert saved is None and "vide" in error
    saved, error = set_custom_deck(
        game_id, "Host", {"chien": MAX_CUSTOM_DECK_CARDS + 1}
    )
    assert saved is None and "limite" in error
    saved, error = set_custom_deck(game_id, "Autre", {"chien": 1})
    assert saved is None and "hôte" in error
    saved, error = set_custom_deck("ZZZZZ", "Host", {"chien": 1})
    assert saved is None and "introuvable" in error


def test_custom_deck_route(client):
    room = create_room("Host", 4)
    game_id = room["id"]
    _set_session(client, "Host")

    response = client.post(
        f"/hub/lobby/{game_id}/custom-deck", json={"deck": {"chien": 2}}
    )
    assert response.status_code == 200
    assert response.get_json() == {"ok": True}
    stored = get_room(game_id)
    assert stored["custom_deck"] == {"chien": 2}
    assert stored["preset_id"] is None

    invalid_payloads = [
        ({"deck": {"inconnu": 1}}, "inconnue"),
        ({"deck": {"chien": "abc"}}, "invalide"),
        ({"deck": {"chien": True}}, "invalide"),
        ({"deck": {"chien": 1.5}}, "invalide"),
        ({"deck": {"chien": 0}}, "vide"),
        ({"deck": {"chien": MAX_CUSTOM_DECK_CARDS + 1}}, "limite"),
        ({"deck": {}}, "vide"),
        ({"deck": "pas-un-dict"}, "objet"),
        ({"autre": 1}, "Payload"),
    ]
    for payload, fragment in invalid_payloads:
        response = client.post(
            f"/hub/lobby/{game_id}/custom-deck", json=payload
        )
        assert response.status_code == 400, payload
        body = response.get_json()
        assert isinstance(body, dict) and "error" in body, payload
        assert fragment in body["error"], (payload, body)

    # JSON absent / malformé / non-objet.
    response = client.post(f"/hub/lobby/{game_id}/custom-deck")
    assert response.status_code == 400
    response = client.post(
        f"/hub/lobby/{game_id}/custom-deck",
        data="{bad",
        content_type="application/json",
    )
    assert response.status_code == 400
    response = client.post(f"/hub/lobby/{game_id}/custom-deck", json=[])
    assert response.status_code == 400


def test_custom_deck_route_permissions_and_status(client):
    room = create_room("Host", 4)
    game_id = room["id"]

    _set_session(client, "Autre")
    response = client.post(
        f"/hub/lobby/{game_id}/custom-deck", json={"deck": {"chien": 1}}
    )
    assert response.status_code == 403

    _set_session(client, "Host")
    response = client.post(
        "/hub/lobby/ZZZZZ/custom-deck", json={"deck": {"chien": 1}}
    )
    assert response.status_code == 404

    playing_room = create_room("Host", 4)
    playing_room["status"] = "playing"
    response = client.post(
        f"/hub/lobby/{playing_room['id']}/custom-deck",
        json={"deck": {"chien": 1}},
    )
    assert response.status_code == 400
