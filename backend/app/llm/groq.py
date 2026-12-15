"""Groq (free tier, very fast). Key: https://console.groq.com/keys"""
from __future__ import annotations

from ._http import error_body, post_json
from .base import LLMError, LLMProvider

URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "llama-3.3-70b-versatile"


class GroqProvider(LLMProvider):
    name = "groq"

    def __init__(self, api_key: str, model: str = "", temperature: float = 0.4, timeout: float = 60.0):
        if not api_key:
            raise LLMError("groq", "missing_key", "GROQ_API_KEY is empty.",
                           "Create a free key at https://console.groq.com/keys and put GROQ_API_KEY=... in backend/.env")
        super().__init__(model or DEFAULT_MODEL, temperature, timeout)
        self.api_key = api_key.strip()

    def generate(self, prompt: str, system: str = "", json_mode: bool = False) -> str:
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        body: dict = {"model": self.model, "messages": messages, "temperature": self.temperature}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        resp = post_json("groq", URL, json=body, headers={"Authorization": f"Bearer {self.api_key}"}, timeout=self.timeout)
        if resp.status_code != 200:
            status, message = error_body(resp)
            hints = {
                401: ("invalid_key", "GROQ_API_KEY is wrong. Copy it again from console.groq.com/keys."),
                404: ("model_not_found", f"Model '{self.model}' isn't available. See console.groq.com/docs/models and set LLM_MODEL."),
                429: ("rate_limited", "Groq free limit reached. Wait a bit or switch provider."),
            }
            code, hint = hints.get(resp.status_code, ("http_error", "Try again in a few minutes."))
            raise LLMError("groq", code, f"HTTP {resp.status_code} {status}: {message}".strip(), hint)
        try:
            return resp.json()["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, ValueError) as exc:
            raise LLMError("groq", "empty", "Groq returned an unexpected answer.", "Try again.") from exc
