"""ترحيل: فصل بيانات الوكالة عن قاعدة التعريفة | split agency data out of the tariff DB.

قبل الفصل كانت جداول الوكالة (client/declaration/declaration_line/app_user/
audit_log) تُنشأ وقت التشغيل داخل **نفس ملفّ** التعريفة. هذا السكربت ينقل تلك
الصفوف (إن وُجدت) إلى قاعدة وكالة منفصلة قابلة للكتابة، **دون تعديل قاعدة
التعريفة** (غير مُتلِف). شغّله مرّةً واحدة عند الترقية إلى النسخة المفصولة.

التشغيل | run:
    python -m scripts.migrate_split                       # من التعريفة الفعّالة → agency.sqlite3
    python -m scripts.migrate_split --from old.sqlite3 --to agency.sqlite3
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import auth, declarations  # noqa: E402
from app.config import settings  # noqa: E402
from app.console import enable_utf8  # noqa: E402

_AGENCY_TABLES = ["agency", "client", "declaration", "declaration_line", "app_user", "audit_log"]


def _has_table(conn, name: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def _cols(conn, table: str) -> list[str]:
    return [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]


def _copy(src, dst, table: str) -> int:
    if not _has_table(src, table):
        return 0
    if dst.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] > 0:
        return 0  # الهدف غير فارغ — تفادي التكرار | skip to avoid duplicates
    dst_cols = _cols(dst, table)
    src_cols = _cols(src, table)
    shared = [c for c in dst_cols if c in src_cols]
    rows = src.execute(f"SELECT {','.join(shared)} FROM {table}").fetchall()
    n = 0
    for row in rows:
        d = dict(zip(shared, row))
        if "agency_id" in dst_cols and "agency_id" not in d:
            d["agency_id"] = 1  # وكالة افتراضية للبيانات القديمة
        keys = list(d.keys())
        dst.execute(f"INSERT INTO {table} ({','.join(keys)}) VALUES ({','.join('?' * len(keys))})",
                    [d[k] for k in keys])
        n += 1
    dst.commit()
    return n


def main(argv=None) -> None:
    enable_utf8()
    ap = argparse.ArgumentParser(description="ترحيل بيانات الوكالة إلى قاعدة منفصلة")
    ap.add_argument("--from", dest="src", default=str(settings.active_sqlite_path()))
    ap.add_argument("--to", dest="dst", default=str(settings.agency_db_path()))
    args = ap.parse_args(argv)

    src_path, dst_path = Path(args.src), Path(args.dst)
    if not src_path.exists():
        raise SystemExit(f"❌ المصدر غير موجود: {src_path}")
    dst_path.parent.mkdir(parents=True, exist_ok=True)

    dst = sqlite3.connect(dst_path)
    declarations.ensure_tables(dst)     # ينشئ مخطّط الوكالة + الوكالة الافتراضية
    auth.ensure_users_table(dst)
    src = sqlite3.connect(src_path)
    try:
        total = {t: _copy(src, dst, t) for t in _AGENCY_TABLES}
    finally:
        src.close()
        dst.close()

    print(f"✅ قاعدة الوكالة | agency DB: {dst_path}")
    moved = {k: v for k, v in total.items() if v}
    print(f"   منقول | migrated: {moved or 'لا شيء (قاعدة تعريفة نظيفة)'}")
    print("ℹ️  قاعدة التعريفة لم تُعدَّل. أنشئ مستخدمًا إن لزم:")
    print("    python -m app.auth admin@agency.dz <motdepasse> --role admin")


if __name__ == "__main__":
    main()
