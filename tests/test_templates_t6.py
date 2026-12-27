"""Régressions T6 : templates, thèmes et composant de bascule."""
from __future__ import annotations

from backend.store import game_get


def _start_game(app):
    host = app.test_client()
    response = host.post(
        "/hub/", data={"action": "create", "pseudo": "Alice", "max_players": "2"}
    )
    assert response.status_code == 302
    game_id = response.headers["Location"].rstrip("/").split("/")[-1]

    response = host.post(
        f"/hub/lobby/{game_id}/custom-deck",
        json={"deck": {"study__1": 24, "chien": 4}},
    )
    assert response.status_code == 200

    guest = app.test_client()
    response = guest.post(
        "/hub/", data={"action": "join", "pseudo": "Bob", "game_id": game_id}
    )
    assert response.status_code == 302

    response = host.post("/game/start", data={"game_id": game_id})
    assert response.status_code == 302
    assert game_get(game_id) is not None
    return game_id, host, guest


def test_hub_and_lobby_templates_use_theme_and_local_assets(client):
    response = client.get("/hub/")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    for needle in (
        "css/fonts.css",
        "css/light-mode/index.css",
        "css/light-mode/theme-switcher.css",
        "js/components/theme-switcher.js",
        "<theme-switcher>",
    ):
        assert needle in html, needle
    assert "css/index.css" not in html
    assert "fonts.googleapis" not in html

    response = client.post(
        "/hub/", data={"action": "create", "pseudo": "Alice", "max_players": "2"}
    )
    game_id = response.headers["Location"].rstrip("/").split("/")[-1]
    response = client.get(f"/hub/lobby/{game_id}")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    for needle in (
        "css/fonts.css",
        "css/light-mode/lobby.css",
        "css/light-mode/theme-switcher.css",
        "js/components/theme-switcher.js",
        "<theme-switcher>",
    ):
        assert needle in html, needle
    assert "fonts.googleapis" not in html


def test_board_and_observer_templates_render_player_name(app):
    game_id, host, _ = _start_game(app)

    response = host.get(f"/game/{game_id}")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    for needle in (
        'window.PLAYER_NAME = "Alice"',
        "id=\"result-overlay\"",
        "css/light-mode/overlays/choice.css",
        "css/light-mode/overlays/error-labelling.css",
        "css/light-mode/overlays/hand-reorder.css",
        "static/vendor/socket.io.min.js",
        "css/fonts.css",
    ):
        assert needle in html, needle
    assert "fonts.googleapis" not in html

    response = host.get(f"/game/{game_id}/observe/Bob")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "window.PLAYER_NAME = null;" in html
    assert "window.IS_OBSERVER = true;" in html
    assert "observer-bar" in html
    assert "static/vendor/socket.io.min.js" in html
    assert "fonts.googleapis" not in html
