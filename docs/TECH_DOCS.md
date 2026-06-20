# مرجع تقني للمطوّرين — Transit Cadet

> **الغرض**: مرجع صيانة تقني لمطوّري المستقبل. يوثّق منطق الحساب، ومرجع الدوال
> لكل وحدة، ونموذج البيانات، والأمن والتدقيق، والخريطة المعمارية، وكيفية التوسعة.
> كل إشارة تُذكر بصيغة `الملف::الدالة` للوصول السريع.
>
> **معماريّة التخزين (اقرأها أولًا)**: `get_conn()` في `app/main.py` يفتح اتصالًا
> على **قاعدة الوكالة** (main، للكتابة) ثم يَصِل **قاعدة التعريفة** للقراءة فقط
> (`ATTACH … AS tariff`). جداول التعريفة غير المؤهَّلة (`tariff_item`،
> `duty_rate`، `tariff_version`…) تُحَلّ تلقائيًّا إلى القاعدة الموصولة لأنها غير
> موجودة في قاعدة الوكالة؛ بينما كتابات الوكالة (`client`/`declaration`/
> `app_user`/`audit_log`) تبقى محليّة. العزل متعدّد المستأجرين عبر `agency_id`.

---

## 1. نظام الحسابات (cascade) — `app/calculator.py::compute_landed_cost`

### المبدأ
الحاسبة تأخذ **قائمة الرسوم كما خُزِّنت** (لا تخترع أي نسبة) وتطبّقها على القيمة
الجمركية `CIF` مع احترام **ترتيب الاحتساب** (`cascade_order`) و**الوعاء**
(`assiette_base`) المخزَّنين في كل صفّ `duty_rate`. المدخل يأتي عادةً من
`TariffSearchEngine.intelligence(item_id).duties`.

### تدفّق الكود
1. **الترتيب**: `ordered = sorted(duties, key=lambda d: d.get("cascade_order") or 99)`
   — الرسوم بلا ترتيب تُدفع إلى الآخر (99).
2. **حلقة على كل رسم** (`compute_landed_cost` السطور 74–105):
   - **رسم نوعي** (`rate_type == "specific"` و`rate_specific` موجود): المبلغ =
     `rate_specific × quantity`. الوعاء هنا = الكمية. إن غابت الكمية يُسجَّل
     تحذير ويُتجاوَز الرسم.
   - **رسم قيمي** (`ad_valorem`، الافتراضي): يقرأ `rate_percent`؛ ثم يحدّد الوعاء:
     - **TVA** (`code == "TVA"`): الوعاء = `cif + other_duties_sum` — أي
       `CIF + مجموع كل الرسوم غير الـ TVA المحسوبة قبلها`.
     - **رسم وعاؤه "+ DD"** (`"DD" in assiette_base` و`code != "DD"`): الوعاء =
       `cif + _sum_code(bd, "DD")` — أي `CIF + قيمة الـ DD المحسوبة`.
     - **الباقي** (DD، DAPS، TIC العاديّة): الوعاء = `cif` (القيمة الجمركية فقط).
   - المبلغ = `base × rate / 100`.
3. **تراكم الوعاء**: بعد كل رسم **غير TVA**، يُضاف مبلغه إلى `other_duties_sum`
   (وعاء الـ TVA لاحقًا). هذا ما يجعل TVA تُحتسب على المجموع بصرف النظر عن
   ترتيب ورودها — لكن **يجب** أن يكون `cascade_order` للـ TVA الأعلى (آخِرًا)
   ليُجمع كل ما قبلها فعلًا.
4. **الإجماليات**: `total_duties = Σ amounts`، و`landed_cost = cif + total_duties`،
   و`effective_rate_pct = 100 × total_duties / cif` (في `as_dict`).
5. **التحذيرات**: إن لم توجد TVA إطلاقًا يُضاف تحذير «لا توجد TVA — تحقّق من الكتاب».

### الترتيب الجزائري القياسي
```
VD (القيمة الجمركية) = CIF
DD   = VD × نسبة DD                          (cascade_order ~1، assiette=CIF)
DAPS = VD × نسبة DAPS                         (assiette=CIF، كالـ DD، بلا إعفاء)
TIC  = VD × نسبة TIC (قيمي) أو نوعي×الكمية
TVA  = (VD + DD + DAPS + TIC) × نسبة TVA      (assiette=CIF+الرسوم، cascade آخِرًا)
```

