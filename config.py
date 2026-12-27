"""Configuration dev / prod."""
import os


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _parse_cors_origins(default=None):
    """CORS_ORIGINS : liste séparée par des virgules, ou '*'."""
    raw = os.environ.get("CORS_ORIGINS", "").strip()
    if not raw:
        return default
    if raw == "*":
        return "*"
    origins = [item.strip() for item in raw.split(",") if item.strip()]
    if "*" in origins:
        return "*"
    return origins or default


class Config:
    DEBUG = False

    def __init__(self):
        self.SECRET_KEY = os.environ.get("SECRET_KEY") or None
        self.DEBUG = bool(self.DEBUG)
        self.BASE_URL = os.environ.get("BASE_URL", "")
        self.HOST = os.environ.get("HOST", "0.0.0.0")
        self.PORT = _env_int("PORT", 5000)
        self.LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").strip().upper() or "INFO"
        # Défaut restrictif : même origine uniquement (Flask-SocketIO reçoit None).
        self.CORS_ORIGINS = _parse_cors_origins(None)


class DevelopmentConfig(Config):
    DEBUG = True

    def __init__(self):
        super().__init__()
        self.DEBUG = True
        # En développement, autorise toutes les origines si CORS_ORIGINS n'est pas défini.
        self.CORS_ORIGINS = _parse_cors_origins("*")


class ProductionConfig(Config):
    DEBUG = False

    def __init__(self):
        super().__init__()
        self.DEBUG = False
        self.CORS_ORIGINS = _parse_cors_origins(None)


config = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}


def get_config(debug: bool | None = None) -> Config:
    """Instancie la configuration d'après DEBUG (variable d'environnement par défaut)."""
    if debug is None:
        debug = _env_bool("DEBUG", False)
    return DevelopmentConfig() if debug else ProductionConfig()
