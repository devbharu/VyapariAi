"""Sarvam AI adapters (REST). Verified against docs.sarvam.ai:
  POST /speech-to-text   multipart: file, model, mode, language_code ("unknown" = auto-detect)
  POST /text-to-speech   json: text, target_language_code, speaker, model -> {"audios": [base64]}
"""
from __future__ import annotations

import base64
import time

import requests

from ..config import Settings
from .base import AudioClip, SpeechError, SpeechToText, TextToSpeech, Transcription

TTS_MAX_CHARS = 2500  # bulbul:v3 limit
_TRANSIENT_EXC = (requests.exceptions.SSLError, requests.exceptions.ConnectionError, requests.exceptions.Timeout)


class _SarvamBase:
    def __init__(self, settings: Settings, session: requests.Session | None = None, *,
                 max_retries: int = 2, retry_delay_s: float = 0.4, timeout_s: int = 60):
        if not settings.sarvam_api_key:
            raise SpeechError("SARVAM_API_KEY is not configured.")
        self._settings = settings
        self._http = session or requests.Session()
        # Close each connection after use so idle keep-alive sockets do not trigger SSLEOFError on reuse.
        self._headers = {"api-subscription-key": settings.sarvam_api_key, "Connection": "close"}
        self._max_retries = max_retries
        self._retry_delay_s = retry_delay_s
        self._timeout_s = timeout_s

    def _post(self, path: str, **kwargs) -> dict:
        url = f"{self._settings.sarvam_base_url}{path}"
        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                resp = self._http.post(url, headers=self._headers, timeout=self._timeout_s, **kwargs)
                break
            except _TRANSIENT_EXC as exc:
                last_exc = exc
                if hasattr(self._http, "close"):
                    try:
                        self._http.close()
                    except Exception:
                        pass
                if attempt < self._max_retries:
                    time.sleep(self._retry_delay_s * (attempt + 1))
                    continue
                raise SpeechError(f"Could not reach Sarvam: {exc}") from exc
            except requests.RequestException as exc:
                raise SpeechError(f"Could not reach Sarvam: {exc}") from exc
        else:  # pragma: no cover
            raise SpeechError(f"Could not reach Sarvam: {last_exc}")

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
