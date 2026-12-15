from app.llm import set_llm_override
from app.llm.fake import FakeLLM


def test_health_and_llm_status(client):
    assert client.get("/api/health").json()["status"] == "ok"
    st = client.get("/api/llm/status").json()
    assert st["provider"] == "offline" and st["available"] is False


def test_samples_load_once(client):
    keys = [s["key"] for s in client.get("/api/samples").json()]
    assert keys == ["sales", "students", "hr"]
    a = client.post("/api/samples/sales").json()
    b = client.post("/api/samples/sales").json()
    assert a["id"] == b["id"] and a["suggestions"] and a["questions"] == 0
    assert client.post("/api/samples/nope").status_code == 404


def test_upload_preview_rename_delete(client):
    csv = b"Name,Score\nAsha,10\nRavi,20\n"
    r = client.post("/api/datasets", files={"file": ("scores.csv", csv, "text/csv")})
    assert r.status_code == 201
    ds = r.json()
    p = client.get(f"/api/datasets/{ds['id']}/preview").json()
    assert p["rows"] == [["Asha", 10], ["Ravi", 20]] and p["total_rows"] == 2
    assert client.patch(f"/api/datasets/{ds['id']}", json={"name": "Scores"}).json()["name"] == "Scores"
    assert client.delete(f"/api/datasets/{ds['id']}").status_code == 204
    assert client.get(f"/api/datasets/{ds['id']}").status_code == 404


def test_bad_upload(client):
    r = client.post("/api/datasets", files={"file": ("x.pdf", b"%PDF", "application/pdf")})
    assert r.status_code == 400 and ".csv" in r.json()["detail"]


def test_ask_offline_then_cells(client):
    ds = client.post("/api/samples/sales").json()
    cell = client.post("/api/ask", json={"dataset_id": ds["id"], "question": "City wise total sales"}).json()
    assert cell["status"] == "ok" and cell["mode"] == "rules" and cell["id"]
    cells = client.get(f"/api/datasets/{ds['id']}/cells").json()
    assert [c["id"] for c in cells] == [cell["id"]]
    assert client.patch(f"/api/cells/{cell['id']}", json={"pinned": True}).json()["pinned"] is True
    csv = client.get(f"/api/cells/{cell['id']}/csv")
    assert csv.status_code == 200 and csv.content.startswith(b"\xef\xbb\xbf") and b"city" in csv.content
    again = client.post(f"/api/cells/{cell['id']}/rerun").json()
    assert again["id"] == cell["id"] and again["status"] == "ok"
    assert client.delete(f"/api/cells/{cell['id']}").status_code == 204
    assert client.get(f"/api/datasets/{ds['id']}/cells").json() == []


def test_ask_with_ai_self_correction(client):
    ds = client.post("/api/samples/sales").json()
    set_llm_override(FakeLLM({
        "write_sql": [{"sql": "SELECT product, COUNT(*) FROM sales_2026 GROUP BY 1"}],
        "fix_sql": [{"sql": "SELECT product_name, COUNT(*) AS orders FROM sales_2026 GROUP BY 1 ORDER BY 2 DESC",
                     "fix": "Used product_name"}],
        "explain": [{"answer": "Earbuds lead.", "report": [], "followups": []}],
    }))
    cell = client.post("/api/ask", json={"dataset_id": ds["id"], "question": "orders per product"}).json()
    assert cell["status"] == "ok" and cell["attempts"] == 1 and cell["answer"] == "Earbuds lead."
    assert any(s["key"] == "fix" for s in cell["steps"])


def test_custom_sql(client):
    ds = client.post("/api/samples/students").json()
    ok = client.post("/api/sql", json={"dataset_id": ds["id"], "sql": "SELECT COUNT(*) AS n FROM students_marks"})
    assert ok.status_code == 200 and ok.json()["result"]["rows"] == [[420]] and ok.json()["mode"] == "manual"
    bad = client.post("/api/sql", json={"dataset_id": ds["id"], "sql": "DROP TABLE students_marks"})
    assert bad.status_code == 400 and "DROP" in bad.json()["detail"]
    err = client.post("/api/sql", json={"dataset_id": ds["id"], "sql": "SELECT nope FROM students_marks"})
    assert err.status_code == 400


def test_missing_things_404(client):
    assert client.post("/api/ask", json={"dataset_id": "abc", "question": "hi"}).status_code == 404
    assert client.get("/api/cells/zzz/csv").status_code == 404


def test_each_visitor_sees_only_their_own_data(client):
    a, b = {"X-Visitor-Id": "visitor-aaaa1111"}, {"X-Visitor-Id": "visitor-bbbb2222"}
    csv = b"Name,Score\nAsha,10\nRavi,20\n"
    ds = client.post("/api/datasets", files={"file": ("scores.csv", csv, "text/csv")}, headers=a).json()
    assert [d["id"] for d in client.get("/api/datasets", headers=a).json()] == [ds["id"]]
    assert client.get("/api/datasets", headers=b).json() == []
    for r in (client.get(f"/api/datasets/{ds['id']}", headers=b),
              client.get(f"/api/datasets/{ds['id']}/preview", headers=b),
              client.patch(f"/api/datasets/{ds['id']}", json={"name": "x"}, headers=b),
              client.delete(f"/api/datasets/{ds['id']}", headers=b),
              client.get(f"/api/datasets/{ds['id']}/cells", headers=b),
              client.post("/api/ask", json={"dataset_id": ds["id"], "question": "total score"}, headers=b)):
        assert r.status_code == 404
    cell = client.post("/api/ask", json={"dataset_id": ds["id"], "question": "total score"}, headers=a).json()
    assert client.delete(f"/api/cells/{cell['id']}", headers=b).status_code == 404
    # Each visitor gets their own copy of a sample.
    sa = client.post("/api/samples/sales", headers=a).json()
    sb = client.post("/api/samples/sales", headers=b).json()
    assert sa["id"] != sb["id"]
    assert client.get("/api/datasets", headers=a).status_code == 200


def test_bad_visitor_id_is_rejected(client):
    assert client.get("/api/datasets", headers={"X-Visitor-Id": "bad id!"}).status_code == 400
