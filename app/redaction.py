"""تنقيح المعطيات الشخصية قبل أيّ مزوّد LLM خارجي | PII redaction before external LLM.

يحمي من نقل معطياتٍ شخصية عبر الحدود إلى Gemini/Claude (Loi 18-07). يُنقّح:
البريد الإلكتروني، أرقام الهاتف الجزائرية، والأرقام الطويلة (NIF=15 رقمًا، RC/RIB).
**لا يلمس الأرقام القصيرة** كي لا يُفسد تصنيف المنتجات (مثل «آيفون 15» أو كود HS).
"""
from __future__ import annotations

import re

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
# هاتف جزائري: +213 أو 0، ثمّ [5-7] ثمّ 8 أرقام (بفواصل اختيارية)
_PHONE = re.compile(r"(?<!\d)(?:\+?213|0)[\s.-]?[5-7]\d(?:[\s.-]?\d){7}(?!\d)")
# أرقام طويلة (NIF/RC/RIB ≥ 12 رقمًا) — أطول من أيّ كود تعريفة (10)
_LONGNUM = re.compile(r"(?<!\d)\d{12,}(?!\d)")

PLACEHOLDER = "[محذوف]"


def redact_pii(text: str) -> tuple[str, int]:
    """يُرجع (النصّ بعد التنقيح، عدد ما نُقّح)."""
    if not text:
        return text, 0
    count = 0

    def _sub(pat: re.Pattern, s: str) -> str:
        nonlocal count
        s2, c = pat.subn(PLACEHOLDER, s)
        count += c
        return s2

    out = _sub(_EMAIL, text)
    out = _sub(_PHONE, out)
    out = _sub(_LONGNUM, out)
    return out, count


def redact(text: str) -> str:
    """نسخة مختصرة تُرجع النصّ المنقّح فقط."""
    return redact_pii(text)[0]
