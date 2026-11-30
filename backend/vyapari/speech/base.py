"""Speech ports. The app depends on these, never on a vendor."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


class SpeechError(Exception):
    pass


@dataclass(frozen=True)
class Transcription:
    text: str
    language_code: str | None


@dataclass(frozen=True)
class AudioClip:
    data: bytes
    mime_type: str


class SpeechToText(ABC):
    @abstractmethod
    def transcribe(self, audio: bytes, filename: str, mime_type: str, language_code: str | None) -> Transcription:
        """language_code None means auto-detect."""


class TextToSpeech(ABC):
    @abstractmethod
    def synthesize(self, text: str, language_code: str) -> AudioClip: ...
