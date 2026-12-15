"""The InsightBot SQL agent, built with LangGraph.

    write_sql -> check_sql -> run_sql -> explain -> END
                    |            |
                    v            v
                 fix_sql <-------+      (on a syntax/safety error, a database error,
                    |                    or an empty result: up to MAX_FIX_ATTEMPTS times)
                    v
                 check_sql ...

- write_sql: the LLM writes DuckDB SQL from the question + schema. With no AI key (or if the AI call
  fails), the built-in rules writer is used instead.
- check_sql: sqlglot check that it is one read-only query on known tables (sql_safety.py).
- run_sql: runs on a read-only DuckDB connection with a time limit.
- fix_sql: the LLM gets the failed SQL + the exact error and writes a corrected query (self-correction).
  An empty result is also sent back once, since it usually means a wrong filter value.
- explain: the LLM turns the rows into a short answer, a report and follow-up questions
  (template text in offline mode). A chart is picked from the result's shape (charts.py).
"""
from __future__ import annotations

import time
from datetime import date
from typing import Any, TypedDict

import duckdb
from langgraph.graph import END, StateGraph

from ..charts import choose_chart
from ..config import get_settings
from ..llm import LLMError, LLMProvider
from ..rules_sql import RuleSQLWriter, RulesError, is_hinglish
from ..schema_text import latest_date, schema_text, table_names
from ..sql_safety import UnsafeSQL, check_sql, run_query, strip_sql
from . import prompts
from .offline_text import offline_explain


class AgentState(TypedDict, total=False):
    question: str
    meta: dict
    history: list[dict]
    today: str
    mode: str                 # "ai" or "rules"
    sql: str
    tried: list[str]
    attempts: int             # number of fixes used
    empty_retry_used: bool
    problem: str              # last error / problem text
    problem_kind: str         # "unsafe" | "db" | "empty" | "timeout"
    assumptions: list[str]
    chart_hint: str
    result: dict
    chart: dict
    answer: str
    report: list[str]
    followups: list[str]
    steps: list[dict]
    status: str               # "ok" | "error"
    error: dict
    notes: list[str]


def _step(state: AgentState, key: str, label: str, status: str, detail: str = "", started: float | None = None,
          **extra: Any) -> list[dict]:
    step = {"key": key, "label": label, "status": status, "detail": detail}
    if started is not None:
        step["ms"] = round((time.perf_counter() - started) * 1000)
    step.update({k: v for k, v in extra.items() if v is not None})
    return [*state.get("steps", []), step]


def _history_text(history: list[dict]) -> str:
    if not history:
        return ""
    lines = ["Earlier questions in this notebook (for follow-ups like 'and in Mumbai?'):"]
    for h in history[-3:]:
        if h.get("sql"):
            lines.append(f"- Q: {h['question']}\n  SQL: {' '.join(h['sql'].split())}")
    return "\n".join(lines) + "\n" if len(lines) > 1 else ""


def _table_text(result: dict, limit: int = 30) -> str:
    cols = [c["name"] for c in result["columns"]]
    lines = [" | ".join(cols)]
    for row in result["rows"][:limit]:
        lines.append(" | ".join("" if v is None else str(v) for v in row))
    return "\n".join(lines)


