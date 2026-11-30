"""Application settings, read once from the environment."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:  # optional convenience for local development
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass


@dataclass(frozen=True)
class Settings:
    db_path: Path
    omniroute_base_url: str
    omniroute_api_key: str
    omniroute_model: str
    sarvam_api_key: str
    sarvam_base_url: str
    stt_model: str
    tts_model: str
    tts_speaker: str
    default_language: str
    sql_max_rows: int
    sql_timeout_ms: int
    llm_timeout_s: int
    cors_origins: tuple[str, ...]
    connections_db_path: Path = Path("./data/connections.db")
    credential_key: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""
    public_api_url: str = "http://localhost:5000"
    frontend_url: str = "http://localhost:5173"
    llm_provider: str = ""
    llm_model: str = ""
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_fallback_models: tuple[str, ...] = ()

    @classmethod
    def from_env(cls) -> "Settings":
        env = os.environ.get
        fallbacks = tuple(m.strip() for m in env("LLM_FALLBACK_MODELS", "").split(",") if m.strip())
        return cls(
            db_path=Path(env("VYAPARI_DB_PATH", "./data/vyapari.db")),
            omniroute_base_url=env("OMNIROUTE_BASE_URL", "http://localhost:20128/v1").rstrip("/"),
            omniroute_api_key=env("OMNIROUTE_API_KEY", "sk_omniroute"),
            omniroute_model=env("OMNIROUTE_MODEL", "auto"),
            sarvam_api_key=env("SARVAM_API_KEY", ""),
            sarvam_base_url=env("SARVAM_BASE_URL", "https://api.sarvam.ai").rstrip("/"),
            stt_model=env("SARVAM_STT_MODEL", "saaras:v3"),
            tts_model=env("SARVAM_TTS_MODEL", "bulbul:v3"),
            tts_speaker=env("SARVAM_TTS_SPEAKER", "shubh"),
            default_language=env("DEFAULT_LANGUAGE", "hi-IN"),
            sql_max_rows=int(env("SQL_MAX_ROWS", "200")),
            sql_timeout_ms=int(env("SQL_TIMEOUT_MS", "2000")),
            llm_timeout_s=int(env("LLM_TIMEOUT_S", "60")),
            cors_origins=tuple(
                o.strip().rstrip("/")
                for o in env("CORS_ORIGINS", "*").split(",")
                if o.strip()
            ) or ("*",),
            connections_db_path=Path(env("CONNECTIONS_DB_PATH", "./data/connections.db")),
            credential_key=env("CREDENTIAL_KEY", ""),
            google_client_id=env("GOOGLE_CLIENT_ID", ""),
            google_client_secret=env("GOOGLE_CLIENT_SECRET", ""),
            public_api_url=env("PUBLIC_API_URL", "http://localhost:5000").rstrip("/"),
            frontend_url=env("FRONTEND_URL", "http://localhost:5173").rstrip("/"),
            llm_provider=env("LLM_PROVIDER", "").strip().lower(),
            llm_model=env("LLM_MODEL", "").strip(),
            llm_api_key=env("LLM_API_KEY", "").strip(),
            llm_base_url=env("LLM_BASE_URL", "").strip().rstrip("/"),
            llm_fallback_models=fallbacks,
        )
