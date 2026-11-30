"""Runtime-configurable LLM manager with encrypted key storage, history, and .env fallback."""
from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass
from pathlib import Path

from cryptography.fernet import Fernet

from ..config import Settings
from .base import LlmClient, LlmError
from .litellm_client import LiteLlmClient, LlmConfig, get_preset, mask_secret, resolve_model
from .omniroute import OmniRouteClient

_ROW_ID = "active"


class LlmConfigError(LlmError):
    """Invalid LLM configuration supplied by the user."""


@dataclass(frozen=True)
class StoredLlmConfig:
    provider: str
    model: str
    api_key: str
    base_url: str
    fallback_models: tuple[str, ...]


class LlmConfigStore:
    """Stores plugged-in LLM keys encrypted at rest inside connections.db, plus an audit history."""

    def __init__(self, path: Path, cipher: Fernet):
        self._path, self._cipher = Path(path), cipher
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS llm_keys ("
                "id TEXT PRIMARY KEY, provider TEXT NOT NULL, model TEXT NOT NULL, "
                "api_key_enc BLOB NOT NULL, api_key_masked TEXT NOT NULL DEFAULT '', "
                "base_url TEXT NOT NULL DEFAULT '', fallback_models TEXT NOT NULL DEFAULT '[]', "
                "is_active INTEGER NOT NULL DEFAULT 0, "
                "created_at TEXT NOT NULL DEFAULT (datetime('now')), "
                "last_used_at TEXT)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS llm_key_history ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, key_id TEXT NOT NULL, event TEXT NOT NULL, "
                "provider TEXT NOT NULL, model TEXT NOT NULL, api_key_masked TEXT NOT NULL DEFAULT '', "
                "detail TEXT NOT NULL DEFAULT '', "
                "created_at TEXT NOT NULL DEFAULT (datetime('now')))"
            )
            # Migrate any legacy single-row entry if llm_keys is still empty.
            has_legacy = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='llm_configs'"
            ).fetchone()
            if has_legacy and conn.execute("SELECT COUNT(*) FROM llm_keys").fetchone()[0] == 0:
                legacy = conn.execute(
                    "SELECT provider, model, api_key_enc, base_url, fallback_models FROM llm_configs WHERE id=?",
                    (_ROW_ID,),
                ).fetchone()
                if legacy:
                    api_key = self._cipher.decrypt(legacy[2]).decode("utf-8") if legacy[2] else ""
                    kid = uuid.uuid4().hex[:12]
                    masked = mask_secret(api_key)
                    conn.execute(
                        "INSERT INTO llm_keys(id, provider, model, api_key_enc, api_key_masked, base_url, fallback_models, is_active, last_used_at) "
                        "VALUES (?,?,?,?,?,?,?,1,datetime('now'))",
                        (kid, legacy[0], legacy[1], legacy[2], masked, legacy[3] or "", legacy[4] or "[]"),
                    )

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path, timeout=10.0)
        conn.execute("PRAGMA busy_timeout = 5000")
        return conn

    def _encrypt(self, api_key: str) -> bytes:
        return self._cipher.encrypt(api_key.encode("utf-8")) if api_key else b""

    def _decrypt(self, blob: bytes) -> str:
        return self._cipher.decrypt(blob).decode("utf-8") if blob else ""

    def get(self) -> StoredLlmConfig | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT provider, model, api_key_enc, base_url, fallback_models "
                "FROM llm_keys WHERE is_active=1 LIMIT 1"
            ).fetchone()
        if not row:
            return None
        return StoredLlmConfig(
            row[0], row[1], self._decrypt(row[2]), row[3] or "", tuple(json.loads(row[4] or "[]"))
        )

    def active_key_id(self) -> str | None:
        with self._connect() as conn:
            row = conn.execute("SELECT id FROM llm_keys WHERE is_active=1 LIMIT 1").fetchone()
        return row[0] if row else None

    def get_key(self, key_id: str) -> tuple[dict, StoredLlmConfig] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, provider, model, api_key_enc, api_key_masked, base_url, fallback_models, "
                "is_active, created_at, last_used_at FROM llm_keys WHERE id=?",
                (key_id,),
            ).fetchone()
        if not row:
            return None
        cfg = StoredLlmConfig(
            row[1], row[2], self._decrypt(row[3]), row[5] or "", tuple(json.loads(row[6] or "[]"))
        )
        meta = self._row_to_meta(row)
        return meta, cfg

    def list_keys(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, provider, model, api_key_enc, api_key_masked, base_url, fallback_models, "
                "is_active, created_at, last_used_at FROM llm_keys "
                "ORDER BY is_active DESC, created_at DESC, rowid DESC"
            ).fetchall()
        return [self._row_to_meta(r) for r in rows]

    @staticmethod
    def _row_to_meta(row) -> dict:
        preset = get_preset(row[1])
        effective = row[2] if row[1] == "omniroute" else resolve_model(row[1], row[2])
        return {
            "id": row[0],
            "provider": row[1],
            "provider_name": preset["name"] if preset else row[1],
            "model": row[2],
            "effective_model": effective,
            "has_api_key": bool(row[3]),
            "api_key_masked": row[4] or "",
            "base_url": row[5] or "",
            "fallback_models": json.loads(row[6] or "[]"),
            "is_active": bool(row[7]),
            "encrypted": True,
            "created_at": row[8],
            "last_used_at": row[9],
        }

    def add_key(self, cfg: StoredLlmConfig, *, activate: bool = True, detail: str = "") -> str:
        key_id = uuid.uuid4().hex[:12]
        masked = mask_secret(cfg.api_key)
        enc = self._encrypt(cfg.api_key)
        with self._connect() as conn:
            if activate:
                conn.execute("UPDATE llm_keys SET is_active=0 WHERE is_active=1")
            conn.execute(
                "INSERT INTO llm_keys(id, provider, model, api_key_enc, api_key_masked, base_url, fallback_models, is_active, last_used_at) "
                "VALUES (?,?,?,?,?,?,?,?, CASE WHEN ?=1 THEN datetime('now') ELSE NULL END)",
                (
                    key_id,
                    cfg.provider,
                    cfg.model,
                    enc,
                    masked,
                    cfg.base_url,
                    json.dumps(list(cfg.fallback_models)),
                    1 if activate else 0,
                    1 if activate else 0,
                ),
            )
            conn.execute(
                "INSERT INTO llm_key_history(key_id, event, provider, model, api_key_masked, detail) VALUES (?,?,?,?,?,?)",
                (key_id, "added", cfg.provider, resolve_model(cfg.provider, cfg.model), masked, detail),
            )
        return key_id

    def activate_key(self, key_id: str) -> dict | None:
        item = self.get_key(key_id)
        if item is None:
            return None
        meta, cfg = item
        with self._connect() as conn:
            conn.execute("UPDATE llm_keys SET is_active=0 WHERE is_active=1")
            conn.execute(
                "UPDATE llm_keys SET is_active=1, last_used_at=datetime('now') WHERE id=?",
                (key_id,),
            )
            conn.execute(
                "INSERT INTO llm_key_history(key_id, event, provider, model, api_key_masked, detail) VALUES (?,?,?,?,?,?)",
                (key_id, "activated", cfg.provider, resolve_model(cfg.provider, cfg.model), meta["api_key_masked"], ""),
            )
        refreshed = self.get_key(key_id)
        return refreshed[0] if refreshed else None

    def record_history(self, key_id: str, event: str, cfg: StoredLlmConfig, detail: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO llm_key_history(key_id, event, provider, model, api_key_masked, detail) VALUES (?,?,?,?,?,?)",
                (key_id, event, cfg.provider, resolve_model(cfg.provider, cfg.model), mask_secret(cfg.api_key), detail),
            )

    def delete_key(self, key_id: str) -> bool:
        item = self.get_key(key_id)
        if item is None:
            return False
        meta, cfg = item
        with self._connect() as conn:
            conn.execute("DELETE FROM llm_keys WHERE id=?", (key_id,))
            conn.execute(
                "INSERT INTO llm_key_history(key_id, event, provider, model, api_key_masked, detail) VALUES (?,?,?,?,?,?)",
                (key_id, "deleted", cfg.provider, meta["effective_model"], meta["api_key_masked"], ""),
            )
        return True

    def list_history(self, limit: int = 50) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, key_id, event, provider, model, api_key_masked, detail, created_at "
                "FROM llm_key_history ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        items = []
        for r in rows:
            preset = get_preset(r[3])
            items.append({
                "id": r[0],
                "key_id": r[1],
                "event": r[2],
                "provider": r[3],
                "provider_name": preset["name"] if preset else r[3],
                "model": r[4],
                "api_key_masked": r[5] or "",
                "detail": r[6] or "",
                "created_at": r[7],
            })
        return items

    def save(self, cfg: StoredLlmConfig) -> None:
        """Backward-compatible helper: stores & activates the given config."""
        self.add_key(cfg, activate=True)

    def clear(self) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE llm_keys SET is_active=0 WHERE is_active=1")


