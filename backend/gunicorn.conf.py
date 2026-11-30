"""Gunicorn production configuration for Vyapari AI."""
import os

bind = f"0.0.0.0:{os.environ.get('PORT', '6001')}"

# Keep workers=1 with gthread threads so in-memory SessionMemory stays shared
# across multi-turn conversations and SQLite WAL writes avoid cross-process contention.
workers = int(os.environ.get("GUNICORN_WORKERS", "1"))
worker_class = "gthread"
threads = int(os.environ.get("GUNICORN_THREADS", "8"))

# Long enough for multi-chunk Sarvam voice transcription + LLM planning turns.
timeout = int(os.environ.get("GUNICORN_TIMEOUT", "120"))
graceful_timeout = 30
keepalive = 5

accesslog = "-"
errorlog = "-"
loglevel = os.environ.get("LOG_LEVEL", "info").lower()

