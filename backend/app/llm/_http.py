"""Small HTTP helper with retries for busy / rate-limited APIs."""
from __future__ import annotations

import time

import httpx

from .base import LLMError

RETRY_STATUS = {429, 500, 502, 503, 504}


def post_json(provider: str, url: str, *, json: dict, headers: dict, timeout: float, retries: int = 2) -> httpx.Response:
    last: httpx.Response | None = None
    for attempt in range(retries + 1):
        try:
            resp = httpx.post(url, json=json, headers=headers, timeout=timeout)
        except httpx.ConnectError as exc:
            raise LLMError(provider, "connection", f"Could not connect to {url.split('/')[2]}.",
                           "Check your internet connection (or that the local server is running).") from exc
        except httpx.TimeoutException as exc:
            raise LLMError(provider, "timeout", f"The request took longer than {timeout:.0f}s.",
                           "Try again, or raise LLM_TIMEOUT_SECONDS in .env.") from exc
        except httpx.HTTPError as exc:
            raise LLMError(provider, "connection", f"Network error talking to {url.split('/')[2]}: {type(exc).__name__}.",
                           "Try again in a few minutes.") from exc
        if resp.status_code not in RETRY_STATUS or attempt == retries:
            return resp
        last = resp
        time.sleep(min(2 ** attempt, 8))
    assert last is not None
    return last


def error_body(resp: httpx.Response) -> tuple[str, str]:
    """Return (status word, message) from a JSON error body if there is one."""
    try:
        data = resp.json()
    except ValueError:
        return "", resp.text[:300]
    err = data.get("error", data) if isinstance(data, dict) else {}
    if isinstance(err, str):
        return "", err
    return str(err.get("status") or err.get("type") or err.get("code") or ""), str(err.get("message") or err)[:500]
