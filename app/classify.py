"""تصنيف ذكي للمنتجات | AI-assisted HS classification.

يفهم وصفًا غامضًا أو اسمًا تجاريًا (عربي/فرنسي) عبر نموذج لغوي (Gemini أو
Claude — يُختار تلقائيًا حسب المفتاح المتوفّر)، يستنتج الفئة الجمركية
(الفصل/البند)، **ثم يطابقها بقاعدتك** لإرجاع أكواد حقيقية.

مبدأ مضادّ للهلوسة: النموذج يقترح **الفصل/البند والكلمات المفتاحية فقط** —
أمّا الأكواد الكاملة (10 أرقام) والرسوم فتُؤخذ حرفيًا من قاعدة بياناتك، ولا
يخترعها النموذج أبدًا. بلا أي مفتاح يسقط تلقائيًا على البحث النصّي.
"""
from __future__ import annotations

from typing import Any

from . import llm
from .hs_code import digits_only, format_dotted
from .search import TariffSearchEngine

_SYSTEM = (
    "أنت مساعد تصنيف جمركي خبير للتعريفة الجزائرية المبنية على النظام المنسّق "
    "العالمي (HS / SH). يصف المستخدم منتجًا قد يكون غامضًا أو اسمًا تجاريًا "
    "(بالعربية أو الفرنسية). استنتج ماهية المنتج فعليًا، ثم اقترح أرجح الفصول "
    "(رقمان) والبنود (4 أرقام) من النظام المنسّق. قدّم كلمات مفتاحية بالفرنسية "
    "تطابق صياغة كتاب التعريفة (الكتاب الجزائري بالفرنسية) وأخرى بالعربية. "
    "لا تخترع أكوادًا وطنية كاملة (10 أرقام) — اكتفِ بالفصل والبند. عند عدم "
    "التأكد أعطِ عدة احتمالات وثقة منخفضة. اجعل التعليل موجزًا بالعربية."
)

# مخطط المخرجات البنيوية (يعمل في Gemini وClaude) | structured-output schema
_SCHEMA = {
    "type": "object",
    "properties": {
        "product_understanding": {"type": "string"},
        "likely_chapters": {"type": "array", "items": {"type": "string"}},
        "likely_headings": {"type": "array", "items": {"type": "string"}},
        "keywords_fr": {"type": "array", "items": {"type": "string"}},
        "keywords_ar": {"type": "array", "items": {"type": "string"}},
        "confidence": {"type": "string"},
        "reasoning": {"type": "string"},
    },
    "required": ["product_understanding", "likely_chapters", "likely_headings",
                 "keywords_fr", "keywords_ar", "confidence", "reasoning"],
    "additionalProperties": False,
}


def _suggest(text: str) -> dict[str, Any]:
    return llm.generate_json(_SYSTEM, f"المنتج المطلوب تصنيفه:\n{text}", _SCHEMA)


def _lite_from_row(row: Any) -> dict[str, Any]:
    g = (lambda k: row[k]) if not isinstance(row, dict) else row.get
    code = g("code") or ""
    return {
        "item_id": g("id"), "code": code, "code_dotted": format_dotted(code),
        "check_key": g("check_key"),
        "description": g("description_ar") or g("description_fr") or "",
        "chapter_code": g("chapter_code"), "heading_code": g("heading_code"),
        "source_page": g("source_page"),
    }


def _lite_from_result(r: Any) -> dict[str, Any]:
    return {
        "item_id": r.item_id, "code": r.code, "code_dotted": r.code_dotted,
        "check_key": r.check_key,
        "description": r.description_ar or r.description_fr or "",
        "chapter_code": r.chapter_code, "heading_code": r.heading_code,
        "source_page": r.source_page,
    }


def _ground(conn, engine: TariffSearchEngine, version_id: int, sug: dict,
            limit: int) -> list[dict[str, Any]]:
    """يحوّل اقتراح الذكاء الاصطناعي إلى أكواد حقيقية من القاعدة."""
    found: dict[str, dict[str, Any]] = {}

    def consider(lite: dict, basis: str, score: float):
        code = lite["code"]
        prev = found.get(code)
        if prev is None or score > prev["score"]:
            found[code] = {**lite, "basis": basis, "score": score}
        elif basis not in prev["basis"]:
            prev["basis"] += " + " + basis

    # 1) الأصناف تحت البنود المقترحة (أكواد حقيقية، إشارة قويّة)
    for hd in (sug.get("likely_headings") or [])[:6]:
        hd = digits_only(hd)[:4]
        if len(hd) < 4:
            continue
        for row in conn.execute(
            "SELECT * FROM tariff_item WHERE version_id=? AND heading_code=? LIMIT 30",
            (version_id, hd),
        ).fetchall():
            consider(_lite_from_row(row), f"بند مقترح {hd}", 92.0)

    # 2) الأصناف في الفصول المقترحة (عند غياب بنود مطابقة)
    if not found:
        for ch in (sug.get("likely_chapters") or [])[:4]:
            ch = digits_only(ch)[:2]
            if len(ch) < 2:
                continue
            for row in conn.execute(
                "SELECT * FROM tariff_item WHERE version_id=? AND chapter_code=? LIMIT 15",
                (version_id, ch),
            ).fetchall():
                consider(_lite_from_row(row), f"فصل مقترح {ch}", 70.0)

    # 3) بحث بالكلمات المفتاحية (فرنسي + عربي)
    kws = " ".join((sug.get("keywords_fr") or []) + (sug.get("keywords_ar") or [])).strip()
    if kws:
        for r in engine.search(kws, limit=20):
            consider(_lite_from_result(r), f"كلمة مفتاحية ({r.match_type})", float(r.score))

    ranked = sorted(found.values(), key=lambda x: x["score"], reverse=True)
    return ranked[:limit]


def classify(conn, version_id: int, text: str, limit: int = 8) -> dict[str, Any]:
    """يصنّف وصف منتج: فهم بالذكاء الاصطناعي + أكواد حقيقية من القاعدة."""
    engine = TariffSearchEngine(conn, version_id)
    out: dict[str, Any] = {"query": text, "ai_used": False, "provider": llm.name(),
                           "candidates": []}

    sug = None
    if llm.available():
        try:
            sug = _suggest(text)
            out["ai_used"] = True
        except Exception as e:  # مفتاح/شبكة/رفض — نسقط على البحث النصّي
            import sys
            print(f"[classify] LLM error: {type(e).__name__}: {e}", file=sys.stderr)
            out["ai_error"] = "تعذّر تشغيل الذكاء الاصطناعي — عُرض بحثٌ نصّي (سُجِّل الخطأ على الخادم)."

    if sug:
        out.update({
            "understanding": sug.get("product_understanding"),
            "reasoning": sug.get("reasoning"),
            "confidence": sug.get("confidence"),
            "likely_chapters": sug.get("likely_chapters"),
            "likely_headings": sug.get("likely_headings"),
            "keywords": {"fr": sug.get("keywords_fr"), "ar": sug.get("keywords_ar")},
        })
        out["candidates"] = _ground(conn, engine, version_id, sug, limit)
    else:
        out["candidates"] = [_lite_from_result(r) for r in engine.search(text, limit=limit)]
        out.setdefault("note",
                       "الذكاء الاصطناعي غير مفعّل (لا مفتاح) — عُرض بحثٌ نصّي.")

    out["disclaimer"] = ("اقتراح آليّ مساعِد — تحقّق من الكود والرسوم من رقم الصفحة "
                         "في الكتاب الرسمي قبل الاعتماد.")
    return out
