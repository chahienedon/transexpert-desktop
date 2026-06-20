# الأمن وحماية المعطيات — دليل التشغيل | Security & Data-Protection Operations

دليلٌ عمليّ لتشغيل **Transit Cadet** بأمان لدى وكالة عبور/استيراد جزائرية. يغطّي
ما حُصِّن في الشيفرة، أعلام الإعداد (config flags)، إجراءات التشغيل (ops)،
وامتثال **القانون 18-07** المتعلّق بحماية الأشخاص الطبيعيين في مجال معالجة
المعطيات ذات الطابع الشخصي.

> كلّ ضابطٍ مذكور هنا مُطبَّقٌ فعلًا في الشيفرة ومُحال إلى ملفّه ودالّته. لا توجد
> «أمنيات» في هذا الدليل — ما لم يُطبَّق بعدُ موضوعٌ صراحةً في قسم **ما تبقّى**.

---

## 1. ما الذي حُصِّن | What was hardened

كلّ ضابطٍ أمنيّ مُطبَّق، مع التهديد الذي يعالجه، والملفّ/الدالّة، ومفتاح الإعداد
الذي يضبطه:

| التهديد (Threat) | الإصلاح (Control) | الملفّ/الدالّة | مفتاح الإعداد/المتغيّر |
|---|---|---|---|
| **Path traversal** في الرفع: اسمٌ خبيث مثل `../../app/main.py` يكتب خارج `uploads` | اسم تخزين عشوائي (`uuid4().hex`) + تجريد مكوّنات المسار (`Path(...).name`) + قائمة بيضاء للامتداد + سقف حجم + احتواءٌ صارم (`resolve()` يجب أن يبدأ بمسار `uploads`) | `app/security.py::safe_upload_path` + `app/main.py::upload` (الفحص `ext not in UPLOAD_ALLOWED_EXT`، حلقة القراءة بسقف) | `MAX_UPLOAD_MB`، `UPLOAD_ALLOWED_EXT` |
| **تسريب PII** عبر نقاط غير محميّة (عملاء/تصاريح تحوي NIF وعناوين) | بوّابة أدوار على كلّ نقاط المعطيات الشخصية عبر `Depends(require(...))` | `app/main.py`: `/clients`، `/declarations`، `/declarations/{id}` (`require("viewer")`) + `app/auth.py::has_role` | الأدوار في جدول `app_user` |
| **سرقة رموز API** من قاعدة البيانات | لا يُخزَّن الرمز الخام أبدًا — تُخزَّن بصمته (SHA-256) فقط؛ الرمز يُعاد مرّةً واحدة عند الإصدار | `app/auth.py::_hash_token`، `create_user`، `issue_token`، `user_by_token` | — |
| **تدوير الرموز** عند الاشتباه/تسجيل الدخول | كلّ `login` يُصدر رمزًا جديدًا ويُبطِل السابق (`UPDATE app_user SET api_token=…`) | `app/auth.py::issue_token` + `app/main.py::login` | — |
| **كلمات مرور بنصّ صريح / هجوم قاموس على المخزَّن** | PBKDF2-HMAC-SHA256 بـ 120000 تكرار + ملحٍ لكلّ مستخدم + مقارنة ثابتة الزمن | `app/auth.py::hash_password`، `verify_password` (`secrets.compare_digest`) | `_ITER` (ثابت) |
| **التخمين بالقوّة الغاشمة (brute force)** على تسجيل الدخول | محدّد معدّل بنافذة منزلقة لكلّ `IP:email`؛ تجاوزٌ → 429 | `app/security.py::RateLimiter.allow` + `app/main.py::login` | `LOGIN_RATE_LIMIT`، `LOGIN_RATE_WINDOW` |
| **هجمات المتصفّح** (clickjacking، MIME-sniffing، XSS، تسريب referrer) | ترويسات أمان على كلّ ردّ + CSP صارمة (`object-src 'none'`, `frame-ancestors 'none'`) + HSTS في الإنتاج | `app/security.py::SecurityHeadersMiddleware` | `SECURITY_HEADERS`، `PRODUCTION` (لـ HSTS) |
| **إفساد/فقدان القاعدة** عند تعطّل مفاجئ أثناء الكتابة | تفعيل WAL + إنفاذ المفاتيح الأجنبية لكلّ اتصال | `app/main.py::get_conn` (`PRAGMA journal_mode=WAL`, `PRAGMA foreign_keys=ON`) | — |
| **النقل العابر للحدود لمعطيات شخصية** إلى Gemini/Claude (مخالفة 18-07) | تنقيح PII (بريد، هاتف جزائري، أرقام طويلة NIF/RC/RIB) قبل أيّ استدعاء LLM؛ **لا يمسّ الأرقام القصيرة** كي لا يُفسد تصنيف المنتجات | `app/redaction.py::redact_pii` + `app/llm.py::_safe` (مغلّفة على `generate_json`/`generate_text`) | `REDACT_PII_BEFORE_LLM` |
| **انعدام التتبّعية القانونية** (مَن فعل ماذا ومتى) | سجلّ تدقيق append-only مربوطٌ بكلّ تغيير: `login`/`login_failed`، `upload`، `activate_version_api`، `create_client`، `export_client`، `anonymize_client`، إنشاء/تعديل التصاريح | `app/audit.py::audit` + استدعاءاتها في `app/main.py` و`app/declarations.py` (جدول `audit_log`) | — |
| **حقوق صاحب المعطيات** (الوصول، النقل، المحو) | تصدير معطيات عميل وتصاريحه؛ ومحو الهوية (anonymize) مع إبقاء السجلّات المحاسبية | `app/main.py`: `GET /clients/{id}/export`, `DELETE /clients/{id}` → `declarations.export_client` / `anonymize_client` | الأدوار (`viewer` للتصدير، `admin` للمحو) |
| **كشف سطح الهجوم** عبر `/docs` و`/openapi` في الإنتاج | تعطيل واجهات التوثيق تلقائيًّا في الإنتاج (يُمرَّر `None` لـ `docs_url`/`redoc_url`/`openapi_url`) | `app/config.py::Settings.docs_enabled` + `app/main.py` (إنشاء `FastAPI(...)`) | `ENABLE_DOCS`، `PRODUCTION` |
| **CORS مفتوح** يسمح لأصلٍ خبيث باستدعاء الـ API | قائمة بيضاء صريحة للأصول؛ فارغة = لا CORS (الواجهة same-origin) | `app/main.py` (إضافة `CORSMiddleware` شرطيًّا) | `CORS_ORIGINS` |

