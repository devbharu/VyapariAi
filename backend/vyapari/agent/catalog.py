"""Compact view of the shop used to ground the planner and to diff state after writes."""
from __future__ import annotations

from ..db.database import Database

MAX_ITEMS = 150


class CatalogRepository:
    def __init__(self, database: Database):
        self._db = database

    def snapshot(self) -> dict:
        conn = self._db.connect_trusted()
        try:
            products = conn.execute(
                "SELECT name, aliases, unit, sell_price, stock_qty FROM products ORDER BY name LIMIT ?", (MAX_ITEMS,)
            ).fetchall()
            customers = conn.execute(
                "SELECT name, credit_balance FROM customers ORDER BY name LIMIT ?", (MAX_ITEMS,)
            ).fetchall()
        finally:
            conn.close()
        return {
            "products": [dict(r) for r in products],
            "customers": [dict(r) for r in customers],
        }

    @staticmethod
    def diff(before: dict, after: dict) -> list[dict]:
        """What a write actually changed: stock levels, balances, and new records."""
        changes: list[dict] = []
        for section, field, label in (("products", "stock_qty", "stock"), ("customers", "credit_balance", "balance")):
            old = {r["name"]: r for r in before[section]}
            for row in after[section]:
                prev = old.get(row["name"])
                if prev is None:
                    changes.append({"item": row["name"], "what": "added", "after": row.get(field)})
                elif prev[field] != row[field]:
                    changes.append({"item": row["name"], "what": label, "before": prev[field], "after": row[field],
                                    "unit": row.get("unit")})
        return changes
