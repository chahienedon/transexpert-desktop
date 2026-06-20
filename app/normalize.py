"""تطبيع النصوص العربية والفرنسية للبحث | Arabic/French text normalization.

محرك البحث الجمركي يستقبل مدخلات بشريّة فوضوية (تشكيل، همزات مختلفة،
أرقام هندية، أحرف فرنسية بلكنات...). هذه الوحدة توحّد كل ذلك في شكل
قابل للمطابقة، دون أي اعتماد خارجي (Python stdlib فقط) كي تعمل في كل مكان.

This module is dependency-free on purpose: it is imported by both the
lightweight SQLite prototype and the production PostgreSQL service.

ملاحظة تقنية: لا نستخدم صنفًا نصّيًا (regex class) للتشكيل العربي، لأن
الحركات هي "علامات مركّبة" (combining marks) يزيلها strip_accents تلقائيًا
عبر تفكيك NFKD. هذا أمتن من كتابة مدى محارف RTL يدويًا.
"""
from __future__ import annotations

import re
import sys
import unicodedata

# --- العربية | Arabic --------------------------------------------------------

# تحويل الأرقام العربية-الهندية والفارسية إلى لاتينية | Arabic-Indic & Persian digits -> ASCII
_DIGIT_MAP = {
    ord(c): str(i % 10)
    for i, c in enumerate(
        "٠١٢٣٤٥٦٧٨٩"  # ٠..٩ (عربي-هندي)
        "۰۱۲۳۴۵۶۷۸۹"  # ۰..۹ (فارسي)
    )
}

# محارف تُحذف كليًّا (تطويل + محارف صفرية العرض) | chars to delete (tatweel + ZW(N)J)
_DELETE = {0x0640: None, 0x200C: None, 0x200D: None}

# توحيد أشكال الحروف المتشابهة | fold visually/semantically equivalent letters
_LETTER_MAP = {
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",   # alef variants -> ا
    "ؤ": "و",                                   # waw-hamza -> و
    "ئ": "ي", "ى": "ي",                         # ya-hamza / alef maqsura -> ي
    "ة": "ه",                                   # ta marbuta -> ه
    "ک": "ك", "ی": "ي",                         # Persian kaf/yeh -> Arabic
}
_LETTER_TRANS = {ord(k): v for k, v in _LETTER_MAP.items()}

_WS = re.compile(r"\s+")
# نُبقي العربية (U+0600–U+06FF) واللاتينية والأرقام والمسافات | keep arabic, latin, digits, ws
_KEEP = re.compile(r"[^0-9a-z؀-ۿ\s]")


def strip_accents(text: str) -> str:
    """إزالة كل العلامات المركّبة | drop all combining marks (Latin accents + Arabic harakat).

    NFKD يفكّك الحرف المركّب إلى أساسٍ + علامة، فنحذف العلامات. هذا يزيل
    التشكيل العربي (الفتحة/الضمة/...) واللكنات الفرنسية (é, è) معًا.
    """
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_arabic(text: str) -> str:
    """توحيد الأرقام والحروف وحذف التطويل | digits + letter folding + tatweel removal."""
    text = text.translate(_DIGIT_MAP)
    text = text.translate(_DELETE)
    text = text.translate(_LETTER_TRANS)
    return text


def normalize_query(text: str | None) -> str:
    """الشكل القياسي القابل للمطابقة لأي مدخل بحث.

    Produces the canonical, comparable form of any search input
    (product name in Arabic or French, or an HS code).
    """
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = normalize_arabic(text)
    text = strip_accents(text)            # يزيل التشكيل العربي واللكنات الفرنسية
    text = text.casefold()
    text = text.replace("œ", "oe").replace("æ", "ae")  # روابط فرنسية | French ligatures
    text = _KEEP.sub(" ", text)
    text = _WS.sub(" ", text).strip()
    return text


def tokenize(text: str | None) -> list[str]:
    """تقطيع إلى كلمات مطبّعة | normalized word tokens (for token-overlap scoring)."""
    norm = normalize_query(text)
    return [t for t in norm.split(" ") if t]


if __name__ == "__main__":  # عرض سريع | quick demo
    try:  # طباعة UTF-8 آمنة على ويندوز (هذه الوحدة مستقلّة بذاتها)
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    samples = [
        "زَيْت الزَّيْتُون",
        "Huile d'olive vierge",
        "TÉLÉPHONES portables",
        "١٢٣ test",
    ]
    for s in samples:
        print(f"{s!r} -> {normalize_query(s)!r}")
