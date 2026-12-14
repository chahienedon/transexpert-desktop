# دليل تعديل TRANSEXPERT — التوافق الكامل مع ALCES والتفوّق الكامل على ConformePro

> دليل تطوير عمليّ بالكود، مبنيّ على **أحدث تقارير الموقعين (يونيو 2026)**. الهدف:
> جعل برنامجك **يتوافق كليًا مع ALCES** (النظام الرسمي) ويصبح **مجموعة فائقة
> (superset) تتفوّق كليًا على ConformePro**. مربوط بملفات مشروعك الفعلية.

---

## القسم 0 — أحدث تقريرَي الموقعين (خلاصة محدَّثة)

### تقرير ALCES (حتى يونيو 2026)
- **إلزاميّة التصريح عبر ALCES:** منذ **1 يونيو 2025** (مذكّرة مطار هواري بومدين
  27 ماي 2025) يجب أن يُقدَّم **التصريح المؤقّت للاستيراد** عبر ALCES حصريًا من
  **وكلاء العبور المعتمدين**.
- **NIF بصيغة 20 رقمًا إلزاميّ** في ALCES منذ يونيو 2024 لكل عملية استيراد (يُدرَج
  في سند الشحن والبيان الجمركي). NIF = 15–20 رقمًا (ولاية/بلدية + تسلسلي + مفاتيح
  تحقّق)، دائم.
- **لا مكافئ EORI:** الهوية = **NIF + NIS + RC + مادة الفرض (article
  d'imposition)**. ويجب أن يحمل RC **أكواد نشاط NAE مطابقة للبضاعة** (عدم التطابق
  = سبب توقيف كلاسيكي).
- **الشبّاك الوحيد (Guichet unique):** يربط الجمارك بـ DGI وABEF وبنك الجزائر
  والوزارات (تجارة/فلاحة/صيدلة) للتراخيص والشهادات (تجارب منذ يوليو 2024).
- **المرحلة 2 (2026):** إضافة إدارة المنازعات، الرقابة اللاحقة (contrôle a
  posteriori)، وإدارة الموارد. + إدارة مخاطر بالذكاء الاصطناعي (قنوات رقابة).
- **إجراء المركبات بالتجميع (Sétif 2 فبراير 2026):** 6 خطوات إلزامية عبر ALCES.

### تقرير التصريح المفصّل (D10/D3) — بنية ما يُدخَل في ALCES
- التصريح المفصّل **يُسند نظامًا جمركيًا (régime)** للبضاعة، بنموذج موحّد.
- **الحقول الإلزامية: الصنف (espèce = SH)، المنشأ (origine)، القيمة (valeur)،
  الكمية (quantité).** وD10 = تعهّد المستورد بشأن الطبيعة والقيمة والمنشأ.
- **القيمة الجمركية = الأساس الذي تُحسب منه الرسوم** (assiette).
- الكود **8 أو 10 أرقام**؛ التعريفة الجديدة ~**15,947** موضعًا فرعيًا (10 أرقام).

### تقرير ConformePro (حتى 2026)
- ما زال: **فاتورة المورّد → ملء تلقائي للمواضع التعريفية → ملف Excel**؛ الخيار
  Premium يُسند كود HS حسب التعريفة السارية؛ إدراج جماعي من Excel؛ Hub امتثال.
- **بلا:** عُهدة مصدر، عمق (تفضيلات/قيود/ملاحظات)، تحقّق هويات (NIF-20/RC/NAE)،
  **جسر إلى ALCES/تصريح D10**، on-prem، أو سير عمل وكالة.

**الاستنتاج:** التفوّق الكامل = (1) بناء **جسر توافق ALCES** لا يملكه المنافس
إطلاقًا، و(2) جعل TRANSEXPERT **مجموعة فائقة** تضيف ما لدى المنافس (استخراج فاتورة،
إدراج جماعي، سعر صرف رسمي) فوق عمقه الحالي.

