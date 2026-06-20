"""تحليل أكواد النظام المنسّق + مفتاح التحقق | HS code parsing & check-key.

تشريح الكود الجمركي الوطني (10 أرقام) المبني على النظام المنسّق العالمي (HS)
الصادر عن المنظمة العالمية للجمارك (WCO):

    1 2 3 4 5 6 7 8 9 10
    └┬┘                      الفصل      Chapter      (رقمان)
    └──┬──┘                  البند      Heading      (4 أرقام)
    └────┬────┘              البند الفرعي الدولي  Subheading / HS6 (6 أرقام، عالمي WCO)
    └──────────┬──────────┘  التفصيل الوطني        National subdivision (حتى 10 أرقام)

مفتاح التحقق (clé de contrôle / check key):
    بعض التعريفات الوطنية (مثل المغرب العربي: تونس، الجزائر) تُلحق برقم
    التعريفة رقمَ تحقّق محسوبًا بخوارزمية modulo. الخوارزمية الدقيقة تختلف
    من بلد لآخر. لذلك نخزّن المفتاح كحقل، ونوفّر نظام "خوارزميات قابلة
    للتركيب" (pluggable) — تُسجّل خوارزمية بلدك الرسمية وتصبح فعّالة دون
    تعديل بقية النظام.

    ⚠️  الخوارزميات المرفقة أدناه أمثلة توضيحية شائعة (mod 11 / mod 97).
        لا تعتبرها رسمية — تحقّق من كتاب التعريفة الرسمي لبلدك وسجّل
        الخوارزمية الصحيحة عبر  register_check_key_algorithm().
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

_DIGITS = re.compile(r"\d")


def digits_only(code: str | None) -> str:
    """يُبقي الأرقام فقط (يحذف النقاط/المسافات) | keep only the digits of a code."""
    if not code:
        return ""
    return "".join(_DIGITS.findall(code))


@dataclass(frozen=True)
class ParsedHsCode:
    """تشريح كود مُحلَّل | the decomposed parts of an HS/national code."""
    raw: str
    digits: str
    chapter: str          # الفصل (رقمان)
    heading: str          # البند (4 أرقام)
    hs6: str              # البند الفرعي الدولي (6 أرقام)
    national: str         # الكود الوطني الكامل (حتى 10)
    check_key: str | None # مفتاح التحقق إن فُصل عنه | optional separate check digit

    @property
    def is_valid_length(self) -> bool:
        return len(self.national) in (6, 8, 10)


def parse(code: str | None, check_key: str | None = None) -> ParsedHsCode:
    """يحلّل سلسلة كود إلى مكوّناته الهرمية | decompose a code string.

    يقبل صيغًا مثل: "8517.12.00.00" أو "8517120000" أو "85 17 12".
    """
    digits = digits_only(code)
    national = digits[:10]
    return ParsedHsCode(
        raw=(code or "").strip(),
        digits=digits,
        chapter=national[:2],
        heading=national[:4],
        hs6=national[:6],
        national=national,
        check_key=(check_key.strip() if check_key else None),
    )


def format_dotted(code: str, pattern: tuple[int, ...] = (4, 2, 2, 2)) -> str:
    """تنسيق منقّط للعرض | group digits for display, e.g. 8517.12.00.00."""
    digits = digits_only(code)
    out, i = [], 0
    for size in pattern:
        if i >= len(digits):
            break
        out.append(digits[i : i + size])
        i += size
    if i < len(digits):
        out.append(digits[i:])
    return ".".join(out)


# --- مفتاح التحقق القابل للتركيب | pluggable check-key algorithms ------------

# توقيع الخوارزمية: تأخذ أرقام الكود وتُعيد رقم/سلسلة التحقق المتوقّعة
CheckKeyFn = Callable[[str], str]
_ALGORITHMS: dict[str, CheckKeyFn] = {}


def register_check_key_algorithm(name: str, fn: CheckKeyFn) -> None:
    """سجّل خوارزمية مفتاح التحقق الرسمية لبلدك | register your country's algorithm."""
    _ALGORITHMS[name] = fn


def available_algorithms() -> list[str]:
    return sorted(_ALGORITHMS)


def compute_check_key(code: str, algorithm: str) -> str:
    digits = digits_only(code)
    if algorithm not in _ALGORITHMS:
        raise KeyError(
            f"خوارزمية غير مسجّلة: {algorithm!r}. المتاح: {available_algorithms()}"
        )
    return _ALGORITHMS[algorithm](digits)


def validate_check_key(code: str, key: str, algorithm: str) -> bool:
    """يتحقق أن المفتاح يطابق الكود وفق الخوارزمية المختارة."""
    return compute_check_key(code, algorithm) == str(key).strip()


def check_key_validation_available() -> bool:
    """هل سُجّلت خوارزمية تحقّق رسمية؟ | is any official algorithm registered?"""
    return bool(_ALGORITHMS)


# ---- قوالب توضيحية (NON-AUTHORITATIVE) — غير مسجّلة عمدًا --------------------
# هذه أمثلة على شكل خوارزميات modulo الشائعة. لا تُسجَّل تلقائيًا، ولن تُستخدم،
# لأن مفتاح التحقق اصطلاح وطني غير منشور: حسابُه دون تأكيد رسمي يُنتج أرقامًا
# خاطئة. بعد أن تحصل على الخوارزمية الصحيحة كتابةً من إدارة الجمارك وتتحقّق
# منها على عيّنة من الأكواد الحقيقية، سجّلها بنفسك:
#
#     from app.hs_code import register_check_key_algorithm
#     register_check_key_algorithm("tn_official", my_verified_fn)
#
# These templates illustrate the SHAPE only. They are intentionally NOT
# registered. The default, safe behavior is: store check_key verbatim, never
# compute or "validate" it.

def example_mod11_template(digits: str) -> str:  # noqa: D401 — قالب فقط
    weights = list(range(2, 2 + len(digits)))
    total = sum(int(d) * w for d, w in zip(reversed(digits), weights))
    r = total % 11
    return "X" if r == 10 else str(r)


def example_mod97_template(digits: str) -> str:
    return f"{int(digits or '0') % 97:02d}"


if __name__ == "__main__":
    p = parse("8517.12.00.00", check_key="7")
    print("digits  :", p.digits)
    print("chapter :", p.chapter, "| heading:", p.heading, "| hs6:", p.hs6)
    print("dotted  :", format_dotted(p.national))
    print("check_key (stored verbatim, NOT computed):", p.check_key)
    print("validation available?:", check_key_validation_available())
