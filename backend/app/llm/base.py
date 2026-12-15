"""Common interface for every LLM provider, plus clear errors."""
from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod


class LLMError(Exception):
    """An LLM call failed. `hint` is a plain-language fix shown to the user."""

    def __init__(self, provider: str, code: str, message: str, hint: str = ""):
        self.provider = provider
        self.code = code
        self.message = message
        self.hint = hint
        super().__init__(f"[{provider}:{code}] {message}" + (f" | Fix: {hint}" if hint else ""))

    def to_dict(self) -> dict:
        return {"provider": self.provider, "code": self.code, "message": self.message, "hint": self.hint}


class LLMProvider(ABC):
    name: str = "base"
    available: bool = True

    def __init__(self, model: str = "", temperature: float = 0.4, timeout: float = 60.0):
        self.model = model
        self.temperature = temperature
        self.timeout = timeout

    @abstractmethod
    def generate(self, prompt: str, system: str = "", json_mode: bool = False) -> str:
        """Return the model's text answer."""

    def generate_json(self, prompt: str, system: str = "") -> dict:
        text = self.generate(prompt, system=system, json_mode=True)
        return parse_json(text, provider=self.name)

    def describe(self) -> dict:
        return {"provider": self.name, "model": self.model, "available": self.available}


def parse_json(text: str, provider: str = "llm") -> dict:
    """Parse JSON from a model answer, tolerating ```json fences and extra words around it."""
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", cleaned, re.DOTALL)
    if fence:
        cleaned = fence.group(1).strip()
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise LLMError(provider, "bad_json", "The model did not return JSON.", "Try again, or use a larger model.")
        try:
            data = json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError as exc:
            raise LLMError(provider, "bad_json", f"Could not read the model's JSON: {exc}", "Try again, or use a larger model.") from exc
    if not isinstance(data, dict):
        raise LLMError(provider, "bad_json", "The model returned JSON that is not an object.")
    return data