> **حماية الثوابت (invariants):** بوّابة الترخيص (`app/licensing.py::subscription_allows_edition`)
> تمنع تطبيق إصدار تعريفة يسري بعد انتهاء الاشتراك — وهذا يصون **عمود
> `tariff_version`** (التحميل والتفعيل بلا تغيير شيفرة). ضوابط التنقيح أعلاه تصون
> الثابت **«اللغة النموذجية تروي ولا تُصدِّر رقمًا»**: الأرقام تأتي حرفيًّا من جداول
> القاعدة، والـ LLM لا يرى إلّا نصًّا منقّحًا.

---

## 2. أعلام الإعداد | Config / env reference

كلّ المفاتيح الأمنية الجديدة معرَّفة في `app/config.py` وتُقرأ من البيئة أو من
ملفّ `.env` (انظر `.env.example`). تُقرأ مرّةً عند الإقلاع.

| المفتاح | الافتراضي | ماذا يفعل |
|---|---|---|
| `PRODUCTION` | `false` | المفتاح الرئيس لوضع الإنتاج: يفعّل ترويسة `Strict-Transport-Security` (HSTS) ويعطّل `/docs` افتراضيًّا. القيم المقبولة: `1/true/yes/on`. |
| `SECURITY_HEADERS` | `1` (مُفعَّل) | يُركِّب `SecurityHeadersMiddleware` (الترويسات + CSP). اجعله `0` فقط خلف بروكسي عكسيّ يضيف الترويسات بنفسه. |
| `CORS_ORIGINS` | `""` (لا CORS) | قائمة أصول مسموحة مفصولة بفواصل (CSV). فارغة = لا `CORSMiddleware` إطلاقًا (الواجهة same-origin، وهو الأكثر أمانًا). |
| `MAX_UPLOAD_MB` | `25` | السقف الأقصى لحجم الملفّ المرفوع بالميغابايت؛ التجاوز → 413. |
| `UPLOAD_ALLOWED_EXT` | `(.xlsx, .xls, .csv, .pdf)` | قائمة بيضاء للامتدادات المسموح برفعها (ثابتة في الشيفرة)؛ غيرها → 400. |
| `REDACT_PII_BEFORE_LLM` | `1` (مُفعَّل) | ينقّح المعطيات الشخصية قبل أيّ استدعاء LLM خارجي. **لا تُطفئه** ما دمت تستخدم مزوّدًا سحابيًّا (Gemini/Claude) — انظر القسم 4. |
| `LOGIN_RATE_LIMIT` | `8` | أقصى عدد محاولات تسجيل دخول لكلّ `IP:email` ضمن النافذة. |
| `LOGIN_RATE_WINDOW` | `300` (ثوانٍ) | طول نافذة تحديد معدّل تسجيل الدخول (5 دقائق). |
| `ENABLE_DOCS` | غير مضبوط | يتجاوز السلوك الافتراضي لـ `/docs`: `1` يفرض عرضها حتى في الإنتاج، `0` يخفيها حتى في التطوير. إن لم يُضبط، يتبع `PRODUCTION`. |

