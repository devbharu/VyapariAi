"""Engine-level access policies (SQLite authorizer callbacks).

The LLM is untrusted. These policies are the real security boundary: SQLite itself
refuses anything outside the allow-lists, whatever the SQL text looks like.
"""
from __future__ import annotations

import sqlite3
from abc import ABC, abstractmethod

OK, DENY = sqlite3.SQLITE_OK, sqlite3.SQLITE_DENY

READABLE_TABLES = frozenset(
    {"products", "customers", "sales", "sale_items", "expenses", "stock_movements", "credit_ledger"}
)
INSERTABLE_TABLES = frozenset(
    {"products", "customers", "sales", "sale_items", "expenses", "stock_movements", "credit_ledger"}
)
# Derived columns (stock_qty, credit_balance, total) are deliberately absent.
UPDATABLE_COLUMNS = {
    "products": frozenset({"name", "aliases", "unit", "cost_price", "sell_price", "reorder_level"}),
    "customers": frozenset({"name", "phone"}),
    "expenses": frozenset({"category", "amount", "note"}),
}
SAFE_FUNCTIONS = frozenset(
    {
        "count", "sum", "avg", "min", "max", "total", "round", "abs", "coalesce", "ifnull", "nullif", "iif",
        "date", "time", "datetime", "julianday", "strftime", "lower", "upper", "length", "substr", "trim",
        "ltrim", "rtrim", "replace", "printf", "group_concat", "like", "glob", "instr", "typeof",
        "row_number", "rank", "dense_rank", "lag", "lead",
    }
)


class AccessPolicy(ABC):
    @abstractmethod
    def authorize(self, action: int, arg1, arg2, db_name, source) -> int: ...


class ReadPolicy(AccessPolicy):
    def authorize(self, action, arg1, arg2, db_name, source) -> int:
        if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_RECURSIVE):
            return OK
        if action == sqlite3.SQLITE_READ:
            return OK if arg1 in READABLE_TABLES else DENY
        if action == sqlite3.SQLITE_FUNCTION:
            return OK if (arg2 or "").lower() in SAFE_FUNCTIONS else DENY
        return DENY


class WritePolicy(AccessPolicy):
    EXTRA_FUNCTIONS = frozenset({"last_insert_rowid"})

    def authorize(self, action, arg1, arg2, db_name, source) -> int:
        if source is not None:  # inside one of our own triggers
            return OK
        if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_RECURSIVE):
            return OK
        if action == sqlite3.SQLITE_READ:
            return OK if arg1 in READABLE_TABLES else DENY
        if action == sqlite3.SQLITE_FUNCTION:
            name = (arg2 or "").lower()
            return OK if name in SAFE_FUNCTIONS or name in self.EXTRA_FUNCTIONS else DENY
        if action == sqlite3.SQLITE_INSERT:
            return OK if arg1 in INSERTABLE_TABLES else DENY
        if action == sqlite3.SQLITE_UPDATE:
            return OK if arg2 in UPDATABLE_COLUMNS.get(arg1, ()) else DENY
        return DENY  # DELETE, DDL, PRAGMA, ATTACH, transactions, ...
