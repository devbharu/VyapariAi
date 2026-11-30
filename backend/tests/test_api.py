import io

import pytest
import requests

from vyapari.container import build_container
from vyapari.api import create_app
from vyapari.db.seed import seed
from vyapari.speech.sarvam import SarvamSpeechToText

from .fakes import FakeStt, FakeTts, SALE_PLAN, ScriptedLlm, j, settings


@pytest.fixture()
def client_factory(tmp_path):
    def make(*llm_replies, stt=None):
        c = build_container(settings(tmp_path), llm=ScriptedLlm(*llm_replies), stt=stt or FakeStt(), tts=FakeTts())
        seed(c.database)
        return create_app(c).test_client()
    return make


def audio():
    return {"audio": (io.BytesIO(b"fake-webm"), "speech.webm", "audio/webm")}


def test_languages_and_health(client_factory):
    client = client_factory()
    langs = client.get("/api/languages").get_json()
    assert {"hi-IN", "kn-IN", "en-IN", "ta-IN", "te-IN"} <= {l["code"] for l in langs} and len(langs) == 11
    assert client.get("/api/health").get_json() == {"status": "ok", "speech": True}
    assert client.get("/ping").get_json() == {"status": "ok", "message": "pong"}
    assert client.get("/api/ping").get_json() == {"status": "ok", "message": "pong"}


def test_text_turn_and_validation(client_factory):
    client = client_factory(j(kind="chat", statements=[], message="Namaste!"))
    ok = client.post("/api/agent/turn", json={"text": "hi", "mode": "assistant", "reply_language": "hi-IN"})
    assert ok.status_code == 200 and ok.get_json()["language"] == "hi-IN"
    assert client.post("/api/agent/turn", json={"text": ""}).status_code == 400
    assert client.post("/api/agent/turn", json={"text": "x", "mode": "nope"}).status_code == 400
    assert client.post("/api/agent/turn", json={"text": "x", "reply_language": "xx-XX"}).status_code == 400


def test_voice_turn_assistant_speaks_and_replies_in_detected_language(client_factory):
    stt = FakeStt(language="kn-IN")
    client = client_factory(SALE_PLAN, j(reply="ಆಯಿತು", title="Sale", view="none"), stt=stt)
    data = {**audio(), "mode": "assistant", "input_language": "auto"}
    body = client.post("/api/agent/voice-turn", data=data, content_type="multipart/form-data").get_json()
    assert stt.asked is None  # auto-detect
    assert body["detected_language"] == "kn-IN" and body["language"] == "kn-IN" and body["audio"]


def test_voice_turn_dictation_is_silent(client_factory):
    client = client_factory(j(kind="chat", statements=[], message="ok"))
    data = {**audio(), "mode": "dictation", "input_language": "hi-IN", "reply_language": "en-IN"}
    body = client.post("/api/agent/voice-turn", data=data, content_type="multipart/form-data").get_json()
    assert body["audio"] is None and body["language"] == "en-IN"


def test_missing_audio_and_speech_not_configured(client_factory, tmp_path):
    assert client_factory().post("/api/voice/transcribe").status_code == 400
    c = build_container(settings(tmp_path), llm=ScriptedLlm(), stt=None, tts=None)
    c.stt = c.tts = None
    resp = create_app(c).test_client().post("/api/voice/transcribe", data=audio(), content_type="multipart/form-data")
    assert resp.status_code == 503


def test_voice_turn_combines_multiple_audio_segments(client_factory):
    class MultiStt(FakeStt):
        def __init__(self):
            super().__init__()
            self.parts = iter(["5 kg rice sold", "to Ramesh on credit"])

        def transcribe(self, audio, filename, mime_type, language_code):
            self.text = next(self.parts)
            return super().transcribe(audio, filename, mime_type, language_code)

    client = client_factory(SALE_PLAN, j(reply="Done", title="Sale", view="none"), stt=MultiStt())
    data = {
        "audio": [
            (io.BytesIO(b"seg1"), "speech-1.webm", "audio/webm"),
            (io.BytesIO(b"seg2"), "speech-2.webm", "audio/webm"),
        ],
        "mode": "assistant",
    }
    res = client.post("/api/agent/voice-turn", data=data, content_type="multipart/form-data")
    assert res.status_code == 200
    assert res.get_json()["transcript"] == "5 kg rice sold to Ramesh on credit"