> **ملاحظة قابلية التوسّع:** `RateLimiter` داخل الذاكرة ولكلّ عامل (worker) عدّاده.
> للنشر متعدّد العمّال استخدم مخزنًا مشتركًا (Redis/slowapi) — موثّق داخل
> `app/security.py`.

---

## 3. دليل التشغيل | Ops

### 3.1 تفعيل وضع الإنتاج
في `.env` (أو متغيّرات بيئة الخدمة):

```
PRODUCTION=true
SECURITY_HEADERS=1
```

أثره: HSTS مُفعَّلة، و`/docs`/`/redoc`/`/openapi.json` مُعطَّلة. شغّل خلف بروكسي
عكسيّ يفرض HTTPS (HSTS بلا TLS عديمة الجدوى).

### 3.2 ضبط CORS
الواجهة (`app/static/index.html`) تُخدَم من نفس الأصل، فالافتراضي الأسلم هو **لا
CORS**. اضبط `CORS_ORIGINS` فقط إن استدعى الـ API من نطاقٍ آخر:

```
CORS_ORIGINS=https://agency.example.dz,https://intranet.example.dz
```

### 3.3 جدولة النسخ الاحتياطي عبر Windows Task Scheduler
السكربت `scripts/backup_db.py` يأخذ نسخة حيّة متّسقة (`sqlite3.Connection.backup`)،
يتحقّق من سلامتها (`PRAGMA integrity_check`)، يكتب بصمة `.sha256`، ويُدوِّر مُبقِيًا
آخر `--keep` جيلًا.

تشغيل يدوي:
```
python -m scripts.backup_db --db tariff_dz_2024.sqlite3 --out backups --keep 14
```

جدولة يومية عبر Task Scheduler (PowerShell، استبدل المسارات بمساراتك الفعلية):
```powershell
$action  = New-ScheduledTaskAction -Execute "python" `
  -Argument "-m scripts.backup_db --db tariff_dz_2024.sqlite3 --out backups --keep 14" `
  -WorkingDirectory "D:\transit-cadet"
$trigger = New-ScheduledTaskTrigger -Daily -At 2:00AM
Register-ScheduledTask -TaskName "TransitCadet-Backup" -Action $action -Trigger $trigger `
  -Description "نسخة احتياطية يومية لقاعدة Transit Cadet" -RunLevel Highest
