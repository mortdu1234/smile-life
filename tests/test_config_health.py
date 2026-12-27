"""Régressions T1 : configuration par environnement, healthz, logs."""
from __future__ import annotations

from pathlib import Path

import pytest

from app import create_app


def _clear_env(monkeypatch):
    for key in ("SECRET_KEY", "DEBUG", "CORS_ORIGINS", "BASE_URL", "LOG_LEVEL"):
        monkeypatch.delenv(key, raising=False)


def test_production_requires_secret_key(monkeypatch):
    _clear_env(monkeypatch)
    monkeypatch.setenv("DEBUG", "false")
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app()


def test_explicit_secret_and_healthz(monkeypatch):
    _clear_env(monkeypatch)
    monkeypatch.setenv("DEBUG", "false")
    application = create_app(secret_key="param-secret")
    assert application.secret_key == "param-secret"
    assert application.config["DEBUG"] is False
    assert application.config["CORS_ORIGINS"] is None

    client = application.test_client()
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.is_json and response.get_json() == {"status": "ok"}
    assert client.get("/hub/").status_code == 200
    assert client.get("/").status_code == 302


def test_debug_fallback_secret_and_cors_default(monkeypatch):
    _clear_env(monkeypatch)
    monkeypatch.setenv("DEBUG", "true")
    application = create_app()
    assert application.config["DEBUG"] is True
    assert application.secret_key == "dev-secret-key"
    assert application.config["CORS_ORIGINS"] == "*"
    assert application.test_client().get("/healthz").status_code == 200


def test_env_secret_and_cors_origins(monkeypatch):
    _clear_env(monkeypatch)
    monkeypatch.setenv("DEBUG", "false")
    monkeypatch.setenv("SECRET_KEY", "env-secret")
    monkeypatch.setenv("CORS_ORIGINS", "https://a.example, https://b.example")
    application = create_app()
    assert application.secret_key == "env-secret"
    assert application.config["CORS_ORIGINS"] == [
        "https://a.example",
        "https://b.example",
    ]

    monkeypatch.setenv("CORS_ORIGINS", "https://a.example,*")
    assert create_app(secret_key="s").config["CORS_ORIGINS"] == "*"


def test_frontend_assets_are_local():
    root = Path(__file__).resolve().parents[1]
    templates = root / "templates"
    for path in templates.rglob("*.html"):
        text = path.read_text(encoding="utf-8")
        assert "fonts.googleapis.com" not in text, path
        assert "cdn.socket.io" not in text, path
    assert (root / "static/vendor/socket.io.min.js").is_file()
    assert (root / "static/css/fonts.css").is_file()
    assert (root / "static/fonts").is_dir()
    assert (root / "Dockerfile").is_file()
    assert (root / "requirements.txt").is_file()
