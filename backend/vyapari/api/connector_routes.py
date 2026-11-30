from __future__ import annotations

from urllib.parse import quote

from flask import Blueprint, current_app, jsonify, redirect, request

from ..connectors.base import ConnectorError
from ..connectors.service import DEFAULT_USER

bp = Blueprint("connectors", __name__, url_prefix="/api/connectors")


def _svc():
    return current_app.extensions["container"].connectors


def _frontend() -> str:
    return current_app.extensions["container"].settings.frontend_url


@bp.get("")
def list_toolkits():
    return jsonify(_svc().list_toolkits(DEFAULT_USER))


@bp.get("/oauth/config")
def get_oauth_config():
    return jsonify(_svc().oauth_status("google"))


@bp.route("/oauth/config", methods=["PUT", "POST"])
def save_oauth_config():
    body = request.get_json(silent=True) or {}
    return jsonify(_svc().save_oauth_credentials("google", body.get("client_id", ""), body.get("client_secret", "")))


@bp.delete("/oauth/config")
def clear_oauth_config():
    return jsonify(_svc().clear_oauth_credentials("google"))


@bp.post("/<slug>/connect")
def connect(slug: str):
    return jsonify(auth_url=_svc().begin_connect(DEFAULT_USER, slug))


@bp.get("/oauth/callback")
def oauth_callback():
    target = f"{_frontend()}/integrations"
    if request.args.get("error"):
        return redirect(f"{target}?error={quote(request.args['error'][:80])}")
    try:
        slug = _svc().complete_connect(request.args.get("code", ""), request.args.get("state", ""))
    except ConnectorError as exc:
        return redirect(f"{target}?error={quote(str(exc)[:120])}")
    return redirect(f"{target}?connected={quote(slug)}")


@bp.delete("/<slug>")
def disconnect(slug: str):
    _svc().disconnect(DEFAULT_USER, slug)
    return jsonify(ok=True)


@bp.patch("/<slug>/config")
def update_config(slug: str):
    config = _svc().update_config(DEFAULT_USER, slug, request.get_json(silent=True) or {})
    return jsonify(config=config)


@bp.errorhandler(ConnectorError)
def _connector_error(err: ConnectorError):
    return jsonify(error={"code": "connector_error", "message": str(err)}), 400
