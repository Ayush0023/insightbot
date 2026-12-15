"""Ollama: runs models on your own laptop, fully free and offline. https://ollama.com"""
from __future__ import annotations

from ._http import error_body, post_json
from .base import LLMError, LLMProvider

DEFAULT_MODEL = "llama3.2"


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(self, base_url: str, model: str = "", temperature: float = 0.4, timeout: float = 120.0):
        super().__init__(model or DEFAULT_MODEL, temperature, timeout)
        self.base_url = base_url.rstrip("/")

    def generate(self, prompt: str, system: str = "", json_mode: bool = False) -> str:
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        body: dict = {"model": self.model, "messages": messages, "stream": False,
                      "options": {"temperature": self.temperature}}
        if json_mode:
            body["format"] = "json"
        try:
            resp = post_json("ollama", f"{self.base_url}/api/chat", json=body, headers={}, timeout=self.timeout, retries=0)
        except LLMError as exc:
            if exc.code == "connection":
                exc.hint = "Ollama isn't running. Install it from ollama.com, then run `ollama serve`."
            raise
        if resp.status_code != 200:
            _, message = error_body(resp)
            if resp.status_code == 404:
                raise LLMError("ollama", "model_not_found", message, f"Run `ollama pull {self.model}` first.")
            raise LLMError("ollama", "http_error", f"HTTP {resp.status_code}: {message}", "Check the Ollama window for errors.")
        return (resp.json().get("message") or {}).get("content", "")
