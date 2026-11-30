from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from ..llm.base import LlmError
from ..llm.litellm_client import PROVIDER_PRESETS
from ..llm.manager import LlmConfigError, LlmManager

bp = Blueprint("llm", __name__, url_prefix="/api/llm")


def _mgr() -> LlmManager:
    mgr = current_app.extensions["container"].llm_manager
    if mgr is None:
        raise LlmConfigError("LLM manager is not initialised.")
    return mgr


@bp.get("/providers")
def list_providers():
    return jsonify(list(PROVIDER_PRESETS))


@bp.get("/config")
def get_config():
    return jsonify(_mgr().public_config())


@bp.route("/config", methods=["PUT", "POST"])
def save_config():
    body = request.get_json(silent=True) or {}
    return jsonify(_mgr().save_config(body))


@bp.delete("/config")
def clear_config():
    return jsonify(_mgr().clear_config())


@bp.post("/test")
def test_config():
    body = request.get_json(silent=True) or {}
    return jsonify(_mgr().test_connection(body))


@bp.get("/keys")
def list_keys():
    return jsonify(_mgr().list_state())


@bp.post("/keys")
def add_key():
    body = request.get_json(silent=True) or {}
    return jsonify(_mgr().add_key(body))


@bp.post("/keys/<key_id>/activate")
def activate_key(key_id: str):
    return jsonify(_mgr().activate_key(key_id))


@bp.post("/keys/<key_id>/test")
def test_saved_key(key_id: str):
    return jsonify(_mgr().test_saved_key(key_id))


@bp.delete("/keys/<key_id>")
def delete_key(key_id: str):
    return jsonify(_mgr().delete_key(key_id))


@bp.errorhandler(LlmConfigError)
def _config_error(err: LlmConfigError):
    return jsonify(error={"code": "llm_config_error", "message": str(err)}), 400


@bp.errorhandler(LlmError)
def _llm_error(err: LlmError):
    return jsonify(error={"code": "llm_failed", "message": str(err)}), 502
