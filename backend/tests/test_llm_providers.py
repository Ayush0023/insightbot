import httpx
import pytest

from app.config import Settings
from app.llm import LLMError, build_llm, parse_json
from app.llm import _http
from app.llm.gemini import GeminiProvider, pick_chat_model
from app.llm.groq import GroqProvider
from app.llm.ollama import OllamaProvider


def _resp(status, payload, url="https://x.test/"):
    return httpx.Response(status, json=payload, request=httpx.Request("POST", url))


@pytest.fixture
def calls(monkeypatch):
    """Queue fake HTTP answers for httpx.post / httpx.get."""
    queue: list = []
    seen: list = []

    def fake(url, **kw):
        seen.append({"url": url, **kw})
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(_http.httpx, "post", fake)
    monkeypatch.setattr(httpx, "get", fake)
    monkeypatch.setattr(_http.time, "sleep", lambda s: None)
    return queue, seen


GEMINI_OK = {"candidates": [{"content": {"parts": [{"text": "pong"}]}, "finishReason": "STOP"}]}


def test_gemini_success_and_key_not_in_url(calls):
    queue, seen = calls
    queue.append(_resp(200, GEMINI_OK))
    llm = GeminiProvider("secret-key", model="gemini-test")
    assert llm.generate("hi", system="sys") == "pong"
    assert "secret-key" not in seen[0]["url"]
    assert seen[0]["headers"]["x-goog-api-key"] == "secret-key"
    assert seen[0]["json"]["systemInstruction"]["parts"][0]["text"] == "sys"


@pytest.mark.parametrize("status,body,code", [
    (400, {"error": {"code": 400, "status": "INVALID_ARGUMENT", "message": "API key not valid. Please pass a valid API key."}}, "invalid_key"),
    (403, {"error": {"status": "PERMISSION_DENIED", "message": "denied"}}, "permission"),
    (404, {"error": {"status": "NOT_FOUND", "message": "models/gemini-old is not found"}}, "model_not_found"),
    (400, {"error": {"status": "FAILED_PRECONDITION", "message": "User location is not supported for the API use."}}, "region"),
])
def test_gemini_errors_are_explained(calls, status, body, code):
    queue, _ = calls
    queue.append(_resp(status, body))
    with pytest.raises(LLMError) as exc:
        GeminiProvider("k", model="gemini-old").generate("hi")
    assert exc.value.code == code
    assert exc.value.hint


def test_gemini_retries_then_reports_rate_limit(calls):
    queue, seen = calls
    queue.extend([_resp(429, {"error": {"status": "RESOURCE_EXHAUSTED", "message": "quota"}})] * 3)
    with pytest.raises(LLMError) as exc:
        GeminiProvider("k", model="m").generate("hi")
    assert exc.value.code == "rate_limited" and len(seen) == 3


def test_gemini_retry_recovers(calls):
    queue, _ = calls
    queue.extend([_resp(503, {"error": {"message": "busy"}}), _resp(200, GEMINI_OK)])
    assert GeminiProvider("k", model="m").generate("hi") == "pong"


def test_gemini_auto_picks_model(calls):
    queue, seen = calls
    queue.append(_resp(200, {"models": [
        {"name": "models/gemini-2.0-flash", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-2.5-flash", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-3.0-flash-preview", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-2.5-pro", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-embedding-001", "supportedGenerationMethods": ["embedContent"]},
    ]}))
    queue.append(_resp(200, GEMINI_OK))
    llm = GeminiProvider("k")
    llm.generate("hi")
    assert llm.model == "gemini-2.5-flash"
    assert seen[1]["url"].endswith("/models/gemini-2.5-flash:generateContent")


def test_pick_chat_model_fallback():
    assert pick_chat_model([]) == "gemini-2.5-flash"


def test_gemini_blocked_and_empty(calls):
    queue, _ = calls
    queue.append(_resp(200, {"promptFeedback": {"blockReason": "SAFETY"}}))
    with pytest.raises(LLMError) as exc:
        GeminiProvider("k", model="m").generate("hi")
    assert exc.value.code == "blocked"
    queue.append(_resp(200, {"candidates": [{"content": {"parts": []}, "finishReason": "MAX_TOKENS"}]}))
    with pytest.raises(LLMError) as exc:
        GeminiProvider("k", model="m").generate("hi")
    assert exc.value.code == "empty"


def test_missing_keys():
    with pytest.raises(LLMError) as exc:
        GeminiProvider("")
    assert exc.value.code == "missing_key" and "aistudio" in exc.value.hint
    with pytest.raises(LLMError):
        GroqProvider("")


def test_groq(calls):
    queue, seen = calls
    queue.append(_resp(200, {"choices": [{"message": {"content": "{\"a\": 1}"}}]}))
    assert GroqProvider("g").generate_json("hi") == {"a": 1}
    assert seen[0]["json"]["response_format"] == {"type": "json_object"}
    queue.append(_resp(401, {"error": {"message": "Invalid API Key", "type": "invalid_request_error"}}))
    with pytest.raises(LLMError) as exc:
        GroqProvider("g").generate("hi")
    assert exc.value.code == "invalid_key"


def test_ollama_not_running(calls):
    queue, _ = calls
    queue.append(httpx.ConnectError("refused"))
    with pytest.raises(LLMError) as exc:
        OllamaProvider("http://localhost:11434").generate("hi")
    assert exc.value.code == "connection" and "ollama serve" in exc.value.hint


def test_parse_json_variants():
    assert parse_json('```json\n{"x": 1}\n```') == {"x": 1}
    assert parse_json('Sure! {"x": [1, 2]} hope that helps') == {"x": [1, 2]}
    with pytest.raises(LLMError):
        parse_json("no json here")


def test_build_llm_switches_provider():
    assert build_llm(Settings(llm_provider="offline")).available is False
    assert build_llm(Settings(llm_provider="groq", groq_api_key="x")).name == "groq"
    assert build_llm(Settings(llm_provider="ollama")).name == "ollama"
    assert build_llm(Settings(llm_provider="gemini", gemini_api_key="x", llm_model="m")).model == "m"


def test_groq_switches_model_when_not_found(monkeypatch):
    import httpx

    from app.llm import groq as groq_mod

    calls = []

    class Resp:
        def __init__(self, status, data):
            self.status_code, self._data, self.text = status, data, ""

        def json(self):
            return self._data

    def fake_post(provider, url, *, json, headers, timeout, retries=2):
        calls.append(json["model"])
        if json["model"] == "llama-3.3-70b-versatile":
            return Resp(404, {"error": {"type": "invalid_request_error", "message": "model does not exist"}})
        return Resp(200, {"choices": [{"message": {"content": "hi"}}]})

    monkeypatch.setattr(groq_mod, "post_json", fake_post)
    monkeypatch.setattr(httpx, "get", lambda *a, **k: Resp(200, {"data": [
        {"id": "whisper-large-v3"}, {"id": "openai/gpt-oss-120b"}, {"id": "llama-3.1-8b-instant"}]}))
    p = groq_mod.GroqProvider("k")
    assert p.generate("x") == "hi"
    assert p.model == "openai/gpt-oss-120b"
    assert calls == ["llama-3.3-70b-versatile", "openai/gpt-oss-120b"]
