"""استخراج PDF إلى مقاطع RAG | PDF -> citation-grounded RAG chunks.

يستخرج نصّ كل صفحة، ويقطّعه إلى مقاطع تحفظ **رقم الصفحة** ومرجع المادة،
ثم يخزّنها في rag_chunk. عقد العُهدة: لا يُخزَّن مقطع بلا رقم صفحة.

في الإنتاج: يُولَّد تضمين متجهي (sentence-transformers/BGE-M3) ويُكتب في
عمود embedding (PostgreSQL/pgvector). في النموذج (SQLite) نكتفي بـ
content_norm للبحث النصّي/الضبابي.

التشغيل | run:
    python -m app.ingestion.pdf_extractor book.pdf --version-id 1
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from app.config import settings           # noqa: E402
from app.normalize import normalize_query  # noqa: E402

# كشف بداية مادة/ملاحظة/فصل (عربي + فرنسي) | detect article/note/chapter headers
_ARTICLE_RE = re.compile(
    r"(?:المادة|الفصل|ملاحظة|قاعدة|Article|Note|Chapitre|Section)\s*[:\-]?\s*[0-9IVXL]+",
    re.IGNORECASE,
)


def extract_pages(pdf_path: Path,
                  page_range: tuple[int, int] | None = None) -> list[tuple[int, str]]:
    """يُرجع [(رقم الصفحة, نص الصفحة)] | per-page text with 1-based page numbers.

    page_range (1-based, شامل) يقصُر القراءة على نطاق صفحات لتسريع المعالجة.
    يكشف ما إذا كان الـ PDF نصّيًا أم ممسوحًا ضوئيًا (يحتاج OCR).
    """
    try:
        import pdfplumber
    except ImportError as e:  # pragma: no cover
        raise SystemExit("يتطلب: pip install pdfplumber") from e

    pages: list[tuple[int, str]] = []
    empty = 0
    with pdfplumber.open(str(pdf_path)) as pdf:
        lo, hi = page_range or (1, len(pdf.pages))
        for i in range(lo, min(hi, len(pdf.pages)) + 1):
            text = pdf.pages[i - 1].extract_text() or ""
            if len(text.strip()) < 5:
                empty += 1
            pages.append((i, text))
    if pages and empty / len(pages) > 0.6:
        print("⚠️  يبدو أن الـ PDF ممسوح ضوئيًا (صور). يلزم OCR — وجودة OCR "
              "العربية خطر حقيقي. فضّل المصدر الرقمي/Excel إن توفّر.", file=sys.stderr)
    return pages


def chunk_pages(pages: list[tuple[int, str]], max_chars: int = 1200,
                overlap: int = 150) -> list[dict]:
    """تقطيع يحفظ رقم الصفحة ومرجع المادة | page-aware chunking.

    يقطّع حسب الفقرات أولًا ثم يجمّعها حتى max_chars، ولا يدمج عبر الصفحات
    كي لا يُفقد رقم الصفحة (الاستشهاد). الحجم/التداخل اضبطهما على بياناتك.
    """
    chunks: list[dict] = []
    idx = 0
    for page_no, text in pages:
        if not text.strip():
            continue
        current_article = None
        buf = ""
        for para in re.split(r"\n\s*\n", text):
            para = para.strip()
            if not para:
                continue
            m = _ARTICLE_RE.search(para)
            if m:
                current_article = m.group(0).strip()
            if len(buf) + len(para) + 1 > max_chars and buf:
                chunks.append({"chunk_index": idx, "page_number": page_no,
                               "article_ref": current_article, "content": buf.strip()})
                idx += 1
                buf = buf[-overlap:] + "\n" + para if overlap else para
            else:
                buf = f"{buf}\n{para}" if buf else para
        if buf.strip():
            chunks.append({"chunk_index": idx, "page_number": page_no,
                           "article_ref": current_article, "content": buf.strip()})
            idx += 1
    return chunks


def embed_texts(texts: list[str]):
    """تضمين متجهي (إنتاج) | embeddings; returns None if model unavailable."""
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:  # pragma: no cover
        return None
    model = SentenceTransformer(settings.EMBEDDING_MODEL)
    return model.encode(texts, normalize_embeddings=True).tolist()


def ingest_pdf(conn, version_id: int, pdf_path: Path, embed: bool = False) -> dict:
    """يستخرج ويقطّع ويخزّن المقاطع. يفرض عقد العُهدة (رقم صفحة إلزامي)."""
    doc_id = conn.execute(
        "INSERT INTO source_document (version_id, filename, file_type, page_count, language) "
        "VALUES (?,?, 'pdf', ?, 'mixed')",
        (version_id, pdf_path.name, 0),
    ).lastrowid

    pages = extract_pages(pdf_path)
    conn.execute("UPDATE source_document SET page_count=? WHERE id=?", (len(pages), doc_id))
    chunks = chunk_pages(pages)

    # عقد العُهدة: ارفض أي مقطع بلا رقم صفحة | provenance contract
    valid = [c for c in chunks if c.get("page_number")]
    quarantined = len(chunks) - len(valid)

    vectors = embed_texts([c["content"] for c in valid]) if embed else None

    # SQLite (النموذج) بلا عمود embedding | prototype has no vector column
    is_sqlite = isinstance(conn, sqlite3.Connection)
    for i, c in enumerate(valid):
        meta = {"vector_dim": (len(vectors[i]) if vectors else None)}
        if is_sqlite:
            conn.execute(
                """INSERT INTO rag_chunk (document_id, version_id, chunk_index, content,
                   content_norm, content_lang, page_number, article_ref, metadata)
                   VALUES (?,?,?,?,?, 'mixed', ?,?,?)""",
                (doc_id, version_id, c["chunk_index"], c["content"],
                 normalize_query(c["content"]), c["page_number"], c["article_ref"],
                 json.dumps(meta, ensure_ascii=False)),
            )
        else:  # PostgreSQL — يشمل عمود embedding
            conn.execute(
                """INSERT INTO rag_chunk (document_id, version_id, chunk_index, content,
                   content_norm, content_lang, page_number, article_ref, embedding, metadata)
                   VALUES (%s,%s,%s,%s,%s,'mixed',%s,%s,%s,%s)""",
                (doc_id, version_id, c["chunk_index"], c["content"],
                 normalize_query(c["content"]), c["page_number"], c["article_ref"],
                 (vectors[i] if vectors else None), json.dumps(meta, ensure_ascii=False)),
            )
    conn.commit()
    return {"document_id": doc_id, "pages": len(pages), "chunks": len(valid),
            "quarantined": quarantined, "embedded": bool(vectors)}


def main(argv=None) -> None:
    from app.console import enable_utf8
    enable_utf8()
    ap = argparse.ArgumentParser(description="استخراج PDF إلى مقاطع RAG مع رقم الصفحة")
    ap.add_argument("pdf")
    ap.add_argument("--version-id", type=int, required=True)
    ap.add_argument("--db", default=str(settings.DEMO_DB_PATH))
    ap.add_argument("--embed", action="store_true", help="ولّد تضمينًا متجهيًا (يتطلب النموذج)")
    args = ap.parse_args(argv)

    conn = sqlite3.connect(args.db)
    conn.execute("PRAGMA foreign_keys=ON")
    stats = ingest_pdf(conn, args.version_id, Path(args.pdf), embed=args.embed)
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    conn.close()


if __name__ == "__main__":
    main()
