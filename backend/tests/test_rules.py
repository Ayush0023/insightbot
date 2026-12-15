"""The offline rules writer (used when no AI key is set) must give sensible SQL for everyday questions."""
import pytest

from app.rules_sql import RuleSQLWriter, RulesError, is_hinglish
from app.sql_safety import check_sql, run_query
from app.schema_text import table_names
from tests.conftest import TODAY


def ask(store, meta, q):
    con = store.connect(meta["id"])
    out = RuleSQLWriter(meta, con, today=TODAY).write(q)
    sql = check_sql(out["sql"], table_names(meta))  # rules output must always pass the safety check
    return out, run_query(con, sql)


def test_hinglish_detection():
    assert is_hinglish("pichhle mahine sabse zyada kis product ki sale hui")
    assert not is_hinglish("Which city has the highest sales?")


def test_last_month_top_product(store, sales):
    out, res = ask(store, sales, "Pichhle mahine sabse zyada kis product ki sale hui?")
    assert "2026-11-01" in out["sql"] and "LIMIT 5" in out["sql"]
    assert res["rows"][0][0] == "Wireless Earbuds"
    assert res["columns"][1]["name"] == "revenue"


@pytest.mark.parametrize("q,first", [
    ("Kitne orders hain?", 1248),
    ("UPI se kitne orders aaye?", 765),
])
def test_counts(store, sales, q, first):
    _, res = ask(store, sales, q)
    assert res["rows"][0][0] == first


def test_city_wise_and_trend(store, sales):
    _, res = ask(store, sales, "City wise total sales")
    assert res["row_count"] == len({r for r in sales["tables"][0]["columns"][4]["top_values"]})
    out, res = ask(store, sales, "Monthly sale trend dikhao")
    assert "%Y-%m" in out["sql"] and res["row_count"] == 11


def test_numeric_filter_count_distinct(store, students):
    out, res = ask(store, students, "Kitne students ke marks 90 se zyada hain?")
    assert "COUNT(DISTINCT" in out["sql"] and "> 90" in out["sql"]
    assert res["row_count"] == 1


def test_join_across_sheets(store, hr):
    out, res = ask(store, hr, "Department wise average salary")
    assert "JOIN" in out["sql"]
    assert res["row_count"] == 5
    out, res = ask(store, hr, "Engineering department mein kitne employees hain?")
    assert "'Engineering'" in out["sql"] and res["rows"][0][0] == 40


def test_gibberish_raises(store, sales):
    with pytest.raises(RulesError):
        RuleSQLWriter(sales, store.connect(sales["id"]), today=TODAY).write("hello there")