> **ملاحظة محمّل البيانات**: `app/ingestion/excel_loader._DUTY_COLUMNS` يولّد
> رسوم `DI/DC/TVA` بأوعية: DI على `CIF`، **DC على `القيمة الجمركية + DI`**،
> TVA على `القيمة الجمركية + الرسوم`. الفرع `"DD" in assiette_base` في الحاسبة
> عامّ: أي رسم نصّ وعاؤه على «DD» يُضاف إليه مجموع ما رُمِّز بـ `DD`. عند استيراد
> أعمدة DI/DC احرص أن يحمل اسم الرسم/الوعاء ما يطابق منطق الحاسبة إن أردت تراكمًا
> على DD (وإلا عُومل DC كرسمٍ وعاؤه CIF).

### مثال رقمي عملي
سطر بـ `CIF = 100000 DZD`، رسوم: `DD = 30%` (order 1)، `DAPS = 2%` (order 1)،
`TVA = 19%` (order 3):

| الرسم | الوعاء (base) | الحساب | المبلغ |
|------|---------------|--------|--------|
| DD   | 100000 (CIF)  | 100000 × 30% | **30000** |
| DAPS | 100000 (CIF)  | 100000 × 2%  | **2000**  |
| TVA  | 132000 (CIF+DD+DAPS) | 132000 × 19% | **25080** |

- `other_duties_sum` بعد DD وDAPS = 32000 → وعاء TVA = 100000 + 32000 = 132000.
- `total_duties = 30000 + 2000 + 25080 = 57080`.
- `landed_cost = 100000 + 57080 = 157080`.
- `effective_rate_pct = 57.08%`.

### المخرجات (`CostBreakdown.as_dict`)
`{cif, currency, quantity, lines[], total_duties, landed_cost, effective_rate_pct,
warnings[]}`، وكل سطر `CostLine` = `{code, name, rate_type, rate, base, amount,
source_page, note}` — مع **رقم الصفحة** للتتبّع.

---

## 2. مرجع الدوال (per-module)

### `app/calculator.py`
| الدالة/الصنف | التوقيع | الوصف |
|---|---|---|
| `CostLine` (dataclass) | `code,name,rate_type,rate,base,amount,source_page,note` | سطر رسمٍ واحد محسوب. |
| `CostBreakdown` (dataclass) | `cif,currency,quantity,lines[],total_duties,landed_cost,warnings[]` | تفصيل كامل؛ `as_dict()` يُسلسله مع `effective_rate_pct`. |
| `compute_landed_cost` | `(duties, cif, quantity=None, currency="DZD") -> CostBreakdown` | المحرّك: يرتّب، يطبّق الأوعية والتدرّج، يجمّع. |
| `_sum_code` | `(bd, code) -> float` | مجموع مبالغ أسطر برمز معيّن (لوعاء «+ DD»). |

### `app/search.py` — `TariffSearchEngine`
| الدالة/الصنف | التوقيع | الوصف |
|---|---|---|
| `SearchResult` (dataclass) | حقول النتيجة + `as_dict()` | نتيجة بحث واحدة (كود/وصف/درجة/نوع المطابقة). |
| `ItemIntelligence` (dataclass) | `item,chapter,heading,duties,preferences,restrictions,agreements,legal_notes,sources` | البطاقة الجمركية الكاملة. |
| `__init__` | `(conn, active_version_id)` | يربط المحرّك بالاتصال وبالإصدار النشط (كل الاستعلامات مقيَّدة به). |
| `search` | `(query, limit=10, min_score=55.0) -> list[SearchResult]` | المدخل العام: يكتشف الكود أولًا وإلا يبحث نصّيًّا. |
| `_search_by_code` | `(q_digits) -> list` | مطابقة دقيقة ثم بادئة (`code = ?` / `LIKE ?%`). |
| `_search_by_text` | `(q_norm, raw, limit, min_score) -> list` | التدرّج: اسم شائع دقيق → تطابق كامل → ضبابي، واحتفاظ بالأفضل لكل سطر. |
| `_candidate_rows` | `(tokens, limit=4000) -> list` | بوابة الترشيح عبر `search_text LIKE`، مع إسقاط الكلمات الوظيفية وترتيب حسب عدد التطابقات. |
| `_to_result` | `(r, score, mtype, matched_on) -> SearchResult` | تحويل صفّ DB إلى نتيجة. |
| `intelligence` | `(item_id) -> ItemIntelligence \| None` | يجمّع السطر + الفصل/البند + الرسوم (بترتيب التدرّج) + الإجراءات التفضيلية وشروطها + القيود + الاتفاقيات + الملاحظات القانونية + المصادر. |
| `_first` / `_row_to_dict` / `_g` / `_rows` | أدوات | قراءة صفوف (sqlite3.Row أو dict) موحَّدة. |
| `_collect_sources` | `(item,duties,preferences,restrictions,legal_notes) -> list` | تجميع الاستشهادات (label/page/reference) بلا تكرار. |

