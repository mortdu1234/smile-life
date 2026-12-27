import logging
import os

from dotenv import load_dotenv

load_dotenv()

from flask import Flask, redirect, request, url_for, jsonify
from flask_socketio import SocketIO
from werkzeug.middleware.proxy_fix import ProxyFix

from backend import cleanup
from backend.webSocket import init_socketio
from config import get_config

logger = logging.getLogger(__name__)
socketio = SocketIO()


def _configure_logging(level_name: str) -> None:
    level = getattr(logging, str(level_name or "INFO").upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def create_app(secret_key: str | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(get_config())

    _configure_logging(app.config.get("LOG_LEVEL", "INFO"))

    debug = bool(app.config.get("DEBUG", False))
    secret = secret_key or app.config.get("SECRET_KEY") or os.environ.get("SECRET_KEY")
    if not secret:
        if debug:
            secret = "dev-secret-key"
            logger.warning(
                "SECRET_KEY non défini : utilisation du secret de développement (DEBUG actif)."
            )
        else:
            raise RuntimeError(
                "SECRET_KEY manquant : définissez la variable d'environnement SECRET_KEY "
                "(ou passez secret_key à create_app) hors mode DEBUG."
            )
    app.secret_key = secret

    base_url = app.config.get("BASE_URL", "")
    logger.info("BASE_URL utilisé : %r", base_url)

    # Corrige les redirects derrière nginx
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_prefix=1)

    cleanup.start_cleanup_worker()

    cors_origins = app.config.get("CORS_ORIGINS")
    if not debug and cors_origins == "*":
        logger.warning("CORS_ORIGINS='*' en production : à restreindre si possible.")
    socketio.init_app(app, async_mode="gevent", cors_allowed_origins=cors_origins)
    init_socketio(socketio)

    from routes.hub import hub_bp
    from routes.game import game_bp, register_socket_events
    register_socket_events(socketio)
    app.register_blueprint(game_bp)
    app.register_blueprint(hub_bp)

    @app.route('/')
    def root():
        return redirect(url_for('hub.index'))

    @app.route('/healthz', methods=['GET'])
    def healthz():
        return jsonify({'status': 'ok'}), 200

    @app.context_processor
    def inject_base_url():
        return {'BASE_URL': base_url}

    return app


if __name__ == '__main__':
    app = create_app()
    debug = bool(app.config['DEBUG'])
    socketio.run(
        app,
        debug=debug,
        host=app.config['HOST'],
        port=app.config['PORT'],
        allow_unsafe_werkzeug=debug,
    )