def test_sarvam_retries_transient_ssl_eof_error(tmp_path):
    class FakeResp:
        status_code = 200
        def json(self):
            return {"transcript": "namaste", "language_code": "hi-IN"}

    class FlakySession:
        def __init__(self):
            self.calls = []
            self.closed = 0

        def close(self):
            self.closed += 1

        def post(self, url, headers=None, timeout=None, **kwargs):
            self.calls.append({"url": url, "headers": headers, "timeout": timeout})
            if len(self.calls) == 1:
                raise requests.exceptions.SSLError("EOF occurred in violation of protocol (_ssl.c:2417)")
            return FakeResp()

    sess = FlakySession()
    stt = SarvamSpeechToText(settings(tmp_path), session=sess, retry_delay_s=0)
    res = stt.transcribe(b"audio", "speech.webm", "audio/webm", None)
    assert res.text == "namaste" and res.language_code == "hi-IN"
    assert len(sess.calls) == 2 and sess.closed == 1
    assert sess.calls[0]["headers"]["Connection"] == "close"
    assert sess.calls[0]["timeout"] == 60


def test_production_security_headers_and_payload_limit(tmp_path):
    c = build_container(settings(tmp_path), llm=ScriptedLlm(), stt=FakeStt(), tts=FakeTts())
    app = create_app(c)
    client = app.test_client()

    res = client.get("/ping")
    assert res.status_code == 200
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"
    assert res.headers["Referrer-Policy"] == "no-referrer"

    app.config["MAX_CONTENT_LENGTH"] = 32
    too_big = client.post("/api/agent/turn", json={"text": "x" * 100})
    assert too_big.status_code == 413
    assert too_big.get_json()["error"]["code"] == "payload_too_large"


def test_sqlite_wal_and_busy_timeout(tmp_path):
    c = build_container(settings(tmp_path), llm=ScriptedLlm(), stt=FakeStt(), tts=FakeTts())
    trusted = c.database.connect_trusted()
    try:
        assert trusted.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        assert trusted.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
    finally:
        trusted.close()

    ro = c.database.connect_read_only()
    try:
        assert ro.execute("PRAGMA query_only").fetchone()[0] == 1
        assert ro.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
    finally:
        ro.close()

    untrusted = c.database.connect_untrusted_write()
    try:
        assert untrusted.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
    finally:
        untrusted.close()


def test_omniroute_retries_transient_ssl_error(tmp_path):
    from vyapari.llm.omniroute import OmniRouteClient

    class FakeResp:
        status_code = 200
        text = ""

        @staticmethod
        def json():
            return {"choices": [{"message": {"content": "ok"}}]}

    class FlakySession:
        def __init__(self):
            self.calls = []

        def post(self, url, json=None, headers=None, timeout=None):
            self.calls.append(headers or {})
            if len(self.calls) == 1:
                raise requests.exceptions.SSLError("transient EOF")
            return FakeResp()

    sess = FlakySession()
    client = OmniRouteClient(settings(tmp_path), session=sess)
    assert client.complete([{"role": "user", "content": "hi"}]) == "ok"
    assert len(sess.calls) == 2
    assert sess.calls[1].get("Connection") == "close"


def test_cors_allows_all_origins_by_default(monkeypatch, tmp_path):
    from dataclasses import replace
    from vyapari.config import Settings

    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.setenv("VYAPARI_DB_PATH", str(tmp_path / "vyapari.db"))
    monkeypatch.setenv("CONNECTIONS_DB_PATH", str(tmp_path / "connections.db"))
    env_settings = Settings.from_env()
    assert env_settings.cors_origins == ("*",)

    c = build_container(replace(settings(tmp_path), cors_origins=env_settings.cors_origins), llm=ScriptedLlm(), stt=FakeStt(), tts=FakeTts())
    client = create_app(c).test_client()
    origin = "https://vyapari-ai-ochre.vercel.app"

    summary = client.get("/api/dashboard/summary", headers={"Origin": origin})
    assert summary.status_code == 200
    assert summary.headers.get("Access-Control-Allow-Origin") in ("*", origin)

    preflight = client.options(
        "/api/dashboard/summary",
        headers={"Origin": origin, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "Content-Type"},
    )
    assert preflight.status_code in (200, 204)
    assert preflight.headers.get("Access-Control-Allow-Origin") in ("*", origin)

    other = client.get("/ping", headers={"Origin": "https://another-frontend.example.com"})
    assert other.status_code == 200
    assert other.headers.get("Access-Control-Allow-Origin") in ("*", "https://another-frontend.example.com")
