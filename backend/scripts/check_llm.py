"""Check your AI setup in one command:   python scripts/check_llm.py

- shows which provider/model .env selects
- for Gemini, lists the models your key can use (so a retired model name is easy to spot)
- sends a tiny test prompt and prints the result, or a plain-language fix
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings  # noqa: E402
from app.llm import LLMError, build_llm  # noqa: E402


def main() -> int:
    s = get_settings()
    print(f"Provider: {s.llm_provider}   Model: {s.llm_model or '(auto)'}")
    if s.llm_provider == "gemini":
        from app.llm.gemini import list_models, pick_chat_model
        key = s.gemini_api_key
        print(f"Key loaded: {'yes (' + key[:4] + '...' + key[-2:] + ')' if key else 'NO - add GEMINI_API_KEY to backend/.env'}")
        try:
            models = list_models(key)
        except LLMError as exc:
            print(f"\nCould not list models: {exc.message}\nFix: {exc.hint}")
            return 1
        chat = [m["name"] for m in models if "generateContent" in m["methods"]]
        print(f"\nModels your key can use for chat ({len(chat)}):")
        for name in chat:
            print("  -", name)
        print(f"\nAuto-pick would choose: {pick_chat_model(models)}")
        if s.llm_model and s.llm_model not in chat:
            print(f"\nWARNING: LLM_MODEL={s.llm_model} is not in this list. Change it, or leave it empty.")
    try:
        llm = build_llm(s)
        if not llm.available:
            print("\nLLM_PROVIDER is offline: the app answers with offline rules, no AI calls.")
            return 0
        answer = llm.generate("TASK: ping\nReply with the single word: pong")
    except LLMError as exc:
        print(f"\nTest FAILED [{exc.code}]: {exc.message}\nFix: {exc.hint}")
        return 1
    print(f"\nTest OK. Model {llm.model} answered: {answer.strip()[:60]!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
