"""Pick a chart for a query result, by the shape of the data.

Rules (first match wins):
- no rows                                  -> none
- one row, only numbers                    -> kpi (big number cards)
- a date/month column + number(s)          -> line
- a text column + one number, <= 6 rows,
  and the question asks for a share        -> pie
- a text column + number(s), <= 40 rows    -> bar (horizontal when labels are long or many)
- two number columns, no text              -> scatter
- anything else                            -> table only
The AI may suggest a chart type; it is used only if it fits the data.
"""
from __future__ import annotations

import re

SHARE_WORDS = re.compile(r"\b(share|percent|percentage|proportion|split|distribution|hissa|pie|kitna\s+percent)\b", re.I)
TIME_NAMES = re.compile(r"(date|month|year|week|day|quarter|time|period|mahina|saal)", re.I)


def _looks_temporal(col: dict, values: list) -> bool:
    if col["kind"] == "date":
        return True
    if col["kind"] == "text" and TIME_NAMES.search(col["name"]):
        sample = [v for v in values if v is not None][:5]
        return bool(sample) and all(re.match(r"^\d{4}(-\d{1,2})?(-\d{1,2})?$", str(v)) for v in sample)
    if col["kind"] == "number" and re.search(r"(year|month)", col["name"], re.I):
        return True
    return False


def choose_chart(result: dict, question: str = "", suggested: str | None = None) -> dict:
    cols = result.get("columns", [])
    rows = result.get("rows", [])
    if not rows or not cols:
        return {"type": "none"}
    col_values = [[r[i] for r in rows] for i in range(len(cols))]
    numeric = [i for i, c in enumerate(cols) if c["kind"] == "number"]
    temporal = [i for i, c in enumerate(cols) if _looks_temporal(c, col_values[i])]
    text = [i for i, c in enumerate(cols) if c["kind"] in ("text", "bool") and i not in temporal]
    measures = [i for i in numeric if i not in temporal]

    if len(rows) == 1 and measures and len(measures) == len(cols):
        return {"type": "kpi", "y": [cols[i]["name"] for i in measures[:4]]}
    if len(rows) == 1 and measures and len(cols) <= 4:
        return {"type": "kpi", "y": [cols[i]["name"] for i in measures[:4]],
                "label": cols[text[0]]["name"] if text else None}

    options: list[dict] = []
    if temporal and measures and len(rows) >= 2:
        options.append({"type": "line", "x": cols[temporal[0]]["name"], "y": [cols[i]["name"] for i in measures[:3]],
                        "series": cols[text[0]]["name"] if text and len(rows) <= 400 else None})
    if text and measures and len(rows) <= 40:
        labels = [str(v) for v in col_values[text[0]]]
        horizontal = len(rows) > 8 or max(len(x) for x in labels) > 14
        options.append({"type": "bar", "x": cols[text[0]]["name"], "y": [cols[i]["name"] for i in measures[:3]],
                        "horizontal": horizontal})
        if len(rows) <= 6 and len(measures) == 1 and all((v or 0) >= 0 for v in col_values[measures[0]]):
            pie = {"type": "pie", "x": cols[text[0]]["name"], "y": [cols[measures[0]]["name"]]}
            if SHARE_WORDS.search(question or ""):
                options.insert(0, pie)
            else:
                options.append(pie)
    if len(measures) >= 2 and not text and not temporal:
        options.append({"type": "scatter", "x": cols[measures[0]]["name"], "y": [cols[measures[1]]["name"]]})

    if not options:
        return {"type": "table"}
    if suggested:
        for opt in options:
            if opt["type"] == suggested:
                return opt
    return options[0]
