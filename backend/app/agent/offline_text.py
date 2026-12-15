"""Template answers when no AI is available (or the AI's explain call fails).

Only numbers from the result are used, formatted the Indian way (4,82,300).
"""
from __future__ import annotations

import re

MONEY_COL = re.compile(r"(revenue|sales|amount|price|salary|budget|cost|income|total_revenue|turnover)", re.I)


def indian(n: float | int | None) -> str:
    if n is None:
        return "-"
    if isinstance(n, float) and not n.is_integer():
        whole, frac = f"{abs(n):.2f}".split(".")
        frac = "." + frac.rstrip("0") if frac.rstrip("0") else ""
    else:
        whole, frac = str(abs(int(n))), ""
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups) + "," + tail
    return ("-" if n < 0 else "") + whole + frac


def fmt(value, col_name: str) -> str:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        s = indian(value)
        return "₹" + s if MONEY_COL.search(col_name) else s
    return str(value)


MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
PERIOD = re.compile(r"^\d{4}(-\d{2})?$")


def period(v) -> str:
    """2026-03 -> Mar 2026, 2026 -> 2026."""
    s = str(v)
    if re.fullmatch(r"\d{4}-\d{2}", s):
        return f"{MONTHS[int(s[5:]) - 1]} {s[:4]}"
    return s


def _trend(question: str, cols: list[str], rows: list, num_i: int, hinglish: bool) -> dict:
    name = cols[num_i]
    pts = [(r[0], r[num_i]) for r in rows if isinstance(r[num_i], (int, float))]
    (a, va), (b, vb) = pts[0], pts[-1]
    peak = max(pts, key=lambda p: p[1])
    low = min(pts, key=lambda p: p[1])
    change = f" ({(vb - va) / va * 100:+.0f}%)" if va else ""
    if hinglish:
        answer = (f"{pretty(name).capitalize()} {period(a)} mein {fmt(va, name)} tha aur {period(b)} mein "
                  f"{fmt(vb, name)}{change}. Sabse zyada {period(peak[0])} mein raha ({fmt(peak[1], name)}).")
    else:
        answer = (f"{pretty(name).capitalize()} went from {fmt(va, name)} in {period(a)} to {fmt(vb, name)} in "
                  f"{period(b)}{change}. The peak was {period(peak[0])} at {fmt(peak[1], name)}.")
    avg = sum(v for _, v in pts) / len(pts)
    report = [f"Highest: {period(peak[0])} ({fmt(peak[1], name)}).",
              f"Lowest: {period(low[0])} ({fmt(low[1], name)}).",
              f"Average per period: {fmt(round(avg, 2), name)} over {len(pts)} periods."]
    return {"answer": answer, "report": report, "followups": []}


def pretty(col: str) -> str:
    return col.replace("_", " ").strip()


def offline_explain(question: str, result: dict, hinglish: bool) -> dict:
    cols = [c["name"] for c in result["columns"]]
    kinds = [c["kind"] for c in result["columns"]]
    rows = result["rows"]
    n = result["row_count"]
    if n == 0:
        answer = ("Is sawaal ke liye koi row nahi mili. Filter ya date range check karo."
                  if hinglish else "No rows matched this question. Try a different filter or date range.")
        return {"answer": answer, "report": [], "followups": []}

    report: list[str] = []
    if n == 1 and len(cols) <= 4:
        parts = [f"{pretty(c)}: {fmt(v, c)}" for c, v in zip(cols, rows[0])]
        label = next((str(v) for v, k in zip(rows[0], kinds) if k in ("text", "date")), None)
        nums = [(c, v) for c, v, k in zip(cols, rows[0], kinds) if k == "number"]
        if label and nums:
            c, v = nums[0]
            answer = (f"Jawab: {label} ({pretty(c)} {fmt(v, c)})." if hinglish
                      else f"Answer: {label}, with {pretty(c)} of {fmt(v, c)}.")
        else:
            answer = ("Jawab: " if hinglish else "Answer: ") + ", ".join(parts) + "."
    elif (len(cols) == 2 and kinds[1] == "number" and n >= 2
          and (cols[0] in ("month", "year") or all(PERIOD.match(str(r[0])) for r in rows))):
        return _trend(question, cols, rows, 1, hinglish)
    else:
        label_i = next((i for i, k in enumerate(kinds) if k in ("text", "date")), None)
        num_i = next((i for i, k in enumerate(kinds) if k == "number" and i != label_i), None)
        if label_i is not None and num_i is not None:
            first = rows[0]
            values = [r[num_i] for r in rows if isinstance(r[num_i], (int, float))]
            total = sum(values) if values else None
            superlative = re.search(r"sabse|most|highest|lowest|least|top|best|maximum|minimum|kaun|which|kis", question, re.I)
            value = f"{pretty(cols[num_i])} {fmt(first[num_i], cols[num_i])}"
            low = re.search(r"\bkam\b|least|lowest|minimum|bottom|worst|fewest", question, re.I)
            if superlative and hinglish:
                answer = f"{first[label_i]} sabse {'peeche' if low else 'aage'} hai: {value}."
            elif superlative:
                answer = f"{first[label_i]} is {'the lowest' if low else 'on top'}, with {value}."
            elif hinglish:
                answer = f"{n} rows mile. Pehle number par {first[label_i]} hai, {value}."
            else:
                answer = f"{n} rows found. {first[label_i]} comes first with {value}."

            if values and len(values) > 1:
                hi = max(rows, key=lambda r: r[num_i] if isinstance(r[num_i], (int, float)) else float("-inf"))
                lo = min(rows, key=lambda r: r[num_i] if isinstance(r[num_i], (int, float)) else float("inf"))
                report.append(f"Highest: {hi[label_i]} ({fmt(hi[num_i], cols[num_i])}).")
                report.append(f"Lowest: {lo[label_i]} ({fmt(lo[num_i], cols[num_i])}).")
                if total and not re.search(r"avg|average|rate|pct|percent", cols[num_i], re.I):
                    share = hi[num_i] / total * 100 if total else 0
                    report.append(f"Total across these rows: {fmt(round(total, 2), cols[num_i])}; "
                                  f"{hi[label_i]} is {share:.0f}% of it.")
        else:
            answer = (f"{n} rows mile. Neeche table mein dekho." if hinglish else f"{n} rows found. See the table below.")
    if result.get("truncated"):
        report.append(f"Only the first {n} rows are shown.")
    followups = (["Isko month wise dikhao", "Top 5 dikhao", "Sabse kam wala kaun hai?"] if hinglish
                 else ["Show this month by month", "Show the top 5", "Which one is the lowest?"])
    return {"answer": answer, "report": report, "followups": followups}
