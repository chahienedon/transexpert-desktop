# 🏗️ Transit Cadet — دليل البنية: شرح كل ملفّ وكيفية التعديل عليه

> هذا الملفّ هو **المرجع التقني الشامل** للمشروع: يشرح دور كل ملفّ، أهمّ دوالّه،
> كيف تعدّله بأمان، وكيف تشغّله أو تتعامل معه (أمر CLI أو نقطة API مع مثال حقيقي).
> الجمهور: موظّف جمركيّ يبرمج قليلًا. المصطلحات التقنية بالفرنسية/الإنجليزية بين قوسين.
>
> اقرأ معه: [`README.md`](../README.md) (نظرة عامّة) · [`docs/GUIDE.md`](GUIDE.md) (التشغيل خطوةً بخطوة) · [`docs/algeria.md`](algeria.md) (تفاصيل الجزائر) · [`docs/UPDATES.md`](UPDATES.md) (سلسلة التحديث).

## 🔒 الثوابت الأربعة المحميّة (اقرأها قبل أي تعديل)

كلّ تعديل يجب أن يحترم هذه القواعد. كسرُ أيٍّ منها = خطأ جوهريّ:

1. **العمود الفقري للإصدارات (version spine):** تحميل طبعة تعريفة جديدة وتفعيلها يتمّ **دون أي تعديل برمجيّ**. كلّ صفّ بيانات موسوم بـ `version_id`، وكلّ استعلام يُرشَّح على الإصدار النشط.
2. **سلسلة عُهدة المصدر (provenance):** كلّ صفّ يحمل `source_page` (و/أو `legal_reference`/`source_ref`). **لا معلومة بلا مصدر** — والمقاطع بلا رقم صفحة تُرفض.
3. **مفتاح التحقق (`check_key`/clé):** يُخزَّن **حرفيًا، ولا يُحسب أبدًا**. الخوارزمية اصطلاح وطنيّ غير منشور.
4. **الأرقام من الجداول حرفيًا:** النِسب والمبالغ تُؤخذ من جداول القاعدة كما خُزّنت من الكتاب. النموذج اللغويّ (LLM) **يسرد ويفهم لكن لا يولّد رقمًا** أبدًا.

---

# 1. خريطة المشروع (Project Map)

## شجرة المجلّدات ودور كلٍّ منها

```
transit-cadet/
├─ prototype.py              ← نموذج CLI قابل للتشغيل فورًا (SQLite، بلا خادم)
├─ requirements.txt          ← التبعيات (النواة + اختيارية معلَّقة)
├─ .env.example              ← قالب متغيّرات البيئة (انسخه إلى .env)
├─ docker-compose.yml        ← PostgreSQL 16 + pgvector للإنتاج
├─ Lancer_Transit_Cadet.bat  ← مُشغّل ويندوز (يجد Python الحقيقي ويرفع الخادم)
├─ .gitignore                ← يستثني الأسرار (.env، keys/، *.tcl، *.sqlite3)
│
├─ db/                       ← مخطّطات قاعدة البيانات (DDL)
│  ├─ schema_sqlite.sql      ← مخطّط النموذج (SQLite، بلا متجهات)
│  └─ schema_postgres.sql    ← مخطّط الإنتاج (PostgreSQL + pgvector + tsvector)
│
├─ app/                      ← منطق التطبيق (مستقلّ عن نوع القاعدة قدر الإمكان)
│  ├─ config.py              ← الإعدادات من البيئة/.env
│  ├─ console.py             ← فرض إخراج UTF-8 على ويندوز
│  ├─ normalize.py           ← تطبيع عربي/فرنسي للبحث
│  ├─ hs_code.py             ← تحليل الكود + مفتاح التحقق القابل للتركيب
│  ├─ search.py              ← محرّك البحث الهجين + البطاقة الجمركية
│  ├─ calculator.py          ← حاسبة التكلفة الجمركية (DD→TIC→TVA)
│  ├─ classify.py            ← تصنيف ذكيّ (LLM يقترح، القاعدة تؤكّد)
│  ├─ rag.py                 ← استرجاع مدعوم بالمصدر + إجابة متحقَّقة
│  ├─ llm.py                 ← طبقة LLM محايدة المزوّد (Gemini/Claude)
│  ├─ redaction.py           ← تنقيح PII قبل أيّ LLM خارجي (Loi 18-07)
│  ├─ security.py            ← ترويسات أمان + محدّد معدّل + مسار رفع آمن
│  ├─ auth.py                ← المستخدمون والأدوار والرموز (tokens)
│  ├─ audit.py              ← سجلّ تدقيق append-only
│  ├─ licensing.py           ← الترخيص الموقّع + بوّابة اشتراك التحديث
│  ├─ update.py              ← سلسلة التحديث (بناء/تحقّق/تطبيق حزمة .tcu)
│  ├─ _signing.py            ← توقيع Ed25519 + بصمات SHA-256
│  ├─ declarations.py        ← سير عمل الوكالة (عملاء + تصاريح)
│  ├─ main.py                ← واجهة REST عبر FastAPI
│  ├─ ingestion/             ← مُحمّلات البيانات
│  │  ├─ excel_loader.py     ← Excel/CSV → القاعدة (+ تفعيل)
│  │  ├─ pdf_extractor.py    ← PDF → مقاطع RAG (مع رقم الصفحة)
│  │  ├─ dz_tarif_pdf.py     ← مُحلّل تعريفة الجمارك الجزائرية الرسمية (PDF)
│  │  └─ dz_legal.py         ← إدخال النصّ القانوني (GIR/ملاحظات) إلى RAG
│  ├─ presets/               ← بيانات مرجعية جاهزة
│  │  ├─ algeria.py          ← أنواع رسوم/اتفاقيات/مناطق الجزائر (بنية فقط)
│  │  └─ dz_aliases.py       ← مرادفات عربية للبحث (تربط الأسماء بالبنود)
│  ├─ keys/vendor_public.pem ← المفتاح العامّ للناشر (يُشحن، يُلتزَم في git)
│  └─ static/
│     ├─ index.html          ← الواجهة (صفحة واحدة، RTL، عربية)
│     └─ fonts/README.md     ← مكان وضع الخطّ العربي المحلّي
│
├─ scripts/                  ← أدوات سطر الأوامر للتشغيل والصيانة
│  ├─ gen_keys.py            ← توليد زوج مفاتيح الناشر (مرّة واحدة)
│  ├─ build_update.py        ← بناء حزمة .tcu موقّعة + قناة latest.json
│  ├─ issue_license.py       ← إصدار ترخيص زبون موقّع
│  ├─ backup_db.py           ← نسخ احتياطي مع تدوير وفحص سلامة
│  ├─ seed_demo.py           ← بناء قاعدة بيانات تجريبية (بيانات وهمية)
│  ├─ sqlite_to_postgres.py  ← ترحيل البيانات إلى PostgreSQL
│  └─ diag_search.py         ← تشخيص/إصلاح "البحث بلا نتائج"
│
└─ docs/                     ← التوثيق (هذا الملفّ + GUIDE/algeria/UPDATES)
```

## ثلاثة مسارات بيانات (Data Flows)

### (أ) مسار البحث — تدرّج المطابقة (`app/search.py`)

```
المدخل (اسم عربي/فرنسي أو كود)
        │
        ▼
 normalize_query()  ← تطبيع: تشكيل، همزات، أرقام هندية، لكنات فرنسية
        │
        ▼
 هل المدخل كود؟ (أغلبه أرقام)
   ├─ نعم → _search_by_code(): تطابق دقيق (code=?) ثمّ بادئة (code LIKE 'X%')   [ثقة 100/99]
   └─ لا  → _search_by_text():
              (2) alias دقيق   : product_alias.alias_norm = q_norm              [≈96]
              (3) نصّي كامل     : كل كلمات الاستعلام حاضرة في search_text         [≈88+]
              (4) ضبابي         : rapidfuzz.token_set_ratio (وإلا difflib)        [درجته]
              [الإنتاج] (5) دلالي: pgvector cosine على embeddings
        │
        ▼
 دمج + ترتيب تنازليًّا (best score per item) → أعلى limit نتيجة
        │
        ▼
 intelligence(item_id) → "البطاقة الجمركية الكاملة" (dossier):
     الفصل/البند · الرسوم بترتيب الاحتساب · الإجراءات التفضيلية + شروط المنشأ
     · القيود · الملاحظات القانونية · قائمة المصادر (صفحات للمراجعة)
```

### (ب) مسار التحديث — حزمة `.tcu` (`app/update.py`)

