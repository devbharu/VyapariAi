from __future__ import annotations

import json

from ..db.database import Database
from ..sql.executor import Statement


class AuditRepository:
    def __init__(self, database: Database):
        self._db = database

    def record(self, *, session_id: str, mode: str, language: str, transcript: str, kind: str,
               statements: tuple[Statement, ...], status: str, error: str | None = None, extra: dict | None = None) -> None:
        entries = [{"sql": s.sql, "params": list(s.params) if not isinstance(s.params, dict) else s.params}
                   for s in statements]
        if extra:
            entries.append(extra)
        payload = json.dumps(entries, ensure_ascii=False)
        conn = self._db.connect_trusted()
        try:
            conn.execute(
                "INSERT INTO audit_log(session_id, mode, language, transcript, kind, statements, status, error) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (session_id, mode, language, transcript, kind, payload, status, error),
            )
            conn.commit()
        finally:
            conn.close()
