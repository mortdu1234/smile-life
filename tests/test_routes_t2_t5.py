"""Régressions T2/T5 : reprise de partie, observateurs, gardes et Socket.IO."""
from __future__ import annotations

from backend import store


def _create_started_game(app):
    host = app.test_client()
    response = host.post(
        "/hub/", data={"action": "create", "pseudo": "H", "max_players": "4"}
    )
    assert response.status_code == 302
    location = response.headers["Location"]
    assert location.startswith("/hub/lobby/")
    game_id = location.rstrip("/").split("/")[-1]

    response = host.post(
        f"/hub/lobby/{game_id}/custom-deck",
        json={"deck": {"study__1": 24, "chien": 4}},
    )
    assert response.status_code == 200

    player = app.test_client()
    response = player.post(
        "/hub/", data={"action": "join", "pseudo": "J", "game_id": game_id}
    )
    assert response.status_code == 302
    assert response.headers["Location"].startswith("/hub/lobby/")

    response = host.post("/game/start", data={"game_id": game_id})
    assert response.status_code == 302
    assert response.headers["Location"] == f"/game/{game_id}"
    return game_id, host, player


def test_join_waiting_duplicate_and_full(app):
    host = app.test_client()
    response = host.post(
        "/hub/", data={"action": "create", "pseudo": "H", "max_players": "4"}
    )
    assert response.status_code == 302
    game_id = response.headers["Location"].rstrip("/").split("/")[-1]
    room = store.room_get(game_id)
    assert room and room["host"] == "H" and room["players"] == ["H"]

    player = app.test_client()
    response = player.post(
        "/hub/", data={"action": "join", "pseudo": "J", "game_id": game_id}
    )
    assert response.status_code == 302
    assert response.headers["Location"].startswith("/hub/lobby/")
    assert room["players"] == ["H", "J"]

    # Doublon en attente refusé, joueurs inchangés.
    response = app.test_client().post(
        "/hub/", data={"action": "join", "pseudo": "J", "game_id": game_id}
    )
    assert response.status_code == 200
    assert "déjà pris" in response.get_data(as_text=True)
    assert room["players"] == ["H", "J"]

    # Salle complète en attente refusée.
    room["max_players"] = 2
    response = app.test_client().post(
        "/hub/", data={"action": "join", "pseudo": "X", "game_id": game_id}
    )
    assert response.status_code == 200
    assert "complète" in response.get_data(as_text=True)
    assert room["players"] == ["H", "J"]


def test_reconnect_playing_redirects_without_duplicate(app):
    game_id, host, player = _create_started_game(app)
    room = store.room_get(game_id)
    assert room["status"] == "playing"
    assert store.game_get(game_id) is not None

    players_before = list(room["players"])
    host_before = room["host"]
    updated_before = room["updated_at"]

    again = app.test_client()
    response = again.post(
        "/hub/", data={"action": "join", "pseudo": "J", "game_id": game_id}
    )
    assert response.status_code == 302
    assert response.headers["Location"] == f"/game/{game_id}"
    assert room["players"] == players_before
    assert room["host"] == host_before
    assert room["updated_at"] == updated_before
    with again.session_transaction() as session:
        assert session.get("pseudo") == "J"
        assert session.get("game_id") == game_id
    assert again.get(f"/game/{game_id}").status_code == 200

    # Inconnu en partie -> refusé, pas d'ajout.
    intruder = app.test_client()
    response = intruder.post(
        "/hub/", data={"action": "join", "pseudo": "K", "game_id": game_id}
    )
    assert response.status_code == 200
    assert "Cette partie a déjà commencé." in response.get_data(as_text=True)
    assert "K" not in room["players"]
    assert intruder.get(f"/game/{game_id}").status_code == 302


def test_finished_game_actions_refused_400(app):
    game_id, host, player = _create_started_game(app)
    game = store.game_get(game_id)
    game.end_game()
    assert game.finished is True
    before = game.to_dict()

    for path in (
        "draw",
        "skip",
        "discard-job",
        "stop-arc-en-ciel",
        "use-role-power",
    ):
        response = host.post(f"/game/{game_id}/{path}")
        assert response.status_code == 400, path
        body = response.get_json()
        assert body["ok"] is False and body["error"] == "La partie est terminée.", (
            path,
            body,
        )

    for path in ("submit-indices", "dismiss", "submit", "submit-hands"):
        response = host.post(f"/game/{game_id}/{path}", json={})
        assert response.status_code == 400, path
        body = response.get_json()
        assert body["ok"] is False and body["error"] == "La partie est terminée.", (
            path,
            body,
        )

    assert game.to_dict()["finished"] is True
    assert game.to_dict()["ranking"] == before["ranking"]
    state = player.get(f"/game/{game_id}/state").get_json()
    assert state["finished"] is True and "ranking" in state and "winners" in state


