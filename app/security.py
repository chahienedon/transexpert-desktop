"""أدوات أمن الطلب | request-security helpers.

- SecurityHeadersMiddleware: ترويسات أمان (CSP/HSTS/X-Frame-Options…).
- RateLimiter: محدّد معدّل داخل الذاكرة (نافذة منزلقة) لحماية /auth/login.
- safe_upload_path: اسم تخزين عشوائي + احتواء صارم يمنع path traversal.
"""
from __future__ import annotations

import re
import threading
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path

from starlette.middleware.base import BaseHTTPMiddleware

from .config import settings


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """يضيف ترويسات الأمان لكلّ ردّ | adds defensive headers to every response."""

    async def dispatch(self, request, call_next):
        resp = await call_next(request)
        h = resp.headers
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("Referrer-Policy", "no-referrer")
        # الواجهة ملفّ واحد بأنماط/سكربت مضمّنة → نسمح بـ inline؛ شدّدها بـ nonce
        # عند فصل الأصول مستقبلًا.
        h.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self' 'unsafe-inline'; connect-src 'self'; font-src 'self' data:; "
            "object-src 'none'; frame-ancestors 'none'; base-uri 'self'",
        )
        if settings.PRODUCTION:
            h.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return resp


class RateLimiter:
    """محدّد معدّل بسيط (نافذة منزلقة) لكلّ عملية | per-process sliding-window limiter.

    ملاحظة إنتاج: لكلّ عامل (worker) عدّاده الخاصّ؛ للنشر متعدّد العمّال استخدم
    مخزنًا مشتركًا (Redis/slowapi).
    """

    def __init__(self) -> None:
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window: float) -> bool:
        now = time.monotonic()
        with self._lock:
            dq = self._hits[key]
            while dq and now - dq[0] > window:
                dq.popleft()
            if len(dq) >= limit:
                return False
            dq.append(now)
            return True


login_limiter = RateLimiter()


_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")


def safe_upload_path(uploads_dir: Path, filename: str) -> tuple[Path, str]:
    """يُرجع (مسار تخزين آمن داخل uploads، الاسم الأصلي المنقّى).

    يمنع path traversal باسمٍ عشوائيّ (uuid) + احتواءٍ صارمٍ داخل المجلّد، فلا
    يستطيع اسمٌ خبيث مثل ``../../app/main.py`` الكتابةَ خارج uploads.
    """
    uploads_dir = Path(uploads_dir)
    raw = Path(filename or "").name  # يجرّد أيّ مكوّن مسار
    cleaned = _UNSAFE.sub("_", raw).strip("._") or "file"
    ext = Path(cleaned).suffix.lower()
    stored = f"{uuid.uuid4().hex}{ext}"
    dest = (uploads_dir / stored).resolve()
    if not str(dest).startswith(str(uploads_dir.resolve())):
        raise ValueError("مسار تخزين غير آمن | unsafe storage path")
    return dest, cleaned
