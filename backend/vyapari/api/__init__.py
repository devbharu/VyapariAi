from __future__ import annotations

import logging
import os

from flask import Flask, jsonify
from flask_cors import CORS
from werkzeug.middleware.proxy_fix import ProxyFix

from ..config import Settings
from ..container import Container, build_container
from .connector_routes import bp as connectors_bp
from .dashboard_routes import bp as dashboard_bp
from .llm_routes import bp as llm_bp
from .routes import bp


def _configure_logging() -> None:
    if logging.getLogger().handlers:
        return
    level_name = os.environ.get("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )


def create_app(container: Container | None = None) -> Flask:
    _configure_logging()
    container = container or build_container(Settings.from_env())
    app = Flask(__name__)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
    app.json.ensure_ascii = False
    app.json.sort_keys = False
    app.extensions["container"] = container
    configured_origins = [o.strip().rstrip("/") for o in container.settings.cors_origins if o.strip()]
    cors_origins: str | list[str] = "*" if (not configured_origins or "*" in configured_origins) else configured_origins
    CORS(
        app,
        resources={
            r"/*": {
                "origins": cors_origins,
                "methods": ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
                "allow_headers": "*",
                "max_age": 86400,
            }
        },
    )
    app.register_blueprint(bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(connectors_bp)
    app.register_blueprint(llm_bp)

    @app.after_request
    def _security_headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        return resp

    @app.errorhandler(413)
    def _payload_too_large(_err):
        return jsonify(error={"code": "payload_too_large", "message": "Request payload exceeds 10 MB limit."}), 413

    @app.errorhandler(500)
    def _internal_error(err):
        app.logger.exception("Unhandled server error: %s", err)
        return jsonify(error={"code": "internal_error", "message": "Internal server error."}), 500

    @app.get("/ping")
    def ping():
        return jsonify(status="ok", message="pong")

    return app
