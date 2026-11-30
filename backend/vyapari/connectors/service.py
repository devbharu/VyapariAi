"""ConnectorService (accounts, OAuth, tokens) and ConnectorSession (the three meta tools)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from .base import ConnectorError, ConnectorHttpError, HttpClient, ToolContext, ToolInputError, validate_arguments
from .oauth import OAuthProvider, google_provider
from .registry import ConnectorRegistry
from .store import ConnectedAccount, CredentialStore

DEFAULT_USER = "shop"
MAX_RESULT_CHARS = 20000


@dataclass
class ToolResult:
    status: str                      # ok | needs_connection | invalid | failed
    data: Any = None
    error: str | None = None
    toolkit: str | None = None
    tool: str | None = None

    @property
    def ok(self) -> bool:
        return self.status == "ok"


class ConnectorService:
    def __init__(self, registry: ConnectorRegistry, store: CredentialStore, providers: dict[str, OAuthProvider],
                 http: HttpClient, redirect_uri: str, state_secret: str):
        self.registry, self._store, self._providers, self._http = registry, store, providers, http
        self._redirect_uri = redirect_uri
        self._states = URLSafeTimedSerializer(state_secret, salt="vyapari-oauth")

    # ---- account lifecycle -------------------------------------------------
    def _provider(self, name: str) -> OAuthProvider | None:
        saved = self._store.get_oauth_client(name)
        if saved and name == "google":
            return google_provider(saved[0], saved[1])
        return self._providers.get(name)

    def oauth_status(self, provider_name: str = "google") -> dict:
        saved = self._store.get_oauth_client(provider_name)
        env_provider = self._providers.get(provider_name)
        if saved:
            cid, secret = saved
            source = "db"
        elif env_provider and env_provider.configured:
            cid, secret = env_provider.client_id, env_provider.client_secret
            source = "env"
        else:
            cid, secret = "", ""
            source = "none"
        return {
            "provider": provider_name,
            "configured": bool(cid and secret),
            "source": source,
            "client_id": cid,
            "has_client_secret": bool(secret),
            "client_secret_preview": _mask(secret),
            "redirect_uri": self._redirect_uri,
        }

    def save_oauth_credentials(self, provider_name: str, client_id: str, client_secret: str) -> dict:
        if provider_name != "google":
            raise ConnectorError(f"Unsupported OAuth provider: {provider_name}")
        cid = str(client_id or "").strip()
        secret = str(client_secret or "").strip()
        if not secret:
            saved = self._store.get_oauth_client(provider_name)
            if saved:
                secret = saved[1]
        if not cid or not secret:
            raise ConnectorError("Enter both Google Client ID and Client Secret.")
        self._store.save_oauth_client(provider_name, cid, secret)
        return self.oauth_status(provider_name)

    def clear_oauth_credentials(self, provider_name: str = "google") -> dict:
        self._store.delete_oauth_client(provider_name)
        return self.oauth_status(provider_name)

    def list_toolkits(self, user_id: str = DEFAULT_USER) -> list[dict]:
        items = []
        for c in self.registry.connectors():
            account = self._store.get(user_id, c.slug)
            provider = self._provider(c.provider)
            items.append({
                "slug": c.slug, "name": c.name, "description": c.description, "icon": c.icon,
                "configured": bool(provider and provider.configured), "connected": account is not None,
                "account": account.label if account else None,
                "config": account.config if account else {},
                "configurable": list(c.configurable_keys),
                "tools": [{"slug": s.slug, "description": s.description, "read_only": s.read_only} for s in c.tool_specs()],
            })
        return items

    def begin_connect(self, user_id: str, slug: str) -> str:
        if slug == "google":
            provider = self._provider("google")
            if provider is None or not provider.configured:
                raise ConnectorError("Google is not set up on this server (missing OAuth client credentials).")
            scopes = tuple(dict.fromkeys(
                s for c in self.registry.connectors() if c.provider == "google" for s in c.scopes
            ))
            state = self._states.dumps({"u": user_id, "t": "google"})
            return provider.authorization_url(scopes, self._redirect_uri, state)
        connector, provider = self._connector_and_provider(slug)
        state = self._states.dumps({"u": user_id, "t": slug})
        return provider.authorization_url(connector.scopes, self._redirect_uri, state)

    def complete_connect(self, code: str, state: str) -> str:
        try:
            payload = self._states.loads(state, max_age=600)
        except (BadSignature, SignatureExpired) as exc:
            raise ConnectorError("The connection attempt expired. Please try again.") from exc
        slug, user_id = payload["t"], payload["u"]
        if slug == "google":
            provider = self._provider("google")
            if provider is None or not provider.configured:
                raise ConnectorError("Google is not set up on this server (missing OAuth client credentials).")
            tokens = provider.exchange_code(self._http, code, self._redirect_uri)
            label = provider.account_label(self._http, tokens.access_token)
            for c in self.registry.connectors():
                if c.provider == "google":
                    existing = self._store.get(user_id, c.slug)
                    self._store.save(ConnectedAccount(user_id, c.slug, label, tokens, existing.config if existing else {}))
            return slug
        _, provider = self._connector_and_provider(slug)
        tokens = provider.exchange_code(self._http, code, self._redirect_uri)
        label = provider.account_label(self._http, tokens.access_token)
        existing = self._store.get(user_id, slug)
        self._store.save(ConnectedAccount(user_id, slug, label, tokens, existing.config if existing else {}))
        return slug

    def disconnect(self, user_id: str, slug: str) -> None:
        if slug == "google":
            for c in self.registry.connectors():
                if c.provider == "google":
                    self._store.delete(user_id, c.slug)
            return
        self._store.delete(user_id, slug)

    def update_config(self, user_id: str, slug: str, values: dict) -> dict:
        connector = self.registry.connector(slug)
        if connector is None or self._store.get(user_id, slug) is None:
            raise ConnectorError("Connect this app first.")
        return self._store.update_config(user_id, slug, connector.validate_config(values))

    def session(self, user_id: str = DEFAULT_USER) -> "ConnectorSession":
        return ConnectorSession(self, user_id)

    # ---- internals ---------------------------------------------------------
    def _connector_and_provider(self, slug: str):
        connector = self.registry.connector(slug)
        if connector is None:
            raise ConnectorError(f"Unknown app: {slug}")
        provider = self._provider(connector.provider)
        if provider is None or not provider.configured:
            raise ConnectorError(f"{connector.name} is not set up on this server (missing OAuth client credentials).")
        return connector, provider

    def _fresh_token(self, account: ConnectedAccount, provider: OAuthProvider, force: bool = False) -> str:
        if force or account.tokens.expiring():
            if not account.tokens.refresh_token:
                raise ConnectorError("The connection expired. Please reconnect.")
            account.tokens = provider.refresh(self._http, account.tokens.refresh_token)
            self._store.update_tokens(account.user_id, account.toolkit, account.tokens)
        return account.tokens.access_token


class ConnectorSession:
    """User-scoped runtime exposing Composio-style meta tools."""

    def __init__(self, service: ConnectorService, user_id: str):
        self._svc, self._user = service, user_id

    # meta tool 1: discover
    def search_tools(self, query: str, limit: int = 8) -> list[dict]:
        return [{"slug": s.slug, "toolkit": s.toolkit, "signature": s.signature(), "description": s.description,
                 "connected": self._svc._store.get(self._user, s.toolkit) is not None}
                for s in self._svc.registry.search(query, limit)]

    # meta tool 2: authenticate
    def manage_connections(self, toolkit: str) -> dict:
        if self._svc._store.get(self._user, toolkit):
            return {"status": "active"}
        return {"status": "needs_connection", "auth_url": self._svc.begin_connect(self._user, toolkit)}

    # meta tool 3: act
    def execute_tool(self, slug: str, arguments: dict) -> ToolResult:
        found = self._svc.registry.tool(slug)
        if found is None:
            return ToolResult("invalid", error=f"Unknown tool: {slug}", tool=slug)
        connector, spec = found
        try:
            validate_arguments(spec.input_schema, arguments)
        except ToolInputError as exc:
            return ToolResult("invalid", error=str(exc), toolkit=spec.toolkit, tool=slug)
        account = self._svc._store.get(self._user, spec.toolkit)
        if account is None:
            return ToolResult("needs_connection", toolkit=spec.toolkit, tool=slug)
        provider = self._svc._provider(connector.provider)
        if provider is None or not provider.configured:
            return ToolResult("failed", error=f"{connector.name} OAuth client credentials are missing.", toolkit=spec.toolkit, tool=slug)
        try:
            data = self._run(connector, spec, account, provider, arguments)
        except ToolInputError as exc:
            return ToolResult("invalid", error=str(exc), toolkit=spec.toolkit, tool=slug)
        except ConnectorError as exc:
            return ToolResult("failed", error=str(exc), toolkit=spec.toolkit, tool=slug)
        return ToolResult("ok", data=data, toolkit=spec.toolkit, tool=slug)

    def _run(self, connector, spec, account, provider, arguments):
        def attempt(force: bool):
            token = self._svc._fresh_token(account, provider, force)
            ctx = ToolContext(self._svc._http, token, account.label, dict(account.config),
                              lambda values: account.config.update(self._svc._store.update_config(self._user, spec.toolkit, values)))
            return connector.run(spec.name, ctx, arguments)
        try:
            return attempt(False)
        except ConnectorHttpError as exc:
            if exc.status == 401:  # token revoked or stale: refresh once and retry
                return attempt(True)
            raise


def _mask(secret: str) -> str:
    if not secret:
        return ""
    if len(secret) <= 8:
        return "*" * max(8, len(secret))
    return f"{secret[:4]}********{secret[-4:]}"
