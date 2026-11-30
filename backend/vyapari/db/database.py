"""SQLite access. Three kinds of connections, each with a different trust level."""
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA_FILE = Path(__file__).with_name("schema.sql")


class Database:
    def __init__(self, path: Path | str):
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    def initialise(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        conn = self.connect_trusted()
        try:
            conn.executescript(SCHEMA_FILE.read_text(encoding="utf-8"))
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")
            conn.commit()
        finally:
            conn.close()

    def connect_trusted(self) -> sqlite3.Connection:
        """Full access. Used only by our own code (schema, seed, audit, dashboard)."""
        conn = sqlite3.connect(self._path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 5000")
        conn.execute("PRAGMA synchronous = NORMAL")
        conn.execute("PRAGMA temp_store = MEMORY")
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def connect_read_only(self) -> sqlite3.Connection:
        """Engine-level read-only handle for LLM-authored SELECTs."""
        conn = sqlite3.connect(f"file:{self._path}?mode=ro", uri=True, timeout=10.0)
        conn.execute("PRAGMA busy_timeout = 5000")
        conn.execute("PRAGMA query_only = ON")
        return conn

    def connect_untrusted_write(self) -> sqlite3.Connection:
        """Writable handle for LLM-authored writes; the caller attaches an authorizer."""
        conn = sqlite3.connect(self._path, isolation_level=None, timeout=10.0)
        conn.execute("PRAGMA busy_timeout = 5000")
        conn.execute("PRAGMA synchronous = NORMAL")
        conn.execute("PRAGMA temp_store = MEMORY")
        conn.execute("PRAGMA foreign_keys = ON")
        return conn