**التدرّج (cascade) في البحث** — أوزان الثقة في `WEIGHTS`: `code=100`،
`alias_exact=96`، `fulltext=88` (+ عدد الكلمات حتى 5)، `fuzzy=`درجة rapidfuzz
نفسها. الضبابي عبر `rapidfuzz.token_set_ratio` وإلا بديل `difflib` واعٍ بالكلمات.

### `app/hs_code.py`
| الدالة | التوقيع | الوصف |
|---|---|---|
| `digits_only` | `(code) -> str` | يُبقي الأرقام فقط. |
| `ParsedHsCode` (dataclass) | `raw,digits,chapter,heading,hs6,national,check_key` + `is_valid_length` | تشريح الكود الهرمي. |
| `parse` | `(code, check_key=None) -> ParsedHsCode` | يفكّك «8517.12.00.00» إلى فصل/بند/HS6/وطني. |
| `format_dotted` | `(code, pattern=(4,2,2,2)) -> str` | تنسيق منقّط للعرض. |
| `register_check_key_algorithm` | `(name, fn)` | يسجّل خوارزمية مفتاح التحقّق الرسمية لبلدك (قابلة للتركيب). |
| `compute_check_key` / `validate_check_key` | `(code[,key], algorithm) -> str/bool` | حساب/تحقّق المفتاح **فقط** بعد تسجيل خوارزمية. |
| `check_key_validation_available` | `() -> bool` | هل سُجّلت خوارزمية رسمية؟ |
| `example_mod11_template` / `example_mod97_template` | قوالب | **توضيحية، غير مسجّلة عمدًا** — السلوك الافتراضي تخزين `check_key` حرفيًّا. |

### `app/auth.py`
| الدالة | التوقيع | الوصف |
|---|---|---|
| `_hash_token` | `(token) -> str` | بصمة SHA-256 للرمز (لا يُخزَّن الخام أبدًا). |
| `ensure_users_table` | `(conn)` | ينشئ `app_user` ويُرقّيه دفاعيًّا (عمود `agency_id`). |
| `hash_password` | `(password, salt=None) -> str` | PBKDF2-HMAC-SHA256، 120k دورة، صيغة `pbkdf2$salt$hash`. |
| `verify_password` | `(password, stored) -> bool` | مقارنة ثابتة الزمن (`compare_digest`). |
| `create_user` | `(conn, email, password, role="viewer", display_name=None, agency_id=1) -> dict` | يُنشئ مستخدمًا ويُعيد الرمز الخام **مرّةً واحدة**. |
| `issue_token` | `(conn, user_id) -> str` | يدوّر الرمز (يُبطل السابق) ويُعيد الخام. |
| `user_by_token` | `(conn, token) -> dict \| None` | يحلّ المستخدم من بصمة الرمز (نشط فقط). |
| `verify_login` | `(conn, email, password) -> dict \| None` | يتحقّق من الاعتماد (الرمز يُصدَر منفصلًا). |
| `has_role` | `(user, minimum) -> bool` | مقارنة الأدوار `viewer<editor<admin`. |
| `list_users` | `(conn) -> list[dict]` | كل المستخدمين بلا أسرار (`_USER_COLS`). |
| `get_user` | `(conn, user_id) -> dict \| None` | مستخدم واحد بلا أسرار. |
| `count_active_admins` | `(conn) -> int` | عدّاد المدراء النشطين (حماية آخر مدير). |
| `update_user` | `(conn, user_id, *, role=None, is_active=None, display_name=None) -> dict \| None` | تعديل دور/تفعيل/اسم (يتحقّق من صلاحية الدور). |
| `set_password` | `(conn, user_id, password) -> bool` | إعادة تعيين كلمة المرور. |
| `delete_user` | `(conn, user_id) -> bool` | حذف نهائي. |
| `__main__` | CLI | `python -m app.auth email password --role --agency-id --db` لإنشاء مستخدم في **قاعدة الوكالة**. |

