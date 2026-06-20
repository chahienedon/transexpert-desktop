"""نسخ احتياطي آمن مع تدوير وفحص سلامة | safe DB backup with rotation + integrity check.

يحمي من فقدان بيانات العملاء/التصاريح (سبق إفراغ القاعدة). شغّله دوريًّا عبر
Windows Task Scheduler (يوميًّا مثلًا). يستخدم واجهة النسخ الحيّ في SQLite (آمنة
أثناء التشغيل)، ثمّ يتحقّق من سلامة النسخة ويُبقي آخر N أجيال فقط.

التشغيل | run:
    python -m scripts.backup_db --db tariff_dz_2024.sqlite3 --out backups --keep 14
"""
from __future__ import annotations

import argparse
import hashlib
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.console import enable_utf8  # noqa: E402


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def backup(db: Path, out: Path, keep: int) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = out / f"{db.stem}.{ts}.sqlite3"

    src = sqlite3.connect(db)
    dst = sqlite3.connect(dest)
    try:
        src.backup(dst)              # نسخ حيّ متّسق | consistent online backup
    finally:
        dst.close()
        src.close()

    # فحص سلامة النسخة | verify the copy
    chk = sqlite3.connect(dest)
    try:
        ok = chk.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        chk.close()
    if ok != "ok":
        dest.unlink(missing_ok=True)
        raise SystemExit(f"❌ فشل فحص السلامة | integrity_check failed: {ok}")

    (dest.with_suffix(".sqlite3.sha256")).write_text(_sha256(dest) + "\n", encoding="utf-8")

    # تدوير: أبقِ آخر keep نسخ | rotate, keep newest N
    backups = sorted(out.glob(f"{db.stem}.*.sqlite3"), reverse=True)
    for old in backups[keep:]:
        old.unlink(missing_ok=True)
        old.with_suffix(".sqlite3.sha256").unlink(missing_ok=True)
    return dest


def main(argv=None) -> None:
    enable_utf8()
    ap = argparse.ArgumentParser(description="نسخ احتياطي لقاعدة البيانات مع تدوير")
    ap.add_argument("--db", required=True, help="مسار قاعدة SQLite")
    ap.add_argument("--out", default=str(ROOT / "backups"))
    ap.add_argument("--keep", type=int, default=14, help="عدد الأجيال المحفوظة")
    args = ap.parse_args(argv)

    db = Path(args.db)
    if not db.exists():
        raise SystemExit(f"❌ القاعدة غير موجودة: {db}")
    dest = backup(db, Path(args.out), args.keep)
    print(f"✅ نسخة احتياطية | backup: {dest}")
    print(f"   بصمة | sha256: {dest.with_suffix('.sqlite3.sha256').read_text().strip()[:16]}…")
    print(f"   محفوظ | keeping last {args.keep} generations في {args.out}")


if __name__ == "__main__":
    main()
