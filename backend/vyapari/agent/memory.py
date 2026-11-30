from __future__ import annotations

from collections import OrderedDict, deque
from threading import Lock


class SessionMemory:
    """Last few turns per session so follow-ups like "and sugar?" make sense."""

    def __init__(self, turns: int = 6, max_sessions: int = 200):
        self._turns, self._max_sessions = turns, max_sessions
        self._data: OrderedDict[str, deque] = OrderedDict()
        self._lock = Lock()

    def recent(self, session_id: str) -> list[tuple[str, str]]:
        with self._lock:
            return list(self._data.get(session_id, ()))

    def remember(self, session_id: str, user_text: str, reply_text: str) -> None:
        with self._lock:
            turns = self._data.setdefault(session_id, deque(maxlen=self._turns))
            turns.append((user_text, reply_text))
            self._data.move_to_end(session_id)
            while len(self._data) > self._max_sessions:
                self._data.popitem(last=False)
