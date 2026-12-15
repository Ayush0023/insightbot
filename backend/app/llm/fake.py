"""Offline and fake providers.

- OfflineProvider: no AI. The agent then uses the rule-based SQL writer (simple questions only).
- FakeLLM: scripted answers for tests, so tests never need a key or the internet.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable

from .base import LLMError, LLMProvider


class OfflineProvider(LLMProvider):
    name = "offline"
    available = False

    def generate(self, prompt: str, system: str = "", json_mode: bool = False) -> str:
        raise LLMError("offline", "offline", "No AI provider is configured.",
                       "Set LLM_PROVIDER=gemini (or groq/ollama) and the key in backend/.env")


class FakeLLM(LLMProvider):
    """Answers by the 'TASK:' line in each prompt and records every call.

    `script` maps a task name to a list of answers, used in order (the last one repeats).
    `responder(task, prompt)` can be given instead for full control.
    """

    name = "fake"

    def __init__(self, script: dict[str, list] | None = None,
                 responder: Callable[[str, str], str] | None = None):
        super().__init__(model="fake-model")
        self.calls: list[dict] = []
        self.script = {k: list(v) for k, v in (script or {}).items()}
        self.responder = responder

    def generate(self, prompt: str, system: str = "", json_mode: bool = False) -> str:
        m = re.search(r"TASK:\s*(\w+)", prompt)
        task = m.group(1) if m else "unknown"
        self.calls.append({"task": task, "prompt": prompt, "json": json_mode})
        if self.responder:
            out = self.responder(task, prompt)
            return out if isinstance(out, str) else json.dumps(out)
        answers = self.script.get(task)
        if answers:
            value = answers.pop(0) if len(answers) > 1 else answers[0]
            return value if isinstance(value, str) else json.dumps(value)
        return json.dumps({"text": "ok"}) if json_mode else "ok"

    def tasks(self) -> list[str]:
        return [c["task"] for c in self.calls]
