"""Read-only SQL: check a query before it runs, then run it with a time limit.

Two layers of protection:
1. `check_sql` parses the query (sqlglot, DuckDB dialect) and allows only ONE read query
   (SELECT / WITH / UNION) on the dataset's own tables. No INSERT, UPDATE, DELETE, CREATE,
   DROP, ATTACH, COPY, PRAGMA, SET, and no file-reading functions like read_csv().
2. The DuckDB connection itself is read-only with external access off (see datasets.py),
   so even a query that slipped past step 1 could not change data or read files.
"""
from __future__ import annotations

import datetime as dt
import decimal
import math
import re
import threading
import time
import uuid

import duckdb
import sqlglot
from sqlglot import exp

BLOCKED_FUNCTIONS = {
    "read_csv", "read_csv_auto", "read_parquet", "parquet_scan", "read_json", "read_json_auto", "read_ndjson",
    "read_text", "read_blob", "glob", "sniff_csv", "read_xlsx", "st_read", "query", "query_table", "getenv",
    "current_setting", "duckdb_settings", "duckdb_extensions", "duckdb_secrets", "load_extension", "pragma",
    "duckdb_databases", "iceberg_scan", "delta_scan", "postgres_scan", "sqlite_scan", "mysql_scan",
}
BLOCKED_NODES = tuple(t for t in (
    getattr(exp, n, None) for n in (
        "Insert", "Update", "Delete", "Create", "Drop", "Alter", "Command", "Pragma", "Set", "Use", "Copy",
        "Attach", "Detach", "Merge", "TruncateTable", "Transaction", "Commit", "Rollback", "Grant", "Describe",
        "LoadData", "Export",
    )
) if t is not None)


class UnsafeSQL(Exception):
    """The query is not allowed. The message is shown to the user and fed back to the agent."""


_STATEMENT_WORDS = re.compile(
    r"^\s*(create|insert|update|delete|drop|alter|copy|attach|detach|pragma|set|export|import|install|load|call|"
    r"replace|merge|truncate|explain|describe|show|use|vacuum|checkpoint|grant|summarize|pivot|unpivot|from|table|values|with|select)\b",
    re.IGNORECASE)


def strip_sql(text: str) -> str:
    """Take SQL out of a model answer: drop ```sql fences, trailing semicolons and extra words."""
    t = text.strip()
    fence = re.search(r"```(?:sql|duckdb)?\s*(.*?)```", t, re.DOTALL | re.IGNORECASE)
    if fence:
        t = fence.group(1).strip()
    m = re.search(r"\b(WITH|SELECT)\b", t, re.IGNORECASE)
    if m and m.start() > 0:
        prefix = t[: m.start()].strip()
        # Drop chatty words like "Here is the query:" but never a SQL keyword such as CREATE ... AS SELECT,
        # so a write statement can't be turned into a harmless-looking SELECT and slip through.
        if not prefix.startswith("(") and not _STATEMENT_WORDS.match(prefix):
            t = t[m.start():]
    return t.strip().rstrip(";").strip()


def check_sql(sql: str, allowed_tables: set[str]) -> str:
    """Return the cleaned SQL if it is a single safe read query, else raise UnsafeSQL."""
    sql = strip_sql(sql)
    if not sql:
        raise UnsafeSQL("The query is empty.")
    try:
        statements = [s for s in sqlglot.parse(sql, read="duckdb") if s is not None]
    except sqlglot.errors.ParseError as exc:
        first = str(exc).splitlines()[0]
        raise UnsafeSQL(f"SQL syntax error: {first}") from exc
    if len(statements) != 1:
        raise UnsafeSQL("Only one SQL statement is allowed at a time.")
    tree = statements[0]
    if not isinstance(tree, exp.Query):
        raise UnsafeSQL(f"Only read queries (SELECT) are allowed, not {tree.key.upper()}.")
    allowed = {t.lower() for t in allowed_tables}
    cte_names = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    for node in tree.walk():
        if BLOCKED_NODES and isinstance(node, BLOCKED_NODES):
            raise UnsafeSQL(f"{node.key.upper()} is not allowed. InsightBot only reads your data.")
        if isinstance(node, exp.Func):
            fname = (node.sql_name() if not isinstance(node, exp.Anonymous) else node.name).lower()
            if fname in BLOCKED_FUNCTIONS or fname.startswith(("read_", "duckdb_", "pg_")):
                raise UnsafeSQL(f"The function {fname}() is not allowed.")
        if isinstance(node, exp.Table):
            if isinstance(node.this, exp.Func) or not node.name:
                raise UnsafeSQL("Table functions are not allowed; query the uploaded tables only.")
            name = node.name.lower()
            if node.args.get("db") or node.args.get("catalog"):
                raise UnsafeSQL(f"Use the plain table name, not '{node.sql()}'.")
            if name not in allowed and name not in cte_names:
                options = ", ".join(sorted(allowed_tables))
                raise UnsafeSQL(f'Table "{node.name}" does not exist. Available tables: {options}.')
    return sql


def _json_value(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, float):
        if math.isnan(v) or math.isinf(v):
            return None
        return int(v) if v.is_integer() and abs(v) < 1e15 else round(v, 6)
    if isinstance(v, decimal.Decimal):
        f = float(v)
        return int(f) if f.is_integer() and abs(f) < 1e15 else round(f, 6)
    if isinstance(v, (int, str)):
        return v
    if isinstance(v, dt.datetime):
        return v.date().isoformat() if v.time() == dt.time() else v.isoformat(sep=" ", timespec="seconds")
    if isinstance(v, (dt.date, dt.time)):
        return v.isoformat()
    if isinstance(v, dt.timedelta):
        return str(v)
    if isinstance(v, uuid.UUID):
        return str(v)
    if isinstance(v, (list, tuple)):
        return [_json_value(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _json_value(x) for k, x in v.items()}
    return str(v)


def _kind(type_name: str) -> str:
    d = str(type_name).upper()
    if any(t in d for t in ("INT", "DOUBLE", "FLOAT", "DECIMAL", "REAL", "NUMERIC")):
        return "number"
    if "TIMESTAMP" in d or d.startswith("DATE"):
        return "date"
    if "BOOL" in d:
        return "bool"
    return "text"


def run_query(con: duckdb.DuckDBPyConnection, sql: str, max_rows: int = 500, timeout: float = 10.0) -> dict:
    """Run a (checked) query. Returns columns with kinds, JSON-safe rows, row count and time taken."""
    timer = threading.Timer(timeout, con.interrupt)
    started = time.perf_counter()
    timer.start()
    try:
        cur = con.execute(sql)
        rows = cur.fetchmany(max_rows + 1)
        description = cur.description or []
    except duckdb.InterruptException as exc:
        raise TimeoutError(f"The query took longer than {timeout:.0f}s and was stopped.") from exc
    finally:
        timer.cancel()
    elapsed = round((time.perf_counter() - started) * 1000)
    truncated = len(rows) > max_rows
    rows = rows[:max_rows]
    columns = [{"name": d[0], "type": str(d[1]), "kind": _kind(d[1])} for d in description]
    return {
        "columns": columns,
        "rows": [[_json_value(v) for v in r] for r in rows],
        "row_count": len(rows),
        "truncated": truncated,
        "ms": elapsed,
    }
