import io

import pytest

from vyapari.container import build_container
from vyapari.api import create_app
from vyapari.db.seed import seed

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
