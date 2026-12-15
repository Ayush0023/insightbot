"""Try AI providers in order, and never let a failure break the app.

Each request goes down the chain (for example Groq, then Pollinations). Any error from a
provider (missing or wrong key, rate limit, timeout, outage, unreadable answer) moves on to
the next one. If every provider fails, an LLMError is raised, and every caller already
handles that by using the offline, rule-based answer. A provider that just failed is skipped
for a short cooldown so visitors are not kept waiting on a service that is down.
"""
from __future__ import annotations

import logging
import time

from .base import LLMError, LLMProvider

log = logging.getLogger(__name__)


class ChainProvider(LLMProvider):
    available = True

    def __init__(self, providers: list[LLMProvider], cooldown_seconds: float = 60.0, clock=time.monotonic):
        if not providers:
            raise ValueError("ChainProvider needs at least one provider")
        first = providers[0]
        super().__init__(first.model, first.temperature, first.timeout)
        self.providers = providers
        self.name = "+".join(p.name for p in providers)
        self.cooldown_seconds = cooldown_seconds
        self._clock = clock
        self._skip_until: dict[int, float] = {}
        self.last_error: LLMError | None = None
        self.last_used: str = ""

    def _cooling(self, i: int) -> bool:
        return self._clock() < self._skip_until.get(i, 0.0)

    def _run(self, call) -> object:
        errors: list[LLMError] = []
        for i, p in enumerate(self.providers):
            if self._cooling(i):
                continue
            try:
                out = call(p)
                self.last_used = p.name
                return out
            except LLMError as exc:
                err = exc
            except Exception as exc:  # anything unexpected still falls through instead of crashing a request
                err = LLMError(p.name, "unexpected", f"{type(exc).__name__}: {exc}"[:300], "Try again later.")
            errors.append(err)
            self.last_error = err
            if err.code != "bad_json":  # one odd answer is not a reason to pause a provider
                self._skip_until[i] = self._clock() + self.cooldown_seconds
            log.warning("AI provider %s failed, trying the next option: %s", p.name, err)
        last = errors[-1] if errors else self.last_error
        raise LLMError(self.name, "all_failed" if errors else "cooldown",
                       "No AI provider answered; using the offline answer." +
                       (f" Last error: {last.provider} {last.code}." if last else ""),
                       last.hint if last else "")

    def generate(self, prompt: str, system: str = "", json_mode: bool = False) -> str:
        return self._run(lambda p: p.generate(prompt, system=system, json_mode=json_mode))  # type: ignore[return-value]

    def generate_json(self, prompt: str, system: str = "") -> dict:
        return self._run(lambda p: p.generate_json(prompt, system=system))  # type: ignore[return-value]

    def describe(self) -> dict:
        return {"provider": self.name, "model": self.model, "available": True, "fallback": "offline",
                "chain": [p.name for p in self.providers],
                "cooling_down": [p.name for i, p in enumerate(self.providers) if self._cooling(i)]}
