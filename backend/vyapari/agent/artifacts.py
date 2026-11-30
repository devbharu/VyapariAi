"""Builds UI artifacts from real query results. The LLM only hints at the view type;
it never produces UI content, so the frontend renders trusted, structured data."""
from __future__ import annotations

from ..sql.executor import QueryResult

SAFE_LINK_PREFIXES = ("https://docs.google.com/", "https://mail.google.com/")


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


class ArtifactBuilder:
    def from_read(self, result: QueryResult, title: str, view: str) -> dict | None:
        if not result.rows:
            return None
        if len(result.rows) == 1 and len(result.columns) == 1 and _is_number(result.rows[0][0]):
            return {"type": "metric", "title": title, "label": result.columns[0], "value": result.rows[0][0]}
        if view == "bar" and len(result.columns) == 2 and all(_is_number(r[1]) for r in result.rows):
            return {"type": "bar", "title": title, "labels": [str(r[0]) for r in result.rows],
                    "values": [r[1] for r in result.rows], "series": result.columns[1]}
        return {"type": "table", "title": title, "columns": result.columns, "rows": result.rows,
                "truncated": result.truncated}

    def from_changes(self, changes: list[dict], title: str) -> dict | None:
        return {"type": "changes", "title": title, "items": changes} if changes else None

    def from_tool(self, result, title: str, app_name: str) -> dict:
        base = {"toolkit": result.toolkit, "app": app_name, "title": title or app_name}
        if result.status == "needs_connection":
            return {"type": "action", "status": "needs_connection", "detail": f"Connect {app_name} to continue.", **base}
        if result.status != "ok":
            return {"type": "action", "status": "failed", "detail": result.error or "The action failed.", **base}
        data = result.data if isinstance(result.data, dict) else {}
        items = data.get("items")
        if isinstance(items, list) and items and all(isinstance(i, dict) for i in items):
            columns = list(items[0].keys())
            return {"type": "table", "title": title or app_name, "columns": columns,
                    "rows": [[i.get(c) for c in columns] for i in items], "truncated": False}
        url = data.get("url")
        return {"type": "action", "status": "done", "detail": data.get("summary", "Done."),
                "url": url if isinstance(url, str) and url.startswith(SAFE_LINK_PREFIXES) else None, **base}