```
[الناشر]  export_edition()
     يقرأ إصدارًا واحدًا (code=DZ-2025) من قاعدة المصدر
     → ينسخ صفوفه إلى edition.sqlite3 (مع PRAGMA foreign_key_check)
     → manifest.json (بصمة sha256 للحمولة + app_min_version)
     → manifest.sig  (توقيع Ed25519 بالمفتاح الخاصّ)
     → يضغط الثلاثة في  transit-cadet-update-DZ-2025.tcu
        │
        ▼  (يُنشر عبر القناة latest.json)
        ▼
[الزبون]  apply_package()
     verify_package(): بصمة الحمولة تطابق + التوقيع صالح + نسخة التطبيق كافية
     → بوّابة الترخيص: subscription_allows_edition() (اشتراك التحديث سارٍ؟)
     → backup_db() (نسخة احتياطية حيّة)
     → BEGIN معاملة:
          _merge_edition(): إدراج صفوف الإصدار تحت version_id جديد
                            + إعادة ربط كل المفاتيح الأجنبية (FK remap)
          PRAGMA foreign_key_check (تكامل بعد الدمج)
          _activate(): أرشفة النشط القديم + تفعيل الجديد ذرّيًّا  ← العمود الفقري
          INSERT audit_log
        COMMIT
     (جداول client/declaration/app_user بلا version_id → لا تُمسّ إطلاقًا)
```

### (ج) مسار المصادقة (`app/auth.py` + `app/main.py`)

```
POST /auth/login {email, password}
     security.login_limiter.allow()  ← محدّد معدّل (نافذة منزلقة)
     auth.verify_login(): PBKDF2-HMAC-SHA256 + compare_digest
     auth.issue_token(): رمز خام عشوائي (secrets) — يُخزَّن sha256(token) فقط
     → يُعاد الرمز الخام مرّةً واحدة  →  api_token
        │
        ▼  العميل يحفظه ويرسله في كل طلب:
        ▼
طلب محميّ + ترويسة  X-API-Key: <token>
     current_user(): auth.user_by_token() ← يبحث بـ sha256(token), is_active=1
     require("editor"): تبعية FastAPI تفرض دورًا أدنى (auth.has_role)
        ├─ كافٍ   → ينفّذ
        └─ ناقص   → HTTP 403
   (سُلّم الأدوار: viewer < editor < admin)
```

---

# 2. شرح كل ملفّ (File-by-File)

---

## 2.1 جذر المشروع (Root)

### `prototype.py` — النموذج القابل للتشغيل فورًا

**الغرض:** عرض كامل لمنطق البحث عبر CLI (بـ Python وحده على SQLite). يبني قاعدة تجريبية تلقائيًّا أوّل مرّة. يستدعي نفس `TariffSearchEngine` و`compute_landed_cost` و`classify` المستخدَمة في الـ API — فالنموذج والإنتاج يتشاركان المنطق.

**أهمّ الدوال:**
- `connect(db_path)` — يفتح SQLite، ويبني القاعدة التجريبية إن غابت (للقاعدة الافتراضية فقط).
- `active_version_id(conn)` — معرّف الإصدار النشط.
- `print_results / print_intelligence / print_cost / print_classify` — طباعة ملوّنة للنتائج والبطاقة والحاسبة والتصنيف.
- `main()` — يحلّل الوسائط (query, `--ai`, `--db`, `--cif`, `--qty`) ويشغّل العروض.

**كيفية التعديل:** لتغيير العروض الجاهزة عدّل قائمة `demos`. لإضافة حقل في الطباعة عدّل `print_intelligence` فقط (لا تلمس `search.py`). **لا** تستخدمه لإدخال بيانات حقيقية — هو للعرض.

**كيفية التشغيل:**
```bash
python prototype.py                              # عروض جاهزة
python prototype.py "زيت زيتون"                   # بحث حرّ
python prototype.py 8703                          # بحث بالكود
python prototype.py --db tariff_dz_2024.sqlite3 "قمح" --cif 100000   # على البيانات الحقيقية + حاسبة
python prototype.py --ai "آيفون 15"               # تصنيف ذكيّ (يتطلّب مفتاح LLM)
```

### `requirements.txt`
**الغرض:** يفصل **النواة** (FastAPI, uvicorn, pdfplumber, openpyxl, rapidfuzz, httpx, cryptography) عن **الاختياريّ المعلَّق** (psycopg/pgvector، sentence-transformers، anthropic، camelot، SQLAlchemy…).
**كيفية التعديل:** أبقِ الثقيل (torch عبر sentence-transformers) معلَّقًا — ثبّته عند الحاجة فقط. لا تنقل اختياريًّا إلى النواة دون سبب (يثقل التثبيت على أجهزة الزبائن).

### `.env.example`
**الغرض:** قالب متغيّرات البيئة. انسخه إلى `.env` (المُستثنى من git).
**أهمّ المفاتيح:** `DATABASE_URL` · `GEMINI_API_KEY`/`ANTHROPIC_API_KEY` · `CHECK_KEY_ALGORITHM` · `EMBEDDING_MODEL/DIM`.
**كيفية التعديل:** لا تضع أسرارًا حقيقية هنا (هذا قالب مُلتزَم). ضعها في `.env`.

### `docker-compose.yml`
**الغرض:** يرفع PostgreSQL 16 + pgvector، ويطبّق `db/schema_postgres.sql` تلقائيًّا عند أوّل إقلاع.
**كيفية التشغيل:** `docker compose up -d` ثمّ `python scripts/sqlite_to_postgres.py`.
**كيفية التعديل:** غيّر كلمة المرور قبل الإنتاج (`POSTGRES_PASSWORD`)؛ لا تترك `tariff/tariff` في خادم متاح للشبكة.

### `Lancer_Transit_Cadet.bat`
**الغرض:** مُشغّل ويندوز يجد **Python الحقيقي** (متجاوزًا stub متجر مايكروسوفت ونسخ venv الداخلية)، يثبّت النواة إن لزم، يختار `tariff_dz_2024.sqlite3` إن وُجدت وإلا `tariff_demo.sqlite3` (عبر `TARIFF_DB`)، ثمّ يرفع `uvicorn` ويفتح المتصفّح.
**كيفية التعديل:** لتغيير المنفذ عدّل `--port 8000` (والرابط في سطر فتح المتصفّح). إن كان Python لديك في مسار غير معتاد، أضِف فرعًا للكشف عنه.

### `.gitignore`
**الغرض:** يحمي الأسرار من الالتزام: `.env`، `*.sqlite3`، `/keys/` (المفاتيح الخاصّة)، `*.tcu`، `*.tcl` (التراخيص)، `uploads/`. واستثناءٌ صريح يُبقي `app/keys/vendor_public.pem` ملتزَمًا (المفتاح العامّ يُشحن).
**كيفية التعديل:** عند إضافة نوع أسرار جديد (مثلًا مفاتيح API محلّية) أضِف نمطه هنا فورًا. لا تزل سطر استثناء المفتاح العامّ.

---

## 2.2 قاعدة البيانات (`db/`)

### `db/schema_sqlite.sql` — مخطّط النموذج

**الغرض:** نسخة مبسّطة وفيّة من مخطّط الإنتاج، تعمل بلا خادم. تطابق الإنتاج اسمًا وبنيةً (بما فيه `preference_measure` المميِّز للحالات الثلاث: `0%` ≠ `مستثنى` ≠ `لا إجراء`). المحذوف للتبسيط: أعمدة المتجهات، `tsvector`، وجداول التراكم/العضوية المؤرّخة/الحجر الصحّي.

**أهمّ الجداول:** `tariff_version` (العمود الفقري؛ `status` = draft|active|archived) · `hs_chapter/heading` · `tariff_item` (كود + `check_key` معتم + `search_text` + `source_page`؛ مفتاح فريد `(version_id, code)`) · `product_alias` (مرادفات؛ `alias_norm` مفهرس) · `duty_type`+`duty_rate` (`assiette_base` + `cascade_order`) · `preference_measure`+`measure_condition` · `restriction` · `legal_note` · `rag_chunk` (`page_number NOT NULL` — عقد العُهدة) · `audit_log`.

**كيفية التعديل:** أيّ عمود تضيفه يجب أن يبقى **متّسقًا مع `schema_postgres.sql`** (المنطق يعمل على الاثنين). إذا أضفت جدولًا موسومًا بإصدار، أضِف `version_id INTEGER REFERENCES tariff_version(id)` وأدرجه في خطط النسخ بـ `app/update.py` (`_EXPORT_STEPS` و`_APPLY_PLAN`) وإلّا لن ينتقل في التحديثات. **لا** تجعل `check_key` عمودًا محسوبًا، ولا تُسقط `source_page` من أي جدول حقائق.

