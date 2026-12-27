"""Routes lobby/hub : types de bots, gardes, statut."""
from __future__ import annotations

from backend.game import (
    BOT_INTERFACES,
    BOT_TYPE_LABELS,
    get_bot_types,
)
from backend.hub import create_room
from backend.store import game_get, room_get


def _login(client, pseudo):
    with client.session_transaction() as session:
        session["pseudo"] = pseudo


def test_bot_type_catalog():
    types = get_bot_types()
    assert types == BOT_TYPE_LABELS
    assert [entry["value"] for entry in types] == [
        "random",
        "learning_easy",
        "learning_medium",
        "learning_expert",
    ]
    assert [entry["label"] for entry in types] == [
        "Aléatoire",
        "IA Facile",
        "IA Moyenne",
        "IA Experte",
    ]
    assert set(BOT_INTERFACES) == {entry["value"] for entry in types}


def test_add_and_remove_bot_guards(client):
    response = client.post(
        "/hub/lobby/ZZZZZ/add-bot", json={"bot_type": "random"}
    )
    assert response.status_code == 404

    room = create_room("Host", 2)
    game_id = room["id"]

    # Non-hôte -> 403.
    _login(client, "Autre")
    response = client.post(
        f"/hub/lobby/{game_id}/add-bot", json={"bot_type": "random"}
    )
    assert response.status_code == 403

    _login(client, "Host")
    # Type inconnu -> 400.
    response = client.post(
        f"/hub/lobby/{game_id}/add-bot", json={"bot_type": "tricheur"}
    )
    assert response.status_code == 400

    # Ajout valide d'un bot IA.
    response = client.post(
        f"/hub/lobby/{game_id}/add-bot", json={"bot_type": "learning_easy"}
    )
    assert response.status_code == 200
    players = response.get_json()["players"]
    bot = next(player for player in players if isinstance(player, dict))
    assert bot["is_bot"] is True and bot["bot_type"] == "learning_easy"
    assert bot["name"] == "Bot IA Facile 1"

    # Salle complète -> 400.
    response = client.post(
        f"/hub/lobby/{game_id}/add-bot", json={"bot_type": "random"}
    )
    assert response.status_code == 400

    # Non-hôte ne peut pas retirer.
    _login(client, "Autre")
    response = client.post(
        f"/hub/lobby/{game_id}/remove-bot", json={"name": bot["name"]}
    )
    assert response.status_code == 403

    _login(client, "Host")
    response = client.post(
        f"/hub/lobby/{game_id}/remove-bot", json={"name": bot["name"]}
    )
    assert response.status_code == 200
    assert response.get_json()["players"] == ["Host"]

    # Salle en jeu -> 400.
    room["status"] = "playing"
    response = client.post(
        f"/hub/lobby/{game_id}/add-bot", json={"bot_type": "random"}
    )
    assert response.status_code == 400
    response = client.post(
        f"/hub/lobby/{game_id}/remove-bot", json={"name": bot["name"]}
    )
    assert response.status_code == 400


def test_lobby_status_and_add_bot_default_and_duplicate_names(client):
    room = create_room("Host", 6)
    game_id = room["id"]

    response = client.get(f"/hub/lobby/ZZZZZ/status")
    assert response.status_code == 404
    response = client.get(f"/hub/lobby/{game_id}/status")
    assert response.status_code == 200
    assert response.get_json()["status"] == "waiting"

    _login(client, "Host")
    # Sans bot_type -> random par défaut.
    response = client.post(f"/hub/lobby/{game_id}/add-bot", json={})
    assert response.status_code == 200
    players = response.get_json()["players"]
    assert players[1]["name"] == "Bot 1" and players[1]["bot_type"] == "random"
    # Un second bot du même type reçoit un numéro distinct.
    response = client.post(
        f"/hub/lobby/{game_id}/add-bot", json={"bot_type": "random"}
    )
    assert response.status_code == 200
    names = [p["name"] for p in response.get_json()["players"] if isinstance(p, dict)]
    assert names == ["Bot 1", "Bot 2"]
    # Nom de bot manquant -> 400.
    response = client.post(f"/hub/lobby/{game_id}/remove-bot", json={})
    assert response.status_code == 400


def test_start_game_with_learning_bot_uses_temp_model(client, tmp_path):
    room = create_room("Host", 3)
    game_id = room["id"]
    _login(client, "Host")
    response = client.post(
        f"/hub/lobby/{game_id}/custom-deck",
        json={"deck": {"study__1": 24, "chien": 4}},
    )
    assert response.status_code == 200
    response = client.post(
        f"/hub/lobby/{game_id}/add-bot", json={"bot_type": "learning_easy"}
    )
    assert response.status_code == 200

    response = client.post("/game/start", data={"game_id": game_id})
    assert response.status_code == 302 and response.headers["Location"] == f"/game/{game_id}"
    game = game_get(game_id)
    assert game is not None
    assert room_get(game_id)["status"] == "playing"
    bot = next(player for player in game.players if getattr(player, "is_bot", False))
    from backend.userIo.learningBotIO import LearningBotIO

    assert isinstance(bot.get_interface(), LearningBotIO)

    response = client.get(f"/game/{game_id}/state")
    assert response.status_code == 200
    state = response.get_json()
    assert any("hand" in player for player in state["players"])

    from backend.userIo.learningModel import get_shared_model

    assert get_shared_model().path == tmp_path / "learning_model.json"
