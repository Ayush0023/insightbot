"""Google Gemini over its REST API (free tier: create a key at https://aistudio.google.com/apikey)."""
from __future__ import annotations

import re

import httpx

from ._http import error_body, post_json
from .base import LLMError, LLMProvider

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
FALLBACK_MODEL = "gemini-2.5-flash"


def explain_error(resp: httpx.Response, model: str) -> LLMError:
    status, message = error_body(resp)
    code, hint = "http_error", ""
    low = message.lower()
    if "api key not valid" in low or "api_key_invalid" in low or resp.status_code == 401:
        code, hint = "invalid_key", "GEMINI_API_KEY is wrong. Copy it again from aistudio.google.com/apikey with no spaces or quotes."
    elif resp.status_code == 403:
        code, hint = "permission", ("This key can't use the Gemini API. Make a fresh key in Google AI Studio "
                                    "(not Google Cloud console), or remove API restrictions on the key.")
    elif resp.status_code == 404:
        code, hint = "model_not_found", (f"Model '{model}' doesn't exist anymore or isn't available to your key. "
                                         "Run `python scripts/check_llm.py` to list working models, then set LLM_MODEL "
                                         "(or leave LLM_MODEL empty to auto-pick).")
    elif resp.status_code == 429:
        code, hint = "rate_limited", ("Free-tier limit reached. Wait a minute (per-minute limit) or until tomorrow "
                                      "(daily limit), or switch LLM_PROVIDER to groq/ollama.")
    elif "location is not supported" in low:
        code, hint = "region", "Gemini isn't available in your region from this server. Use LLM_PROVIDER=groq or ollama."
    elif resp.status_code >= 500:
        code, hint = "server_busy", "Gemini is busy or down. Try again in a few minutes."
    elif resp.status_code == 400:
        code, hint = "bad_request", "The request was rejected. Check LLM_MODEL and that your key is from Google AI Studio."
    return LLMError("gemini", code, f"HTTP {resp.status_code} {status}: {message}".strip(), hint)


def list_models(api_key: str, timeout: float = 20.0) -> list[dict]:
    """Return models your key can use: [{name, methods, display_name}]."""
    if not api_key:
        raise LLMError("gemini", "missing_key", "GEMINI_API_KEY is empty.", "Add GEMINI_API_KEY=... to backend/.env")
    models: list[dict] = []
    page_token = ""
    for _ in range(10):
        params = {"pageSize": 200}
        if page_token:
            params["pageToken"] = page_token
        try:
            resp = httpx.get(f"{BASE_URL}/models", params=params, headers={"x-goog-api-key": api_key}, timeout=timeout)
        except httpx.HTTPError as exc:
            raise LLMError("gemini", "connection", f"Could not reach Gemini: {exc}", "Check your internet connection.") from exc
        if resp.status_code != 200:
            raise explain_error(resp, "(listing models)")
        data = resp.json()
        for m in data.get("models", []):
            models.append({
                "name": m.get("name", "").removeprefix("models/"),
                "display_name": m.get("displayName", ""),
                "methods": m.get("supportedGenerationMethods", []),
            })
        page_token = data.get("nextPageToken", "")
        if not page_token:
            break
    return models


def _version_key(name: str) -> tuple:
    nums = [int(n) for n in re.findall(r"\d+", name)[:3]]
    return tuple(nums) + (0,) * (3 - len(nums))


def pick_chat_model(models: list[dict]) -> str:
    """Pick the newest stable 'flash' model that supports generateContent."""
    skip = ("preview", "exp", "image", "tts", "live", "audio", "thinking", "lite", "learnlm", "gemma", "robotics", "computer")
    candidates = [m["name"] for m in models
                  if "generateContent" in m["methods"] and "flash" in m["name"]
                  and not any(s in m["name"] for s in skip) and "latest" not in m["name"]]
    if not candidates:
        candidates = [m["name"] for m in models if "generateContent" in m["methods"] and m["name"].startswith("gemini")]
    return max(candidates, key=_version_key) if candidates else FALLBACK_MODEL


class GeminiProvider(LLMProvider):
    name = "gemini"

    def __init__(self, api_key: str, model: str = "", temperature: float = 0.4, timeout: float = 60.0):
        if not api_key:
            raise LLMError("gemini", "missing_key", "GEMINI_API_KEY is empty.",
                           "Create a free key at https://aistudio.google.com/apikey and put GEMINI_API_KEY=... in backend/.env")
        super().__init__(model, temperature, timeout)
        self.api_key = api_key.strip().strip('"').strip("'")
        self.auto_model = not model

    def _resolve_model(self) -> str:
        if not self.model:
            try:
                self.model = pick_chat_model(list_models(self.api_key, timeout=min(self.timeout, 20)))
            except LLMError as exc:
                if exc.code in ("invalid_key", "permission", "missing_key"):
                    raise
                self.model = FALLBACK_MODEL
        return self.model

    def generate(self, prompt: str, system: str = "", json_mode: bool = False) -> str:
        model = self._resolve_model()
        body: dict = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": self.temperature},
        }
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        if json_mode:
            body["generationConfig"]["responseMimeType"] = "application/json"
        resp = post_json("gemini", f"{BASE_URL}/models/{model}:generateContent", json=body,
                         headers={"x-goog-api-key": self.api_key}, timeout=self.timeout)
        if resp.status_code == 404 and self.auto_model:
            # The auto-picked model went away: pick again once.
            self.model = ""
            model = self._resolve_model()
            resp = post_json("gemini", f"{BASE_URL}/models/{model}:generateContent", json=body,
                             headers={"x-goog-api-key": self.api_key}, timeout=self.timeout)
        if resp.status_code != 200:
            raise explain_error(resp, model)
        data = resp.json()
        block = (data.get("promptFeedback") or {}).get("blockReason")
        if block:
            raise LLMError("gemini", "blocked", f"Gemini blocked the request ({block}).", "Rephrase the input and try again.")
        candidates = data.get("candidates") or []
        if not candidates:
            raise LLMError("gemini", "empty", "Gemini returned no answer.", "Try again.")
        parts = (candidates[0].get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        if not text.strip():
            reason = candidates[0].get("finishReason", "unknown")
            raise LLMError("gemini", "empty", f"Gemini returned an empty answer (finishReason={reason}).", "Try again.")
        return text
