"""إدخال النصّ القانوني إلى RAG | ingest legal prose (notes, GIRs) into rag_chunk.

كتاب التعريفة يحوي — إلى جانب جداول الأكواد — نصًّا قانونيًا: القواعد العامة
لتفسير النظام المنسّق (GIR)، الأحكام التمهيدية، وملاحظات الأقسام والفصول. هذه
الوحدة تستخرج **النثر القانوني فقط** (تُسقط صفوف الجداول) وتخزّنه مقاطعَ في
rag_chunk مع **رقم الصفحة** (عقد العُهدة) ليُجيب /ask مع استشهاد.

يُعيد استخدام pdf_extractor (extract_pages + chunk_pages)، ثم يرشّح المقاطع:
نُبقي النثر ونُسقط المقاطع التي يغلب عليها صفوف التعريفة (أكواد منقّطة).

التشغيل | run:
    python -m app.ingestion.dz_legal "Tarif-2024.pdf" --db tariff_dz_2024.sqlite3 --pages 1-60
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from app.config import settings                      # noqa: E402
from app.ingestion.pdf_extractor import chunk_pages, extract_pages  # noqa: E402
from app.normalize import normalize_query            # noqa: E402

_CODE_LINE = re.compile(r"^\s*\d{2,4}[.\s]\d{2}", re.MULTILINE)   # سطر جدول تعريفة
_WORD = re.compile(r"[A-Za-zÀ-ÿؐ-ۿ]{3,}")


def _is_prose(text: str) -> bool:
    """نثر قانوني وليس جدولًا | keep legal prose, drop tariff-table-heavy chunks."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return False
    code_lines = sum(1 for ln in lines if _CODE_LINE.match(ln))
    words = len(_WORD.findall(text))
    # نثر: قليل من أسطر الأكواد + كثافة كلمات كافية
    return code_lines / len(lines) < 0.30 and words >= 12


def ingest_legal(conn, version_id: int, pdf_path: Path,
                 page_range: tuple[int, int] | None = None) -> dict:
    doc_id = conn.execute(
        "INSERT INTO source_document (version_id, filename, file_type, language) "
        "VALUES (?,?, 'pdf', 'fr')",
        (version_id, pdf_path.name + " [legal]"),
    ).lastrowid

    pages = extract_pages(pdf_path, page_range)   # يقرأ النطاق فقط (أسرع)
    chunks = chunk_pages(pages, max_chars=900, overlap=100)

    kept = 0
    for ch in chunks:
        if not ch.get("page_number") or not _is_prose(ch["content"]):
            continue
        conn.execute(
            """INSERT INTO rag_chunk (document_id, version_id, chunk_index, content,
               content_norm, content_lang, page_number, article_ref, metadata)
               VALUES (?,?,?,?,?, 'fr', ?,?, NULL)""",
            (doc_id, version_id, ch["chunk_index"], ch["content"],
             normalize_query(ch["content"]), ch["page_number"], ch.get("article_ref")),
        )
        kept += 1
    conn.commit()
    return {"document_id": doc_id, "chunks_total": len(chunks), "chunks_kept": kept}


def main(argv=None) -> None:
    from app.console import enable_utf8
    enable_utf8()
    ap = argparse.ArgumentParser(description="إدخال النصّ القانوني إلى RAG")
    ap.add_argument("pdf")
    ap.add_argument("--db", default=str(settings.DEMO_DB_PATH))
    ap.add_argument("--pages", help="نطاق صفحات مثل 1-60 (افتراضيًا الكل)")
    args = ap.parse_args(argv)

    rng = None
    if args.pages:
        a, b = args.pages.split("-")
        rng = (int(a), int(b))

    conn = sqlite3.connect(args.db)
    conn.execute("PRAGMA foreign_keys=ON")
    vid = conn.execute("SELECT id FROM tariff_version WHERE status='active' ORDER BY id DESC LIMIT 1").fetchone()[0]
    st = ingest_legal(conn, vid, Path(args.pdf), rng)
    print(f"✅ مقاطع قانونية | legal chunks kept: {st['chunks_kept']} / {st['chunks_total']}")
    conn.close()


if __name__ == "__main__":
    main()
