"""Groq (free tier, very fast). Key: https://console.groq.com/keys"""
from __future__ import annotations

from ._http import error_body, post_json
from .base import LLMError, LLMProvider

import httpx

URL = "https://api.groq.com/openai/v1/chat/completions"
MODELS_URL = "https://api.groq.com/openai/v1/models"
DEFAULT_MODEL = "llama-3.3-70b-versatile"
# Tried in order when the chosen model isn't available to this key.
PREFERRED_MODELS = ("llama-3.3-70b-versatile", "openai/gpt-oss-120b", "openai/gpt-oss-20b",
                    "llama-3.1-8b-instant", "meta-llama/llama-4-scout-17b-16e-instruct")
_SKIP_WORDS = ("whisper", "guard", "tts", "embed", "orpheus", "prompt-guard")


class GroqProvider(LLMProvider):
    name = "groq"

    def __init__(self, api_key: str, model: str = "", temperature: float = 0.4, timeout: float = 60.0):
        if not api_key:
            raise LLMError("groq", "missing_key", "GROQ_API_KEY is empty.",
                           "Create a free key at https://console.groq.com/keys and put GROQ_API_KEY=... in backend/.env")
        super().__init__(model or DEFAULT_MODEL, temperature, timeout)
        self.api_key = api_key.strip()

    def _available_models(self) -> list[str]:
        try:
            resp = httpx.get(MODELS_URL, headers={"Authorization": f"Bearer {self.api_key}"}, timeout=min(self.timeout, 20.0))
            if resp.status_code != 200:
                return []
            ids = [m.get("id", "") for m in resp.json().get("data", []) if m.get("active", True)]
        except (httpx.HTTPError, ValueError, AttributeError):
            return []
        return [i for i in ids if i and not any(w in i.lower() for w in _SKIP_WORDS)]

    def _switch_model(self) -> bool:
        """Pick another chat model this key can use. True if the model changed."""
        ids = self._available_models()
        if not ids:
            return False
        choice = next((m for m in PREFERRED_MODELS if m in ids and m != self.model), None)
        choice = choice or next((m for m in ids if m != self.model), None)
        if not choice:
            return False
        self.model = choice
        return True

    def generate(self, prompt: str, system: str = "", json_mode: bool = False) -> str:
        try:
            return self._generate(prompt, system, json_mode)
        except LLMError as exc:
            if exc.code == "model_not_found" and self._switch_model():
                return self._generate(prompt, system, json_mode)
            raise

    def _generate(self, prompt: str, system: str = "", json_mode: bool = False) -> str:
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
