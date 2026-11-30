from __future__ import annotations

from abc import ABC, abstractmethod


class LlmError(Exception):
    pass


class LlmClient(ABC):
    @abstractmethod
    def complete(self, messages: list[dict], *, temperature: float = 0.2, max_tokens: int = 1200) -> str:
        """Return the assistant text for an OpenAI-style message list."""
