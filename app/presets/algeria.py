"""إعداد الجزائر | Algeria preset — بيانات مرجعية بنيوية مؤكَّدة.

مبني على بحثٍ في المصادر الرسمية (douane.gov.dz, commerce.gov.dz) ومرايا
موثوقة (انظر docs/algeria.md للمصادر ومستوى الثقة لكل بند).

⚠️  هذا الملف يحوي **بيانات مرجعية بنيوية فقط** (أنواع الرسوم، الاتفاقيات،
    المناطق) — لا نِسبًا لكل كود. النِسب الفعلية لكل بند (DD/TVA/TIC/DAPS)
    تُحمَّل من بياناتك (التعريفة الرسمية / conformepro)، فهي تتغيّر مع كل
    قانون مالية. مفتاح التحقق (clé) يُخزَّن حرفيًا ولا يُحسب أبدًا (الخوارزمية
    غير منشورة).

البنية الجزائرية المؤكَّدة:
    NGP = 10 أرقام (6 دولي HS + 4 وطني)
    NDP = 11 رقمًا = NGP(10) + رقم مفتاح (clé)
    21 قسمًا · 97 فصلًا (الفصل 77 محجوز) · تعريفة 10 أرقام نافذة منذ 2016.
"""
from __future__ import annotations

CODE_LENGTH = 10           # NGP
HAS_CHECK_KEY = True       # NDP = NGP + clé (تُخزَّن، لا تُحسب)
HS_EDITION = "HS2022"      # تحقّق من الطبعة النافذة في إصدارك

# أنواع الرسوم | duty types (بنيوية؛ النسب لكل كود من بياناتك)
DUTY_TYPES = [
    # code,  name_ar,                      name_fr,                              description
    ("DD",   "الرسوم الجمركية",            "Droits de Douane",
     "قيمي على القيمة الجمركية (CIF). شرائح شائعة 0/5/15/30٪ (شريحة 60٪ غير مؤكدة)."),
    ("TVA",  "الرسم على القيمة المضافة",   "Taxe sur la Valeur Ajoutée",
     "19٪ عادي / 9٪ مخفّض. الوعاء: CIF + DD + TIC + DAPS (لا يُحسب على نفسه)."),
    ("TIC",  "الرسم الداخلي على الاستهلاك", "Taxe Intérieure de Consommation",
     "سلع محددة فقط؛ قيمي و/أو نوعي (مبلغ لكل وحدة/كغ)."),
    ("DAPS", "الرسم الإضافي المؤقت للوقاية", "Droit Additionnel Provisoire de Sauvegarde",
     "قائمة محددة في الجريدة الرسمية؛ 30–120٪ على القيمة الجمركية، بلا إعفاء."),
    # محجوزة (غير مؤكدة كرسوم قائمة دائمة) — لا تُبذَر افتراضيًا:
    # ("TCS", "رسم المساهمة التضامنية", "Taxe de Contribution de Solidarité", "تحقّق"),
    # ("PRCT","رسم شبه جبائي", "Para-fiscal", "ظهر على مصدر ثالث فقط — تحقّق"),
]

# المناطق الجغرافية | geographical areas
GEO_AREAS = [
    # code,        area_type, iso,  name_ar,                                   name_fr
    ("DZ",         "country", "DZ", "الجزائر",                                  "Algérie"),
    ("EU",         "bloc",    None, "الاتحاد الأوروبي",                         "Union Européenne"),
    ("GAFTA",      "bloc",    None, "منطقة التجارة الحرة العربية الكبرى",       "GZALE / GAFTA"),
    ("TN",         "country", "TN", "تونس",                                     "Tunisie"),
    ("AfCFTA",     "bloc",    None, "منطقة التجارة الحرة القارية الإفريقية",    "ZLECAf / AfCFTA"),
    ("ROW",        "bloc",    None, "سائر الدول (المعاملة العامة)",             "Reste du monde (NPF)"),
]

# الاتفاقيات التجارية | trade agreements
TRADE_AGREEMENTS = [
    # code,    name_ar,                                  name_fr,                          area, proof,                       notes
    ("EU_AA",  "اتفاق الشراكة الجزائر–الاتحاد الأوروبي",  "Accord d'association Algérie–UE", "EU",
     "EUR.1 / EUR-MED / تصريح المنشأ على الفاتورة",
     "نافذ منذ 2005 (تفكيك صناعي 2020). قيد نزاع منذ 2025 — تحقّق من البنود المتبقية الخاضعة للرسم والحصص الزراعية."),
    ("GZALE",  "منطقة التجارة الحرة العربية الكبرى",       "GZALE (GAFTA)",                  "GAFTA",
     "شهادة المنشأ العربية (من غرف التجارة/CACI)",
     "إعفاء 0٪ منذ 2009. استبعاد بعض الدول؛ عضوية موريتانيا مجمّدة — استخدم علم مشاركة لكل شريك."),
    ("DZ_TN",  "الاتفاق التفضيلي الجزائر–تونس",            "Accord préférentiel Algérie–Tunisie", "TN",
     "شهادة منشأ من سلطة بلد التصدير",
     "نافذ منذ 2014. قوائم C1 (0٪) / C2 (NPF −40٪) / C3 (0٪ ضمن حصة)."),
    ("AfCFTA", "منطقة التجارة الحرة القارية الإفريقية",    "ZLECAf / AfCFTA",                "AfCFTA",
     "شهادة منشأ AfCFTA",
     "مصادق عليها 2021؛ التطبيق محدود (GTI). أبقِ أغلب البنود على المعاملة العامة حتى تأكيد جدول الجزائر."),
    # ⚠️ لا تُنشئ اتفاقية أغادير — الجزائر **ليست** عضوًا فيها (مؤكَّد).
]

