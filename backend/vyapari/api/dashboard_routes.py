from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from ..db.seed import clear, seed

bp = Blueprint("dashboard", __name__, url_prefix="/api/dashboard")


def _repo():
    return current_app.extensions["container"].dashboard


def _int(name: str, default: int) -> int:
    try:
        return int(request.args.get(name, default))
    except ValueError:
        return default


@bp.get("/summary")
def summary():
    return jsonify(_repo().summary())


@bp.get("/trend")
def trend():
    return jsonify(_repo().trend(_int("days", 7)))


@bp.get("/top-products")
def top_products():
    return jsonify(_repo().top_products(_int("days", 30), _int("limit", 5)))


@bp.get("/inventory")
def inventory():
    return jsonify(_repo().inventory())


@bp.get("/low-stock")
def low_stock():
    return jsonify(_repo().low_stock())


@bp.get("/credit")
def credit():
    return jsonify(_repo().credit())


@bp.get("/sales")
def sales():
    return jsonify(_repo().sales(_int("limit", 30)))


@bp.get("/expenses")
def expenses():
    return jsonify(_repo().expenses(_int("limit", 30)))


@bp.post("/seed")
def seed_demo():
    return jsonify(seed(current_app.extensions["container"].database))


@bp.post("/clear")
def clear_shop():
    return jsonify(clear(current_app.extensions["container"].database))
