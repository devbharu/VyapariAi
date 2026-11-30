"""Encrypted connected-account storage. Lives in its own SQLite file, never visible to the LLM's SQL."""
from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path

from cryptography.fernet import Fernet


@dataclass
class TokenSet:
    access_token: str
    refresh_token: str | None
    expires_at: float  # epoch seconds

    def expiring(self, margin: int = 60) -> bool:
        return time.time() >= self.expires_at - margin


@dataclass
class ConnectedAccount:
    user_id: str
    toolkit: str
    label: str | None
    tokens: TokenSet
    config: dict = field(default_factory=dict)


class CredentialStore:
    def __init__(self, path: Path, cipher: Fernet):
        self._path, self._cipher = Path(path), cipher
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS connected_accounts ("
                "user_id TEXT NOT NULL, toolkit TEXT NOT NULL, label TEXT, tokens_enc BLOB NOT NULL, "
                "config TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL DEFAULT (datetime('now')), "
                "PRIMARY KEY (user_id, toolkit))"
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._path)

    def _encrypt(self, tokens: TokenSet) -> bytes:
        return self._cipher.encrypt(json.dumps(tokens.__dict__).encode())

    def _decrypt(self, blob: bytes) -> TokenSet:
        return TokenSet(**json.loads(self._cipher.decrypt(blob)))

    def save(self, account: ConnectedAccount) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO connected_accounts(user_id, toolkit, label, tokens_enc, config) VALUES (?,?,?,?,?) "
                "ON CONFLICT(user_id, toolkit) DO UPDATE SET label=excluded.label, tokens_enc=excluded.tokens_enc",
                (account.user_id, account.toolkit, account.label, self._encrypt(account.tokens), json.dumps(account.config)),
            )

    def get(self, user_id: str, toolkit: str) -> ConnectedAccount | None:
        with self._connect() as conn:
            row = conn.execute("SELECT label, tokens_enc, config FROM connected_accounts WHERE user_id=? AND toolkit=?",
                               (user_id, toolkit)).fetchone()
        return ConnectedAccount(user_id, toolkit, row[0], self._decrypt(row[1]), json.loads(row[2])) if row else None

    def update_tokens(self, user_id: str, toolkit: str, tokens: TokenSet) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE connected_accounts SET tokens_enc=? WHERE user_id=? AND toolkit=?",
                         (self._encrypt(tokens), user_id, toolkit))

    def update_config(self, user_id: str, toolkit: str, values: dict) -> dict:
        account = self.get(user_id, toolkit)
        if account is None:
            return {}
        merged = {**account.config, **values}
        with self._connect() as conn:
            conn.execute("UPDATE connected_accounts SET config=? WHERE user_id=? AND toolkit=?",
                         (json.dumps(merged), user_id, toolkit))
        return merged

    def delete(self, user_id: str, toolkit: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM connected_accounts WHERE user_id=? AND toolkit=?", (user_id, toolkit))