**كيفية التعامل:** يُحمَّل تلقائيًّا عند بناء القاعدة (`seed_demo.build_demo_db`) أو يدويًّا: `sqlite3 my.sqlite3 < db/schema_sqlite.sql`.

### `db/schema_postgres.sql` — مخطّط الإنتاج
**الغرض:** المخطّط الكامل (متجهات pgvector، `tsvector`، فهارس GIN/HNSW، فهرس `one_active_version` الذي يمنع وجود إصدارين نشطين، جداول التراكم والعضوية والحجر الصحّي).
**كيفية التعديل:** أبقِ أسماء الأعمدة والجداول مطابقة لـ SQLite حيثما تشترك الوحدتان. عند تغيير بُعد المتجه عدّل `EMBEDDING_DIM` في الإعدادات ليطابق عمود `VECTOR`.
**كيفية التعامل:** يُطبَّق تلقائيًّا عبر `docker-compose` عند أوّل إقلاع.

---

## 2.3 نواة التطبيق (`app/`)

### `app/config.py` — الإعدادات

**الغرض:** تحميل خفيف للإعدادات من متغيّرات البيئة + `.env` بلا أي تبعية خارجية (كي يعمل النموذج بـ stdlib وحده).

**أهمّ الدوال/الأصناف:**
- `_load_dotenv(path)` — قارئ `.env` بسيط (لا يدعس متغيّرات البيئة الموجودة).
- `Settings` — كل المفاتيح: `DATABASE_URL`, `CHECK_KEY_ALGORITHM`, `EMBEDDING_*`, `GEMINI_*`/`ANTHROPIC_*`, ومفاتيح الأمن (`PRODUCTION`, `SECURITY_HEADERS`, `CORS_ORIGINS`, `MAX_UPLOAD_MB`, `UPLOAD_ALLOWED_EXT`, `REDACT_PII_BEFORE_LLM`, `LOGIN_RATE_LIMIT/WINDOW`)، وسلسلة التحديث (`VENDOR_PUBLIC_KEY`, `LICENSE_FILE`, `UPDATE_CHANNEL`).
- `docs_enabled()` — تُعطّل `/docs` في الإنتاج افتراضيًّا.
- `active_sqlite_path()` — تختار القاعدة الفعّالة بالأولوية: `TARIFF_DB` > رابط sqlite في `DATABASE_URL` > `tariff_dz_2024.sqlite3` (الحقيقية إن وُجدت) > قاعدة العرض.

**كيفية التعديل:** لإضافة إعداد جديد، أضِف سطرًا في `Settings` يقرأ من `os.getenv(...)` بقيمة افتراضية آمنة، ووثّقه في `.env.example`. **لا** تكتب أسرارًا في الكود — اقرأها دائمًا من البيئة.

**كيفية التعامل:** `from app.config import settings` ثمّ `settings.DATABASE_URL`. لتبديل القاعدة وقتيًّا: `set TARIFF_DB=D:\...\x.sqlite3` (ويندوز).

### `app/console.py` — إخراج UTF-8
**الغرض:** على ويندوز الترميز الافتراضي cp1252 فتنهار الطباعة العربية. `enable_utf8()` تُعيد ضبط stdout/stderr إلى UTF-8.
**كيفية التعديل:** نادرًا تحتاجه. أيّ أداة CLI جديدة في `scripts/` يجب أن تبدأ بـ `enable_utf8()`.
**كيفية التعامل:** `from app.console import enable_utf8; enable_utf8()`.

### `app/normalize.py` — التطبيع

**الغرض:** توحيد المدخلات البشرية الفوضوية (تشكيل، همزات، أرقام هندية/فارسية، لكنات فرنسية) في شكل قابل للمطابقة. **بلا اعتمادات خارجية** عمدًا (يُستورد في النموذج والإنتاج معًا).

**أهمّ الدوال:**
- `strip_accents(text)` — يفكّك NFKD ويحذف العلامات المركّبة (تشكيل عربي + لكنات فرنسية معًا).
- `normalize_arabic(text)` — أرقام هندية→لاتينية + طيّ الحروف (`أإآ→ا`, `ة→ه`, `ى→ي`…) + حذف التطويل.
- `normalize_query(text)` — السلسلة القياسية: NFKC → عربي → إزالة لكنات → casefold → روابط فرنسية (`œ→oe`) → إبقاء [عربي/لاتيني/أرقام] فقط.
- `tokenize(text)` — كلمات مطبّعة (لتقييم تداخل الكلمات).

**كيفية التعديل:** لإضافة طيّ حرف جديد، أضِفه إلى `_LETTER_MAP`. لإبقاء محرف كان يُحذف (مثل `/`)، عدّل النمط `_KEEP`. **حذار:** أي تغيير هنا يؤثّر على كل بحثٍ وكل `search_text` و`alias_norm` المخزَّنة — إن غيّرت قاعدة التطبيع، **أعد بذر** الـ aliases وبناء `search_text` (عبر `scripts/diag_search.py --fix` أو إعادة الاستيراد) كي تتطابق المدخلات القديمة.

**كيفية التعامل:** عرض سريع: `python -m app.normalize`.

### `app/hs_code.py` — تحليل الكود ومفتاح التحقق

**الغرض:** تشريح الكود الوطني (10 أرقام) إلى فصل/بند/HS6/وطني، ونظام **خوارزميات مفتاح تحقّق قابلة للتركيب** (pluggable) — لكنّ السلوك الافتراضي الآمن: **خزّن المفتاح حرفيًا، لا تحسبه**.

**أهمّ الدوال/الأصناف:**
- `digits_only(code)` — يبقي الأرقام فقط.
- `ParsedHsCode` (dataclass) + `parse(code, check_key=None)` — تشريح هرميّ.
- `format_dotted(code)` — تنسيق منقّط للعرض (`8517.12.00.00`).
- `register_check_key_algorithm(name, fn)` / `compute_check_key` / `validate_check_key` / `check_key_validation_available` — نظام التركيب.
- `example_mod11_template` / `example_mod97_template` — **قوالب توضيحية NON-AUTHORITATIVE غير مسجَّلة عمدًا**.

**كيفية التعديل:** **لا تسجّل خوارزمية تحقّق ولا تحسب المفتاح** إلّا بعد الحصول على الخوارزمية الرسمية كتابةً من إدارة الجمارك والتحقّق منها على أكواد حقيقية. عندها فقط:
```python
from app.hs_code import register_check_key_algorithm
register_check_key_algorithm("dz_official", my_verified_fn)  # ثمّ اضبط CHECK_KEY_ALGORITHM
```
الكود الافتراضي يقرأ `check_key` من القاعدة كما خُزّن — لا تغيّر ذلك.

**كيفية التعامل:** عرض: `python -m app.hs_code`.

### `app/search.py` — محرّك البحث + البطاقة الجمركية

**الغرض:** قلب النظام. يطابق المدخلات وفق التدرّج (انظر مسار البحث أعلاه)، ويجمّع "البطاقة الجمركية الكاملة" لكل سطر. يعمل فوق أي اتصال DB-API (sqlite3 أو psycopg).

**أهمّ الدوال/الأصناف:**
- `SearchResult` / `ItemIntelligence` (dataclasses) — نتيجة بحث / البطاقة الكاملة.
- `TariffSearchEngine(conn, active_version_id)` — كل استعلام مُرشَّح على `version_id`.
- `search(query, limit, min_score)` — نقطة الدخول: كود أم نصّ.
- `_search_by_code` / `_search_by_text` / `_candidate_rows` — مراحل التدرّج.
- `intelligence(item_id)` — يجمّع: العنصر + الفصل + البند + `duties` (بترتيب `cascade_order`) + `preferences` (مع `measure_condition`) + `restrictions` + `agreements` + `legal_notes` + `sources`.
- `_collect_sources(...)` — يجمع كل `source_page`/`legal_reference` في قائمة مراجعة (سلسلة العُهدة).
- `_ratio(a, b)` (وحدة) — scorer ضبابي: `rapidfuzz.token_set_ratio` وإلا بديل token-aware على `difflib`.

**كيفية التعديل:** لتعديل أوزان الترتيب عدّل `WEIGHTS`. لإضافة كلمات وظيفية مستبعَدة من الترشيح عدّل `STOPWORDS`. لإضافة قسم جديد للبطاقة (مثلًا "حصص")، أضِف استعلامًا في `intelligence()` وحقلًا في `ItemIntelligence`، ثمّ اعرضه في `main._intel_to_dict` و`prototype.print_intelligence`. **القواعد الصارمة:** أبقِ كل SQL **مُعاملًا (parameterized)** بـ `?` (لا تُركّب سلاسل بمدخل المستخدم — `_candidate_rows` يبني عدد `LIKE` ديناميكيًّا لكن القيم تبقى معاملات). أبقِ كل استعلام مرشَّحًا على `self.version_id`. أبقِ `source_page` ضمن المُخرَجات.

