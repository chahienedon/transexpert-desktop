"""طبقة نموذج لغوي محايدة المزوّد | provider-agnostic LLM layer.

يدعم **Google Gemini** (عبر REST، بلا SDK إضافي) و**Anthropic Claude**. يختار
المزوّد تلقائيًا حسب المفتاح المتوفّر: Gemini إن وُجد GEMINI_API_KEY، وإلا
Claude إن وُجد ANTHROPIC_API_KEY، وإلا لا شيء (يسقط المتصل على بحثٍ نصّي).

المفاتيح تُقرأ من البيئة/‏.env تلقائيًا (انظر app/config.py) — لا تدخّل يدوي.
"""
from __future__ import annotations

import json
from typing import Any

from . import redaction
from .config import settings


def _safe(user: str) -> str:
    """ينقّح أيّ معطيات شخصية قبل إرسالها لمزوّد خارجي (Loi 18-07)."""
    return redaction.redact(user) if settings.REDACT_PII_BEFORE_LLM else user

GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def provider() -> str | None:
    if settings.GEMINI_API_KEY:
        return "gemini"
    if settings.ANTHROPIC_API_KEY:
        return "claude"
    return None


def available() -> bool:
    return provider() is not None


def name() -> str:
    p = provider()
    if p == "gemini":
        return f"Google Gemini ({settings.GEMINI_MODEL})"
    if p == "claude":
        return f"Anthropic Claude ({settings.ANTHROPIC_MODEL})"
    return "—"


# --- Gemini (REST عبر httpx) -------------------------------------------------

# مفاتيح مخطط لا يدعمها responseSchema في Gemini | keys Gemini's schema rejects
_GEMINI_DROP = {"additionalProperties", "$schema", "title", "default", "examples"}


def _clean_schema(s: Any) -> Any:
    if isinstance(s, dict):
        return {k: _clean_schema(v) for k, v in s.items() if k not in _GEMINI_DROP}
    if isinstance(s, list):
        return [_clean_schema(x) for x in s]
    return s


def _gemini(system: str, user: str, schema: dict | None = None,
            max_tokens: int = 2048) -> str:
    import httpx

    gen: dict[str, Any] = {
        "maxOutputTokens": max_tokens,
        "temperature": 0.2,
        # نعطّل "التفكير" في gemini-2.5 كي لا يستنزف ميزانية المخرجات (يُفرغ الرد)
        "thinkingConfig": {"thinkingBudget": 0},
    }
    if schema:
        gen["responseMimeType"] = "application/json"
        gen["responseSchema"] = _clean_schema(schema)
    payload = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": gen,
    }
    url = GEMINI_ENDPOINT.format(model=settings.GEMINI_MODEL)
    r = httpx.post(url, params={"key": settings.GEMINI_API_KEY}, json=payload,
                   timeout=settings.LLM_TIMEOUT)
    r.raise_for_status()
    cand = r.json()["candidates"][0]
    text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []))
    if not text.strip():
        raise RuntimeError(f"ردّ فارغ من Gemini | empty response (finish={cand.get('finishReason')})")
    return text


# --- Claude (SDK) ------------------------------------------------------------

def _claude(system: str, user: str, max_tokens: int = 1024) -> str:
    import anthropic
    c = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    m = c.messages.create(model=settings.ANTHROPIC_MODEL, max_tokens=max_tokens,
                          system=system, messages=[{"role": "user", "content": user}])
    return "".join(b.text for b in m.content if getattr(b, "type", "") == "text")


# --- الواجهة العامة | public API ---------------------------------------------

def generate_json(system: str, user: str, json_schema: dict) -> dict:
    """يُرجع dict مُحلَّلًا من ردّ النموذج بمخرجاتٍ بنيوية (JSON).

    json_schema: مخطط بسيط (object/array/string) مدعوم في Gemini وفي Claude
    (عبر output_config.format).
    """
    user = _safe(user)
    p = provider()
    if p == "gemini":
        return json.loads(_gemini(system, user, schema=json_schema))
    if p == "claude":
        import anthropic
        c = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
        resp = c.messages.create(
            model=settings.ANTHROPIC_MODEL, max_tokens=1024, system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"format": {"type": "json_schema", "schema": json_schema}},
        )
        txt = next(b.text for b in resp.content if getattr(b, "type", "") == "text")
        return json.loads(txt)
    raise RuntimeError("لا مزوّد ذكاء اصطناعي مُهيّأ | no LLM provider configured")


def generate_text(system: str, user: str, max_tokens: int = 800) -> str:
    user = _safe(user)
    p = provider()
    if p == "gemini":
        return _gemini(system, user, max_tokens=max_tokens)
    if p == "claude":
        return _claude(system, user, max_tokens=max_tokens)
    raise RuntimeError("لا مزوّد ذكاء اصطناعي مُهيّأ | no LLM provider configured")
