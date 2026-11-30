"""OmniRoute gateway client (OpenAI-compatible: POST {base}/chat/completions)."""
from __future__ import annotations

import requests

from ..config import Settings
from .base import LlmClient, LlmError


class OmniRouteClient(LlmClient):
    def __init__(self, settings: Settings, session: requests.Session | None = None):
        self._s = settings
        self._http = session or requests.Session()

    def complete(self, messages, *, temperature=0.2, max_tokens=1200) -> str:
        body = {"model": self._s.omniroute_model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens}
        headers = {"Authorization": f"Bearer {self._s.omniroute_api_key}", "Content-Type": "application/json"}
        try:
            resp = self._http.post(f"{self._s.omniroute_base_url}/chat/completions", json=body, headers=headers, timeout=self._s.llm_timeout_s)
        except requests.RequestException as exc:
            raise LlmError(f"Could not reach OmniRoute at {self._s.omniroute_base_url}: {exc}") from exc
        if resp.status_code != 200:
            raise LlmError(f"OmniRoute returned {resp.status_code}: {resp.text[:200]}")
        try:
            return resp.json()["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, ValueError) as exc:
            raise LlmError("Unexpected response shape from OmniRoute.") from exc
