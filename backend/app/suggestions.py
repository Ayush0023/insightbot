"""Starter questions for a dataset, built from its columns (no AI needed)."""
from __future__ import annotations

import re


def _pretty(name: str) -> str:
    return re.sub(r" name$", "", name.rstrip("_").replace("_", " "))


def suggest(meta: dict, limit: int = 4) -> list[str]:
    out: list[str] = []
    t = max(meta["tables"], key=lambda x: x["rows"])
    cols = t["columns"]
    text = [c for c in cols if c["kind"] == "text" and 2 <= c.get("distinct", 0) <= 60 and not c["name"].endswith("id")]
    nums = [c for c in cols if c["kind"] == "number" and not c["name"].endswith("id")]
    dates = [c for c in cols if c["kind"] == "date"]
    has_money = any(re.search(r"revenue|sales|amount", c["name"]) for c in nums) or (
        any(re.search(r"quantity|qty|units", c["name"]) for c in nums) and any(re.search(r"price|rate", c["name"]) for c in nums))
    metric = "sale" if has_money else (_pretty(nums[0]["name"]) if nums else None)
    if text and metric:
        if dates and has_money:
            out.append(f"Pichhle mahine sabse zyada kis {_pretty(text[0]['name'])} ki sale hui?")
        else:
            agg = "average " if nums and re.search(r"mark|score|salary|rating|price", nums[0]["name"]) else "total "
            out.append(f"{_pretty(text[0]['name']).capitalize()} wise {agg}{metric}")
    if dates and has_money:
        out.append(f"Monthly {metric} trend dikhao")
    if len(text) > 1 and metric:
        word = "sales" if has_money else f"average {metric}"
        out.append(f"Which {_pretty(text[1]['name'])} has the highest {word}?")
    if text:
        out.append(f"Har {_pretty(text[-1]['name'])} mein kitne records hain?")
    if len(meta["tables"]) > 1:
        out.append(f"Show 10 rows from {meta['tables'][-1]['name']}")
    return list(dict.fromkeys(out))[:limit]
