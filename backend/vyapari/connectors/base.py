"""Connector building blocks, modelled on Composio's toolkit / tool / connected-account concepts.

Toolkit   = a Connector subclass (Gmail, Google Sheets, ...)
Tool      = a method on it, declared with @tool
Account   = one user's authenticated link to a toolkit (stored encrypted)
Session   = a user-scoped runtime exposing three meta tools: search, manage connections, execute
"""
from __future__ import annotations

from abc import ABC
from dataclasses import dataclass, field
from typing import Any, Callable

import requests
from requests.adapters import HTTPAdapter


def _new_http_session() -> requests.Session:
    session = requests.Session()
    adapter = HTTPAdapter(pool_connections=10, pool_maxsize=20)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


class ConnectorError(Exception):
    """A tool failed for a reason the user or LLM can understand."""


class ToolInputError(ConnectorError):
    """The caller (LLM or user) can fix this by changing the arguments."""


class ConnectorHttpError(ConnectorError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class HttpClient:
    """Thin JSON client that refuses to talk to hosts outside an allow-list."""

    def __init__(self, session: requests.Session | None = None, allowed_suffixes=("googleapis.com",), timeout: int = 20):
        self._http = session or _new_http_session()
        self._suffixes, self._timeout = tuple(allowed_suffixes), timeout

    def request(self, method: str, url: str, *, token: str | None = None, params=None, json=None, form=None) -> dict:
        host = requests.utils.urlparse(url).hostname or ""
        if not any(host == s or host.endswith("." + s) for s in self._suffixes):
            raise ConnectorError(f"Blocked request to unapproved host: {host}")
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        try:
            resp = self._http.request(method, url, headers=headers, params=params, json=json, data=form, timeout=self._timeout)
        except requests.RequestException as exc:
            raise ConnectorError(f"Network error: {exc}") from exc
        if resp.status_code >= 400:
            raise ConnectorHttpError(resp.status_code, self._message(resp))
        return resp.json() if resp.content else {}

    @staticmethod
    def _message(resp) -> str:
        try:
            err = resp.json().get("error")
            return err.get("message") if isinstance(err, dict) else str(err or resp.text[:200])
        except ValueError:
            return resp.text[:200]


@dataclass(frozen=True)
class ToolSpec:
    slug: str            # e.g. GMAIL_SEND_EMAIL
    toolkit: str         # e.g. gmail
    name: str            # e.g. send_email
    description: str
    input_schema: dict
    read_only: bool = False
    keywords: tuple[str, ...] = ()

    def signature(self) -> str:
        props, required = self.input_schema.get("properties", {}), set(self.input_schema.get("required", []))
        args = ", ".join(f"{k}{'' if k in required else '?'}: {v.get('type', 'any')}" for k, v in props.items())
        return f"{self.slug}({args})"


def tool(name: str, description: str, schema: dict, *, read_only: bool = False, keywords: tuple[str, ...] = ()):
    """Declare a connector method as an LLM-callable tool."""
    def mark(fn: Callable) -> Callable:
        fn._tool_meta = {"name": name, "description": description, "schema": schema, "read_only": read_only, "keywords": keywords}
        return fn
    return mark


@dataclass
class ToolContext:
    http: HttpClient
    token: str
    account_label: str | None
    config: dict
    save_config: Callable[[dict], None]


class Connector(ABC):
    slug: str = ""
    name: str = ""
    description: str = ""
    icon: str = "plug"                 # icon key understood by the frontend
    provider: str = "google"           # which OAuth provider authenticates it
    scopes: tuple[str, ...] = ()
    configurable_keys: tuple[str, ...] = ()

    def tool_specs(self) -> list[ToolSpec]:
        specs = []
        for attr in dir(self):
            meta = getattr(getattr(self, attr), "_tool_meta", None)
            if meta:
                specs.append(ToolSpec(f"{self.slug}_{meta['name']}".upper(), self.slug, meta["name"], meta["description"],
                                      meta["schema"], meta["read_only"], tuple(meta["keywords"])))
        return sorted(specs, key=lambda s: s.slug)

    def run(self, tool_name: str, ctx: ToolContext, arguments: dict) -> Any:
        return getattr(self, tool_name)(ctx, arguments)

    def validate_config(self, values: dict) -> dict:
        """Return the cleaned config or raise ConnectorError. Default: nothing is configurable."""
        if values:
            raise ConnectorError("This connector has no settings.")
        return {}


def validate_arguments(schema: dict, args: Any) -> dict:
    """Minimal JSON-schema check: required keys, primitive types, no unknown keys."""
    if not isinstance(args, dict):
        raise ToolInputError("Arguments must be an object.")
    props = schema.get("properties", {})
    unknown = set(args) - set(props)
    if unknown:
        raise ToolInputError(f"Unknown arguments: {', '.join(sorted(unknown))}")
    missing = [k for k in schema.get("required", []) if args.get(k) in (None, "")]
    if missing:
        raise ToolInputError(f"Missing required arguments: {', '.join(missing)}")
    kinds = {"string": str, "integer": int, "number": (int, float), "array": list, "object": dict, "boolean": bool}
    for key, value in args.items():
        expected = kinds.get(props[key].get("type"))
        if expected and (not isinstance(value, expected) or (props[key]["type"] in ("integer", "number") and isinstance(value, bool))):
            raise ToolInputError(f"Argument '{key}' must be of type {props[key]['type']}.")
    return args
