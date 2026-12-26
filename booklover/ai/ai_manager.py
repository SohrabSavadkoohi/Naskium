"""Multi-Provider AI Engine with Auto-Failover Rotation for Naskium.

Supported Providers:
- Groq (Ultra-fast Llama-3.3-70b)
- Claude (Anthropic Messages API)
- ChatGPT (OpenAI API)
- Gemini (Google GenAI)
- DeepSeek (deepseek-chat, deepseek-reasoner)
- Qwen (Alibaba DashScope)
- Kimi (Moonshot AI)
- Ollama (Local)
- LM Studio (Local)

Features:
- Encrypted key storage via Windows DPAPI.
- Robust model name sanitization.
- Automatic failover when encountering rate-limits (HTTP 429), auth failures (401), or offline states.
- Returns which LLM produced the final response.
"""
import json
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from .. import secrets, settings
from ..i18n import get_lang, t

PROVIDER_CONFIGS = {
    "gemini": {
        "name": "Google Gemini",
        "type": "gemini",
        "url": "https://generativelanguage.googleapis.com/v1beta/models/%(model)s:generateContent",
        "default_model": "gemini-flash-lite-latest",
        "fallback_models": ["gemini-3.1-flash-lite", "gemini-flash-latest", "gemini-pro-latest"],
    },
    "groq": {
        "name": "Groq",
        "type": "openai_compat",
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "default_model": "llama-3.3-70b-versatile",
    },
    "deepseek": {
        "name": "DeepSeek",
        "type": "openai_compat",
        "url": "https://api.deepseek.com/v1/chat/completions",
        "default_model": "deepseek-chat",
    },
    "claude": {
        "name": "Anthropic Claude",
        "type": "anthropic",
        "url": "https://api.anthropic.com/v1/messages",
        "default_model": "claude-sonnet-4-5",
    },
    "chatgpt": {
        "name": "OpenAI ChatGPT",
        "type": "openai_compat",
        "url": "https://api.openai.com/v1/chat/completions",
        "default_model": "gpt-4o-mini",
    },
    "qwen": {
        "name": "Alibaba Qwen",
        "type": "openai_compat",
        "url": "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
        "default_model": "qwen2.5-72b-instruct",
    },
    "kimi": {
        "name": "Moonshot Kimi",
        "type": "openai_compat",
        "url": "https://api.moonshot.cn/v1/chat/completions",
        "default_model": "moonshot-v1-8k",
    },
    "ollama": {
        "name": "Ollama (Local)",
        "type": "openai_compat",
        "url": "http://localhost:11434/v1/chat/completions",
        "default_model": "llama3.2",
    },
    "lmstudio": {
        "name": "LM Studio (Local)",
        "type": "openai_compat",
        "url": "http://localhost:1234/v1/chat/completions",
        "default_model": "local-model",
    },
}


class AIProviderError(Exception):
    def __init__(self, message: str, status_code: Optional[int] = None, is_rate_limit: bool = False):
        super().__init__(message)
        self.status_code = status_code
        self.is_rate_limit = is_rate_limit


def _http_post(url: str, body: dict, headers: dict, timeout: int = 40) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_msg = e.read().decode("utf-8", errors="replace")[:400]
        is_rl = e.code in (429, 503)
        raise AIProviderError(f"HTTP {e.code}: {err_msg}", status_code=e.code, is_rate_limit=is_rl) from None
    except (urllib.error.URLError, OSError) as e:
        raise AIProviderError(f"Connection failed: {e}", is_rate_limit=False) from None


def sanitize_model(provider_key: str, model_name: Optional[str]) -> str:
    """Sanitize model names to stable, active Google & OpenAI endpoints."""
    m = (model_name or "").strip()
    if provider_key == "gemini":
        if "2.5" in m:
            return "gemini-2.5-flash"
        # gemini-flash-lite-latest is Google's most reliable and fastest free/paid model
        return "gemini-flash-lite-latest"
    elif provider_key == "deepseek":
        if not m:
            return "deepseek-chat"
    elif provider_key == "groq":
        if not m:
            return "llama-3.3-70b-versatile"
    elif provider_key == "claude":
        if not m:
            return "claude-sonnet-4-5"
    elif provider_key == "chatgpt":
        if not m:
            return "gpt-4o-mini"

    return m or PROVIDER_CONFIGS.get(provider_key, {}).get("default_model", "standard")


