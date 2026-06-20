#!/usr/bin/env python3
"""تشخيص وإصلاح "لا نتائج للبحث" | diagnose & fix empty search results.

يعمل بـ Python وحده (لا يحتاج خادمًا). يفحص كل قواعد SQLite في جذر المشروع،
ويُظهر القاعدة التي **سيستعملها التطبيق فعليًا** (عبر active_sqlite_path)، ثم:
  • هل يوجد إصدار نشط؟
  • كم عدد الأصناف؟ كم اسمًا عربيًا (product_alias)؟ هل search_text معبّأ؟
  • يُجري بحثًا تجريبيًا بالعربية/الكود ويُظهر النتائج.

التشغيل | run:
    python scripts/diag_search.py                 # تشخيص فقط
    python scripts/diag_search.py --fix           # تشخيص + إصلاح القاعدة الفعّالة
    python scripts/diag_search.py --db tariff_dz_2024.sqlite3 --fix

الإصلاح (--fix) آمن وقابل لإعادة التشغيل (idempotent):
  1) إن لم يوجد إصدار نشط → يفعّل أحدث إصدار.
  2) يحذف الأسماء العربية المنسَّقة السابقة ثم يعيد بذرها (بلا تكرار).
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.console import enable_utf8  # noqa: E402
from app.config import settings      # noqa: E402
from app.search import TariffSearchEngine  # noqa: E402

TEST_QUERIES = ["قمح", "زيت زيتون", "سيارة", "8703", "ble"]


def _active_version(conn) -> int | None:
    row = conn.execute(
        "SELECT id FROM tariff_version WHERE status='active' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return row[0] if row else None


def _latest_version(conn) -> int | None:
    row = conn.execute("SELECT id FROM tariff_version ORDER BY id DESC LIMIT 1").fetchone()
    return row[0] if row else None


def diagnose(db_path: Path) -> None:
    print("\n" + "=" * 70)
    print(f"قاعدة | DB: {db_path}  ({'موجودة' if db_path.exists() else 'غير موجودة!'})")
    print("=" * 70)
    if not db_path.exists():
        return
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    vers = conn.execute(
        "SELECT id, code, status FROM tariff_version ORDER BY id"
    ).fetchall()
    print("الإصدارات | versions:", [(v["id"], v["code"], v["status"]) for v in vers] or "— لا شيء")
    vid = _active_version(conn)
    print("الإصدار النشط | active version id:", vid if vid else "⚠️ لا يوجد إصدار نشط")

    if vid is None:
        print("→ السبب المحتمل: لا إصدار نشط. شغّل مع --fix لتفعيل أحدث إصدار.")
        conn.close()
        return

    n_items = conn.execute(
        "SELECT COUNT(*) FROM tariff_item WHERE version_id=?", (vid,)).fetchone()[0]
    n_alias = conn.execute(
        "SELECT COUNT(*) FROM product_alias WHERE version_id=?", (vid,)).fetchone()[0]
    n_ar = conn.execute(
        "SELECT COUNT(*) FROM product_alias WHERE version_id=? AND lang='ar'", (vid,)).fetchone()[0]
    n_search = conn.execute(
        "SELECT COUNT(*) FROM tariff_item WHERE version_id=? AND COALESCE(search_text,'')<>''",
        (vid,)).fetchone()[0]
    print(f"الأصناف | items: {n_items} | search_text معبّأ: {n_search}")
    print(f"الأسماء (alias): {n_alias} | منها عربية | arabic: {n_ar}")

    if n_items == 0:
        print("→ السبب: لا أصناف في الإصدار النشط (الاستيراد لم ينجح).")
    elif n_ar == 0:
        print("→ ⚠️ السبب الأرجح: لا أسماء عربية مبذورة → البحث بالعربية يرجع فارغًا.")
        print("   الحل: شغّل هذا السكربت مع --fix (يبذر أسماء app/presets/dz_aliases.py).")

    print("\nاختبار البحث | test searches:")
    engine = TariffSearchEngine(conn, vid)
    for q in TEST_QUERIES:
        try:
            res = engine.search(q, limit=3)
            tag = "✅" if res else "❌"
            top = f" → {res[0].code} ({res[0].match_type} {res[0].score:.0f})" if res else ""
            print(f"  {tag} {q!r}: {len(res)} نتيجة{top}")
        except Exception as e:
            print(f"  ⚠️ {q!r}: خطأ {e}")
    conn.close()


def fix(db_path: Path) -> None:
    from app.presets.dz_aliases import seed_aliases

    print("\n" + "-" * 70)
    print(f"إصلاح | fixing: {db_path}")
    print("-" * 70)
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys=ON")

    vid = _active_version(conn)
    if vid is None:
        latest = _latest_version(conn)
        if latest is None:
            print("✗ لا إصدار في القاعدة — استورد التعريفة أولًا (dz_tarif_pdf). توقّف.")
            conn.close()
            return
        conn.execute("UPDATE tariff_version SET status='active', "
                     "activated_at=datetime('now') WHERE id=?", (latest,))
        conn.commit()
        vid = latest
        print(f"✓ فُعّل الإصدار #{vid} (لم يكن هناك إصدار نشط).")

    # حذف الأسماء المنسَّقة السابقة لجعل البذر idempotent | purge then reseed
    before = conn.execute("SELECT COUNT(*) FROM product_alias WHERE version_id=?",
                          (vid,)).fetchone()[0]
    conn.execute("DELETE FROM product_alias WHERE version_id=? AND source='curated'", (vid,))
    conn.commit()
    st = seed_aliases(conn, vid)
    after = conn.execute("SELECT COUNT(*) FROM product_alias WHERE version_id=?",
                         (vid,)).fetchone()[0]
    print(f"✓ أسماء عربية مربوطة | aliases linked: {st['links']} "
          f"(الإجمالي: {before} → {after})")
    if st["unmatched"]:
        print(f"  لم تُطابَق (لا أصناف لبنودها في هذه القاعدة): "
              f"{[a for a, _ in st['unmatched']]}")
    conn.close()


def main() -> None:
    enable_utf8()
    ap = argparse.ArgumentParser(description="تشخيص/إصلاح بحث بلا نتائج")
    ap.add_argument("--db", help="مسار قاعدة محددة (افتراضيًا القاعدة الفعّالة + كل قواعد الجذر)")
    ap.add_argument("--fix", action="store_true", help="طبّق الإصلاح على القاعدة الفعّالة")
    args = ap.parse_args()

    active = settings.active_sqlite_path()
    print(f"★ القاعدة التي سيستعملها التطبيق فعليًا | app will use: {active}")

    targets = [Path(args.db)] if args.db else sorted(ROOT.glob("*.sqlite3"))
    for db in targets:
        diagnose(db)

    if args.fix:
        target = Path(args.db) if args.db else active
        fix(target)
        print("\nبعد الإصلاح | after fix:")
        diagnose(target)


if __name__ == "__main__":
    main()
