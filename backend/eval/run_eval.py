"""SQL accuracy check: does the agent's SQL return the same answer as hand-written gold SQL?

Run offline (rules writer):   python -m eval.run_eval
Run with your AI provider:    python -m eval.run_eval --ai      (uses LLM_PROVIDER / keys from .env)

Comparison (execution accuracy):
- Values are compared, not column names. Numbers match within 0.5% (rounding).
- Row order is ignored unless the gold SQL has ORDER BY.
- If the gold answer is a single row (a "top 1" question), the prediction passes when its FIRST row
  matches, because the agent may show the top 5 for context.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.agent.graph import SQLAgent  # noqa: E402
from app.datasets import DatasetStore  # noqa: E402
from app.llm import get_llm  # noqa: E402
from app.llm.fake import OfflineProvider  # noqa: E402
from app.sql_safety import run_query  # noqa: E402

QUESTIONS = Path(__file__).resolve().parent / "questions.json"


def _norm(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return round(float(v), 6)
    return str(v).strip().lower() if v is not None else None


def _same_value(a, b) -> bool:
    a, b = _norm(a), _norm(b)
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) <= max(0.005 * max(abs(a), abs(b)), 0.01)
    return a == b


def _row_match(gold_row, pred_row) -> bool:
    """Every gold value must appear in the predicted row (extra predicted columns are fine)."""
    used = set()
    for g in gold_row:
        hit = next((i for i, p in enumerate(pred_row) if i not in used and _same_value(g, p)), None)
        if hit is None:
            return False
        used.add(hit)
    return True


def results_match(gold_rows: list, pred_rows: list, ordered: bool) -> bool:
    if len(gold_rows) == 1:
        return bool(pred_rows) and _row_match(gold_rows[0], pred_rows[0])
    if len(gold_rows) != len(pred_rows):
        return False
    if ordered:
        return all(_row_match(g, p) for g, p in zip(gold_rows, pred_rows))
    left = list(pred_rows)
    for g in gold_rows:
        idx = next((i for i, p in enumerate(left) if _row_match(g, p)), None)
        if idx is None:
            return False
        left.pop(idx)
    return True


def run(use_ai: bool = False, verbose: bool = True) -> dict:
    spec = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    today = date.fromisoformat(spec["today"])
    llm = get_llm() if use_ai else OfflineProvider()
    rows_out = []
    with tempfile.TemporaryDirectory() as tmp:
        store = DatasetStore(Path(tmp))
        metas: dict[str, dict] = {}
        for item in spec["items"]:
            name = item["sample"]
            if name not in metas:
                metas[name] = store.create(name, (ROOT / "sample_data" / name).read_bytes())
            meta = metas[name]
            con = store.connect(meta["id"])
            try:
                gold = run_query(con, item["gold"], max_rows=1000)["rows"]
                out = SQLAgent(llm, con, today=today).ask(item["question"], meta)
                pred = out["result"]["rows"] if out["status"] == "ok" and out["result"] else []
                ok = out["status"] == "ok" and results_match(gold, pred, "order by" in item["gold"].lower()
                                                             and len(gold) > 1)
            finally:
                con.close()
            rows_out.append({"id": item["id"], "question": item["question"], "ok": ok, "mode": out["mode"],
                             "attempts": out["attempts"], "sql": out["sql"],
                             "error": (out.get("error") or {}).get("message")})
            if verbose:
                mark = "PASS" if ok else "FAIL"
                print(f"{mark}  {item['id']:<4} [{out['mode']}{'+fix' * out['attempts']}]  {item['question']}")
                if not ok:
                    print(f"        got SQL: {out['sql'] or '-'}")
                    if rows_out[-1]["error"]:
                        print(f"        error:   {rows_out[-1]['error']}")
    passed = sum(r["ok"] for r in rows_out)
    summary = {"passed": passed, "total": len(rows_out), "accuracy": round(passed / len(rows_out), 3),
               "provider": llm.name, "results": rows_out}
    if verbose:
        print(f"\nExecution accuracy: {passed}/{len(rows_out)} = {summary['accuracy']:.0%}  (provider: {llm.name})")
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ai", action="store_true", help="use the AI provider from .env instead of offline rules")
    ap.add_argument("--json", help="also save the results to this JSON file")
    args = ap.parse_args()
    summary = run(use_ai=args.ai)
    if args.json:
        Path(args.json).write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
