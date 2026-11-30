"""Turns raw LLM text into a validated Plan. LLM output is untrusted input."""
from __future__ import annotations

import json
import re

from ..sql.executor import Statement
from .models import Plan, PlanKind

_TOOL_SLUG = re.compile(r"^[A-Z0-9_]{3,60}$")
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class PlanError(Exception):
    pass


def extract_json(raw: str) -> dict:
    text = _FENCE.sub("", (raw or "").strip())
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise PlanError("No JSON object found.")
    try:
        value = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise PlanError(f"Invalid JSON: {exc.msg}") from exc
    if not isinstance(value, dict):
        raise PlanError("Top-level JSON must be an object.")
    return value


class PlanParser:
    def parse(self, raw: str) -> Plan:
        data = extract_json(raw)
        try:
            kind = PlanKind(data.get("kind"))
        except ValueError as exc:
            raise PlanError("'kind' must be read, write, chat or clarify.") from exc
        message = str(data.get("message") or "")
        if kind in (PlanKind.CHAT, PlanKind.CLARIFY):
            return Plan(kind, (), message)
        tool, arguments = "", {}
        if kind is PlanKind.TOOL:
            tool, arguments = str(data.get("tool") or ""), data.get("arguments", {})
            if not _TOOL_SLUG.match(tool):
                raise PlanError("'tool' must be one of the listed tool slugs.")
            if not isinstance(arguments, dict):
                raise PlanError("'arguments' must be an object.")
        items = data.get("statements") or []
        if not isinstance(items, list) or (not items and kind is not PlanKind.TOOL):
            raise PlanError("'statements' must be a non-empty list.")
        limit = {PlanKind.READ: 3, PlanKind.WRITE: 8, PlanKind.TOOL: 2}[kind]
        if len(items) > limit:
            raise PlanError(f"At most {limit} statements for kind '{kind.value}'.")
        statements = []
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("sql"), str):
                raise PlanError("Each statement needs a string 'sql'.")
            params = item.get("params", [])
            if isinstance(params, dict):
                params = dict(params)
            elif isinstance(params, list):
                params = tuple(params)
            else:
                raise PlanError("'params' must be a list or object.")
            statements.append(Statement(item["sql"], params))
        return Plan(kind, tuple(statements), message, tool, arguments)