### `app/audit.py`
| الدالة | التوقيع | الوصف |
|---|---|---|
| `audit` | `(conn, action, *, actor_id=None, entity_table=None, entity_id=None, version_id=None, note=None) -> None` | يسجّل «مَن فعل ماذا ومتى» في `audit_log` (best-effort: ينشئ الجدول إن غاب، ولا يُفشل العملية الأساسية). |

### `app/declarations.py` (مع عزل `agency_id`)
| الدالة | التوقيع | الوصف |
|---|---|---|
| `ensure_tables` | `(conn)` | ينشئ مخطّط الوكالة (`agency/client/declaration/declaration_line/audit_log`) ووكالة افتراضية #1. |
| `create_client` | `(conn, name, nif="", address="", contact="", actor_id=None, agency_id=1) -> dict` | عميل جديد موسوم بالوكالة. |
| `list_clients` | `(conn, agency_id=None) -> list` | مصفّاة على الوكالة إن مُرِّرت. |
| `export_client` | `(conn, client_id, agency_id=None) -> dict \| None` | تصدير بيانات عميل وتصاريحه (حقّ الوصول). |
| `anonymize_client` | `(conn, client_id, actor_id=None, agency_id=None) -> dict \| None` | محو الهوية مع إبقاء أرقام التصاريح. |
| `create_declaration` | `(conn, version_id, client_id, reference="", direction="import", currency="DZD", created_by=None, notes="", actor_id=None, agency_id=1) -> dict` | تصريح مربوط بالإصدار النشط لحظة الإنشاء. |
| `_item_duties` | `(conn, item_id) -> (list, dict\|None)` | رسوم السطر + لقطته. |
| `add_line` | `(conn, declaration_id, item_id, cif_value, quantity=None, actor_id=None) -> dict` | يضيف سطرًا ويحسب رسومه عبر `compute_landed_cost`، يخزّن `breakdown` كـ JSON، ثم يعيد الجمع. |
| `_recompute` | `(conn, declaration_id)` | يعيد جمع إجماليات CIF/الرسوم/النهائي. |
| `get_declaration` | `(conn, declaration_id, agency_id=None) -> dict \| None` | تصريح كامل (عميل + أسطر) مقيّد بالوكالة. |
| `list_declarations` | `(conn, agency_id=None) -> list` | قائمة مصفّاة على الوكالة. |
| `set_status` | `(conn, declaration_id, status, actor_id=None, agency_id=None) -> dict \| None` | `draft/submitted/cleared` فقط. |

> **الفصل المنطقي**: جداول الوكالة تعيش في القاعدة الكاتبة؛ `version_id`/
> `tariff_item_id` فيها **مراجع منطقية** (بلا FK عابر للقواعد)، و`declaration_line`
> يخزّن لقطة (code/desc/breakdown) فلا يحتاج مفتاحًا حيًّا إلى `tariff_item`.

### `app/settings_store.py`
| الدالة | التوقيع | الوصف |
|---|---|---|
| `dotenv_path` | `() -> Path` | مسار `.env` القابل للكتابة (`TC_DOTENV` أو بيانات المستخدم عند التجميد). |
| `_apply_live` | `(key, value)` | يطبّق القيمة على كائن الإعدادات الحيّ. |
| `set_values` | `(updates) -> dict` | يكتب مفاتيح **من القائمة المسموحة فقط** إلى `.env` ويطبّقها حيًّا؛ يُعيد `public_view`. |
| `public_view` | `() -> dict` | حالة آمنة بلا أسرار (مفاتيح «مضبوط/لا»، المزوّد، القناة، مسار dotenv). |

