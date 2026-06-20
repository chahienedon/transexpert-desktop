"""محمّل التعريفة من Excel/CSV | structured tariff loader (Excel/CSV).

يحوّل ملف التعريفة المهيكل (الذي تصدّره من PDF أو تعدّه يدويًا) إلى أسطر
في قاعدة البيانات، ضمن "إصدار مسوّدة" جديد. ثم تفعّله بأمان عبر
activate_version() — وهذا هو جوهر "التحديث الديناميكي".

يعمل على اتصال sqlite3 (النموذج) أو أي اتصال DB-API. CSV عبر المكتبة
القياسية؛ XLSX يتطلب openpyxl (اختياري).

التشغيل | run:
    python -m app.ingestion.excel_loader path/to/tarif.csv \\
        --code TN-2027 --country Tunisia --activate
"""
from __future__ import annotations

import argparse
import csv
import sqlite3
import sys
from pathlib import Path
from typing import Iterable, Iterator

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from app.config import settings           # noqa: E402
from app.hs_code import digits_only       # noqa: E402
from app.normalize import normalize_query  # noqa: E402

# خريطة الأعمدة: عدّلها لتطابق رؤوس ملفك | edit to match YOUR file's headers.
# المفتاح = الحقل الداخلي، القيمة = اسم العمود في ملفك.
COLUMN_MAP = {
    "code":           "code",            # الكود الوطني (10 أرقام)
    "check_key":      "cle",             # مفتاح التحقق (يُنقل حرفيًا)
    "description_ar": "designation_ar",
    "description_fr": "designation_fr",
    "unit":           "unite",
    "di":             "DI",              # الرسم الجمركي ٪ | import duty %
    "tva":            "TVA",             # ٪
    "dc":             "DC",              # الأداء على الاستهلاك ٪
    "source_page":    "page",
}

# أنواع الرسوم العمودية في الملف -> (code, اسم عربي, اسم فرنسي, ترتيب الاحتساب)
_DUTY_COLUMNS = {
    "di":  ("DI",  "الرسم الجمركي عند الاستيراد", "Droit d'importation", 1, "القيمة الجمركية CIF"),
    "dc":  ("DC",  "الأداء على الاستهلاك",        "Droit de consommation", 2, "القيمة الجمركية + DI"),
    "tva": ("TVA", "الضريبة على القيمة المضافة",  "TVA", 3, "القيمة الجمركية + الرسوم"),
}


# --- قراءة الملف | file reading ----------------------------------------------

def read_rows(path: Path) -> Iterator[dict]:
    """يقرأ CSV (stdlib) أو XLSX (openpyxl) كقاموس لكل سطر."""
    suffix = path.suffix.lower()
    if suffix in (".csv", ".txt"):
        with path.open(encoding="utf-8-sig", newline="") as f:
            yield from csv.DictReader(f)
    elif suffix in (".xlsx", ".xlsm"):
        try:
            from openpyxl import load_workbook
        except ImportError as e:  # pragma: no cover
            raise SystemExit("XLSX يتطلب: pip install openpyxl") from e
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        rows = ws.iter_rows(values_only=True)
        header = [str(c).strip() if c is not None else "" for c in next(rows)]
        for r in rows:
            yield {header[i]: r[i] for i in range(len(header))}
    else:
        raise SystemExit(f"امتداد غير مدعوم | unsupported: {suffix}")


# --- التحقق | validation -----------------------------------------------------

class RowError(ValueError):
    pass


def _clean_code(raw) -> str:
    code = digits_only(str(raw or ""))
    if not (6 <= len(code) <= 12):
        raise RowError(f"كود غير صالح | invalid code: {raw!r}")
    return code


def _num(raw):
    if raw is None or str(raw).strip() in ("", "-", "—"):
        return None
    try:
        return float(str(raw).replace("%", "").replace(",", ".").strip())
    except ValueError:
        raise RowError(f"رقم غير صالح | invalid number: {raw!r}")


# --- الكتابة في قاعدة البيانات | DB writes -----------------------------------

def create_draft_version(conn, code: str, country: str, title: str = "",
                         hs_edition: str = "", source_note: str = "") -> int:
    cur = conn.execute(
        """INSERT INTO tariff_version (code, country, title, hs_edition, status, source_note)
           VALUES (?,?,?,?, 'draft', ?)""",
        (code, country, title or code, hs_edition, source_note),
    )
    vid = cur.lastrowid
    conn.execute(
        "INSERT INTO audit_log (action, entity_table, entity_id, version_id, note) "
        "VALUES ('insert','tariff_version',?,?, 'create draft')",
        (vid, vid),
    )
    return vid


def _duty_type_id(conn, code, name_ar, name_fr) -> int:
    row = conn.execute("SELECT id FROM duty_type WHERE code = ?", (code,)).fetchone()
    if row:
        return row[0]
    return conn.execute(
        "INSERT INTO duty_type (code, name_ar, name_fr) VALUES (?,?,?)",
        (code, name_ar, name_fr),
    ).lastrowid


def _ensure_chapter_heading(conn, vid: int, code: str, cache: dict) -> int | None:
    ch, hd = code[:2], code[:4]
    if ("ch", ch) not in cache:
        row = conn.execute("SELECT id FROM hs_chapter WHERE version_id=? AND code=?", (vid, ch)).fetchone()
        cache[("ch", ch)] = row[0] if row else conn.execute(
            "INSERT INTO hs_chapter (version_id, code) VALUES (?,?)", (vid, ch)).lastrowid
    if ("hd", hd) not in cache:
        row = conn.execute("SELECT id FROM hs_heading WHERE version_id=? AND code=?", (vid, hd)).fetchone()
        cache[("hd", hd)] = row[0] if row else conn.execute(
            "INSERT INTO hs_heading (version_id, chapter_id, code) VALUES (?,?,?)",
            (vid, cache[("ch", ch)], hd)).lastrowid
    return cache[("hd", hd)]


