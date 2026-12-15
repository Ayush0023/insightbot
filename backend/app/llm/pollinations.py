"""Pollinations.ai text API: free, works without a key (rate limited).

No key: the public endpoint https://text.pollinations.ai/openai (OpenAI-style chat).
With POLLINATIONS_API_KEY: https://gen.pollinations.ai/v1/chat/completions (higher limits).
Docs: https://enter.pollinations.ai/api/docs/llm.txt
"""
from __future__ import annotations

from ._http import error_body, post_json
from .base import LLMError, LLMProvider

PUBLIC_URL = "https://text.pollinations.ai/openai"
KEYED_URL = "https://gen.pollinations.ai/v1/chat/completions"
DEFAULT_MODEL = "openai"


class PollinationsProvider(LLMProvider):
    name = "pollinations"

    def __init__(self, api_key: str = "", model: str = "", temperature: float = 0.4, timeout: float = 15.0):
        super().__init__(model or DEFAULT_MODEL, temperature, timeout)
        self.api_key = (api_key or "").strip()

    def generate(self, prompt: str, system: str = "", json_mode: bool = False) -> str:
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        body: dict = {"model": self.model, "messages": messages, "private": True}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        url = KEYED_URL if self.api_key else PUBLIC_URL
        # No retries: if the free endpoint is busy we move on to the next option straight away.
        resp = post_json("pollinations", url, json=body, headers=headers, timeout=self.timeout, retries=0)
        if resp.status_code != 200:
            status, message = error_body(resp)
            code = {401: "invalid_key", 402: "quota", 429: "rate_limited"}.get(resp.status_code, "http_error")
            raise LLMError("pollinations", code, f"HTTP {resp.status_code} {status}: {message}".strip(),
                           "The free Pollinations API is busy; the app used its offline rules instead.")
        try:
            text = resp.json()["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, ValueError, TypeError) as exc:
            raise LLMError("pollinations", "empty", "Pollinations returned an unexpected answer.", "Try again.") from exc
        if not text.strip():
            raise LLMError("pollinations", "empty", "Pollinations returned an empty answer.", "Try again.")
        return text
