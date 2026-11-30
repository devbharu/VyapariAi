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
            conn.execute(
                "CREATE TABLE IF NOT EXISTS oauth_clients ("
                "provider TEXT PRIMARY KEY, client_id TEXT NOT NULL, client_secret_enc BLOB NOT NULL, "
                "updated_at TEXT NOT NULL DEFAULT (datetime('now')))"
            )

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path, timeout=10.0)
        conn.execute("PRAGMA busy_timeout = 5000")
        return conn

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

    def save_oauth_client(self, provider: str, client_id: str, client_secret: str) -> None:
        enc = self._cipher.encrypt(client_secret.encode("utf-8"))
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO oauth_clients(provider, client_id, client_secret_enc) VALUES (?,?,?) "
                "ON CONFLICT(provider) DO UPDATE SET client_id=excluded.client_id, "
                "client_secret_enc=excluded.client_secret_enc, updated_at=datetime('now')",
                (provider, client_id, enc),
            )

    def get_oauth_client(self, provider: str) -> tuple[str, str] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT client_id, client_secret_enc FROM oauth_clients WHERE provider=?",
                (provider,),
            ).fetchone()
        if not row:
            return None
        return row[0], self._cipher.decrypt(row[1]).decode("utf-8")

    def delete_oauth_client(self, provider: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM oauth_clients WHERE provider=?", (provider,))
