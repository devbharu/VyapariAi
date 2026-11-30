"""Runs LLM-authored SQL under layered protection.

Layers: size limits -> authorizer policy -> read-only handle (reads) -> timeout ->
row cap -> atomic transaction with zero-row detection (writes).
"""
from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass, field
from typing import Any, Sequence

from ..db.database import Database
from .policy import AccessPolicy, ReadPolicy, WritePolicy

MAX_SQL_CHARS = 4000
MAX_STATEMENTS = 8
Scalar = (str, int, float, type(None))


class SqlRejected(Exception):
    """The statement is not allowed (policy, shape, or size)."""


class SqlExecutionError(Exception):
    """The statement was allowed but failed (constraint, syntax, no match)."""


@dataclass(frozen=True)
class Statement:
    sql: str
    params: tuple | dict = ()


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool = False


@dataclass
class WriteResult:
    rowcounts: list[int] = field(default_factory=list)


class SafeSqlExecutor:
    def __init__(self, database: Database, max_rows: int = 200, timeout_ms: int = 2000):
        self._db = database
        self._max_rows = max_rows
        self._timeout_s = timeout_ms / 1000

    # ---- public API -------------------------------------------------------
    def run_read(self, stmt: Statement) -> QueryResult:
        self._validate(stmt)
        conn = self._db.connect_read_only()
        try:
            self._arm(conn, ReadPolicy())
            try:
                cur = conn.execute(stmt.sql, stmt.params)
                if cur.description is None:
                    raise SqlRejected("Only SELECT queries are allowed here.")
                rows = cur.fetchmany(self._max_rows + 1)
            except sqlite3.Error as exc:
                raise self._translate(exc) from exc
            truncated = len(rows) > self._max_rows
            return QueryResult([d[0] for d in cur.description], [list(r) for r in rows[: self._max_rows]], truncated)
        finally:
            conn.close()

    def run_write_plan(self, statements: Sequence[Statement]) -> WriteResult:
        if not statements:
            raise SqlRejected("Nothing to write.")
        if len(statements) > MAX_STATEMENTS:
            raise SqlRejected(f"At most {MAX_STATEMENTS} statements per action.")
        for stmt in statements:
            self._validate(stmt)
        conn = self._db.connect_untrusted_write()
        result = WriteResult()
        try:
            conn.execute("BEGIN IMMEDIATE")  # transaction control stays trusted
            try:
                self._arm(conn, WritePolicy())
                for index, stmt in enumerate(statements, start=1):
                    cur = conn.execute(stmt.sql, stmt.params)
                    if cur.description is not None:
                        raise SqlRejected("Write plans may not contain SELECT statements.")
                    if cur.rowcount == 0:
                        raise SqlExecutionError(
                            f"Statement {index} changed no rows. Check that the product or customer name "
                            "matches an existing record exactly."
                        )
                    result.rowcounts.append(cur.rowcount)
                self._disarm(conn)
                conn.execute("COMMIT")
            except sqlite3.Error as exc:
                self._rollback(conn)
                raise self._translate(exc) from exc
            except Exception:
                self._rollback(conn)
                raise
            return result
        finally:
            conn.close()

    # ---- helpers ----------------------------------------------------------
    @staticmethod
    def _validate(stmt: Statement) -> None:
        sql = (stmt.sql or "").strip()
        if not sql:
            raise SqlRejected("Empty SQL.")
        if len(sql) > MAX_SQL_CHARS:
            raise SqlRejected("SQL is too long.")
        values = stmt.params.values() if isinstance(stmt.params, dict) else stmt.params
        if not all(isinstance(v, Scalar) for v in values):
            raise SqlRejected("Parameters must be plain strings, numbers or null.")

    def _arm(self, conn: sqlite3.Connection, policy: AccessPolicy) -> None:
        conn.set_authorizer(policy.authorize)
        deadline = time.monotonic() + self._timeout_s
        conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10_000)

    @staticmethod
    def _disarm(conn: sqlite3.Connection) -> None:
        conn.set_authorizer(None)
        conn.set_progress_handler(None, 0)

    def _rollback(self, conn: sqlite3.Connection) -> None:
        self._disarm(conn)
        if conn.in_transaction:
            conn.execute("ROLLBACK")

    @staticmethod
    def _translate(exc: sqlite3.Error) -> Exception:
        message = str(exc)
        if "not authorized" in message or isinstance(exc, sqlite3.ProgrammingError):
            return SqlRejected("That operation is not permitted.")
        if "NOT NULL constraint failed" in message and message.rstrip().endswith("_id"):
            column = message.rsplit(":", 1)[-1].strip()
            return SqlExecutionError(
                f"{column} was NULL: a name lookup matched no existing record. "
                "Use the exact product or customer name from the catalog, or ask the shopkeeper to clarify."
            )
        if "interrupted" in message:
            return SqlExecutionError("The query took too long.")
        return SqlExecutionError(message)
