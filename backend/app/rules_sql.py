"""Rule-based question -> SQL, used when no AI key is set (LLM_PROVIDER=offline).

It understands simple English and Hinglish questions on one table (or two tables that share an
ID column), for example:
  "pichhle mahine sabse zyada kis product ki sale hui"   -> top product by revenue last month
  "city wise total sales"                                -> revenue per city
  "average marks by subject"                             -> AVG(marks) per subject
  "monthly sales trend"                                  -> revenue per month
  "kitne students ke marks 90 se zyada hain"             -> COUNT with a filter
Anything harder needs the AI provider. This is a fallback, not a replacement for the agent.
"""
from __future__ import annotations

import calendar
import re
from datetime import date

import duckdb

HINGLISH = {"kya", "kitna", "kitne", "kitni", "kaun", "kaunsa", "kaunse", "kaunsi", "kis", "kisne", "kiske", "kisko",
            "sabse", "zyada", "jyada", "jada", "kam", "mein", "me", "ka", "ki", "ke", "hai", "hain", "hui", "hua",
            "pichhle", "pichle", "mahine", "mahina", "saal", "har", "dikhao", "batao", "wala", "wali", "aur", "ausat",
            "kul", "bikri", "kamai", "laaye", "wise"}
MONEY_WORDS = r"(sales?|revenue|kamai|bikri|income|earnings?|amount|business|turnover|bechne|becha|bika|biki)"
QTY_WORDS = r"(units?|quantity|qty|pieces?|items?\s+sold|maal)"
AVG_WORDS = r"(average|avg|mean|ausat|aaust|avarage|averege)"
COUNT_WORDS = r"(how many|kitne|kitni|count|number of|no\.? of|sankhya|kitno)"
SUM_WORDS = r"(total|sum|kul|jod|overall)"
TOP_WORDS = r"(sabse\s+(zyada|jyada|jada|adhik|upar|accha|achha|best)|most|highest|maximum|max|top|best|largest|biggest|leading|number one|no\.?\s*1)"
LOW_WORDS = r"(sabse\s+(kam|neeche|ghatiya|bura)|least|lowest|minimum|min|bottom|worst|smallest|fewest)"
ENTITY_WORDS = r"\b(who|kaun|kisne|kiske|kisko|kis|kaunsa|kaunse|kaunsi|which)\b"
TREND_MONTH = r"(trend|monthly|month\s*wise|mahine\s*wise|har\s+mahine|per\s+month|each\s+month|every\s+month|month\s+by\s+month|over\s+time|mahinewar)"
TREND_YEAR = r"(yearly|year\s*wise|saal\s*wise|har\s+saal|per\s+year|each\s+year|annual)"
GENERIC_TOKENS = {"name", "id", "type", "no", "number", "value", "total", "date", "mode", "pct", "col", "lakh", "s"}
NON_ADDITIVE = re.compile(r"(marks?|score|rating|salary|price|rate|attendance|percent|pct|age|budget|grade)", re.I)
MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
MONTHS["sept"] = 9


class RulesError(Exception):
    pass


def is_hinglish(question: str) -> bool:
    words = set(re.findall(r"[a-z]+", question.lower()))
    return len(words & HINGLISH) >= 2


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _aliases(col: dict) -> list[str]:
    name = col["name"].rstrip("_")
    out = {name.replace("_", " "), str(col.get("original", "")).lower().strip()}
    for tok in name.split("_"):
        if len(tok) >= 3 and tok not in GENERIC_TOKENS:
            out.add(tok)
    return sorted((a for a in out if a), key=len, reverse=True)


def _find(alias: str, text: str) -> int:
    m = re.search(r"(?<![a-z0-9])" + re.escape(alias) + r"(s|es)?(?![a-z0-9])", text)
    return m.start() if m else -1


def _month_start(d: date) -> date:
    return d.replace(day=1)


def _add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    return date(d.year + y, m + 1, 1)


