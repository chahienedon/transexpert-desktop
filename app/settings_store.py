"""مخزن إعدادات قابل للتعديل من الواجهة | runtime settings store (.env writer).

يتيح لشاشة الإعدادات (admin) ضبط مفتاح Gemini ورابط قناة التحديث، فيكتبها إلى
ملفّ `.env` القابل للكتابة (في بيانات المستخدم بعد التثبيت) **ويطبّقها حيًّا** على
كائن الإعدادات — فيعمل الذكاء الاصطناعي/قناة التحديث دون إعادة تشغيل.

أمان: قائمة مفاتيح مسموحة فقط؛ لا يُعاد أيّ سرّ للواجهة (تُعرض حالة «مضبوط» فقط).
"""
from __future__ import annotations

import os
from pathlib import Path

from .config import ROOT, settings

# المفاتيح المسموح بضبطها من الواجهة | allow-list of user-writable keys
_ALLOWED = {"GEMINI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_MODEL", "UPDATE_CHANNEL", "EUR_RATE"}
# مفاتيح رقمية تُحوَّل عند التطبيق الحيّ | keys coerced to float on live-apply
_NUMERIC = {"EUR_RATE"}
# المفاتيح السرّية (لا تُعاد قيمتها أبدًا) | secret keys (value never returned)
_SECRET = {"GEMINI_API_KEY", "ANTHROPIC_API_KEY"}


def dotenv_path() -> Path:
    """مسار ملفّ .env القابل للكتابة | the writable .env path."""
    env = os.getenv("TC_DOTENV")
    if env:
        return Path(env)
    from .paths import is_frozen, user_data_dir
    if is_frozen():
        d = user_data_dir()
        d.mkdir(parents=True, exist_ok=True)
        return d / ".env"
    return ROOT / ".env"


def _apply_live(key: str, value: str) -> None:
    """يطبّق القيمة على كائن الإعدادات الحيّ (مع تحويل المفاتيح الرقمية)."""
    if hasattr(settings, key):
        setattr(settings, key, float(value) if key in _NUMERIC else value)


def set_values(updates: dict[str, str]) -> dict:
    """يكتب/يحدّث مفاتيح في .env (محافظًا على الباقي) ويطبّقها حيًّا."""
    p = dotenv_path()
    lines = p.read_text(encoding="utf-8").splitlines() if p.exists() else []
    keyidx = {}
    for i, line in enumerate(lines):
        s = line.strip()
        if s and not s.startswith("#") and "=" in s:
            keyidx[s.split("=", 1)[0].strip()] = i

    for key, value in updates.items():
        if key not in _ALLOWED:
            continue
        newline = f"{key}={value}"
        if key in keyidx:
            lines[keyidx[key]] = newline
        else:
            lines.append(newline)
        os.environ[key] = value
        _apply_live(key, value)

    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return public_view()


def public_view() -> dict:
    """عرضٌ آمن (بلا أسرار) لحالة الإعدادات | safe, secret-free settings view."""
    from . import llm
    return {
        "provider": llm.name(),
        "gemini_key_set": bool(settings.GEMINI_API_KEY),
        "anthropic_key_set": bool(settings.ANTHROPIC_API_KEY),
        "gemini_model": settings.GEMINI_MODEL,
        "update_channel": settings.UPDATE_CHANNEL or "",
        "eur_rate": float(settings.EUR_RATE),
        "dotenv": str(dotenv_path()),
    }
