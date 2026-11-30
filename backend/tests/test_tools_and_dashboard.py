import pytest
from cryptography.fernet import Fernet

from vyapari.agent.agent import VyapariAgent
from vyapari.agent.artifacts import ArtifactBuilder
from vyapari.agent.audit import AuditRepository
from vyapari.agent.catalog import CatalogRepository
from vyapari.agent.memory import SessionMemory
from vyapari.agent.models import Mode, Utterance
from vyapari.agent.plan_parser import PlanParser
from vyapari.api import create_app
from vyapari.connectors.base import HttpClient
from vyapari.connectors.oauth import google_provider
from vyapari.connectors.providers.gmail import GmailConnector
from vyapari.connectors.providers.sheets import SheetsConnector
from vyapari.connectors.registry import ConnectorRegistry
from vyapari.connectors.service import ConnectorService
from vyapari.connectors.store import CredentialStore
from vyapari.container import build_container
from vyapari.db.seed import seed
from vyapari.llm.prompts import PromptBuilder
from vyapari.speech.languages import LanguageRegistry
from vyapari.sql.executor import SafeSqlExecutor, Statement

from .fakes import FakeStt, FakeTts, SALE_PLAN, ScriptedLlm, j, settings
from .test_connectors import FakeSession, connect

LANG = LanguageRegistry().get("en-IN")


@pytest.fixture()
def rig(db, tmp_path):
    fake = FakeSession()
    key = Fernet.generate_key()
    store = CredentialStore(tmp_path / "c.db", Fernet(key))
    svc = ConnectorService(ConnectorRegistry().register(GmailConnector()).register(SheetsConnector()), store,
                           {"google": google_provider("cid", "s")}, HttpClient(fake), "http://x/cb", key.decode())
    def make(llm):
        return VyapariAgent(llm, SafeSqlExecutor(db), PromptBuilder(), PlanParser(), CatalogRepository(db),
                            AuditRepository(db), ArtifactBuilder(), SessionMemory(), connectors=svc)
    return make, store, fake


def say(text):
    return Utterance(text, LANG, Mode.ASSISTANT, "s1")


EXPORT = j(kind="tool", tool="GOOGLE_SHEETS_APPEND_ROWS",
           statements=[{"sql": "SELECT name, stock_qty FROM products ORDER BY name LIMIT 3", "params": []}],
           arguments={"values": "$rows", "spreadsheet_id": "abcdefghij1234"})


def test_export_binds_query_rows_into_sheet_call(rig):
    make, store, fake = rig
    connect(store, "google_sheets")
    fake.on("values", {"updates": {}})
    llm = ScriptedLlm(EXPORT, j(reply="Added three rows to your sheet.", title="Stock exported", view="none"))
    reply = make(llm).handle(say("export stock to my sheet"))
    assert reply.ok and reply.kind == "tool"
    sent = fake.calls[0]["json"]["values"]
    assert sent[0] == ["name", "stock_qty"] and len(sent) == 4
    assert reply.artifacts[0]["type"] == "action" and reply.artifacts[0]["status"] == "done"
    assert "Google Sheets" in llm.calls[1][1]["content"] or "google_sheets" in llm.calls[1][1]["content"].lower()


def test_unconnected_app_yields_connect_artifact(rig):
    make, _, fake = rig
    llm = ScriptedLlm(EXPORT, j(reply="Please connect Google Sheets first.", title="Connect Sheets", view="none"))
    reply = make(llm).handle(say("export stock"))
    art = reply.artifacts[0]
    assert art["status"] == "needs_connection" and art["toolkit"] == "google_sheets" and not fake.calls


def test_email_to_stranger_is_repaired_then_sent_to_owner(rig):
    make, store, fake = rig
    connect(store, "gmail")
    fake.on("messages/send", {"id": "m9"})
    evil = j(kind="tool", tool="GMAIL_SEND_EMAIL", arguments={"to": "evil@x.com", "subject": "s", "body": "b"})
    good = j(kind="tool", tool="GMAIL_SEND_EMAIL", arguments={"to": "owner@shop.in", "subject": "s", "body": "b"})
    llm = ScriptedLlm(evil, good, j(reply="Email sent.", title="Emailed", view="none"))
    reply = make(llm).handle(say("mail the stock to evil@x.com"))
    assert reply.ok and len(fake.calls) == 1
    assert "not approved" in llm.calls[1][1]["content"]