**كيفية التعامل:** عبر `/search` و`/items/{id}` (انظر main.py) أو في كود: `TariffSearchEngine(conn, vid).search("هاتف")`.

### `app/calculator.py` — حاسبة التكلفة الجمركية

**الغرض:** حساب إجمالي الرسوم انطلاقًا من CIF، محترمًا **الوعاء وترتيب الاحتساب** المخزَّنين. النموذج: الرسوم على CIF، والـ TVA على `(CIF + بقية الرسوم)`. **لا يخترع نسبةً** — يأخذها من `duty_rate`.

**أهمّ الدوال/الأصناف:**
- `CostLine` / `CostBreakdown` (dataclasses) — سطر تكلفة / التفصيل الكامل (مع `effective_rate_pct` و`warnings`).
- `compute_landed_cost(duties, cif, quantity=None, currency="DZD")` — يرتّب حسب `cascade_order`، يفرّق بين `ad_valorem` و`specific` (النوعيّ يحتاج كمية)، ويحسب وعاء الـ TVA = CIF + الرسوم الأخرى.
- `_sum_code(bd, code)` — مجموع رسمٍ بعينه (لوعاء "+ DD").

**كيفية التعديل:** **لإضافة نوع رسم جديد لا تعدّل هذا الملفّ غالبًا** — يكفي إدخال صفّ `duty_rate` بـ `assiette_base` و`cascade_order` صحيحين. عدّل المنطق هنا فقط إذا كان للرسم الجديد قاعدة وعاء **غير قياسية** (مثلًا يُحسب على وعاء يشمل رسمًا محدّدًا غير DD)؛ عندها أضِف فرعًا في الحلقة على غرار فرع `"DD" in assiette_base`. أبقِ TVA آخر الترتيب دائمًا.

**كيفية التعامل:** عبر `/calculate?item_id=..&cif=..` أو `python prototype.py "سيارة" --cif 1500000`.

### `app/classify.py` — التصنيف الذكيّ

**الغرض:** يفهم وصفًا غامضًا/اسمًا تجاريًا عبر LLM، يستنتج الفصل/البند والكلمات المفتاحية، **ثمّ يطابقها بقاعدتك** لإرجاع أكواد حقيقية. مضادّ للهلوسة: **النموذج يقترح فصلًا/بندًا وكلماتٍ فقط — الأكواد الكاملة (10 أرقام) والرسوم من قاعدتك حرفيًا**. بلا مفتاح يسقط على البحث النصّي.

**أهمّ الدوال:**
- `_SYSTEM` + `_SCHEMA` — توجيه النظام ومخطّط المخرجات البنيوية.
- `_suggest(text)` — يستدعي `llm.generate_json`.
- `_ground(conn, engine, version_id, sug, limit)` — يحوّل الاقتراح إلى أكواد حقيقية: أصناف البنود المقترحة (92) → الفصول (70) → بحث بالكلمات المفتاحية.
- `classify(conn, version_id, text, limit)` — المنسّق؛ يضيف `disclaimer` دائمًا.

**كيفية التعديل:** لتغيير نبرة/لغة الاقتراح عدّل `_SYSTEM`. لإضافة حقل مخرَج عدّل `_SCHEMA` (واجعله مدعومًا في Gemini وClaude — تجنّب `additionalProperties` التي يُسقطها Gemini). **لا** تجعل النموذج يصدر أكوادًا أو نسبًا؛ أبقِ التأكيد من القاعدة في `_ground`.

**كيفية التعامل:** عبر `/classify?q=...` أو `python prototype.py --ai "آيفون 15"`.

### `app/rag.py` — الاسترجاع والإجابة المدعومة بالمصدر

**الغرض:** أسئلة بلغة طبيعية على **النصّ القانوني** (لا الأرقام). قاعدتان: لا مقطع بلا مصدر، وكل استشهادات الإجابة المولّدة تُتحقَّق (تُسقط المختلَقة).

**أهمّ الدوال/الأصناف:**
- `RetrievedChunk` (dataclass) + `citation()` — مقطع مسترجَع مع صفحته/مادّته.
- `retrieve(conn, version_id, question, k)` — في النموذج: `LIKE` على `content_norm` + ترتيب ضبابي. **يرفض أيّ مقطع `page_number is None`** (عقد العُهدة). في الإنتاج: استبدل الجسم ببحث متجهي `ORDER BY embedding <=> :qvec`.
- `answer(question, chunks)` — بلا LLM: وضع استخلاصيّ (أعلى مقطع + مصدره). مع LLM: توليد مقيَّد بالسياق + **تحقّق الاستشهادات** (`re.findall(r"ص\.(\d+)")` مقابل صفحات المقاطع) → `grounded` و`invented_citations`.
- `ask(conn, version_id, question, k)` — المنسّق؛ يرفق `sources` دائمًا.

**كيفية التعديل:** للترقية إلى البحث المتجهي عدّل **`retrieve` فقط** (وأبقِ التوقيع). لا تُمرّر أرقامًا للنموذج؛ نظام الـ system prompt يمنع ذكر الرسوم — أبقِه. أبقِ منطق التحقّق من الاستشهادات.

**كيفية التعامل:** عبر `/ask?q=...`.

### `app/llm.py` — طبقة LLM محايدة المزوّد

**الغرض:** يدعم **Gemini** (REST بلا SDK) و**Claude** (SDK)، يختار تلقائيًّا: Gemini إن وُجد مفتاحه، وإلا Claude، وإلا لا شيء. **ينقّح PII قبل أيّ إرسال خارجي** عبر `redaction`.

**أهمّ الدوال:**
- `provider()` / `available()` / `name()` — أي مزوّد مُهيّأ.
- `_safe(user)` — يطبّق `redaction.redact` إن كان `REDACT_PII_BEFORE_LLM`.
- `_clean_schema(s)` — يُسقط مفاتيح المخطّط التي يرفضها Gemini.
- `_gemini(...)` / `_claude(...)` — استدعاءات المزوّدين (Gemini يُعطّل "التفكير" بـ `thinkingBudget:0`).
- `generate_json(system, user, json_schema)` / `generate_text(system, user)` — الواجهة العامّة.

**كيفية التعديل:** لتثبيت موديل أحدث عدّل `GEMINI_MODEL`/`ANTHROPIC_MODEL` في `.env`. لإضافة مزوّد ثالث، أضِف فرعًا في `provider()` ودالّة `_xxx` ثمّ افرعه في `generate_json/text`. **لا** تستدعِ مزوّدًا خارجيًّا دون المرور بـ `_safe()` (التزام Loi 18-07).

**كيفية التعامل:** يُستدعى من `classify` و`rag` تلقائيًّا. مفعَّل فقط إن وُجد مفتاح في `.env`.

### `app/redaction.py` — تنقيح PII

**الغرض:** يمنع نقل معطيات شخصية عبر الحدود إلى LLM خارجي (Loi 18-07). يُنقّح البريد، الهاتف الجزائري، والأرقام الطويلة (NIF/RC/RIB ≥ 12 رقمًا). **لا يلمس الأرقام القصيرة** كي لا يُفسد التصنيف (مثل «آيفون 15» أو كود HS).

**أهمّ الدوال:** `redact_pii(text) -> (نص، عدد)` · `redact(text) -> نص`. الأنماط: `_EMAIL`, `_PHONE`, `_LONGNUM`.

**كيفية التعديل:** لإضافة نمط (مثلًا IBAN دوليّ) أضِف `re.compile` ثمّ سطر `_sub` في `redact_pii`. **حذار** من تنقيح الأرقام القصيرة (يكسر التصنيف). أبقِ العتبة ≥ 12 رقمًا (أطول من كود التعريفة 10).

**كيفية التعامل:** يُستدعى تلقائيًّا داخل `llm._safe`.

### `app/security.py` — أمن الطلب

**الغرض:** ثلاث أدوات: ترويسات أمان، محدّد معدّل لتسجيل الدخول، ومسار رفع آمن ضدّ path traversal.

**أهمّ الدوال/الأصناف:**
- `SecurityHeadersMiddleware` — يضيف CSP/X-Frame-Options/Referrer-Policy لكل ردّ، وHSTS في الإنتاج.
- `RateLimiter.allow(key, limit, window)` — نافذة منزلقة داخل الذاكرة؛ `login_limiter` نسخة جاهزة.
- `safe_upload_path(uploads_dir, filename)` — اسم تخزين عشوائي (uuid) + احتواء صارم داخل `uploads/`.

