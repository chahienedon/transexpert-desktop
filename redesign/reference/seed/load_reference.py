#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""تحميل البيانات المرجعية للتجارة إلى SQLite | load trade reference into SQLite.

يقرأ trade_reference.json ويبني قاعدة trade_reference.sqlite3 بجداول ref_* جاهزة
للاستعلام أو للنسخ إلى جداول TRANSEXPERT الحقيقية (انظر اقرأني.md). المكتبة
القياسية فقط (json + sqlite3) — بلا أي تثبيت.

التشغيل:
    python load_reference.py
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent
SRC = BASE / "trade_reference.json"
DB = BASE / "trade_reference.sqlite3"

DDL = """
CREATE TABLE IF NOT EXISTS ref_agreement(
    code TEXT PRIMARY KEY, name_ar TEXT, name_fr TEXT, type TEXT, since TEXT, scope TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS ref_area(
    code TEXT PRIMARY KEY, name_ar TEXT, name_fr TEXT);
CREATE TABLE IF NOT EXISTS ref_membership(
    agreement TEXT, country TEXT, joined TEXT, notes TEXT,
    PRIMARY KEY(agreement, country));
CREATE TABLE IF NOT EXISTS ref_rule_of_origin(
    agreement TEXT PRIMARY KEY, general_rule TEXT, threshold_pct INTEGER, basis TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS ref_cumulation(
    agreement TEXT PRIMARY KEY, type TEXT, participants TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS ref_proof(
    code TEXT PRIMARY KEY, name_ar TEXT, agreements TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS ref_country_customs(
    country TEXT PRIMARY KEY, name_ar TEXT, authority TEXT, tariff_digits INTEGER,
    tariff_subpositions INTEGER, e_system TEXT, single_window TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS ref_hs_framework(k TEXT PRIMARY KEY, v TEXT);
"""


def main() -> None:
    data = json.loads(SRC.read_text(encoding="utf-8"))
    conn = sqlite3.connect(str(DB))
    conn.executescript(DDL)

    # مسح ثم إدراج (idempotent) | wipe then insert
    for t in ("ref_agreement", "ref_area", "ref_membership", "ref_rule_of_origin",
              "ref_cumulation", "ref_proof", "ref_country_customs", "ref_hs_framework"):
        conn.execute(f"DELETE FROM {t}")

    for a in data["trade_agreements"]:
        conn.execute("INSERT INTO ref_agreement VALUES(?,?,?,?,?,?,?)",
                     (a["code"], a.get("name_ar"), a.get("name_fr"), a.get("type"),
                      a.get("since"), a.get("scope"), a.get("notes")))
    for g in data["geographical_areas"]:
        conn.execute("INSERT INTO ref_area VALUES(?,?,?)",
                     (g["code"], g.get("name_ar"), g.get("name_fr")))
    for m in data["area_memberships"]:
        conn.execute("INSERT OR REPLACE INTO ref_membership VALUES(?,?,?,?)",
                     (m["agreement"], m["country"], m.get("joined"), m.get("notes")))
    for r in data["rules_of_origin"]:
        conn.execute("INSERT INTO ref_rule_of_origin VALUES(?,?,?,?,?)",
                     (r["agreement"], r.get("general_rule"), r.get("threshold_pct"),
                      r.get("basis"), r.get("notes")))
    for c in data["cumulation"]:
        conn.execute("INSERT INTO ref_cumulation VALUES(?,?,?,?)",
                     (c["agreement"], c.get("type"),
                      json.dumps(c.get("participants", []), ensure_ascii=False), c.get("notes")))
    for p in data["proof_of_origin"]:
        conn.execute("INSERT INTO ref_proof VALUES(?,?,?,?)",
                     (p["code"], p.get("name_ar"),
                      json.dumps(p.get("agreements", []), ensure_ascii=False), p.get("notes")))
    for cc in data["country_customs"]:
        conn.execute("INSERT INTO ref_country_customs VALUES(?,?,?,?,?,?,?,?)",
                     (cc["country"], cc.get("name_ar"), cc.get("authority"),
                      cc.get("tariff_digits"), cc.get("tariff_subpositions"),
                      cc.get("e_system"), cc.get("single_window"), cc.get("notes")))
    for k, v in data["hs_framework"].items():
        conn.execute("INSERT INTO ref_hs_framework VALUES(?,?)",
                     (k, json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v)))

    conn.commit()

    print("=" * 52)
    print("  تم تحميل البيانات المرجعية إلى:", DB.name)
    print("=" * 52)
    for t in ("ref_agreement", "ref_area", "ref_membership", "ref_rule_of_origin",
              "ref_cumulation", "ref_proof", "ref_country_customs"):
        n = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        print(f"  {t:22} : {n}")
    print("-" * 52)
    print("  مثال — أعضاء GAFTA:")
    rows = conn.execute("SELECT country, joined FROM ref_membership WHERE agreement='GAFTA' ORDER BY country").fetchall()
    print("   ", ", ".join(f"{c}({j})" if j else c for c, j in rows))
    conn.close()


if __name__ == "__main__":
    main()
