"""VyapariAgent: facade over plan -> execute -> (repair) -> respond."""
from __future__ import annotations

import json
import re

from ..connectors.service import ConnectorService, ToolResult
from ..llm.base import LlmClient
from ..llm.prompts import PromptBuilder
from ..sql.executor import QueryResult, SafeSqlExecutor, SqlExecutionError, SqlRejected
from .artifacts import ArtifactBuilder
from .audit import AuditRepository
from .catalog import CatalogRepository
from .fallbacks import DONE, SORRY
from .memory import SessionMemory
from .models import AgentReply, Plan, PlanKind, Utterance
from .plan_parser import PlanError, PlanParser, extract_json

PROMPT_ROWS = 25
_MARKDOWN = re.compile(r"[*_`#>]+")


class VyapariAgent:
    def __init__(self, llm: LlmClient, executor: SafeSqlExecutor, prompts: PromptBuilder, parser: PlanParser,
                 catalog: CatalogRepository, audit: AuditRepository, artifacts: ArtifactBuilder,
                 memory: SessionMemory, connectors: ConnectorService | None = None, max_repairs: int = 2):
        self._llm, self._executor, self._prompts, self._parser = llm, executor, prompts, parser
        self._catalog, self._audit, self._artifacts, self._memory = catalog, audit, artifacts, memory
        self._connectors, self._max_repairs = connectors, max_repairs

    def handle(self, u: Utterance) -> AgentReply:
        before = self._catalog.snapshot()
        history = self._memory.recent(u.session_id)
        session = self._connectors.session() if self._connectors else None
        tools = session.search_tools(u.text) if session else []
        previous_attempt: str | None = None

        for _ in range(self._max_repairs + 1):
            raw = self._llm.complete(
                self._prompts.planner_messages(u.text, u.language, before, history, previous_attempt, tools), temperature=0.1
            )
            try:
                plan = self._parser.parse(raw)
            except PlanError as exc:
                previous_attempt = f"{raw[:800]}\nERROR: {exc}"
                continue

            if plan.kind in (PlanKind.CHAT, PlanKind.CLARIFY):
                text = self._clean(plan.message) or SORRY.get(u.language.code, SORRY["en-IN"])
                return self._finish(u, plan.kind.value, text, [], [])

            if plan.kind is PlanKind.TOOL and session is None:
                previous_attempt = f"{self._describe(plan)}\nERROR: No external tools are available."
                continue

            try:
                if plan.kind is PlanKind.TOOL:
                    outcome, artifacts, status = self._run_tool(u, plan, session)
                    if status == "invalid":
                        self._audit_plan(u, plan, "failed", outcome["error"])
                        previous_attempt = f"{self._describe(plan)}\nERROR: {outcome['error']}"
                        continue
                    self._audit_plan(u, plan, "ok" if status == "ok" else status, outcome.get("error"))
                    title, _, text = self._respond(u, outcome, [])
                    artifacts = [{**a, "title": title or a.get("title", "")} for a in artifacts]
                    return self._finish(u, "tool", text, artifacts, [s.sql for s in plan.statements])
                outcome, results, changes = self._execute(plan, before)
            except (SqlRejected, SqlExecutionError) as exc:
                self._audit_plan(u, plan, "failed", str(exc))
                previous_attempt = f"{self._describe(plan)}\nERROR: {exc}"
                continue

            self._audit_plan(u, plan, "ok")
            title, view, text = self._respond(u, outcome, changes)
            artifacts = self._build_artifacts(plan, results, changes, title, view)
            return self._finish(u, plan.kind.value, text, artifacts, [s.sql for s in plan.statements])

        text = SORRY.get(u.language.code, SORRY["en-IN"])
        return self._finish(u, "error", text, [], [], ok=False)

    # ---- steps ------------------------------------------------------------
    def _execute(self, plan: Plan, before: dict):
        if plan.kind is PlanKind.READ:
            results = [self._executor.run_read(s) for s in plan.statements]
            return self._read_outcome(results), results, []
        write = self._executor.run_write_plan(plan.statements)
        changes = CatalogRepository.diff(before, self._catalog.snapshot())
        return {"kind": "write", "statements_applied": len(write.rowcounts)}, [], changes

    @staticmethod
    def _read_outcome(results: list[QueryResult]) -> dict:
        return {"kind": "read", "results": [
            {"columns": r.columns, "rows": r.rows[:PROMPT_ROWS], "row_count": len(r.rows), "truncated": r.truncated}
            for r in results]}

    def _run_tool(self, u: Utterance, plan: Plan, session):
        """Returns (outcome for the responder, artifacts, status). Raises SqlRejected for bad feeding SELECTs."""
        reads = [self._executor.run_read(s) for s in plan.statements]
        result: ToolResult = session.execute_tool(plan.tool, self._bind(plan.arguments, reads))
        connector = self._connectors.registry.connector(result.toolkit) if result.toolkit else None
        app = connector.name if connector else (result.toolkit or "the app")
        if result.status == "invalid":
            return {"kind": "tool", "error": result.error}, [], "invalid"
        outcome = {"kind": "tool", "app": app, "status": result.status}
        if result.status == "ok":
            outcome["result"] = self._shrink(result.data)
        elif result.status == "failed":
            outcome["error"] = result.error
        return outcome, [self._artifacts.from_tool(result, "", app)], result.status

    @staticmethod
    def _bind(arguments: dict, reads: list[QueryResult]) -> dict:
        def sub(value):
            if value not in ("$rows", "$text"):
                return value
            if not reads:
                raise SqlRejected("The placeholder '$rows'/'$text' needs a SELECT in 'statements'.")
            table = [reads[0].columns] + reads[0].rows
            if value == "$rows":
                return table
            return "\n".join(" | ".join("" if c is None else str(c) for c in row) for row in table)
        return {k: sub(v) for k, v in arguments.items()}

    @staticmethod
    def _shrink(data):
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            return {**data, "items": data["items"][:PROMPT_ROWS]}
        if isinstance(data, dict) and isinstance(data.get("values"), list):
            return {**data, "values": data["values"][:PROMPT_ROWS]}
        return data

    def _respond(self, u: Utterance, outcome: dict, changes: list[dict]) -> tuple[str, str, str]:
        done = DONE.get(u.language.code, DONE["en-IN"])
        raw = self._llm.complete(
            self._prompts.responder_messages(u.text, u.language, u.mode.value, outcome, changes), temperature=0.3
        )
        try:
            data = extract_json(raw)
        except PlanError:
            return "", "none", self._clean(raw) or done
        return str(data.get("title") or ""), str(data.get("view") or "none"), self._clean(str(data.get("reply") or "")) or done

    def _build_artifacts(self, plan: Plan, results, changes, title: str, view: str) -> list[dict]:
        if plan.kind is PlanKind.WRITE:
            item = self._artifacts.from_changes(changes, title)
            return [item] if item else []
        built = [self._artifacts.from_read(r, title if i == 0 else "", view) for i, r in enumerate(results)]
        return [a for a in built if a]

    def _finish(self, u: Utterance, kind: str, text: str, artifacts: list[dict], sql: list[str], ok: bool = True) -> AgentReply:
        self._memory.remember(u.session_id, u.text, text)
        return AgentReply(text=text, kind=kind, language=u.language.code, mode=u.mode.value,
                          artifacts=artifacts, sql=sql, ok=ok)

    def _audit_plan(self, u: Utterance, plan: Plan, status: str, error: str | None = None) -> None:
        extra = {"tool": plan.tool, "argument_keys": sorted(plan.arguments)} if plan.kind is PlanKind.TOOL else None
        self._audit.record(session_id=u.session_id, mode=u.mode.value, language=u.language.code,
                           transcript=u.text, kind=plan.kind.value, statements=plan.statements,
                           status=status, error=error, extra=extra)

    @staticmethod
    def _describe(plan: Plan) -> str:
        body = [{"sql": s.sql, "params": list(s.params) if not isinstance(s.params, dict) else s.params} for s in plan.statements]
        if plan.kind is PlanKind.TOOL:
            body.append({"tool": plan.tool, "arguments": plan.arguments})
        return json.dumps(body, ensure_ascii=False)

    @staticmethod
    def _clean(text: str) -> str:
        return _MARKDOWN.sub("", text).strip()