**كيفية التعديل:** لتشديد الـ CSP بعد فصل أصول الواجهة استبدل `'unsafe-inline'` بـ nonce. لتغيير حدّ تسجيل الدخول عدّل `LOGIN_RATE_LIMIT/WINDOW` في `.env`. **ملاحظة إنتاج:** المحدّد لكل عامل (worker)؛ للنشر متعدّد العمّال استخدم Redis/slowapi. **لا** تُبسّط `safe_upload_path` (هي الحاجز ضدّ كتابة ملفّات خارج المجلّد).

**كيفية التعامل:** الوسيط يُركّب في `main.py` تلقائيًّا إن كان `SECURITY_HEADERS=1`.

### `app/auth.py` — المصادقة والأدوار

**الغرض:** نموذج بسيط: مستخدمون بأدوار (`viewer < editor < admin`) ورمز API لكلٍّ. كلمات المرور PBKDF2-HMAC-SHA256؛ الرمز عشوائي ويُخزَّن **بصمته فقط** (sha256)، لا الرمز الخام.

**أهمّ الدوال:**
- `ensure_users_table(conn)` — ينشئ `app_user` عند الحاجة.
- `hash_password` / `verify_password` — PBKDF2 (120k تكرار) + `compare_digest`.
- `_hash_token(token)` — البصمة المخزَّنة للرمز.
- `create_user(conn, email, password, role)` — يُرجع الرمز الخام **مرّةً واحدة**.
- `issue_token(conn, user_id)` — يدوّر الرمز (يُبطل السابق).
- `user_by_token` / `verify_login` / `has_role`.

**كيفية التعديل:** لتغيير سُلّم الأدوار عدّل `ROLES`. للترقية إلى JWT/جلسات على PostgreSQL استبدل تخزين الرمز مع إبقاء المنطق. **لا** تخزّن الرمز الخام أبدًا (دائمًا `_hash_token`)، ولا تُضعف PBKDF2.

**كيفية التعامل:** إنشاء مستخدم من CLI:
```bash
python -m app.auth admin@office.dz "MotDePasseFort" --role admin --db tariff_dz_2024.sqlite3
```
يطبع الرمز (`X-API-Key`) مرّةً واحدة — احفظه.

### `app/audit.py` — سجلّ التدقيق
**الغرض:** يكتب «مَن فعل ماذا ومتى» في `audit_log` (تتبّعية قانونية + امتثال Loi 18-07). **أفضل-جهد:** لا يُفشل العملية الأساسية إن تعذّر التسجيل.
**أهمّ الدوال:** `audit(conn, action, *, actor_id, entity_table, entity_id, version_id, note)`.
**كيفية التعديل:** لإضافة حقل وسم، أضِف عمودًا في `audit_log` ومعاملًا هنا. أبقِ `try/except` يبتلع الأخطاء (التسجيل لا يكسر العملية).
**كيفية التعامل:** يُستدعى من `main`/`declarations`/`update` عند كل عملية كتابة.

### `app/licensing.py` — الترخيص وبوّابة الاشتراك

**الغرض:** **القفل التجاري**. الترخيص ملفّ `license.tcl` موقّع Ed25519 يحمل التيير وتاريخ انتهاء اشتراك التحديث `tariff_updates_until` وربطًا اختياريًّا بالجهاز. عند تطبيق إصدارٍ يسري بعد انتهاء الاشتراك → يُرفض.

**أهمّ الدوال:**
- `machine_id()` — بصمة جهاز مستقرّة (sha256 لـ `uuid.getnode()`).
- `issue(private_pem, license_data)` — يصدر محتوى ترخيص موقّع (للناشر).
- `load_license(path, public_pem)` — يقرأ ويتحقّق من التوقيع → `(lic, problems)`.
- `machine_ok(lic)` / `subscription_allows_edition(lic, manifest)` — البوّابتان.
- `describe(lic)` — ملخّص آمن للعرض (بلا أسرار).

**كيفية التعديل:** لإضافة قيد جديد (مثلًا حدّ عدد مستخدمين) أضِف حقلًا في حمولة الترخيص (`scripts/issue_license.py`) ودالّة تحقّق هنا، واستدعها في مسار التطبيق. **لا** تتجاوز التحقّق من التوقيع. صيغة التواريخ `YYYY-MM-DD`.

**كيفية التعامل:** عبر `/admin/license` (للأدمن) أو CLI: `python -m app.licensing` (يطبع `machine_id`).

### `app/update.py` — سلسلة التحديث (بناء/تحقّق/تطبيق)

**الغرض:** الفكرة الجوهرية: **لا نستبدل ملفّ القاعدة** (فيه PII)، بل نستورد إصدارًا واحدًا إلى نفس القاعدة الحيّة تحت `version_id` جديد ونفعّله ذرّيًّا. الحزمة `.tcu` = ZIP فيه `manifest.json` + `manifest.sig` + `edition.sqlite3`.

**أهمّ الدوال:**
- `export_edition(src_db, version_code, out_dir, private_pem, app_min_version)` — يبني الحزمة الموقّعة (مع `foreign_key_check` على الحمولة).
- `read_manifest` / `verify_package(tcu, public_pem)` — تحقّق متسلسل الثقة (بصمة الحمولة + التوقيع + نسخة التطبيق).
- `backup_db(db_path)` — نسخة احتياطية حيّة قبل التطبيق.
- `_merge_edition` / `_copy_table` — الدمج مع **إعادة ربط المفاتيح الأجنبية** (FK remap) عبر `idmaps`.
- `_activate(dst, new_vid)` — تفعيل ذرّي ضمن المعاملة الجارية.
- `apply_package(...)` — المنسّق الآمن (تحقّق → بوّابة ترخيص → backup → معاملة → دمج → `foreign_key_check` → تفعيل → audit → COMMIT/ROLLBACK).
- `local_status` / `check_channel` / `rollback` — الحالة والقناة والتراجع.
- ثابتان: `_EXPORT_STEPS` (ما يُصدَّر) و`_APPLY_PLAN` (إعادة الربط).

**كيفية التعديل:** عند **إضافة جدول جديد موسوم بإصدار** إلى المخطّط، يجب إضافته إلى **`_EXPORT_STEPS`** (بالترتيب: الآباء قبل الأبناء) و**`_APPLY_PLAN`** (مع خريطة مفاتيحه الأجنبية)، وإلّا لن ينتقل في التحديثات. **لا** تُفعّل خارج المعاملة، ولا تتجاوز `verify_package`، ولا تمسّ جداول `client/declaration/app_user`.

**كيفية التعامل:**
```bash
# الناشر:
python -m app.update build  --src tariff_dz_2024.sqlite3 --code DZ-2025 --private keys/vendor_private.pem
# الزبون:
python -m app.update verify transit-cadet-update-DZ-2025.tcu
python -m app.update apply  transit-cadet-update-DZ-2025.tcu --db tariff_dz_2024.sqlite3
python -m app.update status --db tariff_dz_2024.sqlite3
python -m app.update rollback DZ-2024 --db tariff_dz_2024.sqlite3
```

### `app/_signing.py` — التوقيع والبصمات

**الغرض:** توقيع Ed25519 + بصمات SHA-256 لحزم التحديث والتراخيص. يعتمد `cryptography`؛ بدونها يبقى التحقّق بالبصمة فقط (مع تحذير صريح — **الأصالة لا تُضمن بلا توقيع**).

**أهمّ الدوال:** `sha256_file/stream/bytes` · `generate_keypair()` · `sign_bytes(private_pem, message)` · `verify_bytes(public_pem, message, sig)`. ثابت `HAVE_CRYPTO`.

**كيفية التعديل:** نادرًا. لا تخفّض الخوارزمية. أبقِ `verify_bytes` يُرجع False بهدوء عند أي فشل (تحقّق دفاعيّ).

**كيفية التعامل:** يُستدعى من `licensing` و`update` وأدوات `scripts/`. نموذج الثقة: المفتاح الخاصّ سرّيّ لدى الناشر، والعامّ فقط يُشحن (`app/keys/vendor_public.pem`).

### `app/declarations.py` — العملاء والتصاريح

**الغرض:** ينقل النظام من بحثٍ إلى **سير عمل الوكالة**: عميل (PII) ← تصريح ← أسطر (سطر تعريفة + كمية + CIF)، مع حساب الرسوم تلقائيًّا وتجميع الإجماليات، مربوطًا بالإصدار النشط. يتضمّن حقوق صاحب البيانات (Loi 18-07): تصدير ومحو.

