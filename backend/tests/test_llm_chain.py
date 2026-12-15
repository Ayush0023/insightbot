"""The AI chain: Groq (if keyed) -> Pollinations (free) -> offline rules, per request, never crashing."""
import httpx
import pytest

from app.agent.graph import SQLAgent
from app.config import Settings
from app.llm import ChainProvider, FakeLLM, LLMError, build_llm, resolve_chain
from app.llm import _http
from app.llm.pollinations import KEYED_URL, PUBLIC_URL, PollinationsProvider
from tests.conftest import TODAY

GOOD = "SELECT city, SUM(quantity * unit_price) AS revenue FROM sales_2026 GROUP BY city ORDER BY revenue DESC LIMIT 5"


def _resp(status, payload, url="https://x.test/"):
    return httpx.Response(status, json=payload, request=httpx.Request("POST", url))


def _ok(text):
    return _resp(200, {"choices": [{"message": {"content": text}}]})


@pytest.fixture
def calls(monkeypatch):
    queue: list = []
    seen: list = []

    def fake(url, **kw):
        seen.append({"url": url, **kw})
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(_http.httpx, "post", fake)
    monkeypatch.setattr(_http.time, "sleep", lambda s: None)
    return queue, seen


def test_auto_chain_order():
    assert resolve_chain(Settings(llm_provider="auto")) == ["pollinations"]
    assert resolve_chain(Settings(llm_provider="auto", groq_api_key="g")) == ["groq", "pollinations"]
    assert resolve_chain(Settings(llm_provider="auto", pollinations_enabled=False)) == []
    assert build_llm(Settings(llm_provider="auto", pollinations_enabled=False)).available is False
    chain = build_llm(Settings(llm_provider="auto", groq_api_key="g"))
    assert isinstance(chain, ChainProvider) and [p.name for p in chain.providers] == ["groq", "pollinations"]


def test_default_is_auto(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    s = Settings(_env_file=None)
    assert s.llm_provider == "auto" and resolve_chain(s) == ["pollinations"]


def test_pollinations_endpoints(calls):
    queue, seen = calls
    queue += [_ok("pong"), _ok("pong")]
    assert PollinationsProvider().generate("hi") == "pong"
    assert seen[0]["url"] == PUBLIC_URL and "Authorization" not in seen[0]["headers"]
    PollinationsProvider("pk").generate("hi")
    assert seen[1]["url"] == KEYED_URL and seen[1]["headers"]["Authorization"] == "Bearer pk"


@pytest.mark.parametrize("item", [_resp(429, {"error": "busy"}), _resp(502, {"error": "x"}), _ok(""),
                                  httpx.ReadTimeout("slow"), httpx.ConnectError("down"), httpx.ReadError("cut")])
def test_pollinations_errors_become_llm_errors(calls, item):
    queue, _ = calls
    queue.append(item)
    with pytest.raises(LLMError):
        PollinationsProvider().generate("hi")


def test_groq_failure_falls_to_pollinations_and_cools_down(calls):
    queue, seen = calls
    queue += [_resp(401, {"error": {"message": "Invalid API Key"}}), _ok('{"sql": "SELECT 1"}')]
    chain = build_llm(Settings(llm_provider="auto", groq_api_key="bad"))
    assert chain.generate_json("hi") == {"sql": "SELECT 1"} and chain.last_used == "pollinations"
    queue.append(_ok("again"))
    assert chain.generate("hi") == "again" and len(seen) == 3  # Groq skipped during cooldown


def test_all_fail_then_recover(calls):
    queue, seen = calls
    queue.append(httpx.ReadTimeout("slow"))
    now = [0.0]
    chain = ChainProvider([PollinationsProvider()], cooldown_seconds=60, clock=lambda: now[0])
    with pytest.raises(LLMError):
        chain.generate("hi")
    with pytest.raises(LLMError) as exc:
        chain.generate("hi")
    assert exc.value.code == "cooldown" and len(seen) == 1
    now[0] = 61
    queue.append(_ok("back"))
    assert chain.generate("hi") == "back"


def test_unexpected_exception_is_contained():
    class Broken(FakeLLM):
        name = "broken"

        def generate(self, *a, **k):
            raise RuntimeError("bug")

    good = FakeLLM({"ping": ["pong"]})
    assert ChainProvider([Broken(), good]).generate("TASK: ping") == "pong"


def test_agent_answers_offline_when_every_provider_fails(calls, store, sales):
    queue, _ = calls
    queue += [httpx.ConnectError("down")] * 10
    chain = build_llm(Settings(llm_provider="auto", groq_api_key="g"))
    out = SQLAgent(chain, store.connect(sales["id"]), today=TODAY).ask("City wise total sales", sales)
    assert out["status"] == "ok" and out["mode"] == "rules" and out["notes"]


def test_agent_reports_which_provider_answered(store, sales):
    class Down(FakeLLM):
        name = "groq"

        def generate(self, *a, **k):
            raise LLMError("groq", "rate_limited", "429")

    up = FakeLLM({"write_sql": [{"sql": GOOD}], "explain": [{"answer": "Delhi.", "report": [], "followups": []}]})
    up.name = "pollinations"
    out = SQLAgent(ChainProvider([Down(), up]), store.connect(sales["id"]), today=TODAY).ask("top cities", sales)
    assert out["status"] == "ok" and out["mode"] == "ai" and out["provider"] == "pollinations"


def test_fix_falls_back_to_rules_when_ai_goes_down(store, sales):
    def responder(task, prompt):
        if task == "write_sql":
            return {"sql": "SELECT nope FROM sales_2026"}
        raise LLMError("pollinations", "rate_limited", "busy")

    out = SQLAgent(FakeLLM(responder=responder), store.connect(sales["id"]), today=TODAY).ask(
        "City wise total sales", sales)
    assert out["status"] == "ok" and out["mode"] == "rules"
    assert any(s["key"] == "fix" and s["status"] == "warning" for s in out["steps"])
