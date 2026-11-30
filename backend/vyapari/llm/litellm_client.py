"""Plug-and-play LLM client powered by LiteLLM (100+ providers, free tiers, and local models)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Callable

# Prevent LiteLLM from fetching remote pricing JSON on every startup/import.
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

import litellm

from .base import LlmClient, LlmError

litellm.suppress_debug_info = True
litellm.drop_params = True

PROVIDER_PRESETS: tuple[dict[str, Any], ...] = (
    {
        "id": "groq",
        "name": "Groq",
        "is_known": True,
        "free_tier": True,
        "requires_api_key": True,
        "default_base_url": "",
        "default_model": "groq/llama-3.3-70b-versatile",
        "suggested_models": [
            "groq/llama-3.3-70b-versatile",
            "groq/openai/gpt-oss-120b",
            "groq/openai/gpt-oss-20b",
            "groq/llama-3.1-8b-instant",
            "groq/qwen/qwen3-32b",
        ],
        "hint": "Free tier with fast inference. Get a key at console.groq.com.",
    },
    {
        "id": "gemini",
        "name": "Google Gemini",
        "is_known": True,
        "free_tier": True,
        "requires_api_key": True,
        "default_base_url": "",
        "default_model": "gemini/gemini-2.5-flash",
        "suggested_models": [
            "gemini/gemini-2.5-flash",
            "gemini/gemini-2.5-flash-lite",
            "gemini/gemini-2.5-pro",
        ],
        "hint": "Free tier via Google AI Studio. Get a key at aistudio.google.com.",
    },
    {
        "id": "openrouter",
        "name": "OpenRouter",
        "is_known": True,
        "free_tier": True,
        "requires_api_key": True,
        "default_base_url": "",
        "default_model": "openrouter/meta-llama/llama-3.3-70b-instruct:free",
        "suggested_models": [
            "openrouter/meta-llama/llama-3.3-70b-instruct:free",
            "openrouter/google/gemma-3-27b-it:free",
            "openrouter/qwen/qwen3-coder:free",
        ],
        "hint": "Many :free models available with an OpenRouter key (openrouter.ai).",
    },
    {
        "id": "ollama",
        "name": "Ollama (Local)",
        "is_known": True,
        "free_tier": True,
        "requires_api_key": False,
        "default_base_url": "http://localhost:11434",
        "default_model": "ollama/llama3.2",
        "suggested_models": [
            "ollama/llama3.2",
            "ollama/qwen2.5:7b",
            "ollama/mistral",
        ],
        "hint": "100% free and offline on your machine. No API key needed.",
    },
    {
        "id": "mistral",
        "name": "Mistral AI",
        "is_known": True,
        "free_tier": True,
        "requires_api_key": True,
        "default_base_url": "",
        "default_model": "mistral/mistral-small-latest",
        "suggested_models": [
            "mistral/mistral-small-latest",
            "mistral/mistral-large-latest",
        ],
        "hint": "Free experimental tier at console.mistral.ai.",
    },
    {
        "id": "openai",
        "name": "OpenAI",
        "is_known": True,
        "free_tier": False,
        "requires_api_key": True,
        "default_base_url": "",
        "default_model": "openai/gpt-4o-mini",
        "suggested_models": ["openai/gpt-4o-mini", "openai/gpt-4.1-mini"],
        "hint": "OpenAI API key.",
    },
    {
        "id": "anthropic",
        "name": "Anthropic",
        "is_known": True,
        "free_tier": False,
        "requires_api_key": True,
        "default_base_url": "",
        "default_model": "anthropic/claude-3-5-haiku-latest",
        "suggested_models": ["anthropic/claude-3-5-haiku-latest", "anthropic/claude-sonnet-4-20250514"],
        "hint": "Anthropic API key.",
    },
    {
        "id": "openai_compatible",
        "name": "Custom OpenAI-compatible",
        "is_known": False,
        "free_tier": False,
        "requires_api_key": False,
        "default_base_url": "http://localhost:20128/v1",
        "default_model": "auto",
        "suggested_models": ["auto"],
        "hint": "Any OpenAI-compatible gateway (OmniRoute, vLLM, LM Studio, Together, etc.).",
    },
    {
        "id": "auto",
        "name": "Custom LiteLLM model",
        "is_known": False,
        "free_tier": False,
        "requires_api_key": False,
        "default_base_url": "",
        "default_model": "",
        "suggested_models": [],
        "hint": "Enter any LiteLLM provider/model string (e.g. deepseek/deepseek-chat).",
    },
)

PROVIDER_IDS = {p["id"] for p in PROVIDER_PRESETS}
_PRESET_MAP = {p["id"]: p for p in PROVIDER_PRESETS}


def get_preset(provider: str) -> dict[str, Any] | None:
    return _PRESET_MAP.get((provider or "").strip().lower())


_NESTED_MODEL_PROVIDERS = {
    "groq",
    "openrouter",
    "together_ai",
    "fireworks_ai",
    "huggingface",
    "bedrock",
    "vertex_ai",
}

_GROQ_MODEL_ALIASES = {
    "gpt-oss-120b": "openai/gpt-oss-120b",
    "gpt-oss-20b": "openai/gpt-oss-20b",
}


def resolve_model(provider: str, model: str) -> str:
    """Normalize a user-supplied provider + model name into a LiteLLM model identifier."""
    clean_model = (model or "").strip()
    clean_provider = (provider or "").strip().lower()
    if not clean_model:
        return ""
    if clean_provider == "groq" or clean_model.startswith("groq/"):
        bare = clean_model[len("groq/"):] if clean_model.startswith("groq/") else clean_model
        bare = _GROQ_MODEL_ALIASES.get(bare, bare)
        return f"groq/{bare}"
    if clean_provider in ("", "auto"):
        return clean_model
    if clean_provider in ("openai_compatible", "custom", "omniroute"):
        return clean_model if clean_model.startswith("openai/") else f"openai/{clean_model}"
    if clean_provider in _NESTED_MODEL_PROVIDERS:
        prefix = f"{clean_provider}/"
        return clean_model if clean_model.startswith(prefix) else f"{prefix}{clean_model}"
    if "/" in clean_model:
        return clean_model
    return f"{clean_provider}/{clean_model}"


def mask_secret(secret: str) -> str:
    """Return a safe asterisk-masked preview of an API key without exposing the secret."""
    if not secret:
        return ""
    if len(secret) <= 8:
        return "*" * max(8, len(secret))
    return f"{secret[:4]}********{secret[-4:]}"


@dataclass(frozen=True)
class LlmConfig:
    provider: str
    model: str
    api_key: str = ""
    base_url: str = ""
    fallback_models: tuple[str, ...] = ()
    timeout_s: int = 60


class LiteLlmClient(LlmClient):
    """Unified LLM client backed by `litellm.completion` with optional model fallbacks."""

    def __init__(self, config: LlmConfig, completion_fn: Callable[..., Any] | None = None):
        self._cfg = config
        self._completion = completion_fn or litellm.completion

    def complete(self, messages: list[dict], *, temperature: float = 0.2, max_tokens: int = 1200) -> str:
        primary = resolve_model(self._cfg.provider, self._cfg.model)
        if not primary:
            raise LlmError("No LLM model is configured. Add a model name in Apps or .env.")

        candidates = [primary] + [
            resolve_model(self._cfg.provider if "/" not in fb else "", fb)
            for fb in self._cfg.fallback_models
            if fb.strip()
        ]
        # Deduplicate while preserving order.
        ordered = list(dict.fromkeys(candidates))

        last_err: Exception | None = None
        for idx, model_name in enumerate(ordered):
            try:
                return self._call_one(
                    model_name=model_name,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    # Only apply explicit base_url to the primary target unless fallback shares openai_compatible.
                    use_base_url=(idx == 0 or self._cfg.provider in ("openai_compatible", "custom", "ollama")),
                )
            except LlmError as exc:
                last_err = exc
        raise last_err or LlmError("LLM request failed.")

    def _call_one(self, *, model_name: str, messages: list[dict], temperature: float, max_tokens: int,
                  use_base_url: bool) -> str:
        kwargs: dict[str, Any] = {
            "model": model_name,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "timeout": self._cfg.timeout_s,
        }
        if self._cfg.api_key:
            kwargs["api_key"] = self._cfg.api_key
        if use_base_url and self._cfg.base_url:
            kwargs["api_base"] = self._cfg.base_url

        try:
            resp = self._completion(**kwargs)
        except Exception as exc:
            raise LlmError(self._format_error(model_name, exc)) from exc

        return self._extract_text(resp, model_name)

    @staticmethod
    def _extract_text(resp: Any, model_name: str) -> str:
        try:
            choices = resp["choices"] if isinstance(resp, dict) else resp.choices
            first = choices[0]
            msg = first["message"] if isinstance(first, dict) else first.message
            content = msg["content"] if isinstance(msg, dict) else msg.content
            return content or ""
        except (KeyError, IndexError, AttributeError, TypeError) as exc:
            raise LlmError(f"Unexpected response shape from {model_name}.") from exc

    @staticmethod
    def _format_error(model_name: str, exc: Exception) -> str:
        msg = str(exc).strip() or exc.__class__.__name__
        return f"LLM call failed for {model_name}: {msg[:240]}"