class SQLAgent:
    def __init__(self, llm: LLMProvider, con: duckdb.DuckDBPyConnection, max_fix_attempts: int | None = None,
                 today: date | None = None):
        s = get_settings()
        self.llm = llm
        self.con = con
        self.max_fix = s.max_fix_attempts if max_fix_attempts is None else max_fix_attempts
        self.max_rows = s.max_result_rows
        self.timeout = s.query_timeout_seconds
        self.today = today or date.today()
        self.graph = self._build()

    # ---- nodes --------------------------------------------------------------------------
    def write_sql(self, state: AgentState) -> AgentState:
        t0 = time.perf_counter()
        meta, question = state["meta"], state["question"]
        notes: list[str] = []
        if self.llm.available:
            try:
                data = self.llm.generate_json(
                    prompts.write_sql_prompt(question, schema_text(meta), state["today"], latest_date(meta),
                                             _history_text(state.get("history", []))),
                    system=prompts.SYSTEM)
                sql = strip_sql(str(data.get("sql", "")))
                assumptions = [str(a) for a in data.get("assumptions", []) if str(a).strip()][:4]
                return {"mode": "ai", "sql": sql, "tried": [sql], "assumptions": assumptions,
                        "chart_hint": str(data.get("chart", "auto")),
                        "steps": _step(state, "write", "Wrote SQL", "done",
                                       f"{self.llm.name} · {self.llm.model}", t0, sql=sql)}
            except LLMError as exc:
                notes.append(f"AI unavailable ({exc.message}). {exc.hint}".strip())
        try:
            out = RuleSQLWriter(meta, self.con, today=self.today).write(question)
        except RulesError as exc:
            msg = str(exc)
            if notes:
                msg = notes[0] + " The offline rules couldn't answer either: " + msg
            return {"status": "error", "error": {"message": msg, "stage": "write"}, "notes": notes,
                    "steps": _step(state, "write", "Wrote SQL", "error", msg, t0)}
        detail = "Offline rules (no AI key)" if not notes else "AI failed, used offline rules"
        return {"mode": "rules", "sql": out["sql"], "tried": [out["sql"]], "assumptions": out["assumptions"],
                "chart_hint": "auto", "notes": notes,
                "steps": _step(state, "write", "Wrote SQL", "warning" if notes else "done", detail, t0, sql=out["sql"])}

    def check(self, state: AgentState) -> AgentState:
        t0 = time.perf_counter()
        try:
            sql = check_sql(state["sql"], table_names(state["meta"]))
        except UnsafeSQL as exc:
            return {"problem": str(exc), "problem_kind": "unsafe",
                    "steps": _step(state, "check", "Safety check", "error", str(exc), t0)}
        return {"sql": sql, "problem": "", "problem_kind": "",
                "steps": _step(state, "check", "Safety check", "done", "Read-only query on your tables", t0)}

    def run(self, state: AgentState) -> AgentState:
        t0 = time.perf_counter()
        try:
            result = run_query(self.con, state["sql"], self.max_rows, self.timeout)
        except TimeoutError as exc:
            return {"problem": str(exc), "problem_kind": "timeout",
                    "steps": _step(state, "run", "Ran query", "error", str(exc), t0)}
        except duckdb.Error as exc:
            msg = str(exc).split("\n\nLINE")[0].strip()
            return {"problem": msg, "problem_kind": "db", "steps": _step(state, "run", "Ran query", "error", msg, t0)}
        if result["row_count"] == 0 and self._can_fix(state) and not state.get("empty_retry_used"):
            return {"result": result, "problem_kind": "empty",
                    "problem": ("The query ran but returned 0 rows. A filter value or date range is probably wrong. "
                                "Compare text filters with the exact values in the schema (case matters), and check "
                                "the date range against the data's dates."),
                    "steps": _step(state, "run", "Ran query", "warning", "0 rows, checking the filters", t0)}
        detail = f"{result['row_count']} row{'s' if result['row_count'] != 1 else ''} in {result['ms']} ms"
        if result["truncated"]:
            detail += f" (first {self.max_rows} shown)"
        return {"result": result, "problem": "", "problem_kind": "",
                "steps": _step(state, "run", "Ran query", "done", detail, t0)}

    def fix(self, state: AgentState) -> AgentState:
        t0 = time.perf_counter()
        meta = state["meta"]
        attempts = state.get("attempts", 0) + 1
        update: AgentState = {"attempts": attempts}
        if state.get("problem_kind") == "empty":
            update["empty_retry_used"] = True
        try:
            data = self.llm.generate_json(
                prompts.fix_sql_prompt(state["question"], schema_text(meta), state["today"], latest_date(meta),
                                       state["sql"], state["problem"], state.get("tried", [])),
                system=prompts.SYSTEM)
        except LLMError as exc:
            # The AI is unavailable right now: try the offline rules before giving up.
            try:
                out = RuleSQLWriter(meta, self.con, today=self.today).write(state["question"])
            except RulesError:
                out = None
            if out and out["sql"] not in state.get("tried", []):
                note = f"AI unavailable ({exc.message}). Used offline rules."
                update.update({"mode": "rules", "sql": out["sql"], "tried": [*state.get("tried", []), out["sql"]],
                               "assumptions": out["assumptions"], "chart_hint": "auto",
                               "notes": [*state.get("notes", []), note],
                               "steps": _step(state, "fix", "Fixed SQL", "warning",
                                              "AI unavailable, used offline rules", t0, sql=out["sql"])})
                return update
            update.update({"status": "error",
                           "error": {"message": f"Couldn't fix the query: {exc.message}", "hint": exc.hint,
                                     "stage": "fix"},
                           "steps": _step(state, "fix", "Fixed SQL", "error", exc.message, t0)})
            return update
        sql = strip_sql(str(data.get("sql", "")))
        why = str(data.get("fix", "")).strip() or "Rewrote the query using the error message."
        extra = [str(a) for a in data.get("assumptions", []) if str(a).strip()]
        update.update({"sql": sql, "tried": [*state.get("tried", []), sql],
                       "assumptions": list(dict.fromkeys([*state.get("assumptions", []), *extra]))[:5],
                       "chart_hint": str(data.get("chart", state.get("chart_hint", "auto"))),
                       "steps": _step(state, "fix", f"Fixed SQL (try {attempts})", "done", why, t0, sql=sql,
                                      problem=state.get("problem"))})
        return update

    def explain(self, state: AgentState) -> AgentState:
        t0 = time.perf_counter()
        result, question = state["result"], state["question"]
        hint = state.get("chart_hint") or "auto"
        chart = choose_chart(result, question, None if hint == "auto" else hint)
        hinglish = is_hinglish(question)
        text: dict | None = None
        if state.get("mode") == "ai" and self.llm.available and result["row_count"] > 0:
            try:
                data = self.llm.generate_json(
                    prompts.explain_prompt(question, state["sql"], _table_text(result), result["row_count"],
                                           state.get("assumptions", []), hinglish),
                    system=prompts.SYSTEM)
                text = {"answer": str(data.get("answer", "")).strip(),
                        "report": [str(x) for x in data.get("report", []) if str(x).strip()][:4],
                        "followups": [str(x) for x in data.get("followups", []) if str(x).strip()][:3]}
                if not text["answer"]:
                    text = None
            except LLMError:
                text = None
        if text is None:
            text = offline_explain(question, result, hinglish)
        return {**text, "chart": chart, "status": "ok",
                "steps": _step(state, "explain", "Wrote answer", "done",
                               "Chart: " + chart["type"], t0)}

    def give_up(self, state: AgentState) -> AgentState:
        problem = state.get("problem") or "Unknown error"
        hint = ("The AI tried to fix it but couldn't. Try rephrasing the question or naming the column."
                if state.get("attempts") else "Try rephrasing the question, or add an AI key for self-correction.")
        return {"status": "error", "error": {"message": problem, "hint": hint, "stage": state.get("problem_kind")}}

    # ---- routing --------------------------------------------------------------------------
    def _can_fix(self, state: AgentState) -> bool:
        return state.get("mode") == "ai" and self.llm.available and state.get("attempts", 0) < self.max_fix

    def _after_write(self, state: AgentState) -> str:
        return "end" if state.get("status") == "error" else "check"

    def _after_check(self, state: AgentState) -> str:
        if not state.get("problem"):
            return "run"
        return "fix" if self._can_fix(state) else "give_up"

    def _after_run(self, state: AgentState) -> str:
        if not state.get("problem"):
            return "explain"
        if state.get("problem_kind") == "empty":
            return "fix"
        return "fix" if self._can_fix(state) else "give_up"

    def _after_fix(self, state: AgentState) -> str:
        return "end" if state.get("status") == "error" else "check"

    def _build(self):
        g = StateGraph(AgentState)
        g.add_node("write_sql", self.write_sql)
        g.add_node("check_sql", self.check)
        g.add_node("run_sql", self.run)
        g.add_node("fix_sql", self.fix)
        g.add_node("explain", self.explain)
        g.add_node("give_up", self.give_up)
        g.set_entry_point("write_sql")
        g.add_conditional_edges("write_sql", self._after_write, {"check": "check_sql", "end": END})
        g.add_conditional_edges("check_sql", self._after_check, {"run": "run_sql", "fix": "fix_sql", "give_up": "give_up"})
        g.add_conditional_edges("run_sql", self._after_run, {"explain": "explain", "fix": "fix_sql", "give_up": "give_up"})
        g.add_conditional_edges("fix_sql", self._after_fix, {"check": "check_sql", "end": END})
        g.add_edge("explain", END)
        g.add_edge("give_up", END)
        return g.compile()

    # ---- public -------------------------------------------------------------------------
    def ask(self, question: str, meta: dict, history: list[dict] | None = None) -> dict:
        started = time.perf_counter()
        state: AgentState = {"question": question.strip(), "meta": meta, "history": history or [],
                             "today": self.today.isoformat(), "steps": [], "attempts": 0, "tried": [],
                             "assumptions": []}
        final = self.graph.invoke(state, {"recursion_limit": 30})
        status = final.get("status") or "error"
        return {
            "question": question.strip(),
            "status": status,
            "mode": final.get("mode", "rules"),
            "provider": (getattr(self.llm, "last_used", "") or self.llm.name) if final.get("mode") == "ai" else "offline",
            "model": self.llm.model if final.get("mode") == "ai" else "",
            "sql": final.get("sql", ""),
            "attempts": final.get("attempts", 0),
            "steps": final.get("steps", []),
            "result": final.get("result") if status == "ok" else None,
            "chart": final.get("chart", {"type": "none"}),
            "answer": final.get("answer", ""),
            "report": final.get("report", []),
            "followups": final.get("followups", []),
            "assumptions": final.get("assumptions", []),
            "notes": final.get("notes", []),
            "error": final.get("error"),
            "ms": round((time.perf_counter() - started) * 1000),
        }