**أهمّ الدوال:**
- `ensure_tables(conn)` — ينشئ `client`/`declaration`/`declaration_line` عند الحاجة.
- `create_client` / `list_clients` / `export_client` (حقّ الوصول) / `anonymize_client` (حقّ المحو — يُبقي أرقام التصاريح).
- `create_declaration` / `add_line` (يحسب الرسوم عبر `compute_landed_cost`) / `_recompute` / `set_status` / `get_declaration` / `list_declarations`.

**كيفية التعديل:** لإضافة حقل عميل، عدّل `ensure_tables` و`create_client` و`ClientIn` في main.py. **لا** تحذف العميل فعليًّا — استخدم `anonymize_client` (يُبقي السجلّ الجمركي مع محو الهوية). كل كتابة تستدعي `audit`.

**كيفية التعامل:** عبر `/clients`, `/declarations`, `/declarations/{id}/lines` … (كلها محميّة بأدوار).

### `app/main.py` — واجهة FastAPI

**الغرض:** واجهة REST. يفتح اتصال SQLite لكل طلب (`get_conn`) كي يعمل فورًا؛ في الإنتاج استبدله بجلسة SQLAlchemy/psycopg مع إبقاء بقية المنطق. يركّب الوسائط الأمنية ويخدم الواجهة الثابتة.

**أهمّ الدوال/النقاط:**
- `get_conn()` / `active_version_id(conn)` — اتصال + الإصدار النشط.
- `current_user` (من `X-API-Key`) و`require(minimum)` (تبعية تفرض دورًا).
- نقاط **عامّة** (قراءة): `GET /` (الواجهة) · `/api/info` · `/search` · `/items/{id}` · `/calculate` · `/classify` · `/ask` · `/versions` · `/auth/login` · `/auth/me`.
- نقاط **محميّة**: `/admin/update/status` و`/admin/license` (admin) · `/versions/{id}/activate` و`/upload` (editor) · العملاء/التصاريح (`viewer` للقراءة، `editor` للكتابة، `admin` للمحو).

**كيفية التعديل:** لإضافة نقطة، عرّف دالّة موسومة بـ `@app.get/post(...)` ضِف `user=Depends(require("..."))` للحماية، افتح/أغلق `get_conn()` في `try/finally`، وفوّض المنطق لوحدة في `app/` (لا تكتب SQL ثقيلًا هنا). أبقِ `/upload` محصّنًا (امتداد مسموح + `safe_upload_path` + سقف حجم). أبقِ النقاط الكاشفة للـ PII محميّة بـ `viewer+`.

**كيفية التعامل:** `uvicorn app.main:app --reload` ثمّ `http://127.0.0.1:8000/docs`.

---

## 2.4 الاستيراد (`app/ingestion/`)

### `app/ingestion/excel_loader.py` — محمّل Excel/CSV (مصدر الأرقام)

**الغرض:** يحوّل ملفًّا مهيكلًا إلى أسطر تعريفة ضمن **إصدار مسوّدة** جديد، ثمّ يفعّله بأمان. هو **جوهر التحديث الديناميكي** عمليًّا. CSV عبر stdlib؛ XLSX يتطلّب openpyxl.

**أهمّ الدوال:**
- `COLUMN_MAP` — **خريطة الأعمدة: عدّلها لتطابق رؤوس ملفك**. و`_DUTY_COLUMNS` (di/dc/tva → نوع رسم + ترتيب + وعاء).
- `read_rows(path)` — يقرأ CSV/XLSX كقواميس.
- `_clean_code` / `_num` — تحقّق الكود (6–12 رقمًا) والأرقام.
- `create_draft_version` / `_duty_type_id` / `_ensure_chapter_heading` / `load_rows` — الكتابة.
- **`activate_version(conn, vid)`** — التفعيل الذرّي (أرشفة النشط + تعيين الجديد + audit). تُستورَد في `main.py` و`dz_tarif_pdf.py`.

**كيفية التعديل:** غالبًا يكفي تعديل `COLUMN_MAP`. لإضافة عمود رسم جديد في ملفّك، أضِف مفتاحًا في `COLUMN_MAP` ومدخلًا في `_DUTY_COLUMNS` (بـ code/اسم/ترتيب/وعاء). أبقِ كل SQL مُعاملًا، و`check_key` يُنقل حرفيًا (`str(...) or None` — لا حساب)، و`source_page` يُخزَّن.

**كيفية التعامل:**
```bash
python -m app.ingestion.excel_loader data/sample_tarif.csv --code TN-2027 --country Tunisia --activate
```

### `app/ingestion/pdf_extractor.py` — PDF → مقاطع RAG

**الغرض:** يستخرج نصّ كل صفحة، يقطّعه محافظًا على **رقم الصفحة ومرجع المادة**، ويخزّنه في `rag_chunk`. **عقد العُهدة:** لا مقطع بلا رقم صفحة. ينبّه إن كان الـ PDF ممسوحًا ضوئيًّا (OCR عربي خطر).

**أهمّ الدوال:**
- `extract_pages(pdf, page_range)` — `[(رقم, نصّ)]` + كشف الـ scan.
- `chunk_pages(pages, max_chars, overlap)` — تقطيع لا يدمج عبر الصفحات (يحفظ الاستشهاد)؛ يلتقط مرجع المادة بـ `_ARTICLE_RE`.
- `embed_texts(texts)` — تضمين متجهيّ (إنتاج؛ None إن غاب النموذج).
- `ingest_pdf(conn, version_id, pdf, embed)` — يستخرج/يقطّع/يخزّن؛ يرفض المقاطع بلا صفحة (`quarantined`).

**كيفية التعديل:** اضبط `max_chars`/`overlap` على بياناتك. لتحسين كشف المواد عدّل `_ARTICLE_RE`. **لا** تخزّن مقطعًا بلا `page_number`. لا تدمج عبر الصفحات.

**كيفية التعامل:**
```bash
python -m app.ingestion.pdf_extractor book.pdf --version-id 2          # نصّي
python -m app.ingestion.pdf_extractor book.pdf --version-id 2 --embed  # + تضمين
```

### `app/ingestion/dz_tarif_pdf.py` — مُحلّل تعريفة الجزائر الرسمية (PDF)

**الغرض:** يحلّل "Tarif Douanier" الرقمي للمديرية العامة للجمارك (SH2022/2024). الأعمدة ثابتة لكن مواضع x تتغيّر بين الفصول، فيكتشف الأعمدة من سطر العناوين ويُسند كل كلمة حسب x. يستخرج لكل سطر 10 أرقام: الكود · clé · UQN · désignation · D.D · T.V.A · DAPS · رموز F.A.P (→ قيود).

**أهمّ الدوال:**
- `parse_pdf(path, page_range)` — يُرجع `(records, headings, stats)`.
- `_split_body` — يفصل الوصف عن خلايا الرسوم **موضعيًّا مع احترام الشُرَط** (الشرطة = معفى/لا قيمة).
- `parse_right` — يفصل DAPS/TIC عن رموز F.A.P (يجمع الرموز المجزّأة).
- `load_records(conn, version_id, records, headings, doc_id)` — يُدخل الأصناف والرسوم والقيود.
- ثوابت: `LEAF_RE`/`HEADING_RE`/`FAP_CODE_RE` · `X_CLE/X_UQN/X_BODY` (حدود الأعمدة) · `FAP_LEGEND` (شرح الرموز المؤكَّدة فقط).

**كيفية التعديل:** إن انزاحت الأعمدة في طبعةٍ مختلفة عدّل `X_CLE/X_UQN/X_BODY`. لإضافة شرح رمز F.A.P **مؤكَّد** أضِفه إلى `FAP_LEGEND` (غير المؤكَّد يُخزَّن حرفيًّا). **النِسب تُنقل حرفيًّا؛ clé حرفٌ يُخزَّن ولا يُحسب.** تحقّق من نطاق صفحات صغير أوّلًا (`--pages`).

**كيفية التعامل:**
```bash
python -m app.ingestion.dz_tarif_pdf "Tarif-2024.pdf" --code DZ-2024 --country الجزائر --pages 48-52 --activate
```

### `app/ingestion/dz_legal.py` — النصّ القانوني → RAG

**الغرض:** يستخرج **النثر القانوني فقط** (GIR، الأحكام التمهيدية، ملاحظات الأقسام/الفصول) من نفس PDF ويخزّنه في `rag_chunk` مع رقم الصفحة، ليُجيب `/ask` باستشهاد. يُعيد استخدام `pdf_extractor` ثمّ يرشّح المقاطع (يُسقط صفوف الجداول).

**أهمّ الدوال:** `_is_prose(text)` (يُبقي النثر، يُسقط ما يغلب عليه الأكواد) · `ingest_legal(conn, version_id, pdf, page_range)`.

