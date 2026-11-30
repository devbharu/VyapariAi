import json

from vyapari.config import Settings
from vyapari.llm.base import LlmClient
from vyapari.speech.base import AudioClip, SpeechToText, TextToSpeech, Transcription


class ScriptedLlm(LlmClient):
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def complete(self, messages, *, temperature=0.2, max_tokens=1200):
        self.calls.append(messages)
        return self.replies.pop(0)


class FakeStt(SpeechToText):
    def __init__(self, text="5 kg rice sold", language="kn-IN"):
        self.text, self.language, self.asked = text, language, None

    def transcribe(self, audio, filename, mime_type, language_code):
        self.asked = language_code
        return Transcription(self.text, self.language)


class FakeTts(TextToSpeech):
    def synthesize(self, text, language_code):
        return AudioClip(b"RIFFfake", "audio/wav")


def j(**kw):
    return json.dumps(kw, ensure_ascii=False)


def settings(tmp_path):
    return Settings(db_path=tmp_path / "t.db", omniroute_base_url="http://x/v1", omniroute_api_key="k",
                    omniroute_model="auto", sarvam_api_key="k", sarvam_base_url="http://s", stt_model="saaras:v3",
                    tts_model="bulbul:v3", tts_speaker="shubh", default_language="hi-IN", sql_max_rows=200,
                    sql_timeout_ms=2000, llm_timeout_s=5, cors_origins=("http://localhost:5173",),
                    connections_db_path=tmp_path / "connections.db", google_client_id="cid", google_client_secret="csecret")


SALE_PLAN = j(kind="write", statements=[
    {"sql": "INSERT INTO sales(customer_id, payment_mode) VALUES ((SELECT id FROM customers WHERE name = ?), ?)", "params": ["Ramesh", "credit"]},
    {"sql": "INSERT INTO sale_items(sale_id, product_id, qty, unit_price) VALUES ((SELECT MAX(id) FROM sales), (SELECT id FROM products WHERE name = ?), ?, ?)", "params": ["Rice", 5, 60]},
])