---

## القسم 1 — المبدأ الحاكم

TRANSEXPERT يعيش في **مرحلة التحضير قبل ALCES**. نحوّله إلى **«محضّر تصريح ALCES +
مدقّق امتثال»**: يُخرج **ملف بيانات D10 كامل ومُتحقَّق منه** (صنف/منشأ/قيمة/كمية/
نظام) مع كل الهويات والشهادات، فيُدخله الوكيل في ALCES **بلا أخطاء وبأقلّ خطر قناة
حمراء**. هذا يخدم النظام الرسمي (لا يصطدم به) ويتفوّق على المنافس بجسرٍ لا يقدّمه.

---

## القسم 2 — التوافق الكامل مع ALCES (وحدات تُبنى)

### 2.1 وحدة الهويات والتحقّق — `app/dz_identifiers.py` (جديد)
تحقّق بنيويّ من الهويات الجزائرية، لتفادي أكثر أسباب التوقيف:

```python
# app/dz_identifiers.py
import re

def validate_nif(nif: str) -> dict:
    """NIF جزائري: 15–20 رقمًا؛ ALCES يتطلّب صيغة 20 رقمًا للاستيراد."""
    digits = re.sub(r"\D", "", nif or "")
    ok_len = 15 <= len(digits) <= 20
    alces_ready = len(digits) == 20
    return {"value": digits, "valid_structure": ok_len,
            "alces_20_ready": alces_ready,
            "wilaya_commune": digits[:6] if ok_len else None,
            "warning": None if alces_ready else "ALCES يتطلّب NIF بصيغة 20 رقمًا"}

def validate_rc(rc: str) -> bool:          # NRC من CNRC
    return bool(re.match(r"^\d{2}/\d{2}-\d{7}[A-Z]\d{2}$", (rc or "").strip()) or len(re.sub(r"\D","",rc or ""))>=8)

def nae_matches_goods(nae_codes: list[str], hs_chapter: str) -> dict:
    """يتحقّق أن نشاط RC (NAE) يغطّي فصل البضاعة — عدم التطابق سبب توقيف."""
    # جدول ربط NAE↔فصول SH (يُبنى من مرجعك)؛ هنا تبسيط:
    covered = bool(nae_codes)  # استبدل بمنطق الربط الحقيقي
    return {"covered": covered,
            "block_risk": not covered,
            "note": "تأكّد أن كود النشاط في RC يغطّي فصل البضاعة" if not covered else ""}
```

**تعديل المخطّط** (على `client` في `app/declarations.py` أو نماذج SaaS):
أضِف `nif` (20)، `rc`، `nis`، `article_imposition`، `nae_codes` (JSON).

### 2.2 وحدة تحضير التصريح المفصّل D10 — `app/declaration_alces.py` (جديد)
تحوّل بطاقة TRANSEXPERT إلى **حقول D10** الجاهزة للإدخال في ALCES:

```python
# app/declaration_alces.py
from .calculator import compute_landed_cost   # موجود
from .search import intelligence               # موجود (البطاقة)

REGIMES = {"mise_conso": "المطابقة للاستهلاك (mise à la consommation)",
           "admission_temp": "القبول المؤقّت", "entrepot": "المستودع", "transit": "العبور"}

def build_d10_line(conn, item_id: int, *, cif: float, qty: float, origin: str,
                   regime: str = "mise_conso") -> dict:
    """سطر تصريح مفصّل مطابق لحقول ALCES الإلزامية."""
    intel = intelligence(conn, item_id)          # الصنف + الرسوم + التفضيلات + المصدر
    cost = compute_landed_cost(conn, item_id, cif_value=cif, quantity=qty)
    return {
        "espece_sh10": intel.item["code"],       # الصنف (SH 10 أرقام)
        "designation": intel.item["description_ar"] or intel.item["description_fr"],
        "cle": intel.item.get("check_key"),       # مفتاح التحقّق
        "origine": origin,                         # المنشأ (يحدّد التفضيل)
        "valeur_douane_cif": cif,                  # القيمة الجمركية (assiette)
        "quantite": qty,
        "regime": regime, "regime_label": REGIMES.get(regime),
        "droits_taxes": cost["breakdown"],         # الرسوم بترتيب الاحتساب
        "total_liquidation": cost["total_landed"],
        "preference": _pick_pref(intel, origin),   # 0%/مُستثنى/لا إجراء + إثبات (EUR.1/GAFTA)
        "sources": intel.sources,                  # عُهدة المصدر (تميّزك)
    }

def _pick_pref(intel, origin):
    for p in intel.preferences:
        if origin and origin in p.get("area",""):
            return {"rate": p.get("pref"), "proof": p.get("proof"), "src": p.get("src")}
    return {"rate": "لا إجراء", "proof": None}
```

