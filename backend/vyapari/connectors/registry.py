from __future__ import annotations

import re

from .base import Connector, ToolSpec

_WORD = re.compile(r"\w+", re.UNICODE)


class ConnectorRegistry:
    def __init__(self):
        self._connectors: dict[str, Connector] = {}
        self._tools: dict[str, tuple[Connector, ToolSpec]] = {}

    def register(self, connector: Connector) -> "ConnectorRegistry":
        self._connectors[connector.slug] = connector
        for spec in connector.tool_specs():
            self._tools[spec.slug] = (connector, spec)
        return self

    def connectors(self) -> list[Connector]:
        return list(self._connectors.values())

    def connector(self, slug: str) -> Connector | None:
        return self._connectors.get(slug)

    def tool(self, slug: str) -> tuple[Connector, ToolSpec] | None:
        return self._tools.get(slug)

    def search(self, query: str, limit: int = 8) -> list[ToolSpec]:
        """Keyword relevance; irrelevant tools are still returned last so small catalogues stay fully visible."""
        words = {w.lower() for w in _WORD.findall(query)}
        def score(spec: ToolSpec) -> int:
            haystack = {w.lower() for w in _WORD.findall(f"{spec.name} {spec.description}")} | {k.lower() for k in spec.keywords}
            return len(words & haystack)
        specs = sorted((s for _, s in self._tools.values()), key=lambda s: (-score(s), s.slug))
        return specs[:limit]