def load_rows(conn, vid: int, rows: Iterable[dict], doc_id: int | None = None,
              column_map: dict = COLUMN_MAP) -> dict:
    """يحمّل الأسطر إلى الإصدار vid. يُرجع إحصاءات + أخطاء الأسطر المرفوضة."""
    m = column_map
    cache: dict = {}
    stats = {"items": 0, "duties": 0, "skipped": 0, "errors": []}

    for n, row in enumerate(rows, start=2):  # 2 = أول سطر بيانات بعد الترويسة
        try:
            code = _clean_code(row.get(m["code"]))
            desc_ar = (row.get(m["description_ar"]) or "").strip() or None
            desc_fr = (row.get(m["description_fr"]) or "").strip() or None
            unit = (row.get(m.get("unit", "")) or "").strip() or None
            page = row.get(m.get("source_page", ""))
            page = int(page) if str(page or "").strip().isdigit() else None
            search = normalize_query(" ".join(filter(None, [desc_ar, desc_fr])))
            heading_id = _ensure_chapter_heading(conn, vid, code, cache)

            iid = conn.execute(
                """INSERT INTO tariff_item
                   (version_id, heading_id, code, check_key, chapter_code, heading_code,
                    hs6, description_ar, description_fr, unit_qty, search_text, source_page)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (vid, heading_id, code, str(row.get(m.get("check_key", "")) or "") or None,
                 code[:2], code[:4], code[:6], desc_ar, desc_fr, unit, search, page),
            ).lastrowid
            stats["items"] += 1

            for key, (dcode, nar, nfr, order, base) in _DUTY_COLUMNS.items():
                col = m.get(key)
                if not col or col not in row:
                    continue
                rate = _num(row.get(col))
                if rate is None:
                    continue
                dtid = _duty_type_id(conn, dcode, nar, nfr)
                conn.execute(
                    """INSERT INTO duty_rate (version_id, tariff_item_id, duty_type_id,
                       rate_type, rate_percent, assiette_base, cascade_order, source_page, notes)
                       VALUES (?,?,?, 'ad_valorem', ?,?,?,?, 'imported')""",
                    (vid, iid, dtid, rate, base, order, page),
                )
                stats["duties"] += 1
        except RowError as e:
            stats["skipped"] += 1
            stats["errors"].append(f"سطر {n}: {e}")
    conn.commit()
    return stats


def activate_version(conn, vid: int) -> None:
    """تفعيل ذرّي: أرشفة الإصدار النشط الحالي وتعيين الجديد نشطًا.

    Atomic-ish swap. في PostgreSQL يضمن فهرس one_active_version عدمَ وجود
    إصدارين نشطين معًا.
    """
    with conn:  # معاملة | transaction
        conn.execute(
            "UPDATE tariff_version SET status='archived', effective_to=date('now') "
            "WHERE status='active'"
        )
        conn.execute(
            "UPDATE tariff_version SET status='active', activated_at=datetime('now') WHERE id=?",
            (vid,),
        )
        conn.execute(
            "INSERT INTO audit_log (action, entity_table, entity_id, version_id, note) "
            "VALUES ('activate_version','tariff_version',?,?, 'activated')",
            (vid, vid),
        )


# --- واجهة سطر الأوامر | CLI --------------------------------------------------

def main(argv=None) -> None:
    from app.console import enable_utf8
    enable_utf8()
    ap = argparse.ArgumentParser(description="تحميل تعريفة من Excel/CSV إلى قاعدة البيانات")
    ap.add_argument("file", help="مسار CSV/XLSX")
    ap.add_argument("--code", required=True, help="رمز الإصدار، مثل TN-2027")
    ap.add_argument("--country", required=True)
    ap.add_argument("--title", default="")
    ap.add_argument("--hs-edition", default="")
    ap.add_argument("--db", default=str(settings.DEMO_DB_PATH), help="مسار SQLite (للنموذج)")
    ap.add_argument("--activate", action="store_true", help="فعّل الإصدار بعد التحميل")
    args = ap.parse_args(argv)

    conn = sqlite3.connect(args.db)
    conn.execute("PRAGMA foreign_keys=ON")
    vid = create_draft_version(conn, args.code, args.country, args.title, args.hs_edition,
                               source_note=f"loaded from {Path(args.file).name}")
    doc = conn.execute(
        "INSERT INTO source_document (version_id, filename, file_type) VALUES (?,?,?)",
        (vid, Path(args.file).name, Path(args.file).suffix.lstrip(".")),
    ).lastrowid
    conn.commit()

    stats = load_rows(conn, vid, read_rows(Path(args.file)), doc_id=doc)
    print(f"إصدار مسوّدة #{vid} | draft version #{vid}")
    print(f"  أسطر محمّلة | items : {stats['items']}")
    print(f"  رسوم        | duties: {stats['duties']}")
    print(f"  مرفوضة      | skipped: {stats['skipped']}")
    for e in stats["errors"][:10]:
        print("   -", e)

    if args.activate:
        activate_version(conn, vid)
        print(f"✅ تم تفعيل الإصدار #{vid} | activated. لم يلزم أي تعديل برمجي.")
    else:
        print(f"ℹ️  للتفعيل لاحقًا: activate_version(conn, {vid})")
    conn.close()


if __name__ == "__main__":
    main()
