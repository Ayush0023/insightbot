"""Prompts for the SQL agent. Each starts with a TASK: line (the fake LLM in tests uses it)."""

SYSTEM = (
    "You are InsightBot, a careful data analyst. You answer questions about the user's uploaded tables by writing "
    "DuckDB SQL. You never invent numbers: every number you mention must come from a query result. "
    "Users write in English, Hindi or Hinglish (Hindi in Latin letters, e.g. 'pichhle mahine sabse zyada sale')."
)

SQL_RULES = """Rules for the SQL:
- ONE read-only query: SELECT or WITH ... SELECT. Never INSERT, UPDATE, DELETE, CREATE, DROP, ATTACH, COPY, PRAGMA or SET.
- Use only the tables and columns listed in the schema. Wrap names in double quotes.
- For text filters use the exact values shown in the schema; if unsure, use ILIKE '%word%'.
- Revenue / sales amount: use a revenue/amount column if one exists, else quantity * price.
- Hinglish: "pichhle mahine" = last month, "is saal" = this year, "sabse zyada" = most/highest,
  "sabse kam" = least/lowest, "kitne/kitni" = how many, "ausat" = average, "har/wise" = group by.
- Relative dates ("last month", "this year") are relative to TODAY. If the data has no rows in that period,
  use the latest such period in the data and say so in "assumptions".
- For "which is the most / least ..." questions return the top 5 rows in order (the first row is the answer),
  so a chart can be drawn. For trends, group by month (strftime(date, '%Y-%m') AS month) and ORDER BY month.
- Give computed columns short snake_case aliases (e.g. total_revenue, avg_marks). Round averages to 2 decimals.
- Don't add LIMIT to aggregate queries that return few rows; for row listings use LIMIT 50."""


def write_sql_prompt(question: str, schema: str, today: str, latest: str | None, history: str) -> str:
    return f"""TASK: write_sql
Today's date: {today}
Latest date in the data: {latest or "no date columns"}

SCHEMA:
{schema}

{SQL_RULES}
{history}
QUESTION: {question}

Reply with JSON only:
{{"sql": "<one DuckDB SELECT query>",
  "assumptions": ["<short note for each guess you made, in the user's language; [] if none>"],
  "chart": "<bar | line | pie | kpi | scatter | table | auto>"}}"""


def fix_sql_prompt(question: str, schema: str, today: str, latest: str | None, bad_sql: str, problem: str,
                   tried: list[str]) -> str:
    earlier = "\n".join(f"- {s}" for s in tried[:-1]) if len(tried) > 1 else "none"
    return f"""TASK: fix_sql
Your SQL for the user's question did not work. Find the cause and write a corrected query.
Today's date: {today}
Latest date in the data: {latest or "no date columns"}

SCHEMA:
{schema}

{SQL_RULES}

QUESTION: {question}

SQL THAT FAILED:
{bad_sql}

PROBLEM:
{problem}

Earlier attempts (don't repeat them):
{earlier}

Reply with JSON only:
{{"sql": "<corrected DuckDB SELECT query>", "fix": "<one short sentence: what was wrong and what you changed>",
  "assumptions": ["<short notes; [] if none>"], "chart": "<bar | line | pie | kpi | scatter | table | auto>"}}"""


def explain_prompt(question: str, sql: str, table_text: str, row_count: int, assumptions: list[str],
                   hinglish: bool) -> str:
    lang = ("Write in Hinglish (Hindi in Latin letters, mixed with English words), like the user."
            if hinglish else "Write in the same language as the question (simple English if unsure).")
    notes = "; ".join(assumptions) if assumptions else "none"
    return f"""TASK: explain
Explain a query result to a non-technical user. {lang}
Use ONLY numbers that appear in the result below. Format money with the rupee sign and Indian commas
(e.g. ₹4,82,300) when the column is money. Never guess numbers that aren't there.

QUESTION: {question}
SQL: {sql}
RESULT ({row_count} rows{", first 30 shown" if row_count > 30 else ""}):
{table_text}
ASSUMPTIONS MADE: {notes}

Reply with JSON only:
{{"answer": "<1-2 sentences that directly answer the question, with the key number(s)>",
  "report": ["<2-4 short insights from the result, one sentence each>"],
  "followups": ["<3 short follow-up questions the user could ask next, same language>"]}}"""