def test_observer_and_permissions(app):
    game_id, host, player = _create_started_game(app)

    # Participant : /state avec sa main uniquement, /pending accessible.
    response = player.get(f"/game/{game_id}/state")
    assert response.status_code == 200
    state = response.get_json()
    j_state = next(p for p in state["players"] if p["name"] == "J")
    h_state = next(p for p in state["players"] if p["name"] == "H")
    assert "hand" in j_state and "hand" not in h_state
    assert player.get(f"/game/{game_id}/pending").get_json() == {"pending": None}

    # Observateur via le hub.
    observer = app.test_client()
    response = observer.post(f"/hub/observe/{game_id}", data={"pseudo": "Obs"})
    assert response.status_code == 302
    location = response.headers["Location"]
    assert location.startswith(f"/game/{game_id}/observe/")
    response = observer.get(location)
    assert response.status_code == 200
    assert "observer-bar" in response.get_data(as_text=True)

    other = "J" if location.endswith("/H") else "H"
    assert observer.get(f"/game/{game_id}/observe/{other}").status_code == 200
    assert observer.get(f"/game/{game_id}/observe/Inconnu").status_code == 404

    response = observer.get(f"/game/{game_id}/state")
    assert response.status_code == 200
    assert all("hand" not in p for p in response.get_json()["players"])
    assert observer.get(f"/game/{game_id}/pending").get_json() == {"pending": None}
    response = observer.post(f"/game/{game_id}/draw")
    assert response.status_code == 403
    assert response.get_json() == {
        "ok": False,
        "error": "Mode observateur : lecture seule.",
    }

    # Observateur dont le pseudo de session est celui d'un joueur : pas de main.
    observer_same = app.test_client()
    assert (
        observer_same.post(
            f"/hub/observe/{game_id}", data={"pseudo": "J"}
        ).status_code
        == 302
    )
    response = observer_same.get(f"/game/{game_id}/state")
    assert response.status_code == 200
    assert all("hand" not in p for p in response.get_json()["players"])

    # Tiers sans session : redirections / 403.
    third = app.test_client()
    response = third.get(f"/game/{game_id}/observe/H")
    assert response.status_code == 302
    assert response.headers["Location"].startswith("/hub/")
    assert "error=" in response.headers["Location"]
    for path in ("state", "pending"):
        response = third.get(f"/game/{game_id}/{path}")
        assert response.status_code == 403, path
        assert response.get_json() == {"ok": False, "error": "Accès refusé."}

    # Participant en vue observateur : lecture seule puis retour au plateau.
    participant_obs = app.test_client()
    participant_obs.post(
        "/hub/", data={"action": "join", "pseudo": "J", "game_id": game_id}
    )
    assert participant_obs.get(f"/game/{game_id}/observe/H").status_code == 200
    with participant_obs.session_transaction() as session:
        assert session.get("observing_game_id") == game_id
    assert participant_obs.get(f"/game/{game_id}/pending").get_json() == {
        "pending": None
    }
    assert participant_obs.post(f"/game/{game_id}/draw").status_code == 403
    assert participant_obs.get(f"/game/{game_id}").status_code == 200
    with participant_obs.session_transaction() as session:
        assert session.get("observing_game_id") is None
    response = participant_obs.get(f"/game/{game_id}/state")
    assert response.status_code == 200
    assert "hand" in next(
        p for p in response.get_json()["players"] if p["name"] == "J"
    )


def test_expired_or_missing_game(app):
    game_id, host, player = _create_started_game(app)
    observer = app.test_client()
    observer.post(f"/hub/observe/{game_id}", data={"pseudo": "Obs"})

    store.game_delete(game_id)

    response = player.get(f"/game/{game_id}")
    assert response.status_code == 302
    assert response.headers["Location"].startswith("/hub/")

    response = app.test_client().post(
        "/hub/",
        data={"action": "join", "pseudo": "J", "game_id": game_id},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "Partie introuvable ou expirée." in response.get_data(as_text=True)

    assert observer.get(f"/game/{game_id}/state").status_code == 404
    response = observer.get(f"/game/{game_id}/pending")
    assert response.status_code == 200
    assert response.get_json() == {"pending": None}
    response = observer.get(f"/game/{game_id}/observe/H")
    assert response.status_code == 302
    assert response.headers["Location"].startswith("/hub/")


def test_socketio_join_guards(app, monkeypatch):
    from app import socketio
    import routes.game as routes_game

    game_id, host, player = _create_started_game(app)

    observer = app.test_client()
    observer.post(f"/hub/observe/{game_id}", data={"pseudo": "H"})

    third = app.test_client()
    impersonator = app.test_client()
    impersonator.post(
        "/hub/", data={"action": "join", "pseudo": "J", "game_id": game_id}
    )

    s_player = socketio.test_client(app, flask_test_client=player)
    try:
        assert s_player.is_connected()
        s_player.get_received()
        s_player.emit("join", {"game_id": game_id, "pseudo": "J"})
        events = [
            e for e in s_player.get_received() if e.get("name") == "game_update"
        ]
        assert len(events) == 1
        data = events[0]["args"][0]
        assert "hand" in next(p for p in data["players"] if p["name"] == "J")
    finally:
        s_player.disconnect()

    s_observer = socketio.test_client(app, flask_test_client=observer)
    try:
        assert s_observer.is_connected()
        s_observer.get_received()
        s_observer.emit("join", {"game_id": game_id, "pseudo": "H"})
        events = [
            e for e in s_observer.get_received() if e.get("name") == "game_update"
        ]
        assert len(events) == 1
        data = events[0]["args"][0]
        # Observateur : aucune main révélée pour aucun joueur.
        observed = next(p for p in data["players"] if p["name"] == "H")
        assert observed["hand_count"] > 0
        assert all("hand" not in p for p in data["players"])
    finally:
        s_observer.disconnect()

    # Tiers et usurpation : refusés sans join_room ni émission.
    join_calls = []
    original_join_room = routes_game.join_room

    def spy_join_room(*args, **kwargs):
        join_calls.append((args, kwargs))
        return original_join_room(*args, **kwargs)

    monkeypatch.setattr(routes_game, "join_room", spy_join_room)
    for test_client, pseudo in ((third, "J"), (impersonator, "H")):
        s_bad = socketio.test_client(app, flask_test_client=test_client)
        try:
            s_bad.get_received()
            s_bad.emit("join", {"game_id": game_id, "pseudo": pseudo})
            events = [
                e for e in s_bad.get_received() if e.get("name") == "game_update"
            ]
            assert events == [], pseudo
        finally:
            s_bad.disconnect()
    assert join_calls == []