class RuleSQLWriter:
    def __init__(self, meta: dict, con: duckdb.DuckDBPyConnection, today: date | None = None):
        self.meta = meta
        self.con = con
        self.today = today or date.today()

    def _distinct_values(self, table: str, col: str) -> list[str]:
        try:
            rows = self.con.execute(
                f"SELECT DISTINCT {_q(col)} FROM {_q(table)} WHERE {_q(col)} IS NOT NULL LIMIT 61").fetchall()
        except duckdb.Error:
            return []
        return [] if len(rows) > 60 else [str(r[0]) for r in rows]

    def write(self, question: str) -> dict:
        text = " " + re.sub(r"[^\w%.<>=-]+", " ", question.lower()) + " "
        assumptions: list[str] = []

        # 1. Find columns and values mentioned, per table.
        mentions: dict[str, dict] = {}
        for t in self.meta["tables"]:
            cols, values = {}, []
            for c in t["columns"]:
                pos = min((p for p in (_find(a, text) for a in _aliases(c)) if p >= 0), default=-1)
                if pos >= 0:
                    cols[c["name"]] = (pos, c)
                if c["kind"] == "text" and c.get("distinct", 99) <= 60:
                    for v in self._distinct_values(t["name"], c["name"]):
                        if len(v) >= 2 and _find(v.lower(), text) >= 0:
                            values.append((c, v))
            mentions[t["name"]] = {"table": t, "cols": cols, "values": values}

        def score(name: str) -> int:
            m = mentions[name]
            named = any(_find(a, text) >= 0 for a in {name.replace("_", " "), name.rstrip("s").replace("_", " ")} if len(a) >= 3)
            return (len(m["cols"]) * 2 + len(m["values"]) * 2 + (3 if named else 0)
                    + (1 if re.search(MONEY_WORDS, text) and self._money_expr(m["table"]) else 0))

        def has_measure(name: str) -> int:
            hits = [p for p, c in mentions[name]["cols"].values() if c["kind"] == "number" and not c["name"].endswith("id")]
            return min(hits) if hits else -1

        main_name = max(mentions, key=lambda n: (score(n), mentions[n]["table"]["rows"]))
        cm_table = re.search(COUNT_WORDS + r"\s+(\w+)", text)
        measured = [n for n in mentions if has_measure(n) >= 0]
        if measured:
            main_name = min(measured, key=has_measure)
        elif cm_table:
            word = cm_table.groups()[-1]
            for n in mentions:
                if word.rstrip("s") and n.rstrip("s") == word.rstrip("s"):
                    main_name = n
        main = mentions[main_name]["table"]
        tables = [main]

        # 2. Metric.
        metric_sql, metric_label, additive = None, None, True
        explicit_metric = False
        numeric_cols = [(p, c) for p, c in mentions[main_name]["cols"].values()
                        if c["kind"] == "number" and not c["name"].endswith("id")]
        numeric_cols.sort(key=lambda pc: pc[0])
        money = self._money_expr(main)
        if numeric_cols:
            col = numeric_cols[0][1]
            metric_sql, metric_label = _q(col["name"]), col["name"]
            additive = not NON_ADDITIVE.search(col["name"])
            explicit_metric = True
        elif re.search(QTY_WORDS, text) and self._find_col(main, r"(quantity|qty|units)"):
            col = self._find_col(main, r"(quantity|qty|units)")
            metric_sql, metric_label = _q(col["name"]), col["name"]
        elif re.search(AVG_WORDS, text) and self._first_measure(main):
            col = self._first_measure(main)
            metric_sql, metric_label, additive = _q(col["name"]), col["name"], False
            assumptions.append(f"Took 'average' to mean the average {col['name']}.")
        elif re.search(MONEY_WORDS, text) and money:
            metric_sql, metric_label = money

        # 3. Numeric comparison filter, e.g. "marks above 90", "90 se zyada".
        where: list[str] = []
        cmp = re.search(r"(above|over|more than|greater than|>=|>|at least)\s+(\d+(?:\.\d+)?)", text) or \
            re.search(r"(\d+(?:\.\d+)?)\s*(se\s+(?:zyada|jyada|upar|adhik)|\+|or more|ya zyada)", text)
        cmp_low = re.search(r"(below|under|less than|<=|<|at most)\s+(\d+(?:\.\d+)?)", text) or \
            re.search(r"(\d+(?:\.\d+)?)\s*(se\s+(?:kam|neeche))", text)
        compare_used = False
        for match, op in ((cmp, ">"), (cmp_low, "<")):
            if match and metric_sql and metric_sql.startswith('"'):
                num = next(g for g in match.groups() if re.fullmatch(r"\d+(?:\.\d+)?", g or ""))
                where.append(f"{metric_sql} {op} {num}")
                compare_used = True

        # 4. "how many students ..." -> COUNT(DISTINCT student_id). Then group by: a text column named in
        #    the question (not one only used for a value filter or for that count).
        count_distinct = None
        cm = re.search(COUNT_WORDS + r"\s+(\w+)(?:\s+(\w+))?", text)
        if cm:
            nxt = " ".join(w for w in cm.groups()[1:] if w)
            cands = [c for p, c in mentions[main_name]["cols"].values()
                     if any(_find(a, nxt) >= 0 for a in _aliases(c)) and (c["kind"] == "text" or c["name"].endswith("id"))]
            cands.sort(key=lambda c: (not c["name"].endswith("id"), c["name"]))
            if cands:
                count_distinct = cands[0]
        skip_cols = {c["name"] for c, _ in mentions[main_name]["values"]}
        if count_distinct is not None:
            token = next((a for a in _aliases(count_distinct) if " " not in a), count_distinct["name"])
            skip_cols |= {c["name"] for c in main["columns"] if token in c["name"]}
        value_cols = skip_cols
        group_col, group_table = None, main
        text_cols = sorted(((p, c) for p, c in mentions[main_name]["cols"].values()
                            if c["kind"] in ("text", "bool") and c["name"] not in value_cols),
                           key=lambda pc: (pc[0], "name" not in pc[1]["name"], pc[1]["name"].endswith("id")))
        if text_cols:
            group_col = text_cols[0][1]
        else:
            for other_name, m in mentions.items():
                if other_name == main_name:
                    continue
                other_text = [c for p, c in sorted(m["cols"].values(), key=lambda pc: pc[0])
                              if c["kind"] == "text" and c["name"] not in {x["name"] for x in main["columns"]}
                              and c["name"] not in {vc["name"] for vc, _ in m["values"]}]
                if other_text and self._join_key(main, m["table"]):
                    group_col, group_table = other_text[0], m["table"]
                    tables.append(m["table"])
                    break
        if group_col is None and re.search(ENTITY_WORDS, text):
            name_col = self._find_col(main, r"name")
            if name_col:
                group_col = name_col

        # 5. Value filters (e.g. "Delhi", "Maths").
        for c, v in mentions[main_name]["values"]:
            if group_col is not None and c["name"] == group_col["name"]:
                continue
            where.append(f"{_q(c['name'])} = '{v.replace(chr(39), chr(39) * 2)}'")

        for other_name, m in mentions.items():
            if other_name == main_name or not m["values"]:
                continue
            if self._join_key(main, m["table"]):
                if m["table"] not in tables:
                    tables.append(m["table"])
                for c, v in m["values"]:
                    where.append(f"{_q(m['table']['name'])}.{_q(c['name'])} = '{v.replace(chr(39), chr(39) * 2)}'")

        # 6. Date filters.
        date_col = next((c for c in main["columns"] if c["kind"] == "date"), None)
        latest = self._latest(main, date_col)
        if date_col and latest:
            d = _q(date_col["name"])
            rng = self._date_range(text, latest, assumptions)
            if rng:
                where.append(f"{d} >= DATE '{rng[0]}' AND {d} < DATE '{rng[1]}'")

        # 7. Trend over time.
        time_group = None
        if date_col and re.search(TREND_YEAR, text):
            time_group = (f"YEAR({_q(date_col['name'])})", "year")
        elif date_col and re.search(TREND_MONTH, text):
            time_group = (f"strftime({_q(date_col['name'])}, '%Y-%m')", "month")

        # 8. Aggregate function.
        wants_avg = re.search(AVG_WORDS, text)
        wants_count = re.search(COUNT_WORDS, text) and not re.search(r"\bkitna\b", text)
        if (wants_count and explicit_metric and count_distinct is None and not compare_used
                and (re.search(TOP_WORDS, text) or re.search(LOW_WORDS, text))):
            # "highest salary kitni hai", "sabse zyada marks kitne" ask for the value, not a count.
            wants_count = None
        avg_note = None
        if count_distinct is not None and wants_count:
            agg, label = f"COUNT(DISTINCT {_q(count_distinct['name'])})", "count"
        elif wants_avg and metric_sql:
            agg = f"ROUND(AVG({metric_sql}), 2)"
            label = f"avg_{metric_label}"
        elif (wants_count and (not metric_sql or compare_used or not re.search(MONEY_WORDS + "|" + QTY_WORDS, text))) \
                or not metric_sql:
            agg, label = "COUNT(*)", "count"
        elif additive or re.search(SUM_WORDS, text):
            agg, label = f"SUM({metric_sql})", ("total_" + metric_label if not metric_label.startswith(("revenue", "total")) else metric_label)
        else:
            agg, label = f"ROUND(AVG({metric_sql}), 2)", f"avg_{metric_label}"
            avg_note = f"Used the average of {metric_label}, since adding it up wouldn't mean much."


        # 9. Order and limit.
        top = re.search(TOP_WORDS, text)
        low = re.search(LOW_WORDS, text)
        n_match = re.search(r"\b(?:top|best|bottom|worst|first|pehle|sabse\s+\w+)\s+(\d{1,2})\b|\b(\d{1,2})\s+(?:best|top|sabse)\b", text)
        limit = int(next(g for g in n_match.groups() if g)) if n_match else None

        from_sql = _q(main["name"])
        for other in tables[1:]:
            key = self._join_key(main, other)
            from_sql += f" JOIN {_q(other['name'])} USING ({_q(key)})"

        if time_group:
            sql = (f"SELECT {time_group[0]} AS {time_group[1]}, {agg} AS {label}\nFROM {from_sql}"
                   + (f"\nWHERE {' AND '.join(where)}" if where else "")
                   + f"\nGROUP BY 1\nORDER BY 1")
        elif group_col is not None:
            direction = "ASC" if low and not top else "DESC"
            if limit is None and (top or low):
                limit = 5  # the first row is the answer; the rest give the chart some context
            sql = (f"SELECT {_q(group_col['name'])}, {agg} AS {label}\nFROM {from_sql}"
                   + (f"\nWHERE {' AND '.join(where)}" if where else "")
                   + f"\nGROUP BY 1\nORDER BY 2 {direction}"
                   + (f"\nLIMIT {limit}" if limit else ""))
        elif (top or low) and metric_sql and not wants_avg and not wants_count:
            fn = "MIN" if low and not top else "MAX"
            sql = f"SELECT {fn}({metric_sql}) AS {fn.lower()}_{metric_label}\nFROM {from_sql}" + \
                  (f"\nWHERE {' AND '.join(where)}" if where else "")
        elif not metric_sql and not wants_count and re.search(r"\b(show|list|dikhao|dikha|display|rows|records)\b", text):
            sql = f"SELECT *\nFROM {from_sql}" + (f"\nWHERE {' AND '.join(where)}" if where else "") + "\nLIMIT 20"
        else:
            sql = f"SELECT {agg} AS {label}\nFROM {from_sql}" + (f"\nWHERE {' AND '.join(where)}" if where else "")

        if avg_note and agg in sql:
            assumptions.append(avg_note)
        if not mentions[main_name]["cols"] and not mentions[main_name]["values"] and not re.search(MONEY_WORDS, text) \
                and not wants_count and not time_group:
            raise RulesError("I couldn't match this question to any column without AI. Try naming a column, "
                             "or add a free Gemini key to use the full AI agent.")
        return {"sql": sql, "assumptions": assumptions,
                "explanation": "Written by the built-in rules (offline mode, no AI)."}

    # ---- helpers --------------------------------------------------------------------------
    @staticmethod
    def _find_col(table: dict, pattern: str) -> dict | None:
        return next((c for c in table["columns"] if re.search(pattern, c["name"])), None)

    def _money_expr(self, table: dict) -> tuple[str, str] | None:
        direct = next((c for c in table["columns"] if c["kind"] == "number"
                       and re.search(r"(revenue|sales|amount|total_price|turnover|net_total|grand_total)", c["name"])), None)
        if direct:
            return _q(direct["name"]), direct["name"]
        qty = self._find_col(table, r"(quantity|qty|units)")
        price = next((c for c in table["columns"] if c["kind"] == "number" and re.search(r"price|rate|mrp", c["name"])), None)
        if qty and price:
            return f"{_q(qty['name'])} * {_q(price['name'])}", "revenue"
        return None

    @staticmethod
    def _first_measure(table: dict) -> dict | None:
        return next((c for c in table["columns"] if c["kind"] == "number" and not c["name"].endswith("id")), None)

    @staticmethod
    def _join_key(a: dict, b: dict) -> str | None:
        names_b = {c["name"] for c in b["columns"]}
        return next((c["name"] for c in a["columns"] if c["name"] in names_b and c["name"].endswith("id")), None)

    @staticmethod
    def _latest(table: dict, date_col: dict | None) -> date | None:
        if not date_col or not date_col.get("max"):
            return None
        try:
            return date.fromisoformat(str(date_col["max"])[:10])
        except ValueError:
            return None

    def _date_range(self, text: str, latest: date, assumptions: list[str]) -> tuple[date, date] | None:
        cur_month = _month_start(self.today)
        if re.search(r"(last|previous|pichhle|pichle|pichhla|pichla|guzre)\s+(month|mahine|mahina)", text):
            start = _add_months(cur_month, -1)
            if latest < start:
                start = _month_start(latest)
                assumptions.append(f"The data ends on {latest}, so 'last month' means {start:%B %Y}.")
            return start, _add_months(start, 1)
        if re.search(r"(this|is|current)\s+(month|mahine)", text):
            start = cur_month if latest >= cur_month else _month_start(latest)
            return start, _add_months(start, 1)
        year_m = re.search(r"\b(20\d{2})\b", text)
        if re.search(r"(last|previous|pichhle|pichle)\s+(year|saal|sal)", text):
            year = self.today.year - 1
            return date(year, 1, 1), date(year + 1, 1, 1)
        for word, num in sorted(MONTHS.items(), key=lambda kv: -len(kv[0])):
            if len(word) >= 3 and re.search(r"(?<![a-z])" + word + r"(?![a-z])", text):
                year = int(year_m.group(1)) if year_m else (latest.year if num <= latest.month else latest.year - 1)
                start = date(year, num, 1)
                return start, _add_months(start, 1)
        if year_m:
            y = int(year_m.group(1))
            return date(y, 1, 1), date(y + 1, 1, 1)
        if re.search(r"(this|is)\s+(year|saal)", text):
            y = self.today.year if latest.year >= self.today.year else latest.year
            return date(y, 1, 1), date(y + 1, 1, 1)
        return None