**التصدير** (لا API رسميّ متاح علنًا → جسر بالتصدير/الطباعة):
- `export_d10_json(decl)` — بنية كاملة قابلة للنسخ إلى حقول ALCES.
- `export_d10_csv(decl)` — لإدراج جماعي (يقابل «الإدراج من Excel» لدى المنافس ويتفوّق عليه بالمصدر).
- `export_d10_pdf(decl)` — ورقة تحضير للوكيل (اطبع → أدخِل في ALCES).

### 2.3 محرّك «فحص ما قبل ALCES» (Pre-flight) — يقلّل القناة الحمراء
قبل التفريغ، شغّل قائمة تحقّق مبنيّة على بياناتك (قيود/ملاحظات/تفضيلات موجودة):

```python
def alces_preflight(conn, decl) -> list[dict]:
    checks = []
    def add(ok, label, fix): checks.append({"ok": ok, "label": label, "fix": fix})
    add(decl.client.nif_alces20, "NIF بصيغة 20 رقمًا", "اطلب شهادة الترقيم الجبائي (DGI)")
    add(decl.client.rc_nae_covers_goods, "كود نشاط RC يغطّي البضاعة", "أضِف كود NAE المناسب")
    add(decl.client.nis and decl.client.article, "NIS ومادة الفرض", "أكمِل الهويات")
    add(decl.invoice_mentions_ok, "بيانات الفاتورة (م.7 تجاري/م.224 ضرائب)", "أضِف NIF/RC/NIS/المادة")
    add(decl.domiciliation_days >= 30, "التوطين البنكي ≥ 30 يومًا قبل الشحن", "أنجِز التوطين مبكرًا (تعليمة 02-22)")
    for line in decl.lines:                        # شهادات حسب القيود (من restriction)
        for r in line.restrictions:
            add(line.has_cert(r), f"شهادة: {r['t']}", r.get("src"))
        if line.origin_eu and not line.eur1:
            add(False, "شهادة EUR.1 (اتفاق الشراكة UE)", "استخرج EUR.1 لتفعيل التفضيل")
    return checks
```

كل عنصر مربوط ببياناتك الموثّقة بالمصدر → **تخفيض مخاطر تفتيش ALCES** (رسالة بيعية قوية).

### 2.4 خريطة الشبّاك الوحيد (التراخيص)
من وحدة **القيود (`restriction`)** الموجودة، اربط كل بند بالجهة المانحة للترخيص
(تجارة/فلاحة/صيدلة) → قائمة تراخيص مطلوبة تُطابق منطق الشبّاك الوحيد.

---

## القسم 3 — التفوّق الكامل على ConformePro (superset)

نُبقي عمقك، **ونضيف ما لديه** فيصبح برنامجك مجموعة فائقة تسبقه في كل خانة:

