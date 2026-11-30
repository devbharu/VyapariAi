"""Languages supported end to end (Sarvam STT detects them, Sarvam TTS can speak them)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    code: str
    name: str
    native_name: str


class LanguageRegistry:
    _LANGUAGES = (
        Language("hi-IN", "Hindi", "हिन्दी"),
        Language("kn-IN", "Kannada", "ಕನ್ನಡ"),
        Language("en-IN", "English", "English"),
        Language("ta-IN", "Tamil", "தமிழ்"),
        Language("te-IN", "Telugu", "తెలుగు"),
        Language("ml-IN", "Malayalam", "മലയാളം"),
        Language("mr-IN", "Marathi", "मराठी"),
        Language("bn-IN", "Bengali", "বাংলা"),
        Language("gu-IN", "Gujarati", "ગુજરાતી"),
        Language("pa-IN", "Punjabi", "ਪੰਜਾਬੀ"),
        Language("od-IN", "Odia", "ଓଡ଼ିଆ"),
    )

    def __init__(self, default_code: str = "hi-IN"):
        self._by_code = {lang.code: lang for lang in self._LANGUAGES}
        self._default = self._by_code.get(default_code, self._by_code["hi-IN"])

    @property
    def default(self) -> Language:
        return self._default

    def all(self) -> list[Language]:
        return list(self._LANGUAGES)

    def get(self, code: str | None) -> Language | None:
        return self._by_code.get(code or "")

    def resolve(self, code: str | None) -> Language:
        """Unknown or missing codes fall back to the default language."""
        return self.get(code) or self._default
