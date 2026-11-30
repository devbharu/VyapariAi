"""OAuth 2.0 authorization-code flow, written from scratch (no vendor SDK)."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from urllib.parse import urlencode

from .base import ConnectorError, HttpClient
from .store import TokenSet


@dataclass(frozen=True)
class OAuthProvider:
    name: str
    client_id: str
    client_secret: str
    auth_url: str
    token_url: str
    userinfo_url: str | None = None
    extra_auth_params: dict = field(default_factory=dict)

    @property
    def configured(self) -> bool:
        return bool(self.client_id and self.client_secret)

    def authorization_url(self, scopes: tuple[str, ...], redirect_uri: str, state: str) -> str:
        params = {"client_id": self.client_id, "redirect_uri": redirect_uri, "response_type": "code",
                  "scope": " ".join(scopes), "state": state, **self.extra_auth_params}
        return f"{self.auth_url}?{urlencode(params)}"

    def exchange_code(self, http: HttpClient, code: str, redirect_uri: str) -> TokenSet:
        data = http.request("POST", self.token_url, form={
            "code": code, "client_id": self.client_id, "client_secret": self.client_secret,
            "redirect_uri": redirect_uri, "grant_type": "authorization_code"})
        return self._tokens(data, fallback_refresh=None)

    def refresh(self, http: HttpClient, refresh_token: str) -> TokenSet:
        data = http.request("POST", self.token_url, form={
            "refresh_token": refresh_token, "client_id": self.client_id, "client_secret": self.client_secret,
            "grant_type": "refresh_token"})
        return self._tokens(data, fallback_refresh=refresh_token)

    def account_label(self, http: HttpClient, access_token: str) -> str | None:
        if not self.userinfo_url:
            return None
        return http.request("GET", self.userinfo_url, token=access_token).get("email")

    @staticmethod
    def _tokens(data: dict, fallback_refresh: str | None) -> TokenSet:
        if "access_token" not in data:
            raise ConnectorError("The provider did not return an access token.")
        return TokenSet(data["access_token"], data.get("refresh_token") or fallback_refresh,
                        time.time() + int(data.get("expires_in", 3600)))


def google_provider(client_id: str, client_secret: str) -> OAuthProvider:
    return OAuthProvider(
        name="google", client_id=client_id, client_secret=client_secret,
        auth_url="https://accounts.google.com/o/oauth2/v2/auth",
        token_url="https://oauth2.googleapis.com/token",
        userinfo_url="https://openidconnect.googleapis.com/v1/userinfo",
        extra_auth_params={"access_type": "offline", "prompt": "consent", "include_granted_scopes": "true"},
    )
