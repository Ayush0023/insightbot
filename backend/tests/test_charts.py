from app.charts import choose_chart


def res(cols, rows):
    return {"columns": [{"name": n, "kind": k} for n, k in cols], "rows": rows}


def test_kpi_for_single_number():
    assert choose_chart(res([("total", "number")], [[10]]))["type"] == "kpi"


def test_line_for_months():
    c = choose_chart(res([("month", "text"), ("revenue", "number")], [["2026-01", 1], ["2026-02", 2]]))
    assert c == {"type": "line", "x": "month", "y": ["revenue"], "series": None}


def test_bar_and_pie():
    r = res([("city", "text"), ("revenue", "number")], [["Delhi", 5], ["Agra", 3], ["Pune", 2]])
    assert choose_chart(r)["type"] == "bar"
    assert choose_chart(r, "city wise share of revenue")["type"] == "pie"
    assert choose_chart(r, suggested="pie")["type"] == "pie"
    assert choose_chart(r, suggested="scatter")["type"] == "bar"  # not possible for this shape


def test_horizontal_bar_for_many_rows():
    rows = [[f"Product {i}", i] for i in range(12)]
    assert choose_chart(res([("product", "text"), ("units", "number")], rows))["horizontal"] is True


def test_scatter_and_table_and_none():
    assert choose_chart(res([("marks", "number"), ("attendance", "number")], [[1, 2], [3, 4]]))["type"] == "scatter"
    assert choose_chart(res([("a", "text"), ("b", "text")], [["x", "y"], ["z", "w"]]))["type"] == "table"
    assert choose_chart(res([("a", "number")], []))["type"] == "none"
