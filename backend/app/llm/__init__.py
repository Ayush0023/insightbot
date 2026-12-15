"""Pick the LLM provider from settings. Change LLM_PROVIDER in .env to switch."""
from __future__ import annotations

from ..config import Settings, get_settings
from .base import LLMError, LLMProvider, parse_json
from .fake import FakeLLM, OfflineProvider

_override: LLMProvider | None = None
_cached: LLMProvider | None = None


def set_llm_override(provider: LLMProvider | None) -> None:
    """Tests use this to plug in FakeLLM."""
    global _override
    _override = provider


def build_llm(settings: Settings | None = None) -> LLMProvider:
    s = settings or get_settings()
    kw = {"temperature": s.llm_temperature, "timeout": s.llm_timeout_seconds}
    if s.llm_provider == "gemini":
        from .gemini import GeminiProvider
        return GeminiProvider(s.gemini_api_key, s.llm_model, **kw)
    if s.llm_provider == "groq":
        from .groq import GroqProvider
        return GroqProvider(s.groq_api_key, s.llm_model, **kw)
    if s.llm_provider == "ollama":
        from .ollama import OllamaProvider
        return OllamaProvider(s.ollama_base_url, s.llm_model, **kw)
    if s.llm_provider == "fake":
        return FakeLLM()
    return OfflineProvider()


def get_llm() -> LLMProvider:
    """Return the configured provider. A config problem (e.g. missing key) becomes an
    OfflineProvider carrying the error, so the app keeps working in rule-based mode."""
    global _cached
    if _override is not None:
        return _override
    if _cached is None:
        try:
            _cached = build_llm()
        except LLMError as exc:
            off = OfflineProvider()
            off.config_error = exc  # type: ignore[attr-defined]
            _cached = off
    return _cached


def reset_llm_cache() -> None:
    global _cached
    _cached = None


__all__ = ["LLMError", "LLMProvider", "parse_json", "get_llm", "build_llm", "set_llm_override",
           "reset_llm_cache", "FakeLLM", "OfflineProvider"]
