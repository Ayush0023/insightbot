"""Pick the LLM provider from settings. Change LLM_PROVIDER in .env to switch."""
from __future__ import annotations

from ..config import Settings, get_settings
from .base import LLMError, LLMProvider, parse_json
from .fake import FakeLLM, OfflineProvider
from .fallback import ChainProvider

_override: LLMProvider | None = None
_cached: LLMProvider | None = None


def set_llm_override(provider: LLMProvider | None) -> None:
    """Tests use this to plug in FakeLLM."""
    global _override
    _override = provider


def resolve_chain(s: Settings) -> list[str]:
    """Providers to try in order for this configuration (empty = offline only)."""
    if s.llm_provider == "auto":
        chain = []
        if s.groq_api_key.strip():
            chain.append("groq")
        if s.gemini_api_key.strip():
            chain.append("gemini")
        if s.pollinations_enabled:
            chain.append("pollinations")
        return chain
    if s.llm_provider in ("offline", "fake"):
        return []
    return [s.llm_provider]


def build_llm(settings: Settings | None = None) -> LLMProvider:
    s = settings or get_settings()
    if s.llm_provider == "fake":
        return FakeLLM()
    kw = {"temperature": s.llm_temperature, "timeout": s.llm_timeout_seconds}
    chain = resolve_chain(s)
    if not chain:
        return OfflineProvider()
    return ChainProvider([_build_real(name, s, kw) for name in chain], cooldown_seconds=s.llm_cooldown_seconds)


def _build_real(provider: str, s: Settings, kw: dict) -> LLMProvider:
    if provider == "gemini":
        from .gemini import GeminiProvider
        return GeminiProvider(s.gemini_api_key, s.llm_model, **kw)
    if provider == "groq":
        from .groq import GroqProvider
        return GroqProvider(s.groq_api_key, s.llm_model, **kw)
    if provider == "pollinations":
        from .pollinations import PollinationsProvider
        return PollinationsProvider(s.pollinations_api_key, "", s.llm_temperature, s.pollinations_timeout_seconds)
    if provider == "ollama":
        from .ollama import OllamaProvider
        return OllamaProvider(s.ollama_base_url, s.llm_model, **kw)
    raise ValueError(provider)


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
           "reset_llm_cache", "FakeLLM", "OfflineProvider", "ChainProvider", "resolve_chain"]