# خريطة أعمدة الاستيراد من conformepro/جداول التعريفة | column map for ingestion.
# عدّلها لتطابق رؤوس ملفك الفعلي. (conformepro يعرض الكود منقّطًا → نطبّعه.)
CONFORMEPRO_COLUMN_MAP = {
    "code":           "code",            # 10 أرقام (NGP) — أزل النقاط
    "check_key":      "cle",             # رقم المفتاح (يُنقل حرفيًا)
    "description_ar": "designation_ar",
    "description_fr": "designation",     # conformepro: التسمية بالفرنسية
    "unit":           "uqn",             # وحدة الكمية الموحّدة
    "di":             "DD",              # ← في الجزائر الرسم اسمه DD (لا DI)
    "tva":            "TVA",
    "dc":             "TIC",             # نعيد استخدام عمود "dc" للـ TIC
    "source_page":    "page",
}


def seed_reference(conn, version_code: str = "DZ-REF",
                   country: str = "الجزائر", title: str = "مرجع الجزائر — بنية فقط") -> int:
    """يُنشئ إصدار مسوّدة للجزائر ويبذر الجداول المرجعية (لا أسطر تعريفة).

    بعدها حمّل أسطر التعريفة الفعلية عبر pdf_extractor أو مستورد conformepro،
    ثم فعّل الإصدار. يعمل على اتصال sqlite3 (مخطط النموذج).
    """
    vid = conn.execute(
        """INSERT INTO tariff_version (code, country, title, hs_edition, status, source_note)
           VALUES (?,?,?,?, 'draft', 'Algeria structural reference — see docs/algeria.md')""",
        (version_code, country, title, HS_EDITION),
    ).lastrowid

    seed_reference_rows(conn)
    conn.execute(
        "INSERT INTO audit_log (action, entity_table, entity_id, version_id, note) "
        "VALUES ('insert','tariff_version',?,?, 'Algeria reference seeded')", (vid, vid),
    )
    conn.commit()
    return vid


def seed_reference_rows(conn) -> dict:
    """يبذر الجداول المرجعية العامّة (أنواع رسوم/مناطق/اتفاقيات) — idempotent.

    هذه الجداول عامّة (بلا version_id)، فتصلح لأي إصدار. تُستعمل لإثراء قاعدة
    مستوردة من PDF بالاتفاقيات والمناطق. تُرجع إحصاءات.
    """
    stats = {"duty_types": 0, "areas": 0, "agreements": 0}
    for code, nar, nfr, desc in DUTY_TYPES:
        if not conn.execute("SELECT 1 FROM duty_type WHERE code=?", (code,)).fetchone():
            conn.execute("INSERT INTO duty_type (code, name_ar, name_fr, description) VALUES (?,?,?,?)",
                         (code, nar, nfr, desc))
            stats["duty_types"] += 1
    for code, atype, iso, nar, nfr in GEO_AREAS:
        if not conn.execute("SELECT 1 FROM geographical_area WHERE code=?", (code,)).fetchone():
            conn.execute("INSERT INTO geographical_area (area_type, iso_code, code, name_ar, name_fr) "
                         "VALUES (?,?,?,?,?)", (atype, iso, code, nar, nfr))
            stats["areas"] += 1
    for code, nar, nfr, area, proof, notes in TRADE_AGREEMENTS:
        if not conn.execute("SELECT 1 FROM trade_agreement WHERE code=?", (code,)).fetchone():
            conn.execute(
                """INSERT INTO trade_agreement (code, name_ar, name_fr, agreement_type,
                   direction, notes) VALUES (?,?,?, 'reciprocal_fta', 'preference_we_apply', ?)""",
                (code, nar, nfr, f"{notes} | إثبات المنشأ: {proof}"))
            stats["agreements"] += 1
    conn.commit()
    return stats


if __name__ == "__main__":
    import sqlite3
    import sys
    from pathlib import Path

    ROOT = Path(__file__).resolve().parent.parent.parent
    sys.path.insert(0, str(ROOT))
    from app.config import settings
    from app.console import enable_utf8

    enable_utf8()
    conn = sqlite3.connect(settings.DEMO_DB_PATH)
    conn.execute("PRAGMA foreign_keys=ON")
    vid = seed_reference(conn)
    print(f"✅ بُذِر مرجع الجزائر في إصدار مسوّدة #{vid}")
    print(f"   أنواع الرسوم: {len(DUTY_TYPES)} | الاتفاقيات: {len(TRADE_AGREEMENTS)} | المناطق: {len(GEO_AREAS)}")
    print("   التالي: حمّل أسطر التعريفة (pdf_extractor/conformepro) ثم فعّل الإصدار.")
    conn.close()
