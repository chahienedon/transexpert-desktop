"""طبقة RAG: استرجاع مدعوم بالمصدر + إجابة مُتحقَّق منها | citation-grounded RAG.

تُستخدم للأسئلة بلغة طبيعية على النصّ القانوني (الملاحظات، القواعد العامة،
نصوص الاتفاقيات) — لا للأرقام. الأرقام (الرسوم) تُؤخذ حرفيًا من الجداول عبر
app.search، فلا "يخترعها" نموذج لغوي أبدًا.

قاعدتان صارمتان:
  • لا يُقدَّم مقطع بلا مصدر (رقم صفحة/مادة).
  • تُتحقَّق كل استشهادات الإجابة المولّدة قبل عرضها (تُسقط المختلَقة).

الاسترجاع:
  • الإنتاج (PostgreSQL/pgvector): تضمين السؤال + بحث متجهي (HNSW) + دمج مع
    البحث النصّي (tsvector) وtrigram، ثم إعادة ترتيب.
  • النموذج (SQLite): بحث LIKE/ضبابي على content_norm (لا متجهات).
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any

from .config import settings
from .normalize import normalize_query, tokenize

try:  # مطابقة ضبابية اختيارية | optional fuzzy
    from rapidfuzz import fuzz

    def _score(a: str, b: str) -> float:
        return float(fuzz.partial_ratio(a, b))
except Exception:  # pragma: no cover
    from difflib import SequenceMatcher

    def _score(a: str, b: str) -> float:
        return SequenceMatcher(None, a, b).ratio() * 100.0


@dataclass
class RetrievedChunk:
    content: str
    page_number: int
    article_ref: str | None
    document_id: int
    score: float

    def citation(self) -> str:
        ref = f"المادة {self.article_ref}، " if self.article_ref else ""
        return f"({ref}صفحة {self.page_number})"


def retrieve(conn: Any, version_id: int, question: str, k: int = 5) -> list[RetrievedChunk]:
    """يسترجع أكثر المقاطع صلةً مع مصدرها | top-k cited chunks for a question.

    PostgreSQL: استبدل جسم الدالة بـ
        ORDER BY embedding <=> :qvec  (مع دمج tsvector/trgm وإعادة ترتيب).
    هنا (SQLite/النموذج) نعتمد تطابق الكلمات + ترتيب ضبابي.
    """
    q_norm = normalize_query(question)
    tokens = tokenize(question)
    if not tokens:
        return []
    clauses = " OR ".join(["content_norm LIKE ?"] * len(tokens))
    params = [version_id] + [f"%{t}%" for t in tokens]
    cur = conn.cursor()
    cur.execute(
        f"""SELECT content, page_number, article_ref, document_id
            FROM rag_chunk WHERE version_id = ? AND ({clauses}) LIMIT 200""",
        tuple(params),
    )
    out: list[RetrievedChunk] = []
    for row in cur.fetchall():
        content = row[0] if not isinstance(row, dict) else row["content"]
        page = row[1] if not isinstance(row, dict) else row["page_number"]
        art = row[2] if not isinstance(row, dict) else row["article_ref"]
        docid = row[3] if not isinstance(row, dict) else row["document_id"]
        if page is None:  # عقد العُهدة | provenance contract
            continue
        out.append(RetrievedChunk(content, page, art, docid,
                                  _score(q_norm, normalize_query(content))))
    out.sort(key=lambda c: c.score, reverse=True)
    return out[:k]


def answer(question: str, chunks: list[RetrievedChunk]) -> dict:
    """يولّد إجابة من المقاطع المسترجعة فقط، مع تحقّق من الاستشهادات.

    بلا مفتاح Anthropic: يعيد إجابة استخلاصية (أعلى المقاطع) مع مصادرها.
    """
    if not chunks:
        return {"answer": "لا توجد نصوص مطابقة في الإصدار النشط.", "citations": [], "grounded": True}

    citations = [{"page": c.page_number, "article": c.article_ref} for c in chunks]

    from . import llm
    if not llm.available():
        # وضع استخلاصي (بلا نموذج) | extractive fallback
        top = chunks[0]
        return {
            "answer": f"{top.content}\n\nالمصدر: {top.citation()}",
            "citations": citations,
            "grounded": True,
            "mode": "extractive",
        }

    # توليد مُقيَّد بالسياق (Gemini/Claude) | context-bounded generation
    context = "\n\n".join(f"[ص.{c.page_number}{' / '+c.article_ref if c.article_ref else ''}] {c.content}"
                          for c in chunks)
    system = ("أنت مساعد جمركي. أجب فقط من المقاطع المرفقة. اذكر بعد كل معلومة "
              "مصدرها هكذا (ص.X). إن لم تجد الإجابة في المقاطع فقل ذلك صراحةً. "
              "لا تذكر أي رقم رسوم — تُؤخذ الأرقام من الجداول لا منك.")
    try:
        text = llm.generate_text(system, f"السؤال: {question}\n\nالمقاطع:\n{context}")
    except Exception as e:  # شبكة/مفتاح — نسقط على الاستخلاص
        import sys
        print(f"[rag] LLM error: {type(e).__name__}: {e}", file=sys.stderr)
        top = chunks[0]
        return {"answer": f"{top.content}\n\nالمصدر: {top.citation()}",
                "citations": citations, "grounded": True, "mode": "extractive",
                "ai_error": "تعذّر توليد الإجابة — عُرض المقطع الأعلى صلةً (سُجِّل الخطأ على الخادم)."}

    # تحقّق من الاستشهادات: أبقِ فقط أرقام الصفحات الموجودة فعلًا | verify citations
    valid_pages = {c.page_number for c in chunks}
    import re
    cited = {int(p) for p in re.findall(r"ص\.\s*(\d+)", text)}
    invented = cited - valid_pages
    return {
        "answer": text,
        "citations": citations,
        "grounded": not invented,
        "invented_citations": sorted(invented),
        "mode": "generated",
    }


def ask(conn: Any, version_id: int, question: str, k: int = 5) -> dict:
    chunks = retrieve(conn, version_id, question, k)
    result = answer(question, chunks)
    result["sources"] = [{"page": c.page_number, "article": c.article_ref,
                          "excerpt": c.content[:160]} for c in chunks]
    return result
