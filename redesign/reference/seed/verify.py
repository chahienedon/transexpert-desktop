#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""فحص قاعدة trade_reference.sqlite3 | verify the loaded reference DB.

التشغيل (في نفس المجلد):
    python verify.py
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

DB = Path(__file__).resolve().parent / "trade_reference.sqlite3"

EXPECTED = {
    "ref_agreement": 6, "ref_area": 6, "ref_membership": 51,
    "ref_rule_of_origin": 5, "ref_cumulation": 4, "ref_proof": 7,
    "ref_country_customs": 9, "ref_hs_framework": 10,
}


def main() -> None:
    if not DB.exists():
        print("[!] not found:", DB)
        print("    شغّل load_reference.py اولا في هذا المجلد.")
        sys.exit(1)

    conn = sqlite3.connect(str(DB))
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]

    print("=" * 52)
    print("  trade_reference.sqlite3  —  فحص")
    print("=" * 52)
    all_ok = True
    for t in tables:
        n = conn.execute("SELECT COUNT(*) FROM " + t).fetchone()[0]
        exp = EXPECTED.get(t)
        mark = "OK" if (exp is None or n == exp) else "??"
        if exp is not None and n != exp:
            all_ok = False
        exp_s = "" if exp is None else f" (expected {exp})"
        print(f"  [{mark}] {t:22} rows={n}{exp_s}")

    print("-" * 52)
    print("  memberships by agreement:")
    for ag, n in conn.execute(
            "SELECT agreement, COUNT(*) FROM ref_membership GROUP BY agreement ORDER BY agreement"):
        print(f"      {ag:10} {n}")

    print("-" * 52)
    print("  GAFTA members:")
    rows = conn.execute(
        "SELECT country, joined FROM ref_membership WHERE agreement='GAFTA' ORDER BY country").fetchall()
    print("     ", ", ".join(f"{c}({j})" if j else c for c, j in rows))

    print("-" * 52)
    print("  agreements:")
    for code, ar, typ in conn.execute("SELECT code, name_ar, type FROM ref_agreement ORDER BY code"):
        print(f"      {code:9} {typ:20} {ar}")

    print("=" * 52)
    print("  RESULT:", "PASS — التحميل تامّ وسليم" if all_ok else "MISMATCH — راجع الاعداد")
    print("=" * 52)
    conn.close()


if __name__ == "__main__":
    main()
