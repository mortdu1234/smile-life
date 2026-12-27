"""Fixtures partagées de la suite de tests Smile Life.

- aucun fichier n'est écrit dans `saves/` : le modèle IA partagé est redirigé
  vers un dossier temporaire par test ;
- le store en mémoire (`_rooms`/`_games`) est vidé avant et après chaque test ;
- l'application de test est créée avec un `SECRET_KEY` explicite.
"""
from __future__ import annotations

import os

import pytest


@pytest.fixture(scope="session")
def app():
    mp = pytest.MonkeyPatch()
    mp.setenv("DEBUG", "false")
    mp.delenv("SECRET_KEY", raising=False)
    mp.delenv("CORS_ORIGINS", raising=False)
    mp.delenv("LOG_LEVEL", raising=False)

    from app import create_app

    application = create_app(secret_key="test-secret")
    application.config.update(TESTING=True)
    try:
        yield application
    finally:
        mp.undo()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture(autouse=True)
def _isolated_state(tmp_path):
    """Isole le store mémoire et le modèle IA entre les tests."""
    from backend import store
    from backend.userIo.learningModel import get_shared_model, reset_shared_model
    import routes.game as routes_game

    store._rooms.clear()
    store._games.clear()
    routes_game._scheduled_bot_games.clear()
    reset_shared_model(None)
    get_shared_model(tmp_path / "learning_model.json")

    # S'assurer qu'aucun environnement résiduel n'influence la config.
    _saved_env = {
        key: os.environ.get(key)
        for key in ("DEBUG", "SECRET_KEY", "CORS_ORIGINS")
    }
    os.environ["DEBUG"] = "false"
    os.environ.pop("SECRET_KEY", None)
    os.environ.pop("CORS_ORIGINS", None)
    try:
        yield
    finally:
        for key, value in _saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        store._rooms.clear()
        store._games.clear()
        routes_game._scheduled_bot_games.clear()
        reset_shared_model(None)
