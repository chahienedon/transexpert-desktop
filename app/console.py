"""إخراج UTF-8 مضمون على ويندوز | force UTF-8 console output.

على ويندوز يكون ترميز الطرفية الافتراضي cp1252، فتنهار أي طباعة عربية
بـ UnicodeEncodeError. هذه الدالة تُعيد ضبط stdout/stderr إلى UTF-8 (مع
استبدال المحارف غير القابلة للعرض) كي تعمل أدوات سطر الأوامر في كل مكان.
"""
from __future__ import annotations

import sys


def enable_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:  # pragma: no cover - بيئات لا تدعم reconfigure
            pass