> القائمة المسموحة `_ALLOWED = {GEMINI_API_KEY, ANTHROPIC_API_KEY, GEMINI_MODEL,
> UPDATE_CHANNEL}`؛ السرّية `_SECRET` لا تُعاد قيمتها أبدًا.

### `app/update.py` (build · verify · apply)
| الدالة | التوقيع | الوصف |
|---|---|---|
| `export_edition` | `(src_db, version_code, out_dir, private_pem=None, app_min_version=None) -> dict` | **build**: يبني حزمة `.tcu` موقّعة لإصدارٍ واحد (نسخ `_EXPORT_STEPS` + فحص FK + manifest + توقيع Ed25519). |
| `read_manifest` | `(tcu_path) -> dict` | يقرأ `manifest.json` من الحزمة. |
| `verify_package` | `(tcu_path, public_pem=None) -> (ok, manifest, problems)` | **verify**: بصمة الحمولة + التوقيع + أدنى نسخة تطبيق. |
| `backup_db` | `(db_path) -> str` | نسخة احتياطية حيّة (sqlite online backup) قبل التطبيق. |
| `_copy_table` / `_merge_edition` | داخلي | **apply**: نسخ الجداول وفق `_APPLY_PLAN` مع **إعادة ربط المفاتيح الأجنبية** (idmaps) وربط `parent_id` في مرور ثانٍ. |
| `_activate` | `(dst, new_vid)` | تبديل ذرّي: أرشفة النشط وتعيين الجديد. |
| `apply_package` | `(tcu_path, db_path, public_pem=None, license_dict=None, activate=True, backup=True, allow_unsigned=False, actor_id=None) -> dict` | يتحقّق ثم يطبّق ضمن معاملة (BEGIN/COMMIT) مع فحص FK بعد الدمج وبوّابة الترخيص. |
| `_licensing_gate` | `(license_dict, manifest)` | استيراد كسول لبوّابة الاشتراك. |
| `local_status` | `(db_path) -> dict` | الإصدار النشط + كل الإصدارات. |
| `check_channel` | `(channel, db_path) -> dict` | يقارن أحدث إصدار في القناة بالنشط. |
| `rollback` | `(db_path, version_code, actor_id=None) -> dict` | إعادة تفعيل إصدارٍ سابقٍ مُثبَّت. |
| `main` | CLI | `build/verify/apply/status/rollback`. |

### `app/main.py` (نقاط النهاية مجمَّعة حسب المجال)
**بنية تحتية**: `get_conn()` (main+ATTACH tariff)، `active_version_id(conn)`،
`current_user(X-API-Key)`، `require(minimum)` (تبعية الدور)، `_intel_to_dict`،
`_agency(user)`.

| المجال | النقطة | الدور | الوصف |
|---|---|---|---|
| واجهة/معلومات | `GET /` · `GET /api/info` | عام | الواجهة وRTL ومعلومات الإصدار. |
| **بحث/قراءة** | `GET /search` · `GET /items/{id}` · `GET /calculate` · `GET /classify` · `GET /ask` · `GET /versions` · `GET /update/notice` | **viewer** | بحث/بطاقة/حاسبة/تصنيف/RAG/قائمة إصدارات/تنبيه تحديث (كلها تتطلّب دخولًا). `/calculate` **يُسجَّل في التدقيق**. |
| مصادقة | `POST /auth/login` · `GET /auth/me` | عام/الحالي | دخول (محدود المعدّل) يُصدر رمزًا؛ والمستخدم الحالي. |
| **admin — تحديث/ترخيص** | `GET /admin/update/status` · `GET /admin/license` | admin | حالة القناة والترخيص. |
| **admin — إعدادات** | `GET /admin/settings` · `POST /admin/settings` | admin | عرض/ضبط مفاتيح `.env` المسموحة. |
| **admin — مستخدمون** | `GET/POST /admin/users` · `PATCH /admin/users/{uid}` · `DELETE /admin/users/{uid}` | admin | CRUD مع **حماية آخر مدير نشط** ومنع حذف الذات وحدّ كلمة المرور (≥8). |
| **admin — استيراد** | `POST /admin/tariff/import` | admin | استيراد Excel/CSV إلى إصدار مسوّدة في **قاعدة التعريفة** وتفعيله ذرّيًّا (بنقرة واحدة). |
| editor — تعريفة | `POST /versions/{id}/activate` · `POST /upload` | editor | تفعيل إصدار / رفع ملف محصَّن. |
| عملاء/تصاريح | `POST/GET /clients` · `GET /clients/{id}/export` · `DELETE /clients/{id}` | editor/viewer/admin | إنشاء/قائمة/تصدير/محو (PII، مقيَّد بالوكالة). |
| تصاريح | `POST /declarations` · `POST …/lines` · `POST …/status` · `GET /declarations[/{id}]` | editor/viewer | سير عمل التصاريح (مقيَّد بالوكالة). |

