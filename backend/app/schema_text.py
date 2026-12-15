"""Describe a dataset's tables in a compact text form for the AI prompt.

Only column names, types, ranges and a few example values are sent to the AI, never the whole file.
"""
from __future__ import annotations


def describe_column(c: dict) -> str:
    parts = [f'  "{c["name"]}" {c["type"]}']
    notes = []
    if c.get("original") and c["original"] != c["name"]:
        notes.append(f'original header "{c["original"]}"')
    if c["kind"] in ("number", "date") and c.get("min") is not None:
        notes.append(f'range {c["min"]} to {c["max"]}')
    if c["kind"] == "text" and c.get("top_values"):
        vals = c["top_values"][:8]
        more = f" ({c['distinct']} distinct)" if c.get("distinct", 0) > len(vals) else ""
        notes.append("values like " + ", ".join(repr(v) for v in vals) + more)
    elif c.get("samples"):
        notes.append("e.g. " + ", ".join(str(v) for v in c["samples"][:3]))
    if c.get("nulls"):
        notes.append(f'{c["nulls"]} empty')
    if notes:
        parts.append(" -- " + "; ".join(notes))
    return "".join(parts)


def schema_text(meta: dict) -> str:
    blocks = []
    for t in meta["tables"]:
        cols = "\n".join(describe_column(c) for c in t["columns"])
        blocks.append(f'TABLE "{t["name"]}" ({t["rows"]:,} rows)\n{cols}')
    return "\n\n".join(blocks)


def latest_date(meta: dict) -> str | None:
    """The most recent date found in any date column (used to read 'last month' etc.)."""
    best = None
    for t in meta["tables"]:
        for c in t["columns"]:
            if c["kind"] == "date" and c.get("max"):
                v = str(c["max"])[:10]
                best = v if best is None or v > best else best
    return best


def table_names(meta: dict) -> set[str]:
    return {t["name"] for t in meta["tables"]}
