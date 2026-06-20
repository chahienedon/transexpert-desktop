"""ترحيل بيانات SQLite إلى PostgreSQL | migrate the SQLite tariff DB into PostgreSQL.

يفترض أن مخطط الإنتاج مُطبَّق مسبقًا على PostgreSQL (عبر docker-compose الذي
يشغّل db/schema_postgres.sql، أو يدويًا). ينسخ الصفوف محافظًا على المعرّفات
(id) عبر OVERRIDING SYSTEM VALUE فتبقى المفاتيح الأجنبية صحيحة، ثم يضبط
متتاليات الـ identity.

⚠️ لم يُختبَر على خادم PostgreSQL حيّ في هذه البيئة (لا Docker متاح هنا).
   راجِع المخرجات عند أول تشغيل. يتطلب: pip install "psycopg[binary]".

التشغيل | run:
    python scripts/sqlite_to_postgres.py \
        --sqlite tariff_dz_2024.sqlite3 \
        --pg "postgresql://tariff:tariff@localhost:5432/tariff"
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import date, datetime

# ترتيب يحترم المفاتيح الأجنبية | FK-safe insertion order
TABLE_ORDER = [
    "tariff_version", "source_document", "hs_chapter", "hs_heading",
    "geographical_area", "trade_agreement", "tariff_item", "product_alias",
    "duty_type", "duty_rate", "preference_measure", "measure_condition",
    "restriction", "legal_note", "rag_chunk", "audit_log",
]


def _sqlite_columns(scon, table) -> list[str]:
    return [r[1] for r in scon.execute(f"PRAGMA table_info({table})")]


def _pg_columns(pcur, table) -> dict[str, str]:
    """يُرجع {اسم العمود: نوع البيانات} للأعمدة غير المولّدة | non-generated cols + types."""
    pcur.execute(
        """SELECT column_name, data_type FROM information_schema.columns
           WHERE table_schema='public' AND table_name=%s AND is_generated='NEVER'""",
        (table,),
    )
    return {r[0]: r[1] for r in pcur.fetchall()}


def _convert(value, pg_type: str):
    if value is None:
        return None
    if pg_type == "boolean":
        return bool(int(value)) if str(value) in ("0", "1") else bool(value)
    if pg_type == "date":
        return date.fromisoformat(str(value)[:10]) if str(value).strip() else None
    if pg_type.startswith("timestamp"):
        s = str(value).strip()
        if not s:
            return None
        try:
            return datetime.fromisoformat(s.replace("T", " "))
        except ValueError:
            return None
    return value


def migrate(sqlite_path: str, pg_dsn: str) -> None:
    try:
        import psycopg
    except ImportError:
        raise SystemExit('يتطلب: pip install "psycopg[binary]"')

    scon = sqlite3.connect(sqlite_path)
    scon.row_factory = sqlite3.Row
    pcon = psycopg.connect(pg_dsn)
    pcur = pcon.cursor()

    total = 0
    for table in TABLE_ORDER:
        scols = _sqlite_columns(scon, table)
        if not scols:
            continue
        pcols = _pg_columns(pcur, table)
        cols = [c for c in scols if c in pcols]        # تقاطع الأعمدة
        if not cols:
            continue
        rows = scon.execute(f"SELECT {', '.join(cols)} FROM {table}").fetchall()
        if not rows:
            print(f"  {table}: 0")
            continue
        data = [tuple(_convert(r[c], pcols[c]) for c in cols) for r in rows]
        ph = ", ".join(["%s"] * len(cols))
        col_list = ", ".join(cols)
        sql = (f"INSERT INTO {table} ({col_list}) OVERRIDING SYSTEM VALUE "
               f"VALUES ({ph}) ON CONFLICT DO NOTHING")
        pcur.executemany(sql, data)
        pcon.commit()
        # اضبط متتالية id | reset identity sequence
        pcur.execute(
            "SELECT setval(pg_get_serial_sequence(%s,'id'), "
            f"COALESCE((SELECT MAX(id) FROM {table}), 1))",
            (table,),
        )
        pcon.commit()
        print(f"  {table}: {len(data)}")
        total += len(data)

    scon.close()
    pcur.close()
    pcon.close()
    print(f"✅ تمّ الترحيل | migrated {total} rows. أعد بناء فهرس embedding بعد توليد المتجهات.")


def main(argv=None) -> None:
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))
    from app.console import enable_utf8
    enable_utf8()
    ap = argparse.ArgumentParser(description="ترحيل SQLite -> PostgreSQL")
    ap.add_argument("--sqlite", default="tariff_dz_2024.sqlite3")
    ap.add_argument("--pg", default="postgresql://tariff:tariff@localhost:5432/tariff")
    args = ap.parse_args(argv)
    migrate(args.sqlite, args.pg)


if __name__ == "__main__":
    main()
