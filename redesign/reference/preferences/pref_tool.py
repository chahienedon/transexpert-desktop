#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""أداة إدخال الإجراءات التفضيلية | preferential-measures entry tool for TRANSEXPERT.

تربط: البند التعريفي × منطقة المنشأ × الاتفاقية × شهادة المنشأ، وتُدرج في
preference_measure (+ measure_condition للشهادة) داخل قاعدة التعريفة، بأمان.

مبدأ صارم: **النسبة تُؤخذ من التعريفة الرسمية — لا تُخترع**. الأداة لا تخمّن رقمًا؛
تطلبه منك، وتفرض التمييز: 0% (تفضيل) ≠ مُستثنى ≠ لا إجراء.

الأوضاع:
    python pref_tool.py <tariff_db> --list
    python pref_tool.py <tariff_db> --csv measures.csv [--dry-run]
    python pref_tool.py <tariff_db> --interactive

الحقول (CSV): hs_code, origin, agreement, measure_type, rate_percent, proof,
              valid_from, valid_to, legal_base, source_page, notes
measure_type: tariff_preference | exclusion_negative_list | preferential_quota | mfn
proof: EUR1 | EUR_MED | GAFTA_COO | GCC_COO | INVOICE_DECL | FORM_A | (فارغ)
"""
from __future__ import annotations

import csv
import re
import sqlite3
import sys
from pathlib import Path

MEASURE_TYPES = {"tariff_preference", "exclusion_negative_list", "preferential_quota", "mfn"}


# ---------------- resolvers ----------------
def active_version(conn) -> int:
    r = conn.execute("SELECT id FROM tariff_version WHERE status='active' ORDER BY id DESC LIMIT 1").fetchone()
    if not r:
        r = conn.execute("SELECT id FROM tariff_version ORDER BY id DESC LIMIT 1").fetchone()
    if not r:
        raise SystemExit("[!] لا يوجد إصدار تعريفة في القاعدة.")
    return r[0]


def resolve_item(conn, version_id, hs_code):
    # الأكواد في قاعدة التعريفة بلا نقاط — نطبّع المدخل إلى أرقام فقط
    code = re.sub(r"\D", "", (hs_code or ""))
    if not code:
        return None
    r = conn.execute("SELECT id, code, COALESCE(description_ar,description_fr) FROM tariff_item "
                     "WHERE version_id=? AND code=?", (version_id, code)).fetchone()
    if r:
        return r
    # بادئة وحيدة | unique prefix
    rows = conn.execute("SELECT id, code, COALESCE(description_ar,description_fr) FROM tariff_item "
                        "WHERE version_id=? AND code LIKE ? LIMIT 6", (version_id, code + "%")).fetchall()
    if len(rows) == 1:
        return rows[0]
    if len(rows) > 1:
        raise ValueError(f"كود غير محدّد '{code}' — مرشّحون: " + ", ".join(x[1] for x in rows))
    return None


def resolve_area(conn, code):
    code = (code or "").strip()
    return conn.execute("SELECT id, COALESCE(name_ar,code) FROM geographical_area "
                        "WHERE code=? OR iso_code=?", (code, code)).fetchone()


def resolve_agreement(conn, code):
    code = (code or "").strip()
    return conn.execute("SELECT id, COALESCE(name_ar,code) FROM trade_agreement WHERE code=?", (code,)).fetchone()


def measure_exists(conn, ver, item_id, area_id, agr_id, mtype, valid_from):
    return conn.execute(
        "SELECT id FROM preference_measure WHERE version_id=? AND IFNULL(tariff_item_id,-1)=IFNULL(?,-1) "
        "AND origin_area_id=? AND agreement_id=? AND measure_type=? AND IFNULL(valid_from,'')=IFNULL(?,'')",
        (ver, item_id, area_id, agr_id, mtype, valid_from or "")).fetchone()


# ---------------- core insert ----------------
def build_row(conn, ver, row):
    """يحوّل صفًّا (dict) إلى قيم جاهزة للإدراج، أو يرمي ValueError برسالة عربية."""
    hs = (row.get("hs_code") or "").strip()
    mtype = (row.get("measure_type") or "").strip()
    if mtype not in MEASURE_TYPES:
        raise ValueError(f"measure_type غير صالح: '{mtype}' (المسموح: {', '.join(sorted(MEASURE_TYPES))})")
    item = resolve_item(conn, ver, hs) if hs else None
    if hs and not item:
        raise ValueError(f"البند غير موجود في الإصدار النشط: {hs}")
    area = resolve_area(conn, row.get("origin"))
    if not area:
        raise ValueError(f"منطقة منشأ غير معروفة: '{row.get('origin')}' (استعمل --list)")
    agr = resolve_agreement(conn, row.get("agreement"))
    if not agr:
        raise ValueError(f"اتفاقية غير معروفة: '{row.get('agreement')}' (استعمل --list)")

    # النسبة + التمييز الثلاثي | rate & three-state
    rate_value = None
    rate_type = None
    raw = (row.get("rate_percent") or "").strip()
    if mtype in ("tariff_preference", "preferential_quota"):
        if raw == "":
            raise ValueError("أدخل rate_percent من التعريفة الرسمية (اكتب 0 للتفضيل الصفري) — لا يُخترع رقم")
        try:
            rate_value = float(raw)
        except ValueError:
            raise ValueError(f"rate_percent ليس رقمًا: '{raw}'")
        rate_type = "ad_valorem"
    elif mtype == "exclusion_negative_list":
        if raw != "":
            raise ValueError("exclusion_negative_list لا يحمل نسبة — اترك rate_percent فارغًا")
    # mfn: بلا نسبة (المعاملة العامة تُقرأ من duty_rate)

    return {
        "item": item, "area": area, "agr": agr, "mtype": mtype,
        "values": (ver, item[0] if item else None, area[0], agr[0], mtype, rate_type, rate_value,
                   None, None, None, None,
                   (row.get("valid_from") or None), (row.get("valid_to") or None),
                   (row.get("legal_base") or None),
                   int(row["source_page"]) if (row.get("source_page") or "").strip().isdigit() else None),
        "proof": (row.get("proof") or "").strip(),
    }


PM_COLS = ("version_id,tariff_item_id,origin_area_id,agreement_id,measure_type,rate_type,rate_value,"
           "rate_currency,rate_unit,phase_down_year,precedence,valid_from,valid_to,legal_base,source_page")


def insert_measure(conn, built):
    cur = conn.execute(f"INSERT INTO preference_measure ({PM_COLS}) VALUES ({','.join('?'*15)})", built["values"])
    mid = cur.lastrowid
    if built["proof"]:
        conn.execute("INSERT INTO measure_condition (preference_measure_id, condition_type, document_code) "
                     "VALUES (?,?,?)", (mid, "proof_of_origin", built["proof"]))
    return mid


# ---------------- modes ----------------
def do_list(conn):
    print("\n== الاتفاقيات (agreement) ==")
    for c, n in conn.execute("SELECT code, COALESCE(name_ar,code) FROM trade_agreement ORDER BY code"):
        print(f"   {c:10} {n}")
    print("\n== مناطق/دول المنشأ (origin) ==")
    for c, n, t in conn.execute("SELECT code, COALESCE(name_ar,code), area_type FROM geographical_area "
                                "WHERE code IS NOT NULL ORDER BY area_type, code"):
        print(f"   {c:14} [{t}] {n}")
    print("\n== شهادات المنشأ (proof) — متاحة في origin_proof إن وُجدت ==")
    try:
        for c, n in conn.execute("SELECT code, name_ar FROM origin_proof ORDER BY code"):
            print(f"   {c:14} {n}")
    except Exception:
        print("   EUR1, EUR_MED, GAFTA_COO, GCC_COO, INVOICE_DECL, FORM_A")


def do_csv(conn, ver, path, dry):
    ins = skip = err = 0
    with open(path, encoding="utf-8-sig", newline="") as f:
        for i, row in enumerate(csv.DictReader(f), start=2):
            hs = (row.get("hs_code") or "").strip()
            if not hs or hs.startswith("#"):
                continue
            try:
                b = build_row(conn, ver, row)
                if measure_exists(conn, ver, b["values"][1], b["area"][0], b["agr"][0], b["mtype"], row.get("valid_from")):
                    print(f"  [تكرار] سطر {i}: {hs} × {b['agr'][0]} × {b['mtype']} — تخطٍّ")
                    skip += 1
                    continue
                label = f"{hs} × {b['area'][1]} × {b['agr'][1]} × {b['mtype']}" + (f" @ {b['values'][6]}%" if b['values'][6] is not None else "")
                if dry:
                    print(f"  [معاينة] سطر {i}: {label}" + (f"  شهادة={b['proof']}" if b['proof'] else ""))
                else:
                    insert_measure(conn, b)
                    print(f"  [أُدرج] سطر {i}: {label}")
                ins += 1
            except Exception as e:
                print(f"  [خطأ] سطر {i}: {e}")
                err += 1
    if not dry:
        conn.commit()
    print("-" * 52)
    print(f"  {'معاينة' if dry else 'أُدرج'}: {ins} · تكرار: {skip} · أخطاء: {err}")
    if dry:
        print("  (لم يُكتب شيء — احذف --dry-run للإدراج الفعلي)")


def do_interactive(conn, ver):
    print("إدخال إجراء تفضيلي (اترك فارغًا للإلغاء).")
    row = {}
    row["hs_code"] = input("  البند (HS code كامل): ").strip()
    if not row["hs_code"]:
        return
    row["origin"] = input("  منطقة المنشأ (رمز، مثل EU/GAFTA/TN): ").strip()
    row["agreement"] = input("  الاتفاقية (رمز، مثل EU_ASSOC/GAFTA): ").strip()
    print("  النوع: 1) tariff_preference  2) exclusion_negative_list  3) preferential_quota  4) mfn")
    row["measure_type"] = {"1": "tariff_preference", "2": "exclusion_negative_list",
                           "3": "preferential_quota", "4": "mfn"}.get(input("  اختر [1-4]: ").strip(), "")
    row["rate_percent"] = input("  النسبة % من التعريفة الرسمية (0 للتفضيل الصفري؛ فارغ لِـ exclusion/mfn): ").strip()
    row["proof"] = input("  شهادة المنشأ (EUR1/EUR_MED/GAFTA_COO/... أو فارغ): ").strip()
    row["valid_from"] = input("  ساري من (YYYY-MM-DD أو فارغ): ").strip()
    row["legal_base"] = input("  الأساس القانوني (أو فارغ): ").strip()
    row["source_page"] = input("  رقم صفحة المصدر (أو فارغ): ").strip()
    try:
        b = build_row(conn, ver, row)
    except Exception as e:
        print("  [خطأ]", e)
        return
    label = f"{row['hs_code']} × {b['area'][1]} × {b['agr'][1]} × {b['mtype']}" + (f" @ {b['values'][6]}%" if b['values'][6] is not None else "")
    print("  سيُدرَج:", label, (f"شهادة={b['proof']}" if b["proof"] else ""))
    if input("  تأكيد؟ (y/N) ").strip().lower() in ("y", "yes", "o"):
        insert_measure(conn, b)
        conn.commit()
        print("  [تمّ]")
    else:
        print("  أُلغي.")


def do_find(conn, ver, query):
    """بحث عن أكواد حقيقية بالكود أو الوصف (فرنسي) أو الاسم العربي (product_alias)."""
    q = (query or "").strip()
    digits = re.sub(r"\D", "", q)
    seen = {}
    if digits and len(digits) >= 2:
        for code, desc in conn.execute(
                "SELECT code, COALESCE(description_ar,description_fr) FROM tariff_item "
                "WHERE version_id=? AND code LIKE ? ORDER BY code LIMIT 30", (ver, digits + "%")):
            seen[code] = desc
    else:
        like = f"%{q}%"
        # 1) وصف البند (فرنسي/عربي/نصّ البحث)
        for code, desc in conn.execute(
                "SELECT code, COALESCE(description_ar,description_fr) FROM tariff_item "
                "WHERE version_id=? AND (IFNULL(description_ar,'') LIKE ? OR IFNULL(description_fr,'') LIKE ? "
                "OR IFNULL(search_text,'') LIKE ?) LIMIT 30", (ver, like, like, like)):
            seen[code] = desc
        # 2) الأسماء العربية/التجارية عبر المرادفات (كما يفعل محرّك البحث)
        try:
            for code, desc in conn.execute(
                    "SELECT ti.code, COALESCE(ti.description_ar,ti.description_fr) "
                    "FROM product_alias pa JOIN tariff_item ti ON ti.id=pa.tariff_item_id "
                    "WHERE pa.version_id=? AND (IFNULL(pa.alias,'') LIKE ? OR IFNULL(pa.alias_norm,'') LIKE ?) LIMIT 30",
                    (ver, like, like)):
                seen.setdefault(code, desc)
        except Exception:
            pass
    if not seen:
        print("  لا نتائج لـ:", q)
        print("  جرّب بالفرنسية (huile, sucre, blé) أو ببادئة الكود (1509).")
        return
    print(f"  نتائج '{q}' ({len(seen)}) — انسخ الكود إلى عمود hs_code:")
    for code, desc in sorted(seen.items())[:25]:
        print(f"   {code:14} {(desc or '')[:60]}")


def main():
    if len(sys.argv) < 3:
        print("الاستعمال:")
        print('   python pref_tool.py "<tariff_db>" --list')
        print('   python pref_tool.py "<tariff_db>" --find "زيت"        (ابحث عن كود بند)')
        print('   python pref_tool.py "<tariff_db>" --csv measures.csv [--dry-run]')
        print('   python pref_tool.py "<tariff_db>" --interactive')
        sys.exit(1)
    db = Path(sys.argv[1])
    if not db.exists():
        print("[!] القاعدة غير موجودة:", db); sys.exit(1)
    mode = sys.argv[2]
    conn = sqlite3.connect(str(db))
    conn.execute("PRAGMA foreign_keys=ON")
    if mode == "--list":
        do_list(conn)
    else:
        ver = active_version(conn)
        if mode == "--csv":
            if len(sys.argv) < 4:
                print("[!] حدّد ملف CSV."); sys.exit(1)
            do_csv(conn, ver, sys.argv[3], "--dry-run" in sys.argv)
        elif mode == "--interactive":
            do_interactive(conn, ver)
        elif mode == "--find":
            if len(sys.argv) < 4:
                print("[!] حدّد نص البحث (كود أو وصف)."); sys.exit(1)
            do_find(conn, ver, sys.argv[3])
        else:
            print("[!] وضع غير معروف:", mode)
    conn.close()


if __name__ == "__main__":
    main()