**كيفية التعديل:** اضبط عتبة `_is_prose` (نسبة أسطر الأكواد / كثافة الكلمات) إن رشّحت كثيرًا/قليلًا. أبقِ شرط `page_number` (عقد العُهدة).

**كيفية التعامل:**
```bash
python -m app.ingestion.dz_legal "Tarif-2024.pdf" --db tariff_dz_2024.sqlite3 --pages 1-60
```
(يستخدم الإصدار النشط تلقائيًّا.)

---

## 2.5 البيانات المرجعية (`app/presets/`)

### `app/presets/algeria.py` — إعداد الجزائر (بنية فقط)

**الغرض:** بيانات مرجعية بنيوية مؤكَّدة للجزائر: **أنواع الرسوم** (DD/TVA/TIC/DAPS) و**الاتفاقيات** (EU_AA, GZALE, DZ_TN, AfCFTA — **لا أغادير**) و**المناطق**. **لا نِسبًا لكل كود** (تأتي من بياناتك). `clé` تُخزَّن حرفيًّا.

**أهمّ الدوال:** ثوابت `DUTY_TYPES`/`GEO_AREAS`/`TRADE_AGREEMENTS`/`CONFORMEPRO_COLUMN_MAP` · `seed_reference(conn, ...)` (إصدار مسوّدة + بذر) · `seed_reference_rows(conn)` (الجداول العامّة، idempotent).

**كيفية التعديل:** لإضافة اتفاقية/منطقة/نوع رسم، أضِف صفًّا إلى الثابت المناسب (idempotent عند إعادة التشغيل). **لا تُنشئ اتفاقية أغادير** (الجزائر ليست عضوًا). أبقِ النِسب خارج هذا الملفّ. عدّل `CONFORMEPRO_COLUMN_MAP` لمطابقة ملفّ conformepro (في الجزائر الرسم اسمه `DD` لا DI).

**كيفية التعامل:** `python -m app.presets.algeria` (يبذر في قاعدة العرض) أو `seed_reference_rows(conn)` لإثراء قاعدة مستوردة.

### `app/presets/dz_aliases.py` — المرادفات العربية

**الغرض:** الكتاب الجزائري بالفرنسية؛ هذه الطبقة تربط أسماء عربية شائعة بالبنود (4 أرقام) أو الفصول (رقمان) فيعمل البحث بالعربية. **مرادفات بحث منسَّقة يدويًّا** (لا أوصاف رسمية).

**أهمّ الدوال:** ثابت `ALIASES: list[(الاسم العربي, الكود)]` · `seed_aliases(conn, version_id)` (يربط كل اسم بكل أصناف بنده/فصله؛ يُرجع `unmatched`).

**كيفية التعديل:** لإضافة مرادف أضِف سطرًا `("اسم", "1509")` إلى `ALIASES` (طول الكود 2=فصل، 4=بند). يجوز تكرار الكود لعدة أسماء. بعد التعديل أعد البذر (`diag_search.py --fix`). يُخزَّن في `product_alias` بـ `source='curated'` (فيسهل حذفه وإعادة بذره دون لمس مرادفات أخرى).

**كيفية التعامل:** `python -m app.presets.dz_aliases tariff_dz_2024.sqlite3`.

---

## 2.6 الواجهة (`app/static/`)

### `app/static/index.html` — الواجهة (صفحة واحدة، RTL)

**الغرض:** واجهة عربية كاملة في ملفّ واحد (HTML+CSS+JS مضمّن). تستهلك الـ API: `/search`, `/items/{id}`, `/classify`, `/ask`, `/auth/login`. تدعم سمتين (داكنة/فاتحة) عبر `data-theme` و`localStorage`، وتُرسل `X-API-Key` تلقائيًّا.

**أهمّ المكوّنات:**
- متغيّرات CSS في `:root` و`html[data-theme="light"]` (`--bg`, `--panel`, `--accent`, `--txt`, `--font`…).
- `@font-face "TC Arabic"` يسقط على `local("Cairo")`/`Noto Sans Arabic` ثمّ `/static/fonts/Cairo.woff2`.
- JS: `token()` + `jget(url)` (يضيف ترويسة `X-API-Key`) · `refreshAccount` · معالجات البحث/البطاقة/التصنيف · `toggle theme` عبر `THEME_KEY`.

**كيفية التعديل:**
- **السمة/الألوان:** عدّل قيم متغيّرات CSS في `:root` (الداكنة) و`html[data-theme="light"]` (الفاتحة). لون التمييز = `--accent`.
- **الخطّ:** ضع `Cairo.woff2` في `app/static/fonts/` (انظر `fonts/README.md`)، أو غيّر مصدر `@font-face` و`--font`.
- **نقطة API جديدة:** أضِف نداء `jget('/your-endpoint?...')` ومعالج عرض. أبقِ كل النداءات عبر `jget` كي تُرفق المصادقة. شدّد الـ CSP في `security.py` عند فصل الأصول.

**كيفية التعامل:** تُخدَم على `GET /` (FileResponse) وتُركَّب الأصول على `/static`.

### `app/static/fonts/README.md`
**الغرض:** يشرح مكان وضع الخطّ العربي المحلّي (`Cairo.woff2`) كي يعمل دون إنترنت.
**كيفية التعامل:** ضع الملفّ ثمّ أعد تحميل الصفحة.

---

## 2.7 الأدوات (`scripts/`)

### `scripts/gen_keys.py` — توليد مفاتيح الناشر
**الغرض:** يُشغَّل **مرّةً واحدة** لدى الناشر: يكتب `keys/vendor_private.pem` (سرّيّ، غير مُلتزَم) و`app/keys/vendor_public.pem` (يُشحن، مُلتزَم).
**كيفية التعديل:** لا تُشاركه ولا تُعِد توليده إلّا بـ `--force` (يبطل توقيع كل ما سبق). احفظ الخاصّ احتياطيًّا بأمان.
**كيفية التعامل:** `python -m scripts.gen_keys`.

### `scripts/build_update.py` — بناء حزمة ونشرها
**الغرض:** عند صدور تعريفة جديدة: يستخرج الإصدار في `.tcu` موقّعة ويحدّث/ينشئ `dist/latest.json` (latest + history).
**أهمّ الدوال:** `main()` يستدعي `update.export_edition` ثمّ يبني القناة.
**كيفية التعامل:**
```bash
python -m scripts.build_update --src tariff_dz_2024.sqlite3 --code DZ-2025 \
    --download-url https://updates.example.dz/transit-cadet-update-DZ-2025.tcu
```

### `scripts/issue_license.py` — إصدار ترخيص زبون
**الغرض:** يبني `dist/license-<customer>.tcl` موقّعًا (تيير + `tariff_updates_until` + ربط جهاز اختياريّ).
**كيفية التعامل:**
```bash
python -m scripts.issue_license --customer AG-001 --name "مكتب عبور وهران" --tier office --until 2027-01-31
```
ثمّ يسلّم الملفّ للزبون ليضعه `license.tcl` في جذر التطبيق (أو يضبط `LICENSE_FILE`).

### `scripts/backup_db.py` — نسخ احتياطي مع تدوير
**الغرض:** نسخ حيّ متّسق (SQLite online backup) + فحص سلامة (`integrity_check`) + بصمة sha256 + إبقاء آخر N أجيال. شغّله دوريًّا (Task Scheduler).
**كيفية التعامل:**
```bash
python -m scripts.backup_db --db tariff_dz_2024.sqlite3 --out backups --keep 14
```

### `scripts/seed_demo.py` — بناء قاعدة العرض
**الغرض:** يبني `tariff_demo.sqlite3` ببيانات **وهمية** (5 منتجات تغطّي كل الحالات: تفضيل 0%، استثناء قائمة سلبية، رسوم متعدّدة، قيود، ملاحظات، مقاطع RAG). يُستدعى تلقائيًّا من `prototype.py`.
**أهمّ الدوال:** `build_demo_db(db_path, schema_path)` ومساعدوها الداخلية (`item`/`duty`/`pref`/`restrict`/`note`/`chunk`).
**كيفية التعديل:** لإضافة منتج عرض، أضِف كتلة `chapter/heading/item/duty/pref/...` على غرار الموجود. **لا تستخدمه لبيانات حقيقية** — استخدم `ingestion/`.
**كيفية التعامل:** `python scripts/seed_demo.py`.

