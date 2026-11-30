"""Sarvam AI adapters (REST). Verified against docs.sarvam.ai:
  POST /speech-to-text   multipart: file, model, mode, language_code ("unknown" = auto-detect)
  POST /text-to-speech   json: text, target_language_code, speaker, model -> {"audios": [base64]}
"""
from __future__ import annotations

import base64

import requests

from ..config import Settings
from .base import AudioClip, SpeechError, SpeechToText, TextToSpeech, Transcription

TTS_MAX_CHARS = 2500  # bulbul:v3 limit


class _SarvamBase:
    def __init__(self, settings: Settings, session: requests.Session | None = None):
        if not settings.sarvam_api_key:
            raise SpeechError("SARVAM_API_KEY is not configured.")
        self._settings = settings
        self._http = session or requests.Session()
        self._headers = {"api-subscription-key": settings.sarvam_api_key}

    def _post(self, path: str, **kwargs) -> dict:
        try:
            resp = self._http.post(f"{self._settings.sarvam_base_url}{path}", headers=self._headers, timeout=30, **kwargs)
        except requests.RequestException as exc:
            raise SpeechError(f"Could not reach Sarvam: {exc}") from exc
        if resp.status_code != 200:
            raise SpeechError(f"Sarvam returned {resp.status_code}: {resp.text[:200]}")
        return resp.json()


class SarvamSpeechToText(_SarvamBase, SpeechToText):
    def transcribe(self, audio, filename, mime_type, language_code):
        data = {
            "model": self._settings.stt_model,
            "mode": "transcribe",
            "language_code": language_code or "unknown",
        }
        payload = self._post("/speech-to-text", data=data, files={"file": (filename, audio, mime_type)})
        return Transcription(text=(payload.get("transcript") or "").strip(), language_code=payload.get("language_code"))


class SarvamTextToSpeech(_SarvamBase, TextToSpeech):
    def synthesize(self, text, language_code):
        body = {
            "text": self._trim(text),
            "target_language_code": language_code,
            "speaker": self._settings.tts_speaker,
            "model": self._settings.tts_model,
        }
        payload = self._post("/text-to-speech", json=body)
        audios = payload.get("audios") or []
        if not audios:
            raise SpeechError("Sarvam returned no audio.")
        return AudioClip(base64.b64decode("".join(audios)), "audio/wav")

    @staticmethod
    def _trim(text: str) -> str:
        if len(text) <= TTS_MAX_CHARS:
            return text
        cut = text[:TTS_MAX_CHARS]
        end = max(cut.rfind("."), cut.rfind("।"), cut.rfind("?"), cut.rfind("!"))
        return cut[: end + 1] if end > 0 else cut
