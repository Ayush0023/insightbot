import io

import pandas as pd
import pytest

from app.datasets import DatasetError, clean_columns, slugify


def test_clean_column_names():
    pairs = clean_columns(["Order ID", "Order ID", "Unit Price (₹)", "", None, "2024 Sales", "select", "Unnamed: 3"])
    names = [p[0] for p in pairs]
    assert names[:3] == ["order_id", "order_id_2", "unit_price"]
    assert names[3] == "col_4" and names[4] == "col_5"
    assert names[5] == "col_2024_sales" and names[6] == "select_" and names[7] == "col_8"
    assert slugify("Attendance %") == "attendance"


def test_messy_csv_types(store):
    csv = ("Name,Amount,Joined On,City\n"
           "Asha,\"₹1,200\",05/11/2026,Delhi\n"
           "Ravi,950,06/11/2026,Agra\n"
           ",,,\n"
           "Meena,\"2,10,000\",07/11/2026,\n")
    meta = store.create("people.csv", csv.encode("utf-8"))
    t = meta["tables"][0]
    kinds = {c["name"]: c["kind"] for c in t["columns"]}
    assert t["name"] == "people" and t["rows"] == 3
    assert kinds == {"name": "text", "amount": "number", "joined_on": "date", "city": "text"}
    con = store.connect(meta["id"])
    assert con.execute("SELECT SUM(amount) FROM people").fetchone()[0] == 212150
    # dd/mm/yyyy: 05/11/2026 is 5 November
    assert str(con.execute("SELECT MIN(joined_on) FROM people").fetchone()[0]) == "2026-11-05"


def test_semicolon_and_latin1_csv(store):
    raw = "Stadt;Umsatz\nMünchen;10\nKöln;20\n".encode("latin-1")
    meta = store.create("de.csv", raw)
    assert [c["name"] for c in meta["tables"][0]["columns"]] == ["stadt", "umsatz"]


def test_excel_multiple_sheets(store):
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        pd.DataFrame({"id": [1, 2], "name": ["a", "b"]}).to_excel(xw, sheet_name="Customers", index=False)
        pd.DataFrame({"id": [1, 1, 2], "total": [5, 6, 7]}).to_excel(xw, sheet_name="Orders 2026", index=False)
        pd.DataFrame().to_excel(xw, sheet_name="Empty", index=False)
    meta = store.create("shop.xlsx", buf.getvalue())
    assert [t["name"] for t in meta["tables"]] == ["customers", "orders_2026"]


@pytest.mark.parametrize("name,raw,msg", [
    ("old.xls", b"x", ".xls"),
    ("notes.pdf", b"x", ".csv"),
    ("empty.csv", b"", "valid CSV"),
    ("blank.csv", b"a,b\n,\n", "no data"),
])
def test_bad_files(store, name, raw, msg):
    with pytest.raises(DatasetError) as exc:
        store.create(name, raw)
    assert msg in str(exc.value)


def test_profile_and_samples(sales):
    t = sales["tables"][0]
    cols = {c["name"]: c for c in t["columns"]}
    assert t["rows"] == 1248
    assert cols["order_date"]["min"] == "2026-01-01" and cols["order_date"]["max"] == "2026-11-30"
    assert "Delhi" in cols["city"]["top_values"]
    assert cols["product_name"]["original"] == "Product Name"


def test_list_get_rename_delete(store, sales, students):
    assert {m["id"] for m in store.list()} == {sales["id"], students["id"]}
    assert store.rename(sales["id"], "My sales")["name"] == "My sales"
    store.delete(students["id"])
    with pytest.raises(KeyError):
        store.get(students["id"])
    with pytest.raises(KeyError):
        store.get("../../etc")