---

## 3. نموذج البيانات — `db/schema_sqlite.sql`

### العمود الفقري للإصدارات (version-spine)
`tariff_version` هو المحور: لكل صفّ تعريفة `version_id`. الحالة
`draft|active|archived`، وإصدارٌ واحد فقط `active`. التحديث الديناميكي = استيراد
إصدارٍ جديد تحت `version_id` جديد ثم تفعيله ذرّيًّا (`activate_version`) — دون مساس
ببيانات الوكالة.

### الإسناد/المصدر (provenance)
`source_document` (sha256/page_count)، و**كل** جدول جوهري يحمل `source_page`
(و`source_ref`/`legal_reference`/`source_article`) — فلا معلومة بلا مصدر.

### الحالات التفضيلية الثلاث (3 preferential states)
`preference_measure.measure_type` يميّز بدقّة:
`mfn` (نسبة أساس) ≠ `tariff_preference`/`preferential_quota` (تفضيل بنسبة، قد
تكون 0%) ≠ `exclusion_negative_list` (مُستثنى صراحةً) — أي **0% ≠ مستثنى ≠ لا
إجراء**. الشروط (إثبات المنشأ…) في `measure_condition`.

### جداول مقيَّدة بالإصدار vs جداول الوكالة
| مقيَّدة بالإصدار (`version_id`) | جداول الوكالة (بلا إصدار) |
|---|---|
| `tariff_version`, `source_document`, `hs_chapter`, `hs_heading`, `tariff_item`, `product_alias`, `duty_rate`, `preference_measure`, `restriction`, `legal_note`, `rag_chunk` | `agency`, `client`, `declaration`, `declaration_line`, `app_user`, `audit_log` |
| جداول مرجعية مشتركة (بلا إصدار): `geographical_area`, `trade_agreement`, `duty_type`, `measure_condition` (عبر الأب) | |

### المنظور المسطّح `v_tariff_flat`
عرضٌ للقراءة يعرض الحقول الستة المطلوبة دون خسارة النموذج الغني:

| عمود العرض | المصدر في النموذج الغني |
|---|---|
| `hs_code` | `tariff_item.code` |
| `cle` | `tariff_item.check_key` |
| `product_desc` | `COALESCE(description_ar, description_fr)` |
| `customs_duty` | `duty_rate.rate_percent` حيث `duty_type.code IN ('DD','DI')` (DD لمحمّل PDF، DI لمحمّل Excel/البذرة) |
| `vat_rate` | `duty_rate.rate_percent` حيث `duty_type.code='TVA'` |
| `regulations` | `GROUP_CONCAT(restriction.description_ar)` |
| (+ `source_page`, `last_updated`=`tariff_version.effective_from`, `is_active`) | |

**متى تُستخدم**: للعرض السريع/التصدير المسطّح (شبكة بسيطة، تقرير). **لا** تُستخدم
للحساب أو للحالات التفضيلية أو للأوعية/التدرّج — تلك تبقى في `duty_rate`/
`preference_measure`. ملاحظة: العرض يأخذ أول `DD`/`TVA` (`LIMIT 1`) فلا يصلح حين
تتعدّد الأوعية.