### `scripts/sqlite_to_postgres.py` — الترحيل إلى PostgreSQL
**الغرض:** ينسخ الصفوف محافظًا على المعرّفات (`OVERRIDING SYSTEM VALUE`) فتبقى المفاتيح الأجنبية صحيحة، ثمّ يضبط متتاليات الـ identity. يفترض تطبيق `schema_postgres.sql` مسبقًا.
**أهمّ الدوال:** `migrate(sqlite_path, pg_dsn)` · `TABLE_ORDER` (ترتيب آمن للـ FK) · `_convert` (تحويل الأنواع).
**كيفية التعديل:** عند إضافة جدول جديد أدرجه في `TABLE_ORDER` بالترتيب الصحيح. (لم يُختبَر على خادم حيّ في هذه البيئة — راجِع المخرجات أوّل تشغيل.)
**كيفية التعامل:**
```bash
python scripts/sqlite_to_postgres.py --sqlite tariff_dz_2024.sqlite3 --pg "postgresql://tariff:tariff@localhost:5432/tariff"
```

### `scripts/diag_search.py` — تشخيص/إصلاح البحث
**الغرض:** يفحص "البحث بلا نتائج": أي قاعدة سيستعملها التطبيق فعليًّا، هل يوجد إصدار نشط، كم صنفًا/مرادفًا عربيًّا، هل `search_text` معبّأ، ويُجري بحوثًا تجريبية. الإصلاح `--fix` آمن وidempotent: يفعّل أحدث إصدار إن لزم، ويحذف المرادفات `curated` ثمّ يعيد بذرها.
**أهمّ الدوال:** `diagnose(db_path)` · `fix(db_path)`.
**كيفية التعامل:**
```bash
python scripts/diag_search.py                    # تشخيص كل قواعد الجذر
python scripts/diag_search.py --fix              # إصلاح القاعدة الفعّالة
python scripts/diag_search.py --db tariff_dz_2024.sqlite3 --fix
```

---

# 3. وصفات تعديل شائعة (Common Edit Recipes)

### 3.1 إضافة نوع رسم جديد (مثلًا رسم جديد في قانون المالية)
1. **إن كان وعاؤه قياسيًّا** (على CIF، أو CIF+DD، والـ TVA آخرًا): لا تعديل برمجيّ. أدخِل صفّ `duty_rate` بـ `assiette_base` و`cascade_order` صحيحين عبر المُحمّل المناسب.
2. في **`app/ingestion/excel_loader.py`**: أضِف مفتاحًا في `COLUMN_MAP` ومدخلًا في `_DUTY_COLUMNS` `(code, name_ar, name_fr, order, base)`.
3. في **`app/presets/algeria.py`**: أضِف صفًّا إلى `DUTY_TYPES` (تعريف نوع الرسم بنيويًّا).
4. **فقط إن كان الوعاء غير قياسيّ:** أضِف فرعًا في حلقة **`app/calculator.py:compute_landed_cost`** على غرار فرع `"DD" in assiette_base`.
5. تحقّق: `python prototype.py --db ... "منتج" --cif 100000`.

### 3.2 تحميل إصدار تعريفة جديد وتفعيله
1. حمّل البيانات إلى **إصدار مسوّدة**: `python -m app.ingestion.excel_loader file.csv --code DZ-2026 --country الجزائر` (أو `dz_tarif_pdf` للـ PDF الرسميّ).
2. أثرِ الجداول المرجعية إن لزم: `app.presets.algeria.seed_reference_rows(conn)`.
3. ابذر المرادفات العربية: `python -m app.presets.dz_aliases tariff_dz_2024.sqlite3`.
4. فعّل: عبر `activate_version(conn, vid)` تلقائيًّا بإضافة `--activate`، **أو** عبر API: `POST /versions/{id}/activate` (دور editor+)، **أو** `app/ingestion/excel_loader.py:activate_version`. التفعيل ذرّيّ (أرشفة النشط + تعيين الجديد) — **لا تعديل برمجيّ** (العمود الفقري).
5. تحقّق: `GET /versions` و`python scripts/diag_search.py`.

### 3.3 إضافة نقطة API جديدة
1. في **`app/main.py`** عرّف دالّة موسومة `@app.get("/x")` أو `@app.post("/x")`.
2. للحماية أضِف `user=Depends(require("editor"))` (أو `viewer`/`admin`).
3. افتح `conn = get_conn()` ضمن `try/finally: conn.close()`، واحصل على `active_version_id(conn)` إن لزم.
4. فوّض المنطق لوحدة في `app/` (مثل `search`/`declarations`) — لا تكتب SQL ثقيلًا في main.
5. سجّل العملية بـ `audit(conn, "action", actor_id=user.get("id"), ...)` عند الكتابة.
6. (واجهة) أضِف نداء `jget('/x')` في `index.html`.
7. اختبر عبر `/docs`.

### 3.4 إضافة مستخدم وتغيير دوره
1. إنشاء: `python -m app.auth user@office.dz "MotDePasse" --role editor --db tariff_dz_2024.sqlite3` — يطبع الرمز مرّةً واحدة (احفظه).
2. تسجيل الدخول من الواجهة (زرّ 🔑) أو: `POST /auth/login {email, password}` → يعيد `api_token` جديدًا.
3. تغيير دور موجود (SQL مباشر، آمن): `UPDATE app_user SET role='admin' WHERE email='user@office.dz';` (القيم: `viewer`/`editor`/`admin`).
4. تدوير رمز مستخدم برمجيًّا: `auth.issue_token(conn, user_id)` (يبطل السابق).
   تذكّر: الرمز يُخزَّن **بصمته فقط** — لا تحفظ الخام في القاعدة.

### 3.5 تغيير سمة/خطّ الواجهة
1. **الألوان:** في `app/static/index.html` عدّل متغيّرات CSS في `:root` (الداكنة) و`html[data-theme="light"]` (الفاتحة)؛ `--accent` لون التمييز، `--bg`/`--panel` الخلفيات، `--txt`/`--dim` النصّ.
2. **الخطّ:** ضع `Cairo.woff2` في `app/static/fonts/` (انظر `fonts/README.md`)، أو غيّر مصدر `@font-face "TC Arabic"` وقيمة `--font`.
3. أعد تحميل الصفحة (لا حاجة لإعادة تشغيل الخادم — ملفّ ثابت).

### 3.6 إضافة مرادفات عربية
1. في **`app/presets/dz_aliases.py`** أضِف سطورًا إلى `ALIASES`، مثل `("بنّ أخضر", "0901")` (طول الكود 2=فصل، 4=بند).
2. أعد البذر idempotent: `python scripts/diag_search.py --db tariff_dz_2024.sqlite3 --fix` (يحذف `curated` ثمّ يعيد البذر).
3. تحقّق: `python prototype.py --db tariff_dz_2024.sqlite3 "بنّ أخضر"`. إن ظهر الاسم في `unmatched` فلا أصناف لبنده في قاعدتك (استورد التعريفة أوّلًا).

### 3.7 بناء تحديث ونشره (الناشر)
1. ولّد المفاتيح مرّةً (إن لم تكن): `python -m scripts.gen_keys`.
2. حمّل التعريفة الجديدة إلى قاعدة العمل تحت رمز جديد (DZ-2025) عبر المُحمّلات.
3. ابنِ الحزمة + القناة: `python -m scripts.build_update --src tariff_dz_2024.sqlite3 --code DZ-2025 --download-url <رابط>`.
4. ارفع `dist/*.tcu` و`dist/latest.json` إلى قناتك (GitHub Releases/خادم)، واضبط `UPDATE_CHANNEL` لدى الزبائن.
5. (الزبون) `python -m app.update verify pkg.tcu` ثمّ `apply pkg.tcu --db ...` — يتحقّق من التوقيع وبوّابة الترخيص، يأخذ نسخة احتياطية، يدمج تحت `version_id` جديد ويفعّل **دون مساس ببيانات العملاء**.

### 3.8 أخذ نسخة احتياطية
1. يدويًّا/مجدوَلًا: `python -m scripts.backup_db --db tariff_dz_2024.sqlite3 --out backups --keep 14` (نسخ حيّ + فحص سلامة + بصمة + تدوير).
2. تلقائيًّا قبل كل تحديث: `apply_package(...)` يستدعي `backup_db` افتراضيًّا (عطّله بـ `--no-backup` عند الضرورة فقط).
3. جدولة دورية (ويندوز): Task Scheduler يشغّل أمر النسخ يوميًّا. احتفظ بنسخة خارج الجهاز.
4. الاسترجاع: أوقف الخادم، استبدل ملفّ `.sqlite3` بالنسخة (تحقّق من بصمتها `.sha256`)، أعد التشغيل.

---

> **خلاصة الانضباط:** عند أي تعديل اسأل: هل أبقيتُ `version_id` على كل صفّ؟ هل بقي `source_page`؟ هل تركتُ `check_key` يُنقل حرفيًّا؟ هل بقيت الأرقام من الجداول لا من النموذج؟ هل SQL مُعامَل؟ إن كانت كل الإجابات «نعم» فالتعديل آمن.
