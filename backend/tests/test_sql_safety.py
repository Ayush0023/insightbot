import duckdb
import pytest

from app.sql_safety import UnsafeSQL, check_sql, run_query, strip_sql

T = {"sales"}


@pytest.mark.parametrize("sql", [
    "SELECT * FROM sales",
    "select city, sum(quantity) from sales group by 1 order by 2 desc limit 5",
    "WITH t AS (SELECT * FROM sales) SELECT COUNT(*) FROM t",
    "SELECT a FROM sales UNION ALL SELECT b FROM sales",
    "SELECT strftime(order_date, '%Y-%m') AS month FROM sales",
    "SELECT * FROM sales s JOIN sales t ON s.id = t.id",
    "SELECT * FROM (SELECT * FROM sales) x",
])
def test_allows_read_queries(sql):
    assert check_sql(sql, T)


@pytest.mark.parametrize("sql,word", [
    ("DROP TABLE sales", "DROP"),
    ("DELETE FROM sales", "DELETE"),
    ("UPDATE sales SET a = 1", "UPDATE"),
    ("INSERT INTO sales VALUES (1)", "INSERT"),
    ("CREATE TABLE x AS SELECT 1", "CREATE"),
    ("SELECT 1; DROP TABLE sales", "one SQL statement"),
    ("PRAGMA table_info(sales)", "PRAGMA"),
    ("SELECT * FROM read_csv('/etc/passwd')", "Table functions"),
    ("SELECT getenv('HOME')", "getenv"),
    ("SELECT * FROM secrets", "does not exist"),
    ("SELECT * FROM 'other.csv'", "does not exist"),
    ("SELECT * FROM main.sales", "plain table name"),
    ("", "empty"),
    ("SELEC * FROM sales", "syntax error"),
])
def test_blocks_unsafe_queries(sql, word):
    with pytest.raises(UnsafeSQL) as exc:
        check_sql(sql, T)
    assert word.lower() in str(exc.value).lower()


def test_strip_sql_from_model_answer():
    assert strip_sql("```sql\nSELECT 1;\n```") == "SELECT 1"
    assert strip_sql("Here is the query: SELECT a FROM t;") == "SELECT a FROM t"
    assert strip_sql("WITH x AS (SELECT 1) SELECT * FROM x") == "WITH x AS (SELECT 1) SELECT * FROM x"


def test_connection_itself_is_read_only(store, sales):
    """Even if a query got past check_sql, the database refuses writes and file access."""
    con = store.connect(sales["id"])
    for sql in ("DROP TABLE sales_2026", "SELECT * FROM read_csv('/etc/hosts')", "SET enable_external_access = true",
                "COPY sales_2026 TO 'out.csv'"):
        with pytest.raises(duckdb.Error):
            con.execute(sql)
    assert con.execute("SELECT COUNT(*) FROM sales_2026").fetchone()[0] == 1248


def test_run_query_json_and_truncation(store, sales):
    con = store.connect(sales["id"])
    res = run_query(con, "SELECT order_date, unit_price * 1.5 AS p, city FROM sales_2026 ORDER BY order_id", max_rows=10)
    assert res["row_count"] == 10 and res["truncated"] is True
    assert [c["kind"] for c in res["columns"]] == ["date", "number", "text"]
    assert res["rows"][0][0] == "2026-01-01"


def test_run_query_timeout():
    con = duckdb.connect()
    with pytest.raises(TimeoutError):
        run_query(con, "SELECT COUNT(*) FROM range(100000000) a, range(100000) b WHERE a.range * b.range = 7",
                  timeout=0.3)
