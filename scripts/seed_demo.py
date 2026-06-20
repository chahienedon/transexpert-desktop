"""بناء قاعدة بيانات تجريبية (SQLite) | build the demo SQLite database.

⚠️  كل القيم هنا بيانات تجريبية وهمية (DEMO) — الأكواد الوطنية الكاملة،
    مفاتيح التحقق، النسب، والاتفاقيات أمثلةٌ توضيحية فقط ولا تمثّل تعريفة
    أي بلد حقيقي. استبدلها ببياناتك الرسمية عبر app/ingestion/.

التشغيل | run:  python scripts/seed_demo.py
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.normalize import normalize_query  # noqa: E402

SCHEMA = ROOT / "db" / "schema_sqlite.sql"
DEFAULT_DB = ROOT / "tariff_demo.sqlite3"


def build_demo_db(db_path: Path = DEFAULT_DB, schema_path: Path = SCHEMA) -> Path:
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    conn.executescript(schema_path.read_text(encoding="utf-8"))
    cur = conn.cursor()

    def ins(table: str, **cols) -> int:
        keys = ",".join(cols)
        qs = ",".join("?" * len(cols))
        cur.execute(f"INSERT INTO {table} ({keys}) VALUES ({qs})", tuple(cols.values()))
        return cur.lastrowid

    # ----- الإصدار النشط + الوثيقة المصدر | active version + source doc -------
    vid = ins(
        "tariff_version", code="DEMO-2026", country="—نموذج تجريبي / DEMO—",
        title="تعريفة تجريبية توضيحية (بيانات وهمية)", hs_edition="HS2022",
        edition_year=2026, status="active", effective_from="2026-01-01",
        activated_at="2026-01-01 00:00:00",
        source_note="DEMO ONLY — بيانات وهمية لأغراض العرض لا غير",
    )
    doc = ins(
        "source_document", version_id=vid, filename="DEMO_TARIF_2026.pdf",
        file_type="pdf", page_count=1200, language="mixed",
    )

    # ----- المناطق الجغرافية | geographical areas ----------------------------
    areas = {
        "GAFTA": ins("geographical_area", area_type="bloc", code="GAFTA",
                     name_ar="منطقة التجارة الحرة العربية الكبرى", name_fr="GZALE/GAFTA"),
        "AGADIR": ins("geographical_area", area_type="bloc", code="AGADIR",
                      name_ar="دول اتفاقية أغادير", name_fr="Pays d'Agadir"),
        "EU": ins("geographical_area", area_type="bloc", code="EU",
                  name_ar="الاتحاد الأوروبي", name_fr="Union Européenne"),
        "SA": ins("geographical_area", area_type="country", iso_code="SA", code="SA",
                  name_ar="المملكة العربية السعودية", name_fr="Arabie Saoudite"),
        "FR": ins("geographical_area", area_type="country", iso_code="FR", code="FR",
                  name_ar="فرنسا", name_fr="France"),
        "ROW": ins("geographical_area", area_type="bloc", code="ROW",
                   name_ar="سائر الدول (المعاملة العامة)", name_fr="Reste du monde (NPF)"),
    }

    # ----- الاتفاقيات | trade agreements -------------------------------------
    agr = {
        "MFN": ins("trade_agreement", code="MFN", name_ar="المعاملة العامة (الدولة الأولى بالرعاية)",
                   name_fr="NPF", agreement_type="mfn_baseline", direction="preference_we_apply"),
        "GAFTA": ins("trade_agreement", code="GAFTA", name_ar="منطقة التجارة الحرة العربية الكبرى",
                     name_fr="GAFTA", agreement_type="reciprocal_fta",
                     direction="preference_we_apply", in_force_from="2005-01-01"),
        "AGADIR": ins("trade_agreement", code="AGADIR", name_ar="اتفاقية أغادير",
                      name_fr="Accord d'Agadir", agreement_type="reciprocal_fta",
                      direction="preference_we_apply", in_force_from="2007-03-27"),
        "EU_ASSOC": ins("trade_agreement", code="EU_ASSOC",
                        name_ar="اتفاق الشراكة مع الاتحاد الأوروبي", name_fr="Accord d'association UE",
                        agreement_type="reciprocal_fta", direction="preference_we_apply"),
    }

    # ----- أنواع الرسوم | duty types -----------------------------------------
    dt = {
        "DI": ins("duty_type", code="DI", name_ar="الرسم الجمركي عند الاستيراد",
                  name_fr="Droit d'importation"),
        "TVA": ins("duty_type", code="TVA", name_ar="الضريبة على القيمة المضافة",
                   name_fr="TVA"),
        "DC": ins("duty_type", code="DC", name_ar="الأداء على الاستهلاك",
                  name_fr="Droit de consommation"),
    }

    chapters, headings = {}, {}

    def chapter(code, ar, fr, page):
        if code not in chapters:
            chapters[code] = ins("hs_chapter", version_id=vid, code=code,
                                  title_ar=ar, title_fr=fr, source_page=page)
        return chapters[code]

    def heading(code, ch, ar, fr, page):
        if code not in headings:
            headings[code] = ins("hs_heading", version_id=vid, chapter_id=chapters[ch],
                                  code=code, title_ar=ar, title_fr=fr, source_page=page)
        return headings[code]

    def item(code, key, hs6, ar, fr, unit, aliases, page):
        ch, hd = code[:2], code[:4]
        search = normalize_query(" ".join([ar, fr, *[a for a, _ in aliases]]))
        iid = ins("tariff_item", version_id=vid, heading_id=headings[hd], code=code,
                  check_key=key, chapter_code=ch, heading_code=hd, hs6=hs6,
                  description_ar=ar, description_fr=fr, unit_qty=unit,
                  search_text=search, source_page=page,
                  source_ref=f"DEMO_TARIF_2026.pdf p.{page}")
        for alias, lang in aliases:
            ins("product_alias", version_id=vid, tariff_item_id=iid, alias=alias,
                alias_norm=normalize_query(alias), lang=lang, alias_type="synonym")
        return iid

    def duty(iid, type_code, rate=None, spec=None, rtype="ad_valorem",
             base=None, order=1, page=None, note="قيمة تجريبية / DEMO"):
        ins("duty_rate", version_id=vid, tariff_item_id=iid, duty_type_id=dt[type_code],
            rate_type=rtype, rate_percent=rate, rate_specific=spec, currency="DZD/TND?",
            assiette_base=base, cascade_order=order, source_page=page, notes=note,
            valid_from="2026-01-01")

    def pref(iid, area, agreement, mtype, rate=None, proof=None, page=None,
             note="مثال تجريبي / DEMO"):
        pid = ins("preference_measure", version_id=vid, tariff_item_id=iid,
                  origin_area_id=areas[area], agreement_id=agr[agreement],
                  measure_type=mtype, rate_type="ad_valorem", rate_value=rate,
                  valid_from="2026-01-01", legal_base=note, source_page=page)
        if proof:
            ins("measure_condition", preference_measure_id=pid,
                condition_type="proof_of_origin", document_code=proof)
        return pid

    def restrict(iid, direction, kind, authority, ar, fr, ref, page):
        ins("restriction", version_id=vid, tariff_item_id=iid, direction=direction,
            kind=kind, authority=authority, description_ar=ar, description_fr=fr,
            legal_reference=ref, source_page=page)

    def note(scope, ref_code, num, ar, fr, article, page):
        ins("legal_note", version_id=vid, scope=scope, ref_code=ref_code, note_number=num,
            note_ar=ar, note_fr=fr, source_article=article, source_page=page)

    def chunk(idx, content, page, article, iid=None):
        ins("rag_chunk", document_id=doc, version_id=vid, tariff_item_id=iid,
            chunk_index=idx, content=content, content_norm=normalize_query(content),
            content_lang="ar", page_number=page, article_ref=article)

    # ===== المنتجات التجريبية | demo products =================================

    # 1) زيت زيتون بكر ممتاز
    chapter("15", "دهون وزيوت", "Graisses et huiles", 310)
    heading("1509", "15", "زيت الزيتون", "Huile d'olive", 312)
    olive = item("1509101000", "5", "150910", "زيت زيتون بكر ممتاز",
                 "Huile d'olive vierge extra", "L",
                 [("زيت زيتون", "ar"), ("huile d'olive", "fr"), ("زيت الزيتون البكر", "ar")], 312)
    duty(olive, "DI", rate=36.0, base="القيمة الجمركية CIF", order=1, page=312)
    duty(olive, "TVA", rate=7.0, base="القيمة الجمركية + DI", order=2, page=312)
    pref(olive, "EU", "EU_ASSOC", "tariff_preference", rate=0.0, proof="EUR.1", page=940,
         note="تفضيل تجريبي 0% بشهادة EUR.1 — DEMO")
    pref(olive, "SA", "GAFTA", "tariff_preference", rate=0.0, proof="GAFTA_COO", page=945)
    note("chapter", "15", "1", "تطبَّق الملاحظات التفسيرية للفصل 15 (مثال).",
         "Notes du chapitre 15 (exemple).", "ملاحظة 1 من الفصل 15", 309)

    # 2) هاتف ذكي
    chapter("85", "أجهزة كهربائية", "Machines et appareils électriques", 1010)
    heading("8517", "85", "أجهزة الهاتف", "Appareils téléphoniques", 1024)
    phone = item("8517130000", "3", "851713", "هواتف ذكية (هواتف للشبكات الخلوية)",
                 "Téléphones intelligents (smartphones)", "u",
                 [("هاتف", "ar"), ("سمارت فون", "ar"), ("telephone portable", "fr"),
                  ("gsm", "fr"), ("هاتف نقال", "ar")], 1024)
    duty(phone, "DI", rate=0.0, base="القيمة الجمركية CIF", order=1, page=1024)
    duty(phone, "TVA", rate=19.0, base="القيمة الجمركية + DI", order=2, page=1024)
    pref(phone, "SA", "GAFTA", "tariff_preference", rate=0.0, proof="GAFTA_COO", page=946)
    restrict(phone, "import", "technical_norm", "وكالة الاتصالات",
             "يخضع للمطابقة الفنية (الموافقة على النوع) قبل التسويق.",
             "Soumis à l'homologation technique avant commercialisation.",
             "مرسوم المطابقة الفنية (مثال)", 1024)

    # 3) قمح صلب — مثال على الاستثناء من الاتفاقية
    chapter("10", "حبوب", "Céréales", 250)
    heading("1001", "10", "قمح ومزيج القمح والشيلم", "Froment et méteil", 251)
    wheat = item("1001190000", "0", "100119", "قمح صلب (عدا للبذر)",
                 "Blé dur (autre que de semence)", "kg",
                 [("قمح", "ar"), ("قمح صلب", "ar"), ("ble dur", "fr"), ("froment", "fr")], 251)
    duty(wheat, "DI", rate=0.0, base="القيمة الجمركية CIF", order=1, page=251)
    duty(wheat, "TVA", rate=0.0, base="القيمة الجمركية + DI", order=2, page=251,
         note="مادة غذائية أساسية — معفاة (مثال)")
    # ← حالة "مستثنى": القمح ضمن القائمة السلبية للاتفاقية (DEMO)
    pref(wheat, "SA", "GAFTA", "exclusion_negative_list", rate=None, page=947,
         note="مدرج ضمن القائمة السلبية الزراعية — لا تفضيل (مثال)")
    restrict(wheat, "import", "license_required", "هيئة الحبوب",
             "يتطلب ترخيص استيراد ومراقبة صحية نباتية (SPS).",
             "Licence d'importation et contrôle phytosanitaire requis.",
             "قرار الترخيص (مثال)", 251)

    # 4) سيارة سياحية بنزين
    chapter("87", "سيارات وعربات", "Véhicules automobiles", 1490)
    heading("8703", "87", "سيارات سياحية", "Voitures de tourisme", 1495)
    car = item("8703231000", "7", "870323",
               "سيارات سياحية بمحرك بنزين، سعة 1500–3000 سم³",
               "Voitures de tourisme à moteur à essence, 1500–3000 cm³", "u",
               [("سيارة", "ar"), ("سيارة سياحية", "ar"), ("voiture", "fr"),
                ("automobile", "fr"), ("طوموبيل", "ar")], 1495)
    duty(car, "DI", rate=30.0, base="القيمة الجمركية CIF", order=1, page=1495)
    duty(car, "DC", rate=60.0, base="القيمة الجمركية + DI (حسب سعة المحرك)", order=2, page=1496)
    duty(car, "TVA", rate=19.0, base="القيمة الجمركية + DI + DC", order=3, page=1496)
    pref(car, "EU", "EU_ASSOC", "tariff_preference", rate=0.0, proof="EUR.1", page=950,
         note="تفكيك تدريجي مكتمل (مثال)")
    restrict(car, "import", "technical_norm", "مركز المطابقة",
             "تخضع لشهادة المطابقة وقد تخضع لقيود على السيارات المستعملة.",
             "Certificat de conformité; restrictions possibles sur les véhicules d'occasion.",
             "تنظيم استيراد المركبات (مثال)", 1495)
    note("chapter", "87", "2", "قواعد خاصة بالمركبات المستعملة (مثال توضيحي).",
         "Règles pour les véhicules d'occasion (exemple).", "ملاحظة 2 من الفصل 87", 1489)

    # 5) أدوية بجرعات
    chapter("30", "منتجات صيدلانية", "Produits pharmaceutiques", 600)
    heading("3004", "30", "أدوية بجرعات", "Médicaments conditionnés", 612)
    med = item("3004900000", "9", "300490",
               "أدوية أخرى بجرعات للبيع بالتجزئة",
               "Autres médicaments présentés pour la vente au détail", "kg",
               [("دواء", "ar"), ("أدوية", "ar"), ("medicament", "fr"), ("دواء بشري", "ar")], 612)
    duty(med, "DI", rate=0.0, base="القيمة الجمركية CIF", order=1, page=612)
    duty(med, "TVA", rate=0.0, base="القيمة الجمركية + DI", order=2, page=612,
         note="إعفاء/نسبة مخفّضة على الأدوية (مثال)")
    pref(med, "EU", "AGADIR", "tariff_preference", rate=0.0, proof="EUR-MED", page=952)
    restrict(med, "import", "license_required", "وزارة الصحة",
             "يستلزم تسجيل الدواء وترخيص استيراد من سلطة الصحة.",
             "Enregistrement du médicament et autorisation d'importation (santé).",
             "قانون الأدوية (مثال)", 612)

    # ----- مقاطع RAG قانونية (مع رقم الصفحة) | legal RAG chunks (page-cited) --
    chunk(1, "القاعدة العامة لتفسير النظام المنسّق رقم 1: العبرة بنصوص البنود "
             "وملاحظات الأقسام أو الفصول. (نص تجريبي).", page=12, article="GIR 1")
    chunk(2, "تُمنح المعاملة التفضيلية بموجب اتفاقية التجارة الحرة العربية الكبرى "
             "عند تقديم شهادة المنشأ العربية المعتمدة. (نص تجريبي).",
          page=945, article="GAFTA")

    conn.commit()
    conn.close()
    return db_path


if __name__ == "__main__":
    from app.console import enable_utf8
    enable_utf8()
    path = build_demo_db()
    print(f"✅ تم بناء قاعدة البيانات التجريبية | demo DB built at: {path}")
    print("   ⚠️  بيانات وهمية للعرض فقط (DEMO data — not real customs values).")