| القدرة | ConformePro | TRANSEXPERT بعد التعديل |
|---|---|---|
| استخراج الفاتورة (PDF/Excel) | ✅ | ✅ **نضيفها** (`invoice_extractor.py`, pdfplumber/openpyxl موجودان) |
| ملء HS تلقائي / إدراج جماعي | ✅ | ✅ (مساعد PPI الحالي + إثراء) |
| سعر الصرف الرسمي اللحظي | ✅ | ✅ **نضيفه** (`exchange_rate.py`) |
| عُهدة المصدر (كل رقم بصفحته) | ❌ | ✅ جوهر |
| عمق: تفضيلات/منشأ/قيود/ملاحظات | ❌ | ✅ |
| حاسبة cascade شفّافة (وعاء+ترتيب) | جزئي | ✅ |
| **تحضير تصريح D10 + جسر ALCES** | ❌ | ✅ **حصريّ** |
| **تحقّق الهويات (NIF-20/RC/NAE/NIS)** | ❌ | ✅ **حصريّ** |
| **فحص ما قبل ALCES (تقليل القناة الحمراء)** | ❌ | ✅ **حصريّ** |
| on-prem / خصوصية | ❌ | ✅ |
| سير عمل وكالة (عملاء/تصاريح/أدوار) | جزئي | ✅ |
| تسعير شفّاف + خطة مجانية | ❌ | ✅ |

**الوحدات المضافة لمعادلته ثم تجاوزه:**

```python
# app/ingestion/invoice_extractor.py — استخراج سطور الفاتورة (يقابل قوّته)
import pdfplumber   # موجود ضمن المتطلبات
def extract_invoice(path: str) -> list[dict]:
    """يستخرج (المنتج، الكمية، السعر) من PDF/Excel للفوترة الأوّلية."""
    rows = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            for tbl in page.extract_tables() or []:
                for r in tbl[1:]:
                    rows.append({"designation": r[0], "qty": r[1], "unit_price": r[2]})
    return rows   # ثم مرّرها لمحرّك التصنيف (search) → HS + رسوم + مصدر

# app/exchange_rate.py — سعر الصرف الرسمي (لتحويل القيمة)
def official_rate(currency="EUR") -> float:
    """سعر رسمي محدَّث (بنك الجزائر). خزّنه يوميًا في settings/DB مع تأريخ."""
    ...
```

---

## القسم 4 — تعديلات الكود الملموسة (مربوطة بملفاتك)

**ملفات جديدة:**
- `app/dz_identifiers.py` — تحقّق الهويات (2.1).
- `app/declaration_alces.py` — بناء/تصدير D10 + preflight (2.2, 2.3).
- `app/ingestion/invoice_extractor.py` — استخراج الفاتورة (3).
- `app/exchange_rate.py` — سعر الصرف الرسمي (3).

**تعديلات مخطّط** (`app/declarations.py`):
- `client`: أضِف `nif`,`rc`,`nis`,`article_imposition`,`nae_codes`.
- `declaration`: أضِف `regime`,`domiciliation_date`,`origin`.
- `declaration_line`: أضِف `origin`,`regime`,`preference`,`eur1`(bool),`certs`(JSON).

**نقاط API جديدة** (`app/main.py`):
- `POST /import/invoice` — رفع فاتورة → سطور مصنّفة (استخراج + تصنيف).
- `GET  /declarations/{id}/alces/preflight` — قائمة فحص ما قبل ALCES.
- `GET  /declarations/{id}/alces/export?format=json|csv|pdf` — ملف D10.
- `POST /clients/{id}/identifiers` — حفظ/تحقّق NIF-20/RC/NAE/NIS.
- `GET  /fx/official?cur=EUR` — سعر الصرف الرسمي.

**تعديلات الواجهة** (الواجهة الجديدة `redesign/ui-v2` أو `saas-mvp`):
- شاشة **هويات العميل** مع مؤشّرات تحقّق (NIF-20 ✓/✗، NAE يغطّي؟).
- شاشة **تحضير تصريح ALCES**: حقول D10 + زر **«تصدير/طباعة لـ ALCES»**.
- شاشة **فحص ما قبل ALCES**: قائمة خضراء/حمراء بما يجب إصلاحه قبل التفريغ.
- **رفع فاتورة** → تصنيف جماعي (يقابل المنافس + المصدر).