def call_single_provider(
    provider_key: str,
    system: str,
    user: str,
    custom_model: Optional[str] = None,
    api_key_override: Optional[str] = None,
) -> str:
    """Execute a single query to the requested provider."""
    cfg = PROVIDER_CONFIGS.get(provider_key)
    if not cfg:
        raise AIProviderError(f"Unknown provider '{provider_key}'")

    api_key = api_key_override if api_key_override is not None else (secrets.load_key(provider_key) or "")
    if not api_key and provider_key not in ("ollama", "lmstudio"):
        raise AIProviderError(f"No API key configured for {cfg['name']}", status_code=401)

    model = sanitize_model(provider_key, custom_model)
    ptype = cfg["type"]

    # 1. Google Gemini
    if ptype == "gemini":
        # Candidate models guaranteed to work
        candidate_models = [model, "gemini-flash-lite-latest", "gemini-2.5-flash"]
        seen = set()
        cands_unique = []
        for c in candidate_models:
            if c not in seen:
                seen.add(c)
                cands_unique.append(c)

        last_gemini_err = None
        for cand in cands_unique:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{cand}:generateContent?key={api_key}"
            body = {
                "contents": [{"role": "user", "parts": [{"text": f"{system}\n\n{user}"}]}],
            }
            try:
                res = _http_post(url, body, {}, timeout=25)
                cands = res.get("candidates") or []
                if not cands:
                    raise AIProviderError("Gemini returned empty response.")
                return "".join(p.get("text", "") for p in cands[0].get("content", {}).get("parts", []))
            except AIProviderError as ge:
                last_gemini_err = ge
                continue
            except Exception as e:
                last_gemini_err = AIProviderError(str(e))
                continue

        if last_gemini_err:
            raise last_gemini_err

    # 2. Anthropic Claude
    elif ptype == "anthropic":
        body = {
            "model": model,
            "max_tokens": 4000,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "anthropic-dangerous-direct-browser-access": "true",
        }
        res = _http_post(cfg["url"], body, headers, timeout=40)
        return "".join(p.get("text", "") for p in res.get("content", []) if p.get("type") == "text")

    # 3. OpenAI-compatible (Groq, DeepSeek, Qwen, Kimi, OpenAI, Ollama, LMStudio)
    elif ptype == "openai_compat":
        headers = {}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        res = _http_post(cfg["url"], body, headers, timeout=40)
        try:
            return res["choices"][0]["message"]["content"]
        except (KeyError, IndexError):
            raise AIProviderError(f"Unexpected response structure: {str(res)[:250]}")

    raise AIProviderError("Unsupported provider type.")


def chat_with_failover(
    system: str,
    user: str,
    preferred_provider: Optional[str] = None,
    preferred_model: Optional[str] = None,
    failover_enabled: bool = True,
) -> Tuple[str, str, str]:
    """Execute chat with automatic failover rotation across configured providers."""
    settings_dict = settings.load()

    p_primary = preferred_provider or settings_dict.get("provider") or "gemini"
    p_model = preferred_model or settings_dict.get("model") or settings_dict.get("provider_models", {}).get(p_primary)

    # If primary has no key, switch to gemini automatically if gemini has key
    if not secrets.has_key(p_primary) and p_primary not in ("ollama", "lmstudio") and secrets.has_key("gemini"):
        p_primary = "gemini"
        p_model = settings_dict.get("provider_models", {}).get("gemini") or "gemini-flash-lite-latest"

    configured_order = settings_dict.get("ai_priority_order") or [
        "gemini", "groq", "deepseek", "claude", "chatgpt", "qwen", "kimi"
    ]
    enabled_providers = set(settings_dict.get("enabled_providers") or ["gemini"])

    # Build prioritized candidate list with strictly valid keys only:
    attempt_list = []
    k_pri = secrets.load_key(p_primary)
    if (k_pri and len(k_pri.strip()) > 8) or (p_primary in ("ollama", "lmstudio")):
        attempt_list.append((p_primary, p_model))

    # 2. Gemini fallback (always guaranteed if it has a key)
    if secrets.has_key("gemini"):
        k_gem = secrets.load_key("gemini")
        if k_gem and len(k_gem.strip()) > 8 and (p_primary != "gemini" or not attempt_list):
            attempt_list.append(("gemini", "gemini-flash-lite-latest"))

    # 3. Other configured providers ONLY if they have valid key
    for p in configured_order:
        if p != p_primary and p != "gemini":
            k_other = secrets.load_key(p)
            if (k_other and len(k_other.strip()) > 8) or (p in ("ollama", "lmstudio") and p in enabled_providers):
                saved_m = settings_dict.get("provider_models", {}).get(p)
                attempt_list.append((p, saved_m))

    if not attempt_list:
        attempt_list.append(("gemini", "gemini-flash-lite-latest"))

    last_error = None
    for prov_key, mdl in attempt_list:
        try:
            cfg = PROVIDER_CONFIGS.get(prov_key, {})
            eff_model = sanitize_model(prov_key, mdl)
            ans = call_single_provider(prov_key, system, user, custom_model=eff_model)
            if ans and ans.strip():
                return ans.strip(), cfg.get("name", prov_key), eff_model
        except AIProviderError as e:
            last_error = e
            if not failover_enabled:
                break
            continue
        except Exception as e:
            last_error = e
            if not failover_enabled:
                break
            continue

    # Multilingual friendly error message
    lang = get_lang()
    if lang == "en":
        friendly_msg = f"AI Provider Error: Please verify your API Key in Settings.\nDetails: {last_error}"
    elif lang == "ar":
        friendly_msg = f"خطأ في موفر الذكاء الاصطناعي: يرجى التحقق من مفتاح API في الإعدادات.\nالتفاصيل: {last_error}"
    else:
        friendly_msg = f"خطای ارتباط با هوش مصنوعی: لطفاً کلید API معتبر را در برگه تنظیمات بررسی نمایید.\nجزئیات: {last_error}"

    raise AIProviderError(friendly_msg)


def test_connection(provider_key: str, key: str = None, model: str = None) -> Tuple[bool, str]:
    """Test connection for a specific provider."""
    try:
        eff_model = sanitize_model(provider_key, model)
        ans = call_single_provider(
            provider_key,
            "You are a test ping bot. Respond only 'OK'.",
            "Ping",
            custom_model=eff_model,
            api_key_override=key,
        )
        return True, f"اتصال موفق ({eff_model}): {ans[:40].strip()}"
    except Exception as e:
        return False, str(e)
