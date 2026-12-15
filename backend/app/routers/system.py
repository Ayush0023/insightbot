"""Health and AI provider status."""
from __future__ import annotations

from fastapi import APIRouter

from ..config import get_settings
from ..llm import LLMError, get_llm, reset_llm_cache

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health():
    return {"status": "ok", "app": get_settings().app_name}


def _status() -> dict:
    llm = get_llm()
    err = getattr(llm, "config_error", None)
    return {"provider": llm.name, "model": llm.model or "(auto)", "available": llm.available,
            "configured": get_settings().llm_provider, "error": err.to_dict() if err else None,
            "max_fix_attempts": get_settings().max_fix_attempts}


@router.get("/llm/status")
def llm_status():
    return _status()


@router.post("/llm/test")
def llm_test():
    """Send a tiny prompt to the configured AI and report the result in plain words."""
    reset_llm_cache()
    llm = get_llm()
    status = _status()
    if not llm.available:
        return {**status, "ok": False, "message": "Offline mode: simple questions use built-in rules, no AI."}
    try:
        answer = llm.generate("TASK: ping\nReply with the single word: pong")
    except LLMError as exc:
        return {**status, "ok": False, "message": exc.message, "hint": exc.hint, "code": exc.code}
    return {**status, "model": llm.model, "ok": True, "message": f"Model answered: {answer.strip()[:40]}"}