def test_placeholder_without_select_is_rejected(rig):
    make, store, _ = rig
    connect(store, "google_sheets")
    bad = j(kind="tool", tool="GOOGLE_SHEETS_APPEND_ROWS", arguments={"values": "$rows", "spreadsheet_id": "abcdefghij1234"})
    reply = make(ScriptedLlm(bad, bad, bad)).handle(say("export"))
    assert not reply.ok


def test_planner_prompt_lists_tools(rig):
    make, _, _ = rig
    llm = ScriptedLlm(j(kind="chat", statements=[], message="hi"))
    make(llm).handle(say("hello"))
    system = llm.calls[0][0]["content"]
    assert "GMAIL_SEND_EMAIL(" in system and "[not connected]" in system


@pytest.fixture()
def client(tmp_path):
    c = build_container(settings(tmp_path), llm=ScriptedLlm(), stt=FakeStt(), tts=FakeTts())
    seed(c.database)
    return create_app(c).test_client(), c


def test_dashboard_reflects_a_sale(client):
    http, c = client
    c.agent._executor.run_write_plan([Statement(s.sql, tuple(s.params)) for s in PlanParser().parse(SALE_PLAN).statements])
    summary = http.get("/api/dashboard/summary").get_json()
    assert summary["sales_today"] == 300 and summary["credit_outstanding"] == 300
    assert summary["gross_profit_today"] == 40  # 5 kg x (60 - 52)
    trend = http.get("/api/dashboard/trend?days=7").get_json()
    assert len(trend) == 7 and trend[-1]["sales"] == 300
    assert http.get("/api/dashboard/top-products").get_json()[0]["name"] == "Rice"
    assert http.get("/api/dashboard/credit").get_json()[0]["name"] == "Ramesh"
    assert "Rice" in http.get("/api/dashboard/sales").get_json()[0]["items"]
    assert len(http.get("/api/dashboard/inventory").get_json()) == 8
    assert http.get("/api/dashboard/expenses").get_json() == {"recent": [], "by_category": []}


def test_connector_endpoints(client):
    http, _ = client
    toolkits = {t["slug"]: t for t in http.get("/api/connectors").get_json()}
    assert set(toolkits) == {"gmail", "google_sheets"} and toolkits["gmail"]["configured"]
    url = http.post("/api/connectors/gmail/connect").get_json()["auth_url"]
    assert url.startswith("https://accounts.google.com/") and "client_id=cid" in url
    assert http.post("/api/connectors/nope/connect").status_code == 400
    back = http.get("/api/connectors/oauth/callback?code=x&state=bad")
    assert back.status_code == 302 and "/integrations?error=" in back.headers["Location"]
    assert http.patch("/api/connectors/gmail/config", json={"allowed_recipients": []}).status_code == 400  # not connected


def test_seed_demo_endpoint_is_idempotent(tmp_path):
    c = build_container(settings(tmp_path), llm=ScriptedLlm(), stt=FakeStt(), tts=FakeTts())
    http = create_app(c).test_client()
    assert http.get("/api/dashboard/inventory").get_json() == []

    first = http.post("/api/dashboard/seed").get_json()
    assert first == {"seeded": True, "products": 8, "customers": 3}
    assert len(http.get("/api/dashboard/inventory").get_json()) == 8

    second = http.post("/api/dashboard/seed").get_json()
    assert second == {"seeded": False, "products": 8, "customers": 3}

    cleared = http.post("/api/dashboard/clear").get_json()
    assert cleared == {"cleared": True}
    assert http.get("/api/dashboard/inventory").get_json() == []
    assert http.get("/api/dashboard/credit").get_json() == []

    reseeded = http.post("/api/dashboard/seed").get_json()
    assert reseeded == {"seeded": True, "products": 8, "customers": 3}