class LlmManager:
    """Resolves active LLM config (saved DB key -> .env LLM_* -> OmniRoute) and manages keys/history."""

    def __init__(self, settings: Settings, store: LlmConfigStore, completion_fn=None):
        self._s = settings
        self._store = store
        self._completion_fn = completion_fn

    def active_source_and_config(self) -> tuple[str, StoredLlmConfig]:
        saved = self._store.get()
        if saved is not None:
            return "ui", saved
        if self._s.llm_model or self._s.llm_provider or self._s.llm_api_key:
            return "env", StoredLlmConfig(
                provider=self._s.llm_provider or "auto",
                model=self._s.llm_model,
                api_key=self._s.llm_api_key,
                base_url=self._s.llm_base_url,
                fallback_models=self._s.llm_fallback_models,
            )
        return "omniroute", StoredLlmConfig(
            provider="omniroute",
            model=self._s.omniroute_model,
            api_key=self._s.omniroute_api_key,
            base_url=self._s.omniroute_base_url,
            fallback_models=(),
        )

    def client(self) -> LlmClient:
        source, cfg = self.active_source_and_config()
        if source == "omniroute" or (cfg.provider == "omniroute" and source == "env"):
            return OmniRouteClient(self._s)
        return self.build_client(cfg)

    def build_client(self, cfg: StoredLlmConfig) -> LlmClient:
        if cfg.provider == "omniroute" and not cfg.base_url and not cfg.api_key:
            return OmniRouteClient(self._s)
        return LiteLlmClient(
            LlmConfig(
                provider=cfg.provider,
                model=cfg.model,
                api_key=cfg.api_key,
                base_url=cfg.base_url,
                fallback_models=cfg.fallback_models,
                timeout_s=self._s.llm_timeout_s,
            ),
            completion_fn=self._completion_fn,
        )

    def public_config(self) -> dict:
        source, cfg = self.active_source_and_config()
        preset = get_preset(cfg.provider)
        effective = cfg.model if cfg.provider == "omniroute" else resolve_model(cfg.provider, cfg.model)
        return {
            "source": source,
            "active_key_id": self._store.active_key_id() if source == "ui" else None,
            "provider": cfg.provider,
            "provider_name": preset["name"] if preset else cfg.provider,
            "model": cfg.model,
            "effective_model": effective,
            "has_api_key": bool(cfg.api_key),
            "api_key_preview": mask_secret(cfg.api_key),
            "base_url": cfg.base_url,
            "fallback_models": list(cfg.fallback_models),
            "configured": bool(cfg.model),
        }

    def list_state(self) -> dict:
        return {
            "active": self.public_config(),
            "keys": self._store.list_keys(),
            "history": self._store.list_history(),
        }

    def _resolve_input(self, payload: dict, *, require_key_for_known: bool = True) -> StoredLlmConfig:
        provider = str(payload.get("provider") or "auto").strip().lower()
        preset = get_preset(provider)

        if preset and preset.get("is_known"):
            # Known providers configure model and base URL automatically.
            model = str(payload.get("model") or preset["default_model"]).strip()
            base_url = str(payload.get("base_url") or preset["default_base_url"]).strip().rstrip("/")
        else:
            model = str(payload.get("model") or "").strip()
            base_url = str(payload.get("base_url") or (preset["default_base_url"] if preset else "")).strip().rstrip("/")

        if not model:
            raise LlmConfigError("Enter a model name (e.g. deepseek/deepseek-chat).")

        existing = self._store.get()
        same_provider = existing is not None and existing.provider == provider
        if "api_key" in payload:
            raw_key = str(payload.get("api_key") or "").strip()
            if not raw_key and not payload.get("clear_api_key") and same_provider and not require_key_for_known:
                api_key = existing.api_key
            else:
                api_key = raw_key
        else:
            api_key = existing.api_key if (same_provider and not require_key_for_known) else ""

        if require_key_for_known and preset and preset.get("requires_api_key") and not api_key:
            raise LlmConfigError(f"Enter your {preset['name']} API key.")

        fallbacks = _parse_fallbacks(payload.get("fallback_models"))
        return StoredLlmConfig(provider, model, api_key, base_url, fallbacks)

    def add_key(self, payload: dict) -> dict:
        cfg = self._resolve_input(payload, require_key_for_known=True)
        activate = bool(payload.get("activate", True))
        self._store.add_key(cfg, activate=activate)
        return self.list_state()

    def activate_key(self, key_id: str) -> dict:
        activated = self._store.activate_key(key_id)
        if activated is None:
            raise LlmConfigError("Saved API key not found.")
        return self.list_state()

    def delete_key(self, key_id: str) -> dict:
        if not self._store.delete_key(key_id):
            raise LlmConfigError("Saved API key not found.")
        return self.list_state()

    def test_saved_key(self, key_id: str) -> dict:
        found = self._store.get_key(key_id)
        if found is None:
            raise LlmConfigError("Saved API key not found.")
        meta, cfg = found
        client = self.build_client(cfg)
        try:
            reply = client.complete(
                [{"role": "user", "content": "Reply with exactly OK."}],
                temperature=0.0,
                max_tokens=128,
            )
        except LlmError as exc:
            self._store.record_history(key_id, "test_failed", cfg, str(exc)[:160])
            raise
        self._store.record_history(key_id, "tested", cfg, "Connection OK")
        return {"ok": True, "model": meta["effective_model"], "reply": reply.strip()[:120]}

    def save_config(self, payload: dict) -> dict:
        cfg = self._resolve_input(payload, require_key_for_known=False)
        self._store.add_key(cfg, activate=True)
        return self.public_config()

    def clear_config(self) -> dict:
        self._store.clear()
        return self.public_config()

    def test_connection(self, payload: dict | None = None) -> dict:
        if payload and (payload.get("model") or payload.get("provider") or payload.get("api_key") or payload.get("base_url")):
            existing = self._store.get()
            provider = str(payload.get("provider") or (existing.provider if existing else "auto")).strip().lower()
            preset = get_preset(provider)
            if preset and preset.get("is_known"):
                model = str(payload.get("model") or preset["default_model"]).strip()
                base_url = str(payload.get("base_url") or preset["default_base_url"]).strip().rstrip("/")
            else:
                model = str(payload.get("model") or (existing.model if existing else "")).strip()
                base_url = str(payload.get("base_url") or "").strip().rstrip("/")
            if not model:
                raise LlmConfigError("Enter a model name to test.")
            raw_key = str(payload.get("api_key") or "").strip()
            same_provider = existing is not None and existing.provider == provider
            api_key = raw_key or (existing.api_key if same_provider and not payload.get("clear_api_key") else "")
            if not api_key and provider == self._s.llm_provider:
                api_key = self._s.llm_api_key
            if preset and preset.get("requires_api_key") and not api_key:
                raise LlmConfigError(f"Enter your {preset['name']} API key to test.")
            fallbacks = _parse_fallbacks(payload.get("fallback_models"))
            cfg = StoredLlmConfig(provider, model, api_key, base_url, fallbacks)
            client = self.build_client(cfg)
            effective = resolve_model(cfg.provider, cfg.model)
        else:
            _, cfg = self.active_source_and_config()
            client = self.client()
            effective = cfg.model if cfg.provider == "omniroute" else resolve_model(cfg.provider, cfg.model)

        reply = client.complete(
            [{"role": "user", "content": "Reply with exactly OK."}],
            temperature=0.0,
            max_tokens=128,
        )
        return {"ok": True, "model": effective, "reply": reply.strip()[:120]}


class DynamicLlmClient(LlmClient):
    """Delegates to whichever LLM configuration is currently active in LlmManager."""

    def __init__(self, manager: LlmManager):
        self._manager = manager

    def complete(self, messages: list[dict], *, temperature: float = 0.2, max_tokens: int = 1200) -> str:
        return self._manager.client().complete(messages, temperature=temperature, max_tokens=max_tokens)


def _parse_fallbacks(raw) -> tuple[str, ...]:
    if raw is None:
        return ()
    if isinstance(raw, str):
        return tuple(item.strip() for item in raw.split(",") if item.strip())
    if isinstance(raw, list):
        return tuple(str(item).strip() for item in raw if str(item).strip())
    return ()