```

> تحقّق من استعادةٍ تجريبية دوريًّا: افتح أحدث نسخة في `backups\` وقارن بصمتها بملفّ
> `.sha256` المرافق. نسخةٌ لا تُستعاد ليست نسخة.

### 3.4 تفعيل BitLocker (تشفير القرص في الراحة)
قاعدة SQLite تُخزَّن نصًّا على القرص (لا تشفير على مستوى الملفّ بعدُ — انظر القسم 5).
شفّر مجلّد المشروع والنسخ الاحتياطية بتشفير القرص الكامل:
```powershell
Enable-BitLocker -MountPoint "D:" -EncryptionMethod XtsAes256 -UsedSpaceOnly -RecoveryPasswordProtector
```
خزِّن مفتاح الاستعادة خارج الجهاز. هذا يحمي `tariff_dz_2024.sqlite3` ومجلّد
`backups\` و`uploads\` إن سُرق الجهاز.

### 3.5 تدوير المفاتيح والرموز
- **رموز API للمستخدمين:** يدور تلقائيًّا عند كلّ `POST /auth/login`. للتدوير
  القسري برمجيًّا استدعِ `app/auth.py::issue_token(conn, user_id)` (يُبطل السابق).
- **إنشاء مستخدم من سطر الأوامر:**
  ```
  python -m app.auth admin@agency.dz "كلمة-سرّ-قويّة" --role admin
  ```
  يُطبع الرمز الخام مرّةً واحدة فقط — انسخه فورًا (المخزَّن بصمته).
- **مفاتيح ناشر التحديثات (Ed25519):** المفتاح العامّ في
  `app/keys/vendor_public.pem` يُشحن مع التطبيق؛ الخاصّ يبقى سرًّا لدى الناشر. تدويرها
  عمليةٌ لدى الناشر (إعادة توقيع التحديثات والتراخيص بمفتاحٍ جديد ثمّ شحن العامّ).

---

## 4. امتثال القانون 18-07 | Loi 18-07 compliance checklist

القانون 18-07 يحكم معالجة المعطيات ذات الطابع الشخصي في الجزائر. العملاء يحملون
NIF وعناوين وجهات اتصال = معطيات شخصية.

| البند | الحالة في التطبيق | الإجراء المطلوب منك |
|---|---|---|
| **الإعلام/التصريح لدى ANPDP** (السلطة الوطنية لحماية المعطيات) | خارج الشيفرة | صرّح بالمعالجة لدى ANPDP قبل التشغيل الفعلي؛ احتفظ بالمرجع. |
| **الموافقة والغاية** | خارج الشيفرة | اجمع موافقة العملاء واربط المعالجة بغاية جمركية محدّدة فقط. |
| **النقل العابر للحدود** | مُعالَج: `REDACT_PII_BEFORE_LLM=1` ينقّح PII قبل Gemini/Claude (`app/llm.py::_safe`) | الحلّ الأمثل: **نموذج LLM محلّي (on-prem)** فينعدم النقل كليًّا (انظر القسم 5)؛ وإلّا أبقِ التنقيح مُفعَّلًا دائمًا. |
| **مدّة الاحتفاظ** | خارج الشيفرة (لا حذف تلقائي للتصاريح القديمة بعدُ) | حدّد مدّة احتفاظ وطبّق المحو الدوريّ عبر `DELETE /clients/{id}` لمن انتهت غايتهم. |
| **حقّ الوصول/النقل** | مُطبَّق: `GET /clients/{id}/export` يصدّر العميل وتصاريحه (`require("viewer")`) | استجب لطلب صاحب المعطيات عبر هذه النقطة؛ الحدث يُسجَّل في `audit_log`. |
| **حقّ المحو** | مُطبَّق: `DELETE /clients/{id}` → `anonymize_client` يمحو الهوية ويُبقي السجلّات المحاسبية (`require("admin")`) | نفّذه عند طلب المحو المشروع؛ مسجَّل في التدقيق. |
| **التتبّعية والمساءلة** | مُطبَّق: `audit_log` يغطّي الدخول والرفع والتفعيل وعمليات العملاء/التصاريح | راجع `audit_log` دوريًّا واحفظه ضمن النسخ الاحتياطية. |

---

## 5. ما تبقّى | Backlog

ضوابط مُوصى بها لم تُطبَّق بعدُ، مرتّبة بالأولوية:

1. **عزل متعدّد المستأجرين (multi-tenant):** لا يوجد عمود `agency_id` بعدُ — كلّ
   المستخدمين يرون كلّ العملاء/التصاريح. لازمٌ قبل خدمة أكثر من وكالة من نفس
   القاعدة.
2. **تشفير القاعدة في الراحة على مستوى الملفّ (SQLCipher):** حاليًّا الحماية عبر
   BitLocker فقط (قرص). SQLCipher يشفّر ملفّ القاعدة نفسه فيبقى محميًّا حتى لو نُسخ
   الملفّ من جهازٍ غير مُقفل.
3. **نموذج LLM محلّي (on-prem):** يلغي النقل العابر للحدود كليًّا (بدل الاعتماد على
   التنقيح فقط) — أقوى امتثالٍ لـ 18-07.
4. **تثبيت التبعيات وفحصها (`pip-audit`):** ثبّت إصدارات `requirements.txt` بدقّة
   وأدرِج `pip-audit` في التشغيل الدوري لرصد الثغرات المعروفة في التبعيات.
5. **محدّد معدّل مشترك:** ترقية `RateLimiter` إلى مخزنٍ مشترك (Redis) للنشر متعدّد
   العمّال؛ والنظر في توسيع تحديد المعدّل ليشمل نقاطًا أخرى لا الدخول وحده.
