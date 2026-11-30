from __future__ import annotations

from flask import Flask, jsonify
from flask_cors import CORS

from ..config import Settings
from ..container import Container, build_container
from .connector_routes import bp as connectors_bp
from .dashboard_routes import bp as dashboard_bp
from .llm_routes import bp as llm_bp
from .routes import bp


def create_app(container: Container | None = None) -> Flask:
    container = container or build_container(Settings.from_env())
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
    app.extensions["container"] = container
    CORS(app, resources={r"/api/*": {"origins": list(container.settings.cors_origins)}})
    app.register_blueprint(bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(connectors_bp)
    app.register_blueprint(llm_bp)

    @app.get("/ping")
    def ping():
        return jsonify(status="ok", message="pong")

    return app
