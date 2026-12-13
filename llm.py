"""Provider-agnostic LLM call used by baseline.py and improved.py.

    call_llm(system, user) -> (answer_text, input_tokens, output_tokens)

Stdlib only (urllib), so there is nothing to install. Token numbers come from the
provider's own usage fields, which is what you are billed on. Only the "mock"
provider estimates tokens (chars / 4), and it says so loudly.

Pick a provider with env vars (see .env.example):
    LLM_PROVIDER = mock | gemini | openai     (default: mock)
    LLM_MODEL    = model id (gemini default: gemini-3.1-flash-lite)

"openai" means any OpenAI-compatible /chat/completions API: Groq, OpenRouter,
OpenAI, Gemini's OpenAI-compat endpoint... set LLM_BASE_URL and LLM_API_KEY.
"""
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def load_env(path=ROOT / ".env"):
    """Tiny .env loader (no python-dotenv). Real environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env()


def provider_name():
    return os.environ.get("LLM_PROVIDER", "mock").strip().lower()


def model_name():
    name = provider_name()
    if name == "mock":
        return "mock"
    default = "gemini-3.1-flash-lite" if name == "gemini" else ""
    return os.environ.get("LLM_MODEL", default)


def est_tokens(text):
    """Rough estimate (chars/4). NOT a billing number; used only offline."""
    return max(1, math.ceil(len(text) / 4))


def pause():
    """Sleep between questions (free tiers rate-limit). Call it OUTSIDE the timed region."""
    delay = float(os.environ.get("LLM_SLEEP_S", "0") or 0)
    if delay > 0 and provider_name() != "mock":
        time.sleep(delay)


_retry_wait_s = 0.0  # total seconds slept in retry backoff since the last take_retry_wait()


def _backoff(seconds):
    global _retry_wait_s
    time.sleep(seconds)
    _retry_wait_s += seconds


def take_retry_wait():
    """Return the seconds spent sleeping between retries since the last call, and reset to 0.
    runner.py uses it to keep rate-limit backoff out of the latency column (it does not remove the
    time the failed attempts themselves took)."""
    global _retry_wait_s
    waited, _retry_wait_s = _retry_wait_s, 0.0
    return waited


def _post_json(url, payload, headers, timeout=90, retries=4):
    body = json.dumps(payload).encode("utf-8")
    first_delay = float(os.environ.get("LLM_RETRY_DELAY_S", "2"))
    # A User-Agent is required: some providers (e.g. Groq behind Cloudflare) reject urllib's default.
    all_headers = {"Content-Type": "application/json", "User-Agent": "brew-buddy-assignment/0.1", **headers}
    delay = first_delay
    for attempt in range(retries):
        req = urllib.request.Request(url, data=body, headers=all_headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:600]
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                print(f"  [llm] HTTP {e.code}, retrying in {delay:g}s ...", file=sys.stderr)
                _backoff(delay)
                delay *= 2
                continue
            raise RuntimeError(f"LLM HTTP {e.code}: {detail}") from None
        except urllib.error.URLError as e:
            if attempt < retries - 1:
                _backoff(delay)
                delay *= 2
                continue
            raise RuntimeError(f"LLM network error: {e.reason}") from None


# ---------------------------------------------------------------- providers
def _mock(system, user):
    ids = re.findall(r"^id:\s*(kb-\d+)", system, flags=re.M)
    text = f"[MOCK ANSWER - no LLM was called] KB entries in prompt: {', '.join(ids) or 'none'}."
    return text, est_tokens(system) + est_tokens(user), est_tokens(text)


def _gemini(system, user):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set (see .env.example)")
    model = os.environ.get("LLM_MODEL", "gemini-3.1-flash-lite")
    gen_cfg = {
        "temperature": float(os.environ.get("LLM_TEMPERATURE", "0")),
        "maxOutputTokens": int(os.environ.get("LLM_MAX_OUTPUT_TOKENS", "400")),
    }
    # Thinking tokens are billed as OUTPUT tokens, so keep them small and visible.
    #   Gemini 3.x -> a level word: minimal | low | medium | high
    #   Gemini 2.5 -> an integer token budget (0 = off)
    thinking = os.environ.get("GEMINI_THINKING", "").strip().lower()
    if thinking:
        gen_cfg["thinkingConfig"] = (
            {"thinkingBudget": int(thinking)} if thinking.lstrip("-").isdigit() else {"thinkingLevel": thinking}
        )
    payload = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": gen_cfg,
    }
    base = os.environ.get("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
    url = f"{base}/models/{model}:generateContent"
    data = _post_json(url, payload, {"x-goog-api-key": key})
    usage = data.get("usageMetadata", {})
    tok_in = usage.get("promptTokenCount", 0)
    tok_out = usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0)
    candidates = data.get("candidates") or []
    if not candidates:
        reason = (data.get("promptFeedback") or {}).get("blockReason", "unknown")
        return f"[no answer returned: blocked ({reason})]", tok_in, tok_out
    parts = (candidates[0].get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
    if not text:
        text = f"[no text returned: finishReason={candidates[0].get('finishReason')}]"
    return text, tok_in, tok_out


def _openai_compatible(system, user):
    key = os.environ.get("LLM_API_KEY")
    model = os.environ.get("LLM_MODEL")
    base = os.environ.get("LLM_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
    if not key or not model:
        raise RuntimeError("LLM_API_KEY and LLM_MODEL must be set for LLM_PROVIDER=openai (see .env.example)")
    max_tokens = int(os.environ.get("LLM_MAX_OUTPUT_TOKENS", "400"))
    payload = {
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": float(os.environ.get("LLM_TEMPERATURE", "0")),
    }
    # api.openai.com wants max_completion_tokens on newer models; others still take max_tokens.
    payload["max_completion_tokens" if "api.openai.com" in base else "max_tokens"] = max_tokens
    data = _post_json(f"{base}/chat/completions", payload, {"Authorization": f"Bearer {key}"})
    usage = data.get("usage", {})
    text = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    return text.strip(), usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)


def call_llm(system, user):
    """Must return (answer_text, input_tokens, output_tokens). Same contract as the starter code."""
    name = provider_name()
    if name == "mock":
        return _mock(system, user)
    if name == "gemini":
        return _gemini(system, user)
    if name in ("openai", "groq", "openrouter"):
        return _openai_compatible(system, user)
    raise RuntimeError(f"Unknown LLM_PROVIDER={name!r}. Use mock, gemini or openai.")


if __name__ == "__main__":
    # Smoke test: python llm.py
    print("provider:", provider_name())
    if provider_name() == "mock":
        print("MOCK provider: set LLM_PROVIDER in .env to make real calls.")
    print(call_llm("You are a test. Reply with one short sentence.", "Say hello."))
