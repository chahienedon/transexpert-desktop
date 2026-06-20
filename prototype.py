#!/usr/bin/env python3
"""النموذج التجريبي | runnable prototype — البحث الجمركي بالاسم.

يوضّح كيف يتحوّل اسمُ منتج (عربي/فرنسي) أو كودٌ إلى "بطاقة جمركية" كاملة:
الكود (مع مفتاح التحقق)، الفصل/البند، الرسوم بترتيب الاحتساب، الإجراءات
التفضيلية وشروط المنشأ، القيود، الملاحظات القانونية — وكلٌّ مع مصدره وصفحته.

يعمل فورًا بـ Python وحده (SQLite). إن لم تتوفّر قاعدة البيانات التجريبية
يبنيها تلقائيًا. rapidfuzz اختياري (يُحسّن المطابقة الضبابية).

التشغيل | run:
    python prototype.py                     # عروض جاهزة | canned demos
    python prototype.py "زيت زيتون"          # بحث حر | free query
    python prototype.py 8517                 # بحث بالكود | by code
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from app.calculator import compute_landed_cost  # noqa: E402
from app.classify import classify as ai_classify  # noqa: E402
from app.console import enable_utf8  # noqa: E402
from app.search import TariffSearchEngine  # noqa: E402
from scripts.seed_demo import DEFAULT_DB, build_demo_db  # noqa: E402

enable_utf8()  # طباعة عربية آمنة على ويندوز | safe Arabic output on Windows

# ألوان طرفية اختيارية | optional terminal colors
def _c(code: str, s: str) -> str:
    return f"\033[{code}m{s}\033[0m" if sys.stdout.isatty() else s

BOLD = lambda s: _c("1", s)
DIM = lambda s: _c("2", s)
CYAN = lambda s: _c("36", s)
GREEN = lambda s: _c("32", s)
YELLOW = lambda s: _c("33", s)


def connect(db_path: Path = DEFAULT_DB) -> sqlite3.Connection:
    if not db_path.exists():
        if db_path == DEFAULT_DB:
            print(DIM("… بناء قاعدة البيانات التجريبية لأول مرة | building demo DB…"))
            build_demo_db(db_path)
        else:
            raise SystemExit(f"قاعدة البيانات غير موجودة | DB not found: {db_path}")
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def active_version_id(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT id FROM tariff_version WHERE status='active' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if not row:
        raise SystemExit("لا يوجد إصدار نشط | no active tariff version")
    return row["id"]


def _rate(v) -> str:
    return "—" if v is None else (f"{v:g}%")


def print_results(engine: TariffSearchEngine, query: str, limit: int = 5) -> int | None:
    print("\n" + "═" * 78)
    print(BOLD(f"🔎 البحث | query: ") + CYAN(query))
    print("═" * 78)
    results = engine.search(query, limit=limit)
    if not results:
        print(YELLOW("  لا نتائج | no matches."))
        return None
    for i, r in enumerate(results, 1):
        tag = {"code": "كود", "alias_exact": "اسم", "fulltext": "نصّي", "fuzzy": "ضبابي"}.get(
            r.match_type, r.match_type)
        desc = r.description_ar or r.description_fr or ""
        key = f"(مفتاح التحقق {r.check_key}) " if r.check_key else ""
        print(f"  {i}. {BOLD(r.code_dotted)}  " + DIM(key) + f" {desc}")
        if r.description_ar and r.description_fr:
            print(f"     {DIM(r.description_fr)}")
        print(f"     {GREEN(f'تطابق {tag} — score {r.score:.0f}')}  "
              + DIM(f"| الفصل {r.chapter_code} / البند {r.heading_code} | ص.{r.source_page}"))
    return results[0].item_id


def print_intelligence(engine: TariffSearchEngine, item_id: int) -> None:
    intel = engine.intelligence(item_id)
    if not intel:
        return
    it = intel.item
    print("\n" + "─" * 78)
    print(BOLD("📋 البطاقة الجمركية الكاملة | full customs dossier"))
    print("─" * 78)
    def pick(d, base):  # عربي إن وُجد وإلا فرنسي | prefer Arabic, fall back to French
        return (d.get(base + "_ar") or d.get(base + "_fr") or "") if d else ""

    key = it.get("check_key") or "—"
    print(f"  الكود | code      : {BOLD(it['code'])}  (مفتاح التحقق | key: {key})")
    print(f"  الوصف | desc      : {it.get('description_ar') or it.get('description_fr') or '—'}")
    if it.get("description_ar") and it.get("description_fr"):
        print(f"            (fr)    : {DIM(it.get('description_fr'))}")
    ch_title = pick(intel.chapter, "title")
    hd_title = pick(intel.heading, "title")
    print(f"  الفصل | chapter   : {it['chapter_code']}" + (f" — {ch_title}" if ch_title else ""))
    print(f"  البند | heading   : {it['heading_code']}" + (f" — {hd_title}" if hd_title else ""))
    print(f"  الوحدة | unit     : {it.get('unit_qty') or '—'}")

    print("\n  " + BOLD("الرسوم المحلية (بترتيب الاحتساب) | domestic levies:"))
    if not intel.duties:
        print(DIM("    —"))
    for d in intel.duties:
        val = _rate(d.get("rate_percent")) if d.get("rate_type") == "ad_valorem" else \
            (f"{d.get('rate_specific')}/{d.get('per_unit') or 'u'}" if d.get("rate_specific") else "—")
        dname = d.get("duty_name_ar") or d.get("duty_name_fr") or ""
        print(f"    [{d.get('cascade_order')}] {dname} ({d.get('duty_code')}): "
              + BOLD(val) + DIM(f"  | الوعاء: {d.get('assiette_base')} | ص.{d.get('source_page')}"))

    print("\n  " + BOLD("الإجراءات التفضيلية | preferential measures:"))
    if not intel.preferences:
        print(DIM("    — (تطبَّق المعاملة العامة MFN)"))
    for p in intel.preferences:
        if p.get("measure_type") == "exclusion_negative_list":
            state = YELLOW("مُستثنى (قائمة سلبية) — لا تفضيل")
        elif p.get("measure_type") == "tariff_preference":
            state = GREEN(f"تفضيل {_rate(p.get('rate_value'))}")
        else:
            state = p.get("measure_type")
        proofs = ", ".join(c.get("document_code") for c in p.get("conditions", []) if c.get("document_code"))
        print(f"    • {p.get('agreement_name_ar')} (منشأ: {p.get('origin_name_ar')}): {state}"
              + (DIM(f" | إثبات المنشأ: {proofs}") if proofs else "")
              + DIM(f" | ص.{p.get('source_page')}"))

    print("\n  " + BOLD("القيود والشروط | restrictions:"))
    if not intel.restrictions:
        print(DIM("    —"))
    for r in intel.restrictions:
        rdesc = r.get("description_ar") or r.get("description_fr") or ""
        print(f"    ⚠ [{r.get('direction')}/{r.get('kind')}] {rdesc} "
              + DIM(f"| {r.get('authority')} | ص.{r.get('source_page')}"))

    if intel.legal_notes:
        print("\n  " + BOLD("ملاحظات قانونية | legal notes:"))
        for n in intel.legal_notes:
            ndesc = n.get("note_ar") or n.get("note_fr") or ""
            print(f"    § {ndesc} " + DIM(f"| {n.get('source_article')} | ص.{n.get('source_page')}"))

    print("\n  " + BOLD("المصادر للمراجعة | sources to verify:"))
    for s in intel.sources:
        loc = f"ص.{s['page']}" if s.get("page") else ""
        ref = s.get("reference") or ""
        print(DIM(f"    ↳ {s['label']}: {loc} {ref}".rstrip()))


def print_cost(engine: TariffSearchEngine, item_id: int, cif: float, qty: float | None) -> None:
    intel = engine.intelligence(item_id)
    if not intel:
        return
    bd = compute_landed_cost(intel.duties, cif, qty)
    print("\n" + "─" * 78)
    print(BOLD(f"🧮 حاسبة التكلفة الجمركية | landed cost  (CIF = {cif:,.2f} {bd.currency})"))
    print("─" * 78)
    for x in bd.lines:
        r = f"{x.rate:g}%" if x.rate_type == "ad_valorem" else f"{x.rate:g}/{'وحدة'}"
        print(f"  {x.code:5} {r:>7}  على {x.base:,.2f}  = " + BOLD(f"{x.amount:,.2f}")
              + (DIM(f"  ({x.note})") if x.note else ""))
    print("  " + "─" * 40)
    print(f"  إجمالي الرسوم | total duties : " + BOLD(f"{bd.total_duties:,.2f} {bd.currency}"))
    print(f"  التكلفة النهائية | landed cost: " + GREEN(BOLD(f"{bd.landed_cost:,.2f} {bd.currency}"))
          + DIM(f"  (نسبة فعلية {bd.as_dict()['effective_rate_pct']}%)"))
    for w in bd.warnings:
        print(YELLOW(f"  ⚠ {w}"))


def print_classify(conn, vid: int, query: str) -> int | None:
    print("\n" + "═" * 78)
    print(BOLD("🤖 تصنيف ذكي | AI classification: ") + CYAN(query))
    print("═" * 78)
    res = ai_classify(conn, vid, query)
    if res.get("ai_used"):
        print(f"  الفهم | understanding: {res.get('understanding')}")
        print(f"  التعليل | reasoning  : {DIM(res.get('reasoning') or '')}")
        print(f"  الثقة | confidence   : {res.get('confidence')}  "
              + DIM(f"| فصول {res.get('likely_chapters')} | بنود {res.get('likely_headings')}"))
    else:
        print(YELLOW("  " + (res.get("note") or res.get("ai_error") or "الذكاء الاصطناعي غير مفعّل")))
    print(BOLD("\n  المرشّحون من قاعدتك | candidates from your DB:"))
    if not res["candidates"]:
        print(DIM("    —"))
    for i, c in enumerate(res["candidates"], 1):
        meta = f"فصل {c.get('chapter_code')} / بند {c.get('heading_code')} | ص.{c.get('source_page')}"
        basis = f" | {c['basis']}" if c.get("basis") else ""
        print(f"  {i}. {BOLD(c['code_dotted'])}  {(c.get('description') or '')[:55]}")
        print("     " + DIM(meta + basis))
    print("\n  " + DIM(res.get("disclaimer", "")))
    return res["candidates"][0]["item_id"] if res["candidates"] else None


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser(description="بحث جمركي بالاسم/الكود")
    ap.add_argument("query", nargs="*", help="اسم المنتج أو الكود")
    ap.add_argument("--ai", action="store_true", help="تصنيف ذكي يفهم المنتج (يتطلب ANTHROPIC_API_KEY)")
    ap.add_argument("--db", default=str(DEFAULT_DB),
                    help="مسار قاعدة البيانات (مثلاً tariff_dz_2024.sqlite3 للبيانات الحقيقية)")
    ap.add_argument("--cif", type=float, help="القيمة الجمركية CIF لحساب التكلفة الإجمالية")
    ap.add_argument("--qty", type=float, help="الكمية (للرسوم النوعية)")
    args = ap.parse_args()

    db_path = Path(args.db)
    conn = connect(db_path)
    vid = active_version_id(conn)
    engine = TariffSearchEngine(conn, vid)

    ver = conn.execute("SELECT code, country FROM tariff_version WHERE id=?", (vid,)).fetchone()
    if db_path == DEFAULT_DB:
        print(YELLOW("⚠️  بيانات تجريبية وهمية — DEMO data only, not real customs values."))
    else:
        print(GREEN(f"📚 الإصدار النشط | active: {ver['code']} — {ver['country']}"))

    if args.query:
        q = " ".join(args.query)
        top = print_classify(conn, vid, q) if args.ai else print_results(engine, q)
        if top:
            print_intelligence(engine, top)
            if args.cif is not None:
                print_cost(engine, top, args.cif, args.qty)
        return

    demos = ["زيت زيتون", "smartphone", "قمح", "8703", "voiture"]
    first_item = None
    for q in demos:
        top = print_results(engine, q)
        if first_item is None:
            first_item = top
    if first_item:
        print_intelligence(engine, first_item)
    print("\n" + DIM('جرّب | try:  python prototype.py --db tariff_dz_2024.sqlite3 "قمح"'))


if __name__ == "__main__":
    main()
