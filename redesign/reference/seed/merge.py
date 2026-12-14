#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""دمج البيانات المرجعية في قاعدة تعريفة TRANSEXPERT | merge reference into a tariff DB.

يدمج trade_reference.sqlite3 في قاعدة التعريفة (tariff_dz_2024.sqlite3 أو
tariff_demo.sqlite3) بأمان:
  - trade_agreement   ← ref_agreement            (جدول موجود في مخطّطك)
  - geographical_area ← ref_area + دول العضويات   (جدول موجود في مخطّطك)
  - area_membership / rule_of_origin / cumulation_matrix / origin_proof /
    country_customs   ← جداول مرافقة تُنشأ إن غابت (محذوفة من مخطّط SQLite،
                        موجودة في مخطّط PostgreSQL الإنتاجي)
الإدراج INSERT OR IGNORE (لا حذف، آمن التكرار). preference_measure لا تُمسّ
(تبقى لكل بند من التعريفة الرسمية).

التشغيل:
    python merge.py "D:\\transexpert\\tariff_dz_2024.sqlite3"
    (انسخ احتياطيًا قبلها: انسخ ملف القاعدة إلى مكان آمن.)
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REF = HERE / "trade_reference.sqlite3"

# DDL للجداول الموجودة في مخطّطك (تُنشأ فقط إن غابت) | from db/schema_sqlite.sql
DDL_AGREEMENT = """CREATE TABLE IF NOT EXISTS trade_agreement(
    id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL UNIQUE, name_ar TEXT, name_fr TEXT,
    agreement_type TEXT, direction TEXT, in_force_from TEXT, in_force_to TEXT, notes TEXT)"""
DDL_AREA = """CREATE TABLE IF NOT EXISTS geographical_area(
    id INTEGER PRIMARY KEY AUTOINCREMENT, area_type TEXT NOT NULL, iso_code TEXT,
    code TEXT UNIQUE, name_ar TEXT, name_fr TEXT)"""
# جداول مرافقة (محذوفة من SQLite، من مخطّط الإنتاج) | companion tables
DDL_COMPANION = """
CREATE TABLE IF NOT EXISTS area_membership(
    agreement_code TEXT, country_iso TEXT, joined TEXT, PRIMARY KEY(agreement_code,country_iso));
CREATE TABLE IF NOT EXISTS rule_of_origin(
    agreement_code TEXT PRIMARY KEY, general_rule TEXT, threshold_pct INTEGER, basis TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS cumulation_matrix(
    agreement_code TEXT PRIMARY KEY, cumulation_type TEXT, participants TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS origin_proof(
    code TEXT PRIMARY KEY, name_ar TEXT, agreements TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS country_customs(
    country_iso TEXT PRIMARY KEY, name_ar TEXT, authority TEXT, tariff_digits INTEGER,
    tariff_subpositions INTEGER, e_system TEXT, single_window TEXT, notes TEXT);
"""


def counts(conn, tables):
    out = {}
    for t in tables:
        try:
            out[t] = conn.execute("SELECT COUNT(*) FROM " + t).fetchone()[0]
        except Exception:
            out[t] = "-"
    return out


def main() -> None:
    if len(sys.argv) < 2:
        print("الاستعمال: python merge.py <مسار قاعدة التعريفة>")
        print("مثال:")
        print("   python merge.py \"D:\\transexpert\\tariff_dz_2024.sqlite3\"")
        print("   python merge.py \"D:\\transexpert\\tariff_demo.sqlite3\"   (للتجربة)")
        print("(انسخ القاعدة احتياطيًا أولًا.)")
        sys.exit(1)
    target = Path(sys.argv[1])
    if not target.exists():
        print("[!] القاعدة الهدف غير موجودة:", target); sys.exit(1)
    if not REF.exists():
        print("[!] trade_reference.sqlite3 غير موجود. شغّل load_reference.py أولًا."); sys.exit(1)

    conn = sqlite3.connect(str(target))
    conn.execute(DDL_AGREEMENT)
    conn.execute(DDL_AREA)
    conn.executescript(DDL_COMPANION)
    conn.execute("ATTACH DATABASE ? AS ref", (str(REF),))

    watch = ["trade_agreement", "geographical_area", "area_membership",
             "rule_of_origin", "cumulation_matrix", "origin_proof", "country_customs"]
    before = counts(conn, watch)

    # 1) الاتفاقيات
    conn.execute("""INSERT OR IGNORE INTO trade_agreement (code,name_ar,name_fr,agreement_type,in_force_from,notes)
        SELECT code,name_ar,name_fr,type,since,notes FROM ref.ref_agreement""")
    # 2) المناطق (كتل)
    conn.execute("""INSERT OR IGNORE INTO geographical_area (area_type,code,name_ar,name_fr)
        SELECT 'bloc',code,name_ar,name_fr FROM ref.ref_area""")
    # 3) المناطق (دول من العضويات + بيانات الدول)
    conn.execute("""INSERT OR IGNORE INTO geographical_area (area_type,iso_code,code,name_ar)
        SELECT 'country', c, c,
               COALESCE((SELECT name_ar FROM ref.ref_country_customs x WHERE x.country=c), c)
        FROM (SELECT DISTINCT country AS c FROM ref.ref_membership)""")
    # 4) الجداول المرافقة
    conn.execute("INSERT OR IGNORE INTO area_membership SELECT agreement,country,joined FROM ref.ref_membership")
    conn.execute("INSERT OR IGNORE INTO rule_of_origin SELECT agreement,general_rule,threshold_pct,basis,notes FROM ref.ref_rule_of_origin")
    conn.execute("INSERT OR IGNORE INTO cumulation_matrix SELECT agreement,type,participants,notes FROM ref.ref_cumulation")
    conn.execute("INSERT OR IGNORE INTO origin_proof SELECT code,name_ar,agreements,notes FROM ref.ref_proof")
    conn.execute("INSERT OR IGNORE INTO country_customs SELECT country,name_ar,authority,tariff_digits,tariff_subpositions,e_system,single_window,notes FROM ref.ref_country_customs")

    conn.commit()
    after = counts(conn, watch)

    print("=" * 56)
    print("  دمج المرجعية في:", target.name)
    print("=" * 56)
    for t in watch:
        print(f"  {t:20} {str(before[t]):>4}  ->  {str(after[t]):>4}")
    print("-" * 56)
    print("  ملاحظة: preference_measure لم تُمسّ — تُملأ لكل بند من التعريفة الرسمية.")
    print("  تمّ بأمان (INSERT OR IGNORE، بلا حذف).")
    print("=" * 56)
    conn.close()


if __name__ == "__main__":
    main()
