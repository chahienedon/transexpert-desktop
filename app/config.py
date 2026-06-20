"""الإعدادات | configuration.

تحميل خفيف يعتمد متغيّرات البيئة + ملف .env اختياري، بلا أي اعتماد خارجي
(كي يعمل النموذج التجريبي بـ stdlib وحده). في الإنتاج يمكن الترقية إلى
pydantic-settings دون تغيير أسماء المفاتيح.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """قارئ .env بسيط (لا يدعس متغيّرات البيئة الموجودة)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key, val = key.strip(), val.strip().strip('"').strip("'")
        os.environ.setdefault(key, val)


_load_dotenv(ROOT / ".env")
# في النسخة المُجمَّعة، حمّل .env القابل للكتابة من بيانات المستخدم | writable .env when frozen
try:
    import sys as _sys
    if getattr(_sys, "frozen", False):
        _base = os.getenv("LOCALAPPDATA") or os.path.expanduser("~/.local/share")
        _load_dotenv(Path(_base) / "TransitCadet" / ".env")
except Exception:
    pass


class Settings:
    # قاعدة البيانات | database
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL", f"sqlite:///{(ROOT / 'tariff_demo.sqlite3').as_posix()}"
    )
    DEMO_DB_PATH: Path = ROOT / "tariff_demo.sqlite3"

    # مفتاح التحقق | check key (التحقّق معطّل افتراضيًا — قيمة معتمَة)
    CHECK_KEY_ALGORITHM: str = os.getenv("CHECK_KEY_ALGORITHM", "")

    # التضمين الدلالي | embeddings (يجب أن يطابق البُعد عمودَ VECTOR في المخطط)
    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3")
    EMBEDDING_DIM: int = int(os.getenv("EMBEDDING_DIM", "1024"))

    # مزوّدو الذكاء الاصطناعي | LLM providers (للتصنيف الذكي وإجابات RAG)
    # Google Gemini (AI Studio) — يُفضَّل تلقائيًا إن وُجد مفتاحه
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "") or os.getenv("GOOGLE_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    # Anthropic Claude (بديل)
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
    ANTHROPIC_MODEL: str = os.getenv("ANTHROPIC_MODEL", "claude-opus-4-8")
    LLM_TIMEOUT: float = float(os.getenv("LLM_TIMEOUT", "60"))

    DEFAULT_TARIFF_VERSION: str = os.getenv("DEFAULT_TARIFF_VERSION", "")

    # سعر صرف اليورو لعرض الإجماليات باليورو | EUR exchange rate (1 EUR = N DZD)
    # قيمة افتراضية قابلة للتعديل من لوحة المدير — ليست قيمة جمركية رسمية.
    EUR_RATE: float = float(os.getenv("EUR_RATE", "150") or "150")

    # نسخة التطبيق وسلسلة التحديث | app version & update supply-chain
    APP_VERSION: str = "0.1.0"
    # المفتاح العامّ لناشر التحديثات (يُشحن مع التطبيق؛ الخاصّ يبقى سرًّا لدى الناشر)
    VENDOR_PUBLIC_KEY: Path = ROOT / "app" / "keys" / "vendor_public.pem"
    # ملفّ ترخيص الزبون (موقّع) — يُقرأ من LICENSE_FILE أو من جذر التطبيق
    LICENSE_FILE: Path = Path(os.getenv("LICENSE_FILE", str(ROOT / "license.tcl")))
    # قناة التحديث: رابط أو مسار latest.json (اختياري) | update channel manifest
    UPDATE_CHANNEL: str = os.getenv("UPDATE_CHANNEL", "")

    # --- أمن وحماية البيانات | security & data protection ---
    # وضع الإنتاج: يفعّل HSTS ويعطّل /docs افتراضيًا | production hardening toggle
    PRODUCTION: bool = os.getenv("PRODUCTION", "").lower() in ("1", "true", "yes", "on")
    SECURITY_HEADERS: bool = os.getenv("SECURITY_HEADERS", "1").lower() in ("1", "true", "yes", "on")
    # قائمة origins مسموحة للـ CORS (CSV)؛ فارغة = لا CORS (الواجهة same-origin)
    CORS_ORIGINS: list = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
    # حدود الرفع | upload limits
    MAX_UPLOAD_MB: int = int(os.getenv("MAX_UPLOAD_MB", "25"))
    UPLOAD_ALLOWED_EXT: tuple = (".xlsx", ".xls", ".csv", ".pdf")
    # تنقيح PII قبل أيّ LLM خارجي | redact PII before external LLM (Loi 18-07)
    REDACT_PII_BEFORE_LLM: bool = os.getenv("REDACT_PII_BEFORE_LLM", "1").lower() in ("1", "true", "yes", "on")
    # تحديد معدّل تسجيل الدخول | login rate-limit (محاولات / نافذة بالثواني)
    LOGIN_RATE_LIMIT: int = int(os.getenv("LOGIN_RATE_LIMIT", "8"))
    LOGIN_RATE_WINDOW: int = int(os.getenv("LOGIN_RATE_WINDOW", "300"))

    def docs_enabled(self) -> bool:
        """هل تُعرض /docs و /openapi؟ افتراضيًّا: مُعطّلة في الإنتاج."""
        v = os.getenv("ENABLE_DOCS", "")
        if v:
            return v.lower() in ("1", "true", "yes", "on")
        return not self.PRODUCTION

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")

    def active_sqlite_path(self) -> Path:
        """مسار قاعدة **التعريفة** (للقراءة) | resolve the read-only TARIFF DB.

        الأولوية: متغيّر TARIFF_DB > رابط sqlite في DATABASE_URL > تعريفة الجزائر
        الحقيقية إن وُجدت > قاعدة العرض. هذه القاعدة تُحدَّث عبر سلسلة التحديث ولا
        تحوي أيّ بيانات وكالة (PII).
        """
        env = os.getenv("TARIFF_DB")
        if env:
            return Path(env)
        # تُفضَّل تعريفة الجزائر الحقيقية إن وُجدت | the real Algerian tariff wins if present
        dz = ROOT / "tariff_dz_2024.sqlite3"
        if dz.exists():
            return dz
        if self.DATABASE_URL.startswith("sqlite:///"):
            return Path(self.DATABASE_URL.replace("sqlite:///", "", 1))
        return self.DEMO_DB_PATH

    def agency_db_path(self) -> Path:
        """مسار قاعدة **بيانات الوكالة** (للكتابة) | resolve the writable AGENCY DB.

        تحوي العملاء والتصاريح والمستخدمين (PII). **منفصلة عن قاعدة التعريفة** كي
        لا يمسّها التحديث، وتعيش في مجلّد قابل للكتابة (%LOCALAPPDATA% بعد التثبيت).
        الأولوية: متغيّر AGENCY_DB > مجلّد البيانات القابل للكتابة.
        """
        env = os.getenv("AGENCY_DB")
        if env:
            return Path(env)
        from .paths import writable_data_dir
        return writable_data_dir() / "agency.sqlite3"


settings = Settings()
