from __future__ import annotations

import base64
import uuid

from flask import Blueprint, current_app, jsonify, request

from ..agent.models import Mode, Utterance
from ..container import Container
from ..llm.base import LlmError
from ..speech.base import SpeechError

bp = Blueprint("api", __name__, url_prefix="/api")
MAX_TEXT = 4000


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def _c() -> Container:
    return current_app.extensions["container"]


def _mode(value) -> Mode:
    try:
        return Mode(value or "assistant")
    except ValueError as exc:
        raise ApiError(400, "bad_mode", "mode must be 'dictation' or 'assistant'.") from exc


def _input_language(value) -> str | None:
    """None means auto-detect."""
    if not value or value == "auto":
        return None
    if _c().languages.get(value) is None:
        raise ApiError(400, "bad_language", f"Unsupported language: {value}")
    return value


def _reply_language(requested, detected: str | None):
    langs = _c().languages
    if requested and requested != "same":
        if langs.get(requested) is None:
            raise ApiError(400, "bad_language", f"Unsupported language: {requested}")
        return langs.get(requested)
    return langs.resolve(detected)


def _session_id(value) -> str:
    return str(value)[:64] if value else uuid.uuid4().hex


def _require_speech(kind: str):
    engine = _c().stt if kind == "stt" else _c().tts
    if engine is None:
        raise ApiError(503, "speech_unavailable", "Speech service is not configured (set SARVAM_API_KEY).")
    return engine


def _audio_uploads() -> list[tuple[bytes, str, str]]:
    files = request.files.getlist("audio")
    if not files:
        raise ApiError(400, "no_audio", "Send the recording as multipart field 'audio'.")
    clips = []
    for file in files:
        data = file.read()
        if data:
            clips.append((data, file.filename or "speech.webm", file.mimetype or "audio/webm"))
    if not clips:
        raise ApiError(400, "empty_audio", "The recording is empty.")
    return clips


def _transcribe_clips(clips: list[tuple[bytes, str, str]], language_code: str | None) -> tuple[str, str | None]:
    stt = _require_speech("stt")
    texts: list[str] = []
    detected: str | None = None
    for data, name, mime in clips:
        result = stt.transcribe(data, name, mime, language_code)
        if result.text:
            texts.append(result.text.strip())
        if detected is None and result.language_code:
            detected = result.language_code
    return " ".join(texts).strip(), detected


@bp.get("/ping")
def api_ping():
    return jsonify(status="ok", message="pong")


@bp.get("/health")
def health():
    c = _c()
    return jsonify(status="ok", speech=c.stt is not None and c.tts is not None)


@bp.get("/languages")
def languages():
    return jsonify([{"code": l.code, "name": l.name, "native_name": l.native_name} for l in _c().languages.all()])


@bp.post("/voice/transcribe")
def transcribe():
    text, detected = _transcribe_clips(_audio_uploads(), _input_language(request.form.get("language")))
    return jsonify(text=text, language=_c().languages.resolve(detected).code)


@bp.post("/voice/speak")
def speak():
    body = request.get_json(silent=True) or {}
    text = str(body.get("text") or "").strip()
    if not text:
        raise ApiError(400, "no_text", "Provide 'text'.")
    language = _reply_language(body.get("language"), None)
    clip = _require_speech("tts").synthesize(text[:MAX_TEXT * 2], language.code)
    return jsonify(audio=base64.b64encode(clip.data).decode(), mime_type=clip.mime_type)


@bp.post("/agent/turn")
def agent_turn():
    body = request.get_json(silent=True) or {}
    text = str(body.get("text") or "").strip()
    if not text:
        raise ApiError(400, "no_text", "Provide 'text'.")
    language = _reply_language(body.get("reply_language"), _input_language(body.get("input_language")))
    utterance = Utterance(text[:MAX_TEXT], language, _mode(body.get("mode")), _session_id(body.get("session_id")))
    return jsonify(_c().agent.handle(utterance).to_dict())


@bp.post("/agent/voice-turn")
def voice_turn():
    clips = _audio_uploads()
    mode = _mode(request.form.get("mode"))
    heard_text, detected_lang = _transcribe_clips(clips, _input_language(request.form.get("input_language")))
    if not heard_text:
        raise ApiError(422, "nothing_heard", "I could not hear anything. Please try again.")
    language = _reply_language(request.form.get("reply_language"), detected_lang)
    reply = _c().agent.handle(Utterance(heard_text[:MAX_TEXT], language, mode, _session_id(request.form.get("session_id"))))
    payload = {"transcript": heard_text, "detected_language": _c().languages.resolve(detected_lang).code,
               **reply.to_dict(), "audio": None, "audio_mime": None}
    if mode is Mode.ASSISTANT and _c().tts is not None:
        try:
            clip = _c().tts.synthesize(reply.text, language.code)
            payload["audio"], payload["audio_mime"] = base64.b64encode(clip.data).decode(), clip.mime_type
        except SpeechError:
            pass  # text reply is still delivered
    return jsonify(payload)


@bp.errorhandler(ApiError)
def _api_error(err: ApiError):
    return jsonify(error={"code": err.code, "message": err.message}), err.status


@bp.errorhandler(SpeechError)
def _speech_error(err: SpeechError):
    return jsonify(error={"code": "speech_failed", "message": str(err)}), 502


@bp.errorhandler(LlmError)
def _llm_error(err: LlmError):
    return jsonify(error={"code": "llm_failed", "message": str(err)}), 502
