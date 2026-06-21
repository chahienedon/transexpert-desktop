# 🛠️ دليل المطوّر | Transit Cadet — DEV GUIDE

دليلٌ عمليّ لمطوّري ومشغّلي تطبيق **Transit Cadet** (تعريفة جمركية ذكية، Python/FastAPI).
ينقسم إلى جزأين مستقلّين:

- **[الجزء A — ربط البرنامج بسلسلة التحديث](#الجزء-a--ربط-البرنامج-بسلسلة-التحديث-update-chain)** (الناشر يبني · القناة تنشر · الزبون يفحص ويطبّق).
- **[الجزء B — كيفية التطوير والتوسعة](#الجزء-b--كيفية-التطوير-development)** (تهيئة البيئة · الخريطة · الوصفات · الاختبار).

> 🔑 مصطلح أساسي: **قاعدة التعريفة (tariff DB، للقراءة)** منفصلة عن **قاعدة الوكالة (agency DB، للكتابة، تحوي PII)**. سلسلة التحديث تمسّ الأولى فقط، ولا تلمس بيانات العملاء أبدًا (`app/config.py: active_sqlite_path()` مقابل `agency_db_path()`).

---

# الجزء A — ربط البرنامج بسلسلة التحديث (Update Chain)

## A.0 — النموذج الكامل بنظرة واحدة

```
┌── الناشر (أنت) ─────────────┐     ┌── القناة (channel) ──┐     ┌── الزبون (نسخة مثبَّتة) ────────────┐
│ gen_keys (مرّة)             │     │  latest.json          │     │ UPDATE_CHANNEL ← رابط latest.json   │
│ حمّل تعريفة جديدة → DB عمل   │     │  +                    │     │ /update/notice (بانر لأي مستخدم)    │
│ build_update → .tcu موقّعة  │ ──► │  *.tcu (موقّعة)        │ ──► │ /admin/update/status (زرّ المدير)   │
│ issue_license → license.tcl │     │  (GitHub Releases /   │     │ app.update verify <pkg.tcu>         │
│                             │     │   خادم / مشاركة)      │     │ app.update apply <pkg.tcu> --db ... │
└─────────────────────────────┘     └───────────────────────┘     └─────────────────────────────────────┘
```

### صيغة الحزمة الموقّعة `.tcu` (أرشيف ZIP)
المصدر: `app/update.py` (الترويسة + `export_edition` + `verify_package`).

| الملفّ داخل `.tcu` | المحتوى |
|---|---|
| `manifest.json` | بيانات الإصدار + `payload_sha256` (بصمة الحمولة) + `app_min_version` + `version_code`/`country`/`effective_from` |
| `manifest.sig` | توقيع **Ed25519** (base64) على بايتات `manifest.json` — اختياري لكن **إلزاميّ عمليًّا للإنتاج** |
| `edition.sqlite3` | قاعدة محمولة فيها صفوف إصدارٍ **واحد فقط** + الجداول المرجعية المشتركة |

**سلسلة الثقة المتسلسلة**: التوقيع يغطّي البيان، والبيان يحمل بصمة الحمولة (`verify_package` يتحقّق من الاثنين معًا، `_signing.sha256_stream` للبصمة و`_signing.verify_bytes` للتوقيع).

### العمود الفقري للإصدارات (version-spine) — لماذا لا نستبدل الملفّ
الحزمة تحمل إصدارًا واحدًا (كلّ الصفوف موسومة بـ `version_id` واحد، انظر `_EXPORT_STEPS`). عند التطبيق (`_merge_edition` في `app/update.py`):

1. يُستورَد الإصدار إلى **نفس القاعدة الحيّة** تحت `version_id` **جديد** (`_insert(dst, "tariff_version", …)`).
2. تُعاد ربط كلّ المفاتيح الأجنبية عبر `idmaps` (`_copy_table` + `_APPLY_PLAN`)، والجداول المرجعية المشتركة (`duty_type`/`geographical_area`/`trade_agreement`) تُطابَق بعمودها الفريد بدل التكرار.
3. يُفعَّل الإصدار الجديد **ذرّيًّا** ضمن المعاملة (`_activate`: يؤرشف النشط الحالي ويفعّل الجديد).
4. جداول `client`/`declaration`/`app_user`/`audit_log` (بلا `version_id`) **لا تُمسّ إطلاقًا** — فهي حتى في قاعدةٍ منفصلة (agency DB).

---

## A.1 — عند الناشر: بناء ونشر إصدار

### مرّة واحدة فقط: ولّد زوج مفاتيح الناشر
المصدر: `scripts/gen_keys.py`.

```bash
python -m scripts.gen_keys
# للاستبدال (حذِرًا): python -m scripts.gen_keys --force
```

يكتب:

| المفتاح | المسار | المصير |
|---|---|---|
| الخاصّ (سرّيّ) | `keys/vendor_private.pem` | **لا يُشحن، لا يُلتزَم في git** — انسخه احتياطيًّا مشفَّرًا |
| العامّ (يُشحن) | `app/keys/vendor_public.pem` | يُلتزَم ويُحزَم مع التطبيق (`settings.VENDOR_PUBLIC_KEY`) |

> ⚠️ **فقدان** المفتاح الخاصّ = لا يمكنك توقيع تحديثاتٍ/تراخيصَ بنفس الهويّة. **تسرُّبه** = غيرك يزوّر حزمًا موثوقة.

### كلّ إصدار جديد (مثلًا قانون المالية في جانفي)
**الخطوة 1** — حمّل التعريفة الجديدة إلى قاعدة عمل تحت رمز إصدار جديد (عبر محمّل Excel/CSV أو PDF):

```bash
# Excel/CSV:
python -m app.ingestion.excel_loader tarif2025.csv --code DZ-2025 --country Algeria
# أو PDF التعريفة الرسمية:
python -m app.ingestion.dz_tarif_pdf "Tarif Douanier 2025.pdf" --code DZ-2025 --db work.sqlite3
```

**الخطوة 2** — ابنِ حزمة `.tcu` الموقّعة وحدّث `latest.json` (سكربت الناشر `scripts/build_update.py`):

```bash
python -m scripts.build_update --src work.sqlite3 --code DZ-2025 \
    --private keys/vendor_private.pem --out dist \
    --download-url https://updates.example.dz/transit-cadet-update-DZ-2025.tcu
```

ينتج في `dist/`: `transit-cadet-update-DZ-2025.tcu` **و** `latest.json` (يُحدِّث `latest` ويُدرج المدخلة في `history`).

> 🔎 الفرق عن `python -m app.update build …`: هذا الأخير (CLI الأدنى في `app/update.py`) يبني `.tcu` فقط؛ بينما `scripts.build_update` يبنيها **وأيضًا** يُنشئ/يحدّث `latest.json` للقناة — استخدمه للنشر.

**الخطوة 3** — ارفع `dist/transit-cadet-update-DZ-2025.tcu` و`dist/latest.json` إلى قناتك العلنية (GitHub Releases / خادم ويب / مشاركة ملفّات).

### إصدار تراخيص الزبائن (القفل التجاري)
المصدر: `scripts/issue_license.py` + `app/licensing.py`.

```bash
python -m scripts.issue_license --customer AG-001 --name "مكتب عبور وهران" \
    --tier office --until 2027-01-31
# ربط بجهاز (اطلب machine_id من الزبون: python -m app.licensing):
python -m scripts.issue_license --customer AG-001 --name "..." --tier pro \
    --until 2027-01-31 --machine-id 3f9a1c2b4d5e6f70
```

ينتج `dist/license-AG-001.tcl` (JSON موقّع: `payload` base64 + `signature`). سلّمه للزبون ليضعه باسم **`license.tcl`** في جذر التطبيق (أو يضبط `LICENSE_FILE`). التيير من `licensing.TIERS = ("solo", "office", "pro")`.

---

## A.2 — ربط الزبون بالقناة (UPDATE_CHANNEL)

`UPDATE_CHANNEL` هو **رابط (أو مسار) ملفّ `latest.json`**. يُضبَط بطريقتين:

### (أ) من لوحة المدير ⚙️ داخل التطبيق — يُطبَّق حيًّا ويُكتب إلى `.env`
المصدر: `app/main.py: POST /admin/settings` → `app/settings_store.py: set_values`.

```bash
curl -X POST http://127.0.0.1:8000/admin/settings \
  -H "X-API-Key: <admin_token>" -H "Content-Type: application/json" \
  -d '{"update_channel":"https://updates.example.dz/latest.json"}'
```

- المفاتيح المسموح بها فقط: `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_MODEL`, `UPDATE_CHANNEL`, `EUR_RATE` (`settings_store._ALLOWED`).
- التطبيق فوريّ (`_apply_live` يضبط `settings.UPDATE_CHANNEL`) **ويُكتب** إلى ملفّ `.env` القابل للكتابة (`dotenv_path()`: `%LOCALAPPDATA%\TransitCadet\.env` بعد التثبيت، أو `TC_DOTENV`، أو جذر المشروع في التطوير).
- الأسرار لا تُعاد للواجهة أبدًا (`public_view()` يعرض «مضبوط» فقط).

### (ب) عبر ملفّ `.env` مباشرةً (تطوير/تشغيل يدويّ)
```dotenv
UPDATE_CHANNEL=https://updates.example.dz/latest.json
```
يقرؤه `app/config.py: _load_dotenv` عند الإقلاع (`settings.UPDATE_CHANNEL`).

### كيف يَظهر التحديث للزبون
المصدر: `app/update.py: check_channel` (يقارن `latest.version_code` بالإصدار النشط محليًّا).

| المسار | مَن | الوظيفة |
|---|---|---|
| `GET /update/notice` | أيّ مستخدم مسجَّل (`require("viewer")`) | بانر «تحديث متاح» للقراءة — يُرجع `update_available`/`current`/`latest`؛ فشل القناة لا يكسر الواجهة |
| `GET /admin/update/status` | المدير (`require("admin"))` | الإصدارات المحليّة (`local_status`) + فحص القناة (`check_channel`)؛ خطأ القناة يُعاد في `channel_error` بلا كسر الحالة المحليّة |

> الفحص اليدويّ من سطر الأوامر: `python -m app.update status --db <tariff_db> --channel https://updates.example.dz/latest.json`.

---

## A.3 — تطبيق التحديث (نافذة صيانة)

> ⚠️ طبّق **والخادم متوقّف** (نافذة صيانة) — أأمن من تبديل القاعدة بينما يُكتَب فيها.

```bash
# 1) تحقّق (توقيع Ed25519 + بصمة SHA-256 + أدنى نسخة تطبيق):
python -m app.update verify transit-cadet-update-DZ-2025.tcu

# 2) طبّق على القاعدة الحيّة (نسخة احتياطية تلقائية + تفعيل + تسجيل audit):
python -m app.update apply transit-cadet-update-DZ-2025.tcu --db tariff_dz_2024.sqlite3
```

ما يجري داخل `apply_package` (في `app/update.py`):

1. **التحقّق** (`verify_package`): يرفض إن فشلت البصمة/التوقيع/أدنى نسخة (إلا مع `--allow-unsigned` غير الموصى به).
2. **بوّابة الترخيص** (`_licensing_gate` → `licensing.subscription_allows_edition`): يرفض إصدارًا يسري (`effective_from`) **بعد** `tariff_updates_until` في `license.tcl`، أو ترخيصًا مربوطًا بجهازٍ آخر (`machine_ok`).
3. **نسخة احتياطية حيّة** قبل أيّ تغيير (`backup_db` → `<db>.backup-YYYYMMDD-HHMMSS.sqlite3`) ما لم تُمرَّر `--no-backup`.
4. **دمج ذرّيّ**: معاملة واحدة → `_merge_edition` → `PRAGMA foreign_key_check` → `_activate` → كتابة `audit_log (action='apply_update')` → `COMMIT`. أيّ خطأ ⇒ `ROLLBACK` كامل (لا تغيير). الإصدار المثبَّت مسبقًا يُكتشَف (`already_installed`) ولا يُكرَّر.

### التراجع (rollback)
```bash
python -m app.update rollback DZ-2024 --db tariff_dz_2024.sqlite3
```
يعيد تفعيل إصدارٍ سابقٍ موجود (`rollback` → `_activate` + `audit_log action='rollback'`). الإصدار القديم يبقى مؤرشفًا، فالتراجع مجّاني وفوريّ.

### البذر عند أوّل تشغيل (seed)
المصدر: `app/desktop.py: seed_tariff_if_missing`. إن غابت قاعدة التعريفة، يبحث عن `seed/*.tcu` في موارد التطبيق (`paths.resource_dir()`)، يهيّئ مخطّطًا فارغًا (`updater._schema_sql()`)، ثمّ يطبّق البذرة بنفس التحقّق الموقَّع. فحتى الإصدار الأوّل يمرّ بـ Ed25519 + SHA-256. لا بذرة ⇒ `/search` يُرجع 503 حتى تُحمَّل تعريفة.

---

## A.4 — جدول المسارات/الأوامر المرجعي

| الأمر / المسار | الطرف | الوظيفة | المصدر |
|---|---|---|---|
| `python -m scripts.gen_keys` | الناشر | توليد زوج المفاتيح (مرّة) | `scripts/gen_keys.py` |
| `python -m scripts.build_update --src … --code … --download-url …` | الناشر | بناء `.tcu` + تحديث `latest.json` | `scripts/build_update.py` |
| `python -m app.update build --src … --code … --private …` | الناشر | بناء `.tcu` فقط (CLI أدنى) | `app/update.py` |
| `python -m scripts.issue_license --customer … --tier … --until …` | الناشر | إصدار ترخيص موقّع `.tcl` | `scripts/issue_license.py` |
| `python -m app.update verify <pkg.tcu>` | الزبون | تحقّق توقيع+بصمة | `app/update.py: verify_package` |
| `python -m app.update apply <pkg.tcu> --db <db>` | الزبون | تطبيق + نسخة احتياطية + تفعيل | `app/update.py: apply_package` |
| `python -m app.update status --db <db> --channel <url>` | الزبون | حالة محليّة + فحص القناة | `app/update.py: local_status`/`check_channel` |
| `python -m app.update rollback <code> --db <db>` | الزبون | إعادة تفعيل إصدار سابق | `app/update.py: rollback` |
| `python -m app.licensing` | الزبون | طباعة `machine_id` للربط | `app/licensing.py: machine_id` |
| `GET /api/info` | عامّ | النسخة + الإصدار النشط | `app/main.py` |
| `GET /update/notice` | viewer | بانر توفّر تحديث | `app/main.py` |
| `GET /admin/update/status` | admin | حالة + فحص القناة | `app/main.py` |
| `GET /admin/license` | admin | ملخّص الترخيص + `machine_id` | `app/main.py` |
| `GET/POST /admin/settings` | admin | قراءة/ضبط `UPDATE_CHANNEL` … | `app/main.py` + `settings_store.py` |

### نموذج الأمان (ملخّص)
- **التوقيع**: Ed25519 — المفتاح الخاصّ `keys/vendor_private.pem` لا يُشحن أبدًا؛ العامّ `app/keys/vendor_public.pem` يُحزَم مع التطبيق (`settings.VENDOR_PUBLIC_KEY`).
- **السلامة**: SHA-256 لبايتات `edition.sqlite3` مُضمَّنة في `manifest.payload_sha256`.
- **التوافق**: `app_min_version` يمنع تطبيق إصدار على نسخة تطبيق أقدم (`settings.APP_VERSION`).
- **القفل التجاري**: `subscription_allows_edition` يقيّد بـ `tariff_updates_until`.
- بدون مكتبة `cryptography` يبقى التحقّق بالبصمة فقط (تحذير `⚠`، بلا ضمان أصالة) — غير موصى به للإنتاج (`app/_signing.py: HAVE_CRYPTO`).

---

# الجزء B — كيفية التطوير (Development)

## B.1 — تهيئة بيئة التطوير

> 🐍 **مفسّر Python على هذا الجهاز**: أوامر `python`/`python3` العامّة هي أكواد Microsoft-Store معطوبة. استخدم **المسار الكامل دائمًا**:
> ```
> C:\Users\Lenovo\AppData\Local\Programs\Python\Python312\python.exe
> ```
> في الأمثلة أدناه نكتب `python` للاختصار؛ استبدلها بالمسار الكامل فعليًّا.

```powershell
# 1) التبعيات
& "C:\Users\Lenovo\AppData\Local\Programs\Python\Python312\python.exe" -m pip install -r requirements.txt

# 2) أنشئ أوّل مدير (يُكتب في قاعدة الوكالة):
& "C:\Users\Lenovo\AppData\Local\Programs\Python\Python312\python.exe" -m app.auth admin@x.dz "MotDePasse8" --role admin
#    يطبع رمز X-API-Key مرّةً واحدة — احفظه.

# 3) شغّل (ويب):
& "C:\Users\Lenovo\AppData\Local\Programs\Python\Python312\python.exe" -m uvicorn app.main:app --reload
#    ثم افتح http://127.0.0.1:8000  (و /docs إن لم يكن PRODUCTION)

# 3-بديل) نافذة سطح المكتب (uvicorn مضمّن + pywebview):
& "C:\Users\Lenovo\AppData\Local\Programs\Python\Python312\python.exe" -m app.desktop
```

تجربة سريعة بلا خادم (نموذج stdlib): `python prototype.py "زيت زيتون"` · `python prototype.py 8703` · `python prototype.py --db tariff_dz_2024.sqlite3 "قمح" --cif 100000`.

---

## B.2 — خريطة المشروع (الطبقات المنطقية)

ملخّص من `docs/TECH_DOCS.md §5`. الطبقات أربع منطقيًّا:

| الطبقة | الملفّات | الدور |
|---|---|---|
| **core** | `app/search.py`, `app/calculator.py`, `app/hs_code.py`, `app/normalize.py`, `app/classify.py`, `app/rag.py`, `app/llm.py`, `app/update.py`, `app/licensing.py`, `app/_signing.py` | البحث والترتيب · الحساب · تحليل الكود · التطبيع · التصنيف الذكي · RAG · تجريد LLM · سلسلة التحديث · الترخيص · التوقيع |
| **data** | `db/schema_sqlite.sql`, `db/schema_postgres.sql`, `app/ingestion/excel_loader.py`, `app/ingestion/pdf_extractor.py`, `app/ingestion/dz_tarif_pdf.py`, `app/ingestion/dz_legal.py` | المخطّط ومحمّلات الاستيراد |
| **ui** | `app/static/index.html` + `app/static/fonts/` | الواجهة RTL |
| **admin** | `app/auth.py`, `app/settings_store.py`, مسارات `/admin/*` في `app/main.py` | المستخدمون/الأدوار + كاتب `.env` + الإعدادات/الاستيراد/التحديث/الترخيص |

### القاعدتان المنفصلتان + `get_conn`
المصدر: `app/main.py: get_conn` + `app/config.py`.

- **قاعدة التعريفة** (`active_sqlite_path()`، **للقراءة**): `tariff_version`, `tariff_item`, `duty_rate`, `preference_measure`, `restriction`, `legal_note`, `rag_chunk`, `source_document`. تُحدَّث عبر سلسلة التحديث. الأولوية: `TARIFF_DB` > `tariff_dz_2024.sqlite3` > قاعدة العرض.
- **قاعدة الوكالة** (`agency_db_path()`، **للكتابة، PII**): `app_user`, `client`, `declaration`, `declaration_line`, `audit_log`. الأولوية: `AGENCY_DB` > مجلّد بيانات قابل للكتابة (`%LOCALAPPDATA%`).
- `get_conn()` يفتح على قاعدة الوكالة (`main`) ثمّ **يصل** قاعدة التعريفة للقراءة:
  ```python
  conn = sqlite3.connect(AGENCY_DB)           # الكتابة → main
  conn.execute("ATTACH DATABASE ? AS tariff", (str(DB_PATH),))   # القراءة → tariff
  ```
  فالقراءات تُحَلّ تلقائيًّا إلى القاعدة الموصولة، والكتابات تذهب إلى قاعدة الوكالة — فلا يمسّ تحديثُ التعريفة بياناتِ الوكالة. (مع `journal_mode=WAL` و`busy_timeout=5000` و`foreign_keys=ON`.)

---

## B.3 — الثوابت الأربعة المحميّة (احترمها في كلّ تغيير)

من `docs/TECH_DOCS.md §2.1` و`docs/ARCHITECTURE.md`:

1. **العمود الفقري للإصدارات (version spine)**: كلّ صفّ تعريفة موسوم بـ `version_id`؛ التبديل بين الإصدارات ذرّيّ عبر `tariff_version.status` (draft|active|archived). لا تَستعلم بلا تقييدٍ بالإصدار النشط (`active_version_id` في `app/main.py`).
2. **سلسلة المصدر (source provenance)**: كلّ صفّ يحمل `source_page`/مرجعًا قانونيًّا. **لا معلومة بلا مصدر** — تظهر في كلّ بطاقة (`_V_TARIFF_FLAT_DDL` يُبرز `source_page`).
3. **مفتاح التحقّق مخزَّن حرفيًّا ولا يُحسَب أبدًا (check_key verbatim)**: `tariff_item.check_key` عرفٌ وطنيّ غير منشور — يُقرأ من القاعدة كما هو، لا يُحسَب (`CHECK_KEY_ALGORITHM` فارغ افتراضيًّا في `config.py`).
4. **الأرقام من الجداول لا من الـ LLM**: النِّسب/المبالغ من `duty_rate` حرفيًّا. الـ LLM يصنّف/يشرح/يرتّب لكنّه **لا يولّد رقمًا** (`compute_landed_cost` يقرأ النسب كما خُزّنت — انظر ترويسة `app/calculator.py`).

---

## B.4 — وصفات تطوير (بالملفّات والدوال الدقيقة)

### (1) إضافة نقطة API
في `app/main.py`: مسار FastAPI + تبعية دور + تدقيق.
```python
@app.get("/my/route")
def my_route(user=Depends(require("editor"))) -> dict:   # require من app/auth.has_role
    conn = get_conn()
    try:
        ...                                              # قراءة tariff.* / كتابة main
        audit(conn, "my_action", actor_id=user.get("id"), note="…")   # app/audit.py
        return {...}
    finally:
        conn.close()
```
الأدوار: `viewer < editor < admin` (`app/auth.py: ROLES`). نمط مرجعيّ: `search`/`calculate`/`import_tariff` في `app/main.py`.

### (2) إضافة نوع رسم / تعديل منطق الحساب
في `app/calculator.py: compute_landed_cost`. القاعدة المطبَّقة: وعاء `TVA = CIF + بقية الرسوم`؛ وبقية الرسوم وعاؤها `CIF` (إلا إن نصّ `assiette_base` على `"+ DD"`)؛ النوع (`ad_valorem`/`specific`) من `rate_type`، والترتيب من `cascade_order`. **لا تخترع نسبة** (الثابت رقم 4) — أضف الرسم في `duty_type`/`duty_rate` ودَع الدالّة تقرؤه.

### (3) إضافة مستخدم/دور
في `app/auth.py`: عدّل `ROLES` (مع الحفاظ على الترتيب الرقميّ)، واستخدم `require(role)` في المسار. الإنشاء عبر CLI: `python -m app.auth <email> <pw> --role <role> [--agency-id N]` (يطبع رمز X-API-Key مرّة). الرموز مخزَّنة كبصمة SHA-256 (`_hash_token`)، وكلمات المرور PBKDF2-HMAC-SHA256.

### (4) تعديل الواجهة
في `app/static/index.html` (Vanilla JS، RTL):
- المُغلِّف `api(url, opts)` يضيف `X-API-Key` تلقائيًّا من `localStorage('tc_token')`، ويضبط `Content-Type: application/json` عند وجود body، ويرمي خطأً بـ `e.status` عند الفشل.
- المساعد `$ = s => document.querySelector(s)`.
- خريطة الأخطاء `ERRMAP` + `errMsg(e)` تترجم رموز HTTP (`401`/`403`/`413`/`429`/`503`…) إلى عربيّة، وتُعرض عبر `showErr(box, e, retry)`.
- الدخول عبر `POST /auth/login` يخزّن `d.api_token` في `localStorage`.

### (5) إضافة إصدار تعريفة
- من الواجهة/الـ API: `POST /admin/tariff/import` (multipart: `file` + `code` + `country` + `activate`) → يكتب «مسوّدة» ثمّ يفعّلها ذرّيًّا في **قاعدة التعريفة** (`app/main.py: import_tariff` → `app/ingestion/excel_loader.py`). الأعمدة المتوقَّعة: `code · cle · designation_ar · designation_fr · unite · DI · TVA · DC · page` (عدّلها في `excel_loader.COLUMN_MAP`).
- من سطر الأوامر: `python -m app.ingestion.excel_loader <file.csv> --code <CODE> --country <X> --activate`، أو محمّل PDF `python -m app.ingestion.dz_tarif_pdf …`.
- التفعيل المستقلّ لإصدارٍ موجود: `POST /versions/{id}/activate` (admin).

### (6) بناء المثبّت
المصدر: `docs/INSTALLER.md`.
```powershell
installer/build.ps1
# الناتج: dist/TransitCadet/TransitCadet-Setup-0.1.0.exe
```
الخطوات داخليًّا: بناء بذرة `.tcu` ← `pyinstaller --noconfirm --clean TransitCadet.spec` ← توقيع Authenticode عبر `signtool` ← `iscc installer/TransitCadet.iss` (تثبيت per-user؛ البيانات في `%LOCALAPPDATA%\TransitCadet\data` تبقى عند إلغاء التثبيت).

---

## B.5 — الاختبار

- الإطار: `fastapi.testclient.TestClient` ضدّ **قواعد مؤقّتة** عبر متغيّرات البيئة قبل الاستيراد: `TARIFF_DB` (قاعدة التعريفة) · `AGENCY_DB` (قاعدة الوكالة) · `TC_DOTENV` (ملفّ `.env` معزول).
- نمط مقترح: هيّئ DBs مؤقّتة → أنشئ admin عبر `app.auth.create_user` → سجّل دخول `POST /auth/login` → مرّر الرمز في `X-API-Key` → افحص `/search`، `/calculate`، `/admin/tariff/import`، `/admin/update/status`.
- اختبارات الوحدة بلا تبعيات: `app/normalize.py`، `app/calculator.py` (منطق نقيّ).
- **تعدّد المستأجرين**: كلّ استعلام مستخدِم مقيَّد بـ `agency_id` (`app/auth.py: _scope` + `delete_user(protect_last_admin=True)` ذرّيّ ضدّ سباق TOCTOU). اختبر العزل بين وكالتين.
- **اختبر دائمًا قبل الالتزام (commit)**؛ وطبّق التحديثات في نافذة صيانة.

---

## B.6 — مراجع

| المستند | الموضوع |
|---|---|
| `README.md` | نظرة عامّة + تشغيل سريع + الحزمة التقنية |
| `docs/ARCHITECTURE.md` | البنية + الجداول + خطّ البحث + الثوابت |
| `docs/TECH_DOCS.md` | الطبقات (§5) + الثوابت الأربعة (§2.1) + القاعدتان |
| `docs/UPDATES.md` | سلسلة التحديث (المرجع الأمنيّ التفصيليّ) |
| `docs/INSTALLER.md` | بناء المثبّت + التوقيع |
| `docs/COMMERCIAL.md` | التيير/التسعير + الترخيص التجاريّ |
| `docs/SECURITY.md`, `docs/GUIDE.md`, `docs/algeria.md` | الأمن · دليل الاستخدام · مرجع الجزائر |
