"""Plain, fixed SQL for the dashboard screens. Trusted code; no LLM involved."""
from __future__ import annotations

from datetime import date, timedelta

from .db.database import Database

TODAY = "date('now','localtime')"


class DashboardRepository:
    def __init__(self, database: Database):
        self._db = database

    def _rows(self, sql: str, params: tuple = ()) -> list[dict]:
        conn = self._db.connect_trusted()
        try:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]
        finally:
            conn.close()

    def _one(self, sql: str, params: tuple = ()):
        rows = self._rows(sql, params)
        return next(iter(rows[0].values())) if rows else 0

    def summary(self) -> dict:
        sales_today = self._one(f"SELECT COALESCE(SUM(total),0) FROM sales WHERE date(sold_at) = {TODAY}")
        sales_yesterday = self._one(f"SELECT COALESCE(SUM(total),0) FROM sales WHERE date(sold_at) = date('now','localtime','-1 day')")
        return {
            "sales_today": sales_today,
            "sales_yesterday": sales_yesterday,
            "bills_today": self._one(f"SELECT COUNT(*) FROM sales WHERE date(sold_at) = {TODAY}"),
            "expenses_today": self._one(f"SELECT COALESCE(SUM(amount),0) FROM expenses WHERE date(spent_at) = {TODAY}"),
            "gross_profit_today": self._one(
                "SELECT COALESCE(SUM(si.qty * (si.unit_price - COALESCE(p.cost_price, si.unit_price))),0) "
                "FROM sale_items si JOIN sales s ON s.id = si.sale_id JOIN products p ON p.id = si.product_id "
                f"WHERE date(s.sold_at) = {TODAY}"),
            "credit_outstanding": self._one("SELECT COALESCE(SUM(credit_balance),0) FROM customers WHERE credit_balance > 0"),
            "customers_owing": self._one("SELECT COUNT(*) FROM customers WHERE credit_balance > 0"),
            "low_stock_count": self._one("SELECT COUNT(*) FROM products WHERE stock_qty <= reorder_level"),
        }

    def trend(self, days: int = 7) -> list[dict]:
        days = max(1, min(days, 90))
        start = (date.today() - timedelta(days=days - 1)).isoformat()
        sales = {r["d"]: r["v"] for r in self._rows(
            "SELECT date(sold_at) d, SUM(total) v FROM sales WHERE date(sold_at) >= ? GROUP BY d", (start,))}
        spend = {r["d"]: r["v"] for r in self._rows(
            "SELECT date(spent_at) d, SUM(amount) v FROM expenses WHERE date(spent_at) >= ? GROUP BY d", (start,))}
        out = []
        for i in range(days):
            d = (date.today() - timedelta(days=days - 1 - i)).isoformat()
            out.append({"date": d, "sales": sales.get(d, 0), "expenses": spend.get(d, 0)})
        return out

    def top_products(self, days: int = 30, limit: int = 5) -> list[dict]:
        return self._rows(
            "SELECT p.name, p.unit, ROUND(SUM(si.qty),2) AS qty, ROUND(SUM(si.line_total),2) AS revenue "
            "FROM sale_items si JOIN sales s ON s.id = si.sale_id JOIN products p ON p.id = si.product_id "
            "WHERE date(s.sold_at) >= date('now','localtime', ?) GROUP BY p.id ORDER BY revenue DESC LIMIT ?",
            (f"-{int(days)} day", int(limit)))

    def inventory(self) -> list[dict]:
        return self._rows("SELECT id, name, aliases, unit, stock_qty, cost_price, sell_price, reorder_level, "
                          "(stock_qty <= reorder_level) AS low FROM products ORDER BY low DESC, name")

    def low_stock(self) -> list[dict]:
        return [r for r in self.inventory() if r["low"]]

    def credit(self) -> list[dict]:
        return self._rows(
            "SELECT c.id, c.name, c.phone, c.credit_balance AS balance, "
            "(SELECT MAX(created_at) FROM credit_ledger l WHERE l.customer_id = c.id) AS last_activity "
            "FROM customers c ORDER BY balance DESC, name")

    def sales(self, limit: int = 30) -> list[dict]:
        return self._rows(
            "SELECT s.id, s.sold_at, s.payment_mode, s.total, c.name AS customer, "
            "(SELECT group_concat(p.name || ' ' || si.qty || ' ' || p.unit, ', ') FROM sale_items si "
            " JOIN products p ON p.id = si.product_id WHERE si.sale_id = s.id) AS items "
            "FROM sales s LEFT JOIN customers c ON c.id = s.customer_id ORDER BY s.id DESC LIMIT ?",
            (max(1, min(limit, 200)),))

    def expenses(self, limit: int = 30) -> dict:
        return {
            "recent": self._rows("SELECT id, category, amount, note, spent_at FROM expenses ORDER BY id DESC LIMIT ?",
                                 (max(1, min(limit, 200)),)),
            "by_category": self._rows(
                "SELECT category, ROUND(SUM(amount),2) AS total FROM expenses "
                "WHERE strftime('%Y-%m', spent_at) = strftime('%Y-%m','now','localtime') GROUP BY category ORDER BY total DESC"),
        }
