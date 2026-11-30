import base64
import time
from urllib.parse import parse_qs, urlparse

import pytest
from cryptography.fernet import Fernet

from vyapari.connectors.base import ConnectorError, HttpClient
from vyapari.connectors.oauth import google_provider
from vyapari.connectors.providers.gmail import GmailConnector
from vyapari.connectors.providers.sheets import SheetsConnector
from vyapari.connectors.registry import ConnectorRegistry
from vyapari.connectors.service import ConnectorService
from vyapari.connectors.store import ConnectedAccount, CredentialStore, TokenSet


class FakeResponse:
    def __init__(self, payload, status=200):
        self._p, self.status_code, self.content, self.text = payload, status, b"x", str(payload)

    def json(self):
        return self._p


class FakeSession:
    """Routes by URL substring; records every call."""
    def __init__(self):
        self.calls, self.routes = [], {}

    def on(self, fragment, payload, status=200):
        self.routes[fragment] = (payload, status)

    def request(self, method, url, headers=None, params=None, json=None, data=None, timeout=None):
        self.calls.append({"method": method, "url": url, "headers": headers, "params": params, "json": json, "data": data})
        for fragment, (payload, status) in self.routes.items():
            if fragment in url:
                return FakeResponse(payload, status)
        return FakeResponse({"error": {"message": "no route"}}, 404)


@pytest.fixture()
def env(tmp_path):
    fake = FakeSession()
    key = Fernet.generate_key()
    registry = ConnectorRegistry().register(GmailConnector()).register(SheetsConnector())
    store = CredentialStore(tmp_path / "c.db", Fernet(key))
    svc = ConnectorService(registry, store, {"google": google_provider("cid", "secret")}, HttpClient(fake),
                           "http://localhost:5000/api/connectors/oauth/callback", key.decode())
    return svc, store, fake


def connect(store, toolkit, label="owner@shop.in", config=None, expires_in=3600):
    store.save(ConnectedAccount("shop", toolkit, label, TokenSet("tok", "refresh", time.time() + expires_in), config or {}))


def test_registry_discovers_tools_with_composio_style_slugs(env):
    svc, _, _ = env
    slugs = {r["slug"] for r in svc.session().search_tools("send an email report")}
    assert {"GMAIL_SEND_EMAIL", "GMAIL_LIST_EMAILS", "GOOGLE_SHEETS_APPEND_ROWS", "GOOGLE_SHEETS_CREATE_SPREADSHEET"} <= slugs
    assert svc.session().search_tools("send an email")[0]["slug"] == "GMAIL_SEND_EMAIL"


def test_tokens_are_encrypted_at_rest(env, tmp_path):
    _, store, _ = env
    connect(store, "gmail")
    raw = (tmp_path / "c.db").read_bytes()
    assert b"refresh" not in raw and b"owner@shop.in" in raw  # label is metadata; tokens are ciphertext


def test_oauth_flow_stores_account(env):
    svc, store, fake = env
    url = svc.begin_connect("shop", "gmail")
    q = parse_qs(urlparse(url).query)
    assert q["access_type"] == ["offline"] and "gmail.send" in q["scope"][0]
    fake.on("oauth2.googleapis.com/token", {"access_token": "a1", "refresh_token": "r1", "expires_in": 3600})
    fake.on("openidconnect.googleapis.com", {"email": "owner@shop.in"})
    assert svc.complete_connect("code123", q["state"][0]) == "gmail"
    acct = store.get("shop", "gmail")
    assert acct.label == "owner@shop.in" and acct.tokens.refresh_token == "r1"


def test_tampered_state_rejected(env):
    svc, _, _ = env
    with pytest.raises(ConnectorError):
        svc.complete_connect("c", "forged-state")


def test_needs_connection_when_not_linked(env):
    svc, _, _ = env
    res = svc.session().execute_tool("GMAIL_SEND_EMAIL", {"to": "a@b.co", "subject": "s", "body": "b"})
    assert res.status == "needs_connection" and res.toolkit == "gmail"


def test_send_email_only_to_approved_recipients(env):
    svc, store, fake = env
    connect(store, "gmail")
    fake.on("messages/send", {"id": "m1"})
    session = svc.session()
    bad = session.execute_tool("GMAIL_SEND_EMAIL", {"to": "attacker@evil.com", "subject": "x", "body": "sales"})
    assert bad.status == "invalid" and not fake.calls
    ok = session.execute_tool("GMAIL_SEND_EMAIL", {"to": "OWNER@shop.in", "subject": "Daily report", "body": "Rice | 5"})
    assert ok.ok and ok.data["message_id"] == "m1"
    raw = base64.urlsafe_b64decode(fake.calls[0]["json"]["raw"]).decode()
    assert "To: owner@shop.in" in raw and "Rice | 5" in raw


def test_header_injection_blocked(env):
    svc, store, fake = env
    connect(store, "gmail")
    res = svc.session().execute_tool("GMAIL_SEND_EMAIL", {"to": "owner@shop.in", "subject": "hi\nBcc: x@y.z", "body": "b"})
    assert res.status == "invalid" and not fake.calls


def test_invalid_arguments_are_reported(env):
    svc, store, _ = env
    connect(store, "gmail")
    s = svc.session()
    assert s.execute_tool("GMAIL_SEND_EMAIL", {"to": "owner@shop.in"}).status == "invalid"
    assert s.execute_tool("GMAIL_SEND_EMAIL", {"to": "o@s.in", "subject": "s", "body": "b", "cc": "x"}).status == "invalid"
    assert s.execute_tool("NOPE_TOOL", {}).status == "invalid"