---

## 4. الأمن والتدقيق

### الأدوار والصلاحيات
- `ROLES = {viewer:0, editor:1, admin:2}` (`app/auth.py`).
- `require(minimum)` (`app/main.py`) تبعية FastAPI تحلّ المستخدم من ترويسة
  `X-API-Key` ثم تفرض الحدّ الأدنى عبر `has_role` (وإلا 403).
- viewer = قراءة (بحث/بطاقة/حاسبة/تصنيف/RAG)؛ editor = كتابة تعريفة/تصاريح؛
  admin = إعدادات + مستخدمون + استيراد + محو PII.

### كلمات المرور والرموز (hashed)
- كلمات المرور: **PBKDF2-HMAC-SHA256** (120k دورة، ملح عشوائي 16 بايت)،
  صيغة `pbkdf2$salt$hash`، تحقّق ثابت الزمن (`secrets.compare_digest`).
- رموز API: عشوائية (`secrets.token_hex(24)`)، **لا تُخزَّن خامًّا** — تُخزَّن
  بصمة SHA-256 فقط (`_hash_token`)؛ يُعاد الخام مرّةً عند الإنشاء/التدوير.
- `/auth/login` محدود المعدّل (`security.RateLimiter`، نافذة منزلقة لكل IP+بريد).

### ما يسجّله `audit_log`
«مَن فعل ماذا» (`actor_id, action, entity_table, entity_id, version_id, note,
created_at`)، append-only، best-effort. يشمل: `login`/`login_failed`،
`calculate` (**كل عملية حساب** مع `code/cif/landed`)، `classify`،
`create/update/delete_account`، `create_client`/`anonymize_client`/`export_client`،
تصاريح، `tariff_import`، `update_settings`، `apply_update`/`rollback`/
`activate_version`.

### تنقيح PII قبل LLM
`app/redaction.py::redact_pii` يُزيل البريد، الهاتف الجزائري، والأرقام الطويلة
(≥12، NIF/RC/RIB) **قبل** أي إرسال لمزوّد خارجي — يستدعيه `app/llm.py::_safe`
المحكوم بـ `settings.REDACT_PII_BEFORE_LLM`. **يتعمّد عدم لمس الأرقام القصيرة**
كي لا يُفسد التصنيف (مثل «آيفون 15» أو كود HS). امتثال Loi 18-07.

### حماية إضافية
- آخر مدير نشط محمي من التعطيل/التخفيض/الحذف (`count_active_admins`).
- `safe_upload_path` يمنع path traversal (اسم uuid + احتواء صارم + قائمة امتدادات + سقف حجم).
- `SecurityHeadersMiddleware` (CSP/HSTS/X-Frame-Options…)، وتوقيع Ed25519 لحزم
  التحديث والتراخيص (`app/_signing.py`).

---

## 5. الخريطة المعمارية (core / data / ui / admin)

> **ملاحظة**: كل الملفّات تعيش فيزيائيًّا تحت `app/` (للاستقرار/التجميد)؛ الجدول
> أدناه هو **البنية المنطقية** لا التنظيم على القرص.

