"""OmniRoute gateway client (OpenAI-compatible: POST {base}/chat/completions)."""
from __future__ import annotations

import time
import requests
from requests.adapters import HTTPAdapter

from ..config import Settings
from .base import LlmClient, LlmError


def _new_session() -> requests.Session:
    session = requests.Session()
    adapter = HTTPAdapter(pool_connections=8, pool_maxsize=16)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


class OmniRouteClient(LlmClient):
    def __init__(self, settings: Settings, session: requests.Session | None = None):
        self._s = settings
        self._http = session or _new_session()

    def complete(self, messages, *, temperature=0.2, max_tokens=1200) -> str:
        body = {"model": self._s.omniroute_model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens}
        headers = {"Authorization": f"Bearer {self._s.omniroute_api_key}", "Content-Type": "application/json"}
        url = f"{self._s.omniroute_base_url}/chat/completions"
        for attempt in range(2):
            req_headers = headers if attempt == 0 else {**headers, "Connection": "close"}
            try:
                resp = self._http.post(url, json=body, headers=req_headers, timeout=self._s.llm_timeout_s)
                break
            except (requests.exceptions.SSLError, requests.exceptions.ConnectionError, requests.exceptions.Timeout) as exc:
                if attempt == 0:
                    time.sleep(0.25)
                    continue
                raise LlmError(f"Could not reach OmniRoute at {self._s.omniroute_base_url}: {exc}") from exc
            except requests.RequestException as exc:
                raise LlmError(f"Could not reach OmniRoute at {self._s.omniroute_base_url}: {exc}") from exc
        if resp.status_code != 200:
            raise LlmError(f"OmniRoute returned {resp.status_code}: {resp.text[:200]}")
        try:
            return resp.json()["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, ValueError) as exc:
            raise LlmError("Unexpected response shape from OmniRoute.") from exc
