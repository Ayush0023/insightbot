"""Build frontend/src/demo/demo-data.json for the click-through preview (npm run build:demo).

Every saved answer comes from the real backend running on the sample files with the offline rules writer.
One extra example shows the self-correction loop with a scripted model (marked "scripted example"),
because the offline rules never make mistakes to fix.
"""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.agent.graph import SQLAgent  # noqa: E402
from app.datasets import DatasetStore  # noqa: E402
from app.llm.fake import FakeLLM, OfflineProvider  # noqa: E402
from app.routers.datasets import SAMPLES  # noqa: E402
from app.sql_safety import run_query  # noqa: E402
from app.suggestions import suggest  # noqa: E402

TODAY = date(2026, 12, 15)
OUT = ROOT.parent / "frontend" / "src" / "demo" / "demo-data.json"

EXTRA = {
    "sales": ["City wise total sales", "Monthly sale trend dikhao", "Top 3 products by quantity sold",
              "UPI se kitne orders aaye?", "Average unit price by category", "Which city has the lowest sales?",
              "Delhi mein total kitni sale hui?", "March 2026 ki total revenue kitni thi?",
              "Har payment mode mein kitne orders hain?", "Kitne orders hain?", "Category wise share of revenue"],
    "students": ["Subject wise average marks", "Kitne students ke marks 90 se zyada hain?",
                 "Maths mein sabse zyada marks kitne hain?", "Kis section ka average sabse accha hai?",
                 "Top 5 students by average marks"],
    "hr": ["Department wise average salary", "Kitne employees remote kaam karte hain?", "Highest salary kitni hai?",
           "Engineering department mein kitne employees hain?", "Work mode wise employee count"],
}

SELF_FIX = {
    "question": "Pichhle mahine sabse zyada kis product ki sale hui?",
    "write": "SELECT product, SUM(quantity * unit_price) AS revenue\nFROM sales_2026\n"
             "WHERE order_date >= DATE '2026-11-01' AND order_date < DATE '2026-12-01'\n"
             "GROUP BY product ORDER BY revenue DESC LIMIT 5",
    "fix": "SELECT product_name, SUM(quantity * unit_price) AS revenue\nFROM sales_2026\n"
           "WHERE order_date >= DATE '2026-11-01' AND order_date < DATE '2026-12-01'\n"
           "GROUP BY product_name ORDER BY revenue DESC LIMIT 5",
}


def main() -> None:
    out: dict = {"today": TODAY.isoformat(), "samples": [], "datasets": {}, "answers": {}, "preview": {}, "seed": {}}
    with tempfile.TemporaryDirectory() as tmp:
        store = DatasetStore(Path(tmp))
        for i, (key, (file, name, desc)) in enumerate(SAMPLES.items()):
            out["samples"].append({"key": key, "file": file, "name": name, "description": desc})
            meta = store.create(file, (ROOT / "sample_data" / file).read_bytes(), display_name=name, sample=key)
            meta["id"] = f"demo-{key}"
            meta["created_at"] = f"2026-12-15T0{9 + i}:00:00+00:00"
            meta["suggestions"] = suggest(meta)
            out["datasets"][key] = meta
            con = store.connect(_id_for(store, key))
            out["preview"][key] = {t["name"]: run_query(con, f'SELECT * FROM "{t["name"]}" LIMIT 100', 100)
                                   for t in meta["tables"]}
            questions = list(dict.fromkeys([*meta["suggestions"], *EXTRA[key]]))
            answers = {}
            for q in questions:
                cell = SQLAgent(OfflineProvider(), con, today=TODAY).ask(q, meta)
                if cell["status"] == "ok":
                    answers[q] = cell
            out["answers"][key] = answers
            if key == "sales":
                llm = FakeLLM({
                    "write_sql": [{"sql": SELF_FIX["write"], "assumptions": ["Sale = quantity × unit price", "Pichhla mahina = November 2026"], "chart": "bar"}],
                    "fix_sql": [{"sql": SELF_FIX["fix"], "fix": 'There is no column "product"; the product column is product_name.'}],
                    "explain": [{"answer": "", "report": [], "followups": []}],
                })
                llm.name, llm.model = "example", "scripted example"
                cell = SQLAgent(llm, con, today=TODAY).ask(SELF_FIX["question"], meta)
                assert cell["status"] == "ok" and cell["attempts"] == 1, cell
                trend = answers["Monthly sale trend dikhao"]
                out["seed"]["sales"] = [cell, trend]
            con.close()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"), default=str), encoding="utf-8")
    n = sum(len(a) for a in out["answers"].values())
    print(f"Wrote {OUT} ({OUT.stat().st_size // 1024} KB, {n} saved answers)")


def _id_for(store: DatasetStore, key: str) -> str:
    return next(m["id"] for m in store.list() if m.get("sample") == key)


if __name__ == "__main__":
    main()