| الطبقة | الملف | الدور المنطقي |
|---|---|---|
| **core** | `app/search.py` | محرّك البحث الهجين + تدرّج المطابقة + البطاقة الجمركية. |
| core | `app/calculator.py` | حاسبة التكلفة الجمركية (cascade). |
| core | `app/hs_code.py` | تشريح الكود ومفتاح التحقّق القابل للتركيب. |
| core | `app/normalize.py` | تطبيع العربية/الفرنسية للبحث. |
| core | `app/classify.py` | تصنيف ذكي (LLM يقترح الفصل/البند، القاعدة تُرسّخ الأكواد). |
| core | `app/rag.py` | استرجاع مدعوم بالمصدر + إجابة مُتحقَّق منها. |
| core | `app/llm.py` | طبقة نموذج لغوي محايدة المزوّد (Gemini/Claude). |
| core | `app/update.py` | سلسلة التحديث (build/verify/apply/rollback). |
| core | `app/licensing.py` | الترخيص وبوّابة اشتراك التحديث. |
| core | `app/_signing.py` | توقيع Ed25519 + بصمات SHA-256. |
| core | `app/redaction.py` | تنقيح PII قبل LLM. |
| core (دعم) | `app/security.py`, `app/config.py`, `app/paths.py`, `app/console.py` | ترويسات/حدّ معدّل/مسار آمن، الإعدادات، المسارات، UTF-8. |
| **data** | `db/schema_sqlite.sql`, `db/schema_postgres.sql` | المخطّط (النموذج/الإنتاج). |
| data | `app/ingestion/excel_loader.py` | محمّل Excel/CSV → إصدار مسوّدة + تفعيل. |
| data | `app/ingestion/dz_tarif_pdf.py`, `app/ingestion/dz_legal.py`, `app/ingestion/pdf_extractor.py` | محمّلات/مستخرجات PDF القانونية والتعريفة. |
| data | قاعدتا SQLite: التعريفة (للقراءة) + الوكالة (للكتابة) | التخزين الفعلي (انظر §0). |
| **ui** | `app/static/index.html`, `app/static/fonts/` | الواجهة RTL (ملف واحد) والخطوط. |
| ui | `app/desktop.py` | غلاف سطح المكتب (تشغيل محلّي). |
| **admin** | `app/settings_store.py` | كتابة `.env` المسموحة + العرض الآمن. |
| admin | `app/auth.py` (إدارة المستخدمين) | `list/get/update/delete_user`, `count_active_admins`. |
| admin | نقاط `/admin/*` في `app/main.py` | إعدادات/مستخدمون/استيراد/حالة تحديث/ترخيص. |

---

## 6. كيف تُوسّع

### إضافة نوع رسم جديد (duty type)
1. أضف صفًّا في `duty_type` (code/name_ar/name_fr) — أو دع `excel_loader._duty_type_id`
   ينشئه عند أول استيراد.
2. أدرج صفوف `duty_rate` بـ `rate_type` + `rate_percent`/`rate_specific` +
   `assiette_base` المناسب + **`cascade_order`** الصحيح (الأصغر يُحسب أولًا؛ TVA
   آخِرًا). لا حاجة لتعديل `compute_landed_cost`: المنطق عامّ — وعاء «+ DD» يُلتقط
   بوجود «DD» في `assiette_base`، وTVA بالرمز `TVA`. لوعاءٍ تراكميّ جديد (غير DD)
   أضف فرعًا في `compute_landed_cost` (السطور 94–99) أو وسّع `_sum_code`.
3. إن استوردت من عمود ملف، أضف مدخلًا في `excel_loader._DUTY_COLUMNS`
   (code، اسمان، order، assiette) ومفتاحًا في `COLUMN_MAP`.

### إضافة نقطة نهاية (endpoint)
في `app/main.py`: عرّف الدالة بـ `@app.<method>(path)` وأضف
`user=Depends(require("viewer"|"editor"|"admin"))`. افتح `conn = get_conn()`
داخل `try/finally: conn.close()`. لأي كتابة/عملية حسّاسة استدعِ
`audit(conn, "action", actor_id=user.get("id"), …)`. لعزل المستأجر مرّر
`agency_id=_agency(user)` لدوال `declarations`.

### إضافة دور (role)
في `app/auth.py` أضف المفتاح إلى `ROLES` برتبة رقمية مناسبة (تحدّد ترتيبه في
المقارنة)؛ يعمل `has_role`/`require` تلقائيًّا. حدّث `UserCreate`/`UserUpdate`
والتحقّق في `/admin/users` إن لزم. راعِ منطق «آخر مدير» إن كان الدور الجديد
امتيازيًّا.

### إعادة توليد المنظور المسطّح (flat view)
`v_tariff_flat` يُنشأ بـ `CREATE VIEW IF NOT EXISTS` في `db/schema_sqlite.sql`.
لتعديله: `DROP VIEW IF EXISTS v_tariff_flat;` ثم أعِد تنفيذ تعريف الـ `CREATE
VIEW` المُحدَّث على القاعدة. لقصره على النشط فقط أضف `WHERE tv.status='active'`.
عدّل الاستعلامات الفرعية للـ DD/TVA إن أردت تجميعًا بدل أول صفّ.