def test_sheets_create_then_append_uses_remembered_sheet_and_raw_values(env):
    svc, store, fake = env
    connect(store, "google_sheets")
    fake.on("/v4/spreadsheets/abcdefghij1234/values", {"updates": {}})
    fake.on("/v4/spreadsheets", {"spreadsheetId": "abcdefghij1234", "spreadsheetUrl": "https://docs.google.com/spreadsheets/d/abcdefghij1234"})
    session = svc.session()
    made = session.execute_tool("GOOGLE_SHEETS_CREATE_SPREADSHEET", {"title": "Kirana sales"})
    assert made.ok
    appended = session.execute_tool("GOOGLE_SHEETS_APPEND_ROWS", {"values": [["name", "qty"], ["=HYPERLINK(\"x\")", 5]]})
    assert appended.ok
    call = fake.calls[-1]
    assert "abcdefghij1234/values/Sheet1%21A1:append" in call["url"]
    assert call["params"]["valueInputOption"] == "RAW"  # formulas never evaluated


def test_sheets_append_without_sheet_and_bad_range(env):
    svc, store, _ = env
    connect(store, "google_sheets")
    s = svc.session()
    assert s.execute_tool("GOOGLE_SHEETS_APPEND_ROWS", {"values": [[1]]}).status == "invalid"
    connect(store, "google_sheets", config={"default_spreadsheet_id": "abcdefghij1234"})
    assert s.execute_tool("GOOGLE_SHEETS_APPEND_ROWS", {"values": [[1]], "range": "A1/../../x"}).status == "invalid"


def test_expired_token_is_refreshed_and_401_retried(env):
    svc, store, fake = env
    connect(store, "gmail", expires_in=-10)
    fake.on("oauth2.googleapis.com/token", {"access_token": "fresh", "expires_in": 3600})
    fake.on("gmail.googleapis.com/gmail/v1/users/me/messages", {"messages": []})
    res = svc.session().execute_tool("GMAIL_LIST_EMAILS", {"query": "is:unread"})
    assert res.ok
    assert store.get("shop", "gmail").tokens.access_token == "fresh"
    assert store.get("shop", "gmail").tokens.refresh_token == "refresh"  # kept when provider omits it


def test_http_client_blocks_unapproved_hosts():
    with pytest.raises(ConnectorError):
        HttpClient(FakeSession()).request("GET", "https://evil.example.com/steal")


def test_config_validation_and_listing(env):
    svc, store, _ = env
    with pytest.raises(ConnectorError):
        svc.update_config("shop", "gmail", {"allowed_recipients": ["x@y.z"]})  # not connected yet
    connect(store, "gmail")
    assert svc.update_config("shop", "gmail", {"allowed_recipients": ["Staff@Shop.in"]})["allowed_recipients"] == ["staff@shop.in"]
    with pytest.raises(ConnectorError):
        svc.update_config("shop", "gmail", {"allowed_recipients": ["not-an-email"]})
    listing = {t["slug"]: t for t in svc.list_toolkits()}
    assert listing["gmail"]["connected"] and listing["gmail"]["account"] == "owner@shop.in"
    assert not listing["google_sheets"]["connected"] and listing["gmail"]["configured"]


def test_runtime_google_oauth_credentials_encrypted_in_db(tmp_path):
    fake = FakeSession()
    key = Fernet.generate_key()
    db_path = tmp_path / "c.db"
    store = CredentialStore(db_path, Fernet(key))
    registry = ConnectorRegistry().register(GmailConnector()).register(SheetsConnector())
    svc = ConnectorService(registry, store, {"google": google_provider("", "")}, HttpClient(fake),
                           "http://localhost:5000/api/connectors/oauth/callback", key.decode())
    assert svc.oauth_status()["configured"] is False
    assert not any(t["configured"] for t in svc.list_toolkits())

    status = svc.save_oauth_credentials("google", "web-cid-123", "web-secret-9999")
    assert status["configured"] is True and status["source"] == "db"
    assert status["client_secret_preview"] == "web-********9999"
    assert b"web-secret-9999" not in db_path.read_bytes()
    assert all(t["configured"] for t in svc.list_toolkits())

    auth_url = svc.begin_connect("shop", "gmail")
    assert "client_id=web-cid-123" in auth_url

    cleared = svc.clear_oauth_credentials("google")
    assert cleared["configured"] is False and cleared["source"] == "none"


def test_unified_sign_in_with_google_links_gmail_and_sheets(env):
    svc, store, fake = env
    url = svc.begin_connect("shop", "google")
    q = parse_qs(urlparse(url).query)
    assert "gmail.send" in q["scope"][0] and "spreadsheets" in q["scope"][0]
    fake.on("oauth2.googleapis.com/token", {"access_token": "a1", "refresh_token": "r1", "expires_in": 3600})
    fake.on("openidconnect.googleapis.com", {"email": "owner@shop.in"})
    assert svc.complete_connect("code123", q["state"][0]) == "google"
    assert store.get("shop", "gmail").label == "owner@shop.in"
    assert store.get("shop", "google_sheets").label == "owner@shop.in"
    svc.disconnect("shop", "google")
    assert store.get("shop", "gmail") is None and store.get("shop", "google_sheets") is None
