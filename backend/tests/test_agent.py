"""The LangGraph SQL agent: write -> check -> run -> explain, with self-correction."""
from app.agent.graph import SQLAgent
from app.llm import LLMError
from app.llm.fake import FakeLLM, OfflineProvider
from tests.conftest import TODAY

GOOD = "SELECT city, SUM(quantity * unit_price) AS revenue FROM sales_2026 GROUP BY city ORDER BY revenue DESC LIMIT 5"
EXPLAIN = {"answer": "Delhi is on top.", "report": ["Delhi leads."], "followups": ["Monthly trend?"]}


def agent(store, meta, llm, **kw):
    return SQLAgent(llm, store.connect(meta["id"]), today=TODAY, **kw)


def test_offline_mode_uses_rules(store, sales):
    out = agent(store, sales, OfflineProvider()).ask("City wise total sales", sales)
    assert out["status"] == "ok" and out["mode"] == "rules" and out["provider"] == "offline"
    assert [s["key"] for s in out["steps"]] == ["write", "check", "run", "explain"]
    assert out["answer"] and out["chart"]["type"] in {"bar", "pie"}


def test_ai_happy_path(store, sales):
    llm = FakeLLM({"write_sql": [{"sql": GOOD, "assumptions": ["Sales = quantity x price"], "chart": "bar"}],
                   "explain": [EXPLAIN]})
    out = agent(store, sales, llm).ask("Which city sells the most?", sales)
    assert out["status"] == "ok" and out["mode"] == "ai" and out["attempts"] == 0
    assert out["answer"] == "Delhi is on top." and out["chart"]["type"] == "bar"
    assert out["result"]["row_count"] == 5
    assert llm.tasks() == ["write_sql", "explain"]
    assert "Today's date: 2026-12-15" in llm.calls[0]["prompt"]


def test_self_corrects_wrong_column(store, sales):
    llm = FakeLLM({"write_sql": [{"sql": "SELECT product, SUM(quantity) FROM sales_2026 GROUP BY product"}],
                   "fix_sql": [{"sql": "SELECT product_name, SUM(quantity) AS units FROM sales_2026 GROUP BY 1",
                                "fix": "Column is product_name"}],
                   "explain": [EXPLAIN]})
    out = agent(store, sales, llm).ask("units per product", sales)
    assert out["status"] == "ok" and out["attempts"] == 1
    fix = [s for s in out["steps"] if s["key"] == "fix"][0]
    assert "product_name" in fix["sql"] and "product" in fix["problem"]
    assert "Referenced column" in llm.calls[1]["prompt"] or "product" in llm.calls[1]["prompt"]
    assert llm.tasks() == ["write_sql", "fix_sql", "explain"]


def test_self_corrects_unsafe_sql(store, sales):
    llm = FakeLLM({"write_sql": [{"sql": "DELETE FROM sales_2026"}],
                   "fix_sql": [{"sql": "SELECT COUNT(*) AS n FROM sales_2026"}], "explain": [EXPLAIN]})
    out = agent(store, sales, llm).ask("how many orders", sales)
    assert out["status"] == "ok" and out["result"]["rows"][0][0] == 1248
    assert out["steps"][1]["status"] == "error"  # safety check caught it


def test_empty_result_retried_once(store, sales):
    llm = FakeLLM({"write_sql": [{"sql": "SELECT * FROM sales_2026 WHERE city = 'delhi'"}],
                   "fix_sql": [{"sql": "SELECT * FROM sales_2026 WHERE city = 'nowhere'"}],
                   "explain": [EXPLAIN]})
    out = agent(store, sales, llm).ask("orders from nowhere", sales)
    # first query returns 0 rows -> one retry; retry also empty -> accepted as a real "no data" answer
    assert out["status"] == "ok" and out["attempts"] == 1 and out["result"]["row_count"] == 0
    assert llm.tasks() == ["write_sql", "fix_sql"]  # no AI explain for empty results
    assert out["answer"]


def test_gives_up_after_max_attempts(store, sales):
    llm = FakeLLM({"write_sql": [{"sql": "SELECT nope FROM sales_2026"}],
                   "fix_sql": [{"sql": "SELECT still_nope FROM sales_2026"}]})
    out = agent(store, sales, llm, max_fix_attempts=2).ask("x", sales)
    assert out["status"] == "error" and out["attempts"] == 2
    assert "still_nope" in out["error"]["message"] and out["error"]["hint"]
    assert llm.tasks() == ["write_sql", "fix_sql", "fix_sql"]


def test_llm_failure_falls_back_to_rules(store, sales):
    def boom(task, prompt):
        raise LLMError("gemini", "rate_limit", "Gemini rate limit", "Wait a minute.")

    out = agent(store, sales, FakeLLM(responder=boom)).ask("Kitne orders hain?", sales)
    assert out["status"] == "ok" and out["mode"] == "rules"
    assert out["notes"] and "rate limit" in out["notes"][0]
    assert out["steps"][0]["status"] == "warning"


def test_explain_failure_uses_offline_text(store, sales):
    def responder(task, prompt):
        if task == "write_sql":
            return {"sql": GOOD}
        raise LLMError("fake", "bad_json", "bad json")

    out = agent(store, sales, FakeLLM(responder=responder)).ask("top cities", sales)
    assert out["status"] == "ok" and out["answer"]


def test_history_goes_into_prompt(store, sales):
    llm = FakeLLM({"write_sql": [{"sql": GOOD}], "explain": [EXPLAIN]})
    agent(store, sales, llm).ask("and for Agra?", sales,
                                 history=[{"question": "Delhi sales", "sql": "SELECT 1"}])
    assert "Delhi sales" in llm.calls[0]["prompt"]


def test_unanswerable_offline(store, sales):
    out = agent(store, sales, OfflineProvider()).ask("hello there", sales)
    assert out["status"] == "error" and out["error"]["message"]