---

## القسم 5 — خارطة التنفيذ (مراحل)

**المرحلة أ (أسبوع):** وحدة الهويات + حقول المخطّط + شاشة الهويات + تحقّق NIF-20.
**المرحلة ب (1–2 أسبوع):** بناء D10 + التصدير (JSON/CSV/PDF) + شاشة تحضير ALCES.
**المرحلة ج (أسبوع):** محرّك preflight + ربط القيود بالشهادات + خريطة الشبّاك الوحيد.
**المرحلة د (1–2 أسبوع):** استخراج الفاتورة + سعر الصرف الرسمي (معادلة المنافس ثم تجاوزه).
**المرحلة هـ:** محتوى «دليل التفريغ في ALCES» + رسالة «قلّل القناة الحمراء».

---

## القسم 6 — قائمة التحقّق النهائية

- [ ] `dz_identifiers.py` (NIF-20، RC، NAE↔بضاعة، NIS، مادة الفرض)
- [ ] حقول الهويات في `client` + شاشة تحقّق
- [ ] `declaration_alces.py` يبني حقول D10 (صنف/منشأ/قيمة/كمية/نظام) من بطاقتك
- [ ] تصدير D10 (JSON/CSV/PDF) — جسر ALCES
- [ ] preflight يربط القيود/الشهادات/التوطين/EUR.1 (تقليل القناة الحمراء)
- [ ] استخراج الفاتورة + إدراج جماعي (معادلة conformepro)
- [ ] سعر الصرف الرسمي اللحظي
- [ ] الحفاظ على: عُهدة المصدر، on-prem، سير عمل الوكالة، التسعير الشفّاف
- [ ] محتوى/تسويق: «حضّر لـ ALCES بثقة، قلّل التفتيش»

---

## القسم 7 — المصادر (التنظيمية والصناعية)

- ALCES — البوابة الرسمية: https://alces.douane.gov.dz/
- المديرية العامة للجمارك — طرق التخليص: https://www.douane.gov.dz/spip.php?article66=
- التعريفة 10 أرقام — وزارة التجارة: https://www.commerce.gov.dz/fr/tarif-douanier-10-chiffres
- دليل القيمة في الجمارك — وزارة المالية: https://www.mf.gov.dz/index.php/fr/guide-sur-la-valeur-en-douane
- التصريح D10 (شرح): https://dz-fr.gitut.com/blog/la-dclaration-en-douane-d10-explique-aux-dbutants/
- قواعد المنشأ (دليل الجمارك): https://www.douane.gov.dz/IMG/pdf/manuel_sur_les_regles_d_origine_applicables_en_algerie.pdf
- ALCES/NIF-20 وإجراءات 2026 (M&M): https://www.mumnet.fr/2026/06/09/alces-algerie-nif-importation-2026/
- الشبّاك الوحيد والمرحلة 2 (Maghreb Emergent): https://www.maghrebemergent.com/les-douanes-algeriennes-accelerent-leur-transformation-numerique-et-devoilent-alces-un-systeme-qui-revolutionne-les-formalites-commerciales/
- ConformePro — الاستيراد: https://conformepro.dz/importation

> تنبيه: لا تتوفّر واجهة برمجة (API) رسمية علنية لـ ALCES؛ الجسر المقترح = تحضير
> وتصدير/طباعة يُدخله الوكيل في ALCES. راقب إتاحة API/الشبّاك الوحيد لتكامل مباشر
> مستقبليّ. النقاط التنظيمية (NIF-20، التوطين 30ي، م.7/م.224) قابلة للتغيير —
> راجعها مع وكيل عبور معتمد قبل الاعتماد التعاقدي.
