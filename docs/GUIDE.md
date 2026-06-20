# 📖 دليل التشغيل والإعداد الشامل | Transit Cadet — Setup & Run Guide

دليل كامل من الصفر حتى الإنتاج لنظام إدارة التعريفة الجمركية (تعريفة الجزائر 2024).

## المحتويات
1. [نظرة عامة](#1-نظرة-عامة)
2. [المتطلبات المسبقة](#2-المتطلبات-المسبقة)
3. [تشغيل بايثون على ويندوز (مهم)](#3-تشغيل-بايثون-على-ويندوز-مهم)
4. [التثبيت](#4-التثبيت)
5. [تشغيل فوري — النموذج التجريبي](#5-تشغيل-فوري--النموذج-التجريبي)
6. [تحميل تعريفة الجزائر الحقيقية](#6-تحميل-تعريفة-الجزائر-الحقيقية)
7. [إثراء البيانات](#7-إثراء-البيانات)
8. [تشغيل الواجهة والـ API](#8-تشغيل-الواجهة-والـ-api)
9. [المستخدمون والأدوار](#9-المستخدمون-والأدوار)
10. [استخدام الميزات](#10-استخدام-الميزات)
11. [تحديث التعريفة (إصدار جديد)](#11-تحديث-التعريفة-إصدار-جديد)
12. [النشر على PostgreSQL](#12-النشر-على-postgresql)
13. [حلّ المشكلات](#13-حلّ-المشكلات)
14. [مرجع المسارات (API)](#14-مرجع-المسارات-api)
15. [بنية المشروع](#15-بنية-المشروع)

---

## 1) نظرة عامة

تُدخل **اسم منتج** (عربي/فرنسي) أو **كودًا** فيعيد النظام: الكود الجمركي (10 أرقام)
+ مفتاح التحقق، الفصل/البند، الرسوم، القيود، الاتفاقيات، والملاحظات القانونية —
وكلٌّ **مقرونٌ بمصدره ورقم صفحته**. ويوفّر: **حاسبة تكلفة**، **بحث قانوني (RAG)**،
**مصادقة وأدوار**، و**إدارة تصاريح**، عبر **سطر أوامر + واجهة ويب + REST API**.

> ⚙️ مستويان: **النموذج** (SQLite، بلا إعداد) للتجربة الفورية، و**الإنتاج**
> (PostgreSQL + pgvector) للتشغيل الحقيقي. المنطق نفسه في الحالتين.

---

## 2) المتطلبات المسبقة

- **Python 3.11+** (طُوِّر على 3.12). *النموذج التجريبي وحده يعمل ببايثون فقط بلا أي حزم.*
- (اختياري) **Docker** — للنشر على PostgreSQL.
- ملف تعريفتك: `Tarif-Douanier-2024.pdf` (أو Excel/CSV) — موجود لديك في `Downloads`.

تأكّد من الإصدار:
```bash
python --version        # يجب أن يكون 3.11 أو أحدث
```

---

## 3) تشغيل بايثون على ويندوز (مهم)

على هذا الجهاز، الأمر `python` المجرّد يفتح **متجر مايكروسوفت** ولا يعمل. استخدم
**المسار الكامل** للمفسّر المثبَّت:
```
C:\Users\Lenovo\AppData\Local\Programs\Python\Python312\python.exe
```
لتسهيل الأمر، عرّف اختصارًا في PowerShell لهذه الجلسة:
```powershell
Set-Alias py312 "C:\Users\Lenovo\AppData\Local\Programs\Python\Python312\python.exe"
py312 --version
```
> في بقية الدليل، كلّما رأيت `python` استبدله بـ `py312` (أو المسار الكامل) على هذا الجهاز.

**عرض العربية في الطرفية:** الكود يفرض إخراج UTF-8 تلقائيًا (لن ينهار)، لكن لعرضٍ
سليم استخدم *Windows Terminal* أو نفّذ أولًا:
```powershell
chcp 65001 ; [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
```

---

## 4) التثبيت

```powershell
# 1) ادخل مجلّد المشروع
cd D:\transit-cadet

# 2) (يُستحسن) بيئة افتراضية
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # على ويندوز PowerShell

# 3) ثبّت النواة (واجهة + استيراد PDF + بحث محسّن)
python -m pip install -r requirements.txt
```
الحزم الثقيلة (PostgreSQL، التضمين الدلالي، جداول PDF المعقّدة) **اختيارية** ومعلَّقة
في `requirements.txt` — ثبّتها عند الحاجة فقط (انظر القسمين 7 و12).

> النموذج التجريبي ([القسم 5](#5-تشغيل-فوري--النموذج-التجريبي)) لا يحتاج خطوة التثبيت إطلاقًا.

---

## 5) تشغيل فوري — النموذج التجريبي

يعمل ببايثون وحده على بيانات **تجريبية وهمية** (يبني قاعدته تلقائيًا أول مرّة):
```powershell
python prototype.py                       # عروض جاهزة
python prototype.py "زيت زيتون"            # بحث بالاسم (عربي)
python prototype.py "huile dolive"        # يتحمّل الأخطاء المطبعية
python prototype.py 8703                   # بحث بالكود
python prototype.py --cif 1000000 "قمح"   # + حاسبة التكلفة
```
> ⚠️ بيانات هذا النموذج وهمية للعرض فقط. للبيانات الحقيقية انتقل للقسم التالي.

---

## 6) تحميل تعريفة الجزائر الحقيقية

إن وُجد الملف `tariff_dz_2024.sqlite3` في المجلّد فالبيانات **محمّلة مسبقًا** —
تجاوز هذه الخطوة. وإلا استوردها من الـ PDF الرسمي:
```powershell
# 1) أنشئ قاعدة فارغة بالمخطط
python -c "import sqlite3,pathlib; c=sqlite3.connect('tariff_dz_2024.sqlite3'); c.executescript(pathlib.Path('db/schema_sqlite.sql').read_text(encoding='utf-8')); c.close()"

# 2) استورد كامل الكتاب وفعّل الإصدار (~17,099 صنفًا، يستغرق دقائق)
python -m app.ingestion.dz_tarif_pdf "C:\Users\Lenovo\Downloads\871178105-Tarif-Douanier-2024.pdf" `
    --code DZ-2024 --db tariff_dz_2024.sqlite3 --activate
```
لاستيراد فصول محدّدة فقط (أسرع للتجربة): أضف `--pages 49-150`.

تحقّق سريعًا:
```powershell
python prototype.py --db tariff_dz_2024.sqlite3 "lait en poudre"
```

---

## 7) إثراء البيانات

كلّها على القاعدة الحقيقية `tariff_dz_2024.sqlite3`:

```powershell
# (أ) أسماء عربية للبحث (~149 اسمًا: قمح، حليب، سيارة، هاتف…)
python -m app.presets.dz_aliases tariff_dz_2024.sqlite3

# (ب) الاتفاقيات والمناطق (EU/GZALE/تونس/AfCFTA)
python -c "import sqlite3; from app.presets import algeria; c=sqlite3.connect('tariff_dz_2024.sqlite3'); print(algeria.seed_reference_rows(c)); c.close()"

# (ج) النصّ القانوني للـ RAG (القواعد العامة + ملاحظات الفصول) — مع رقم الصفحة
python -m app.ingestion.dz_legal "C:\Users\Lenovo\Downloads\871178105-Tarif-Douanier-2024.pdf" --db tariff_dz_2024.sqlite3
#   (أضف --pages 1-60 للاكتفاء بالقواعد العامة والملاحظات الأولى)
```
> 🔒 **مهم:** SQLite يسمح بكاتبٍ واحد. شغّل خطوات الاستيراد/الإثراء **بالتتابع**،
> ولا تشغّلها أثناء عمل خادم الويب (تقفل القاعدة لحظيًا).

**الذكاء الاصطناعي (مدموج وجاهز):** يستخدم **Google Gemini** عبر REST (يعتمد
`httpx` من النواة — بلا حزمة إضافية). المفتاح في ملف `.env`:
```
GEMINI_API_KEY=...        # من Google AI Studio
GEMINI_MODEL=gemini-2.5-flash
```
يُختار المزوّد تلقائيًا: Gemini إن وُجد مفتاحه، وإلا Claude (يتطلب `pip install
anthropic` + `ANTHROPIC_API_KEY`)، وإلا **بحثٌ نصّي** (بلا أي مفتاح، لا يتعطّل).

> **التصنيف الذكي** يستنتج الفئة من وصفٍ غامض أو اسمٍ تجاري (مثل «جهاز لتبريد
> الطعام» → ثلاجة → بند 8418، أو «iphone 15» → بند 8517)، ثم يُرجع **أكوادًا
> حقيقية من قاعدتك** — النموذج يقترح الفئة فقط ولا يخترع كودًا. التشغيل: الطرفية
> `python prototype.py --ai "وصف"` · زر «🤖 فهم ذكي» في الواجهة · `GET /classify?q=`.
> ويُستعمل المزوّد نفسه لتوليد إجابات `/ask` (RAG) مع الاستشهاد.

(اختياري) للبحث الدلالي العربي/الفرنسي عبر تضمين متجهي: `pip install sentence-transformers` (كبير).

---

## 8) تشغيل الواجهة والـ API

**الأسهل (نقرة واحدة):** انقر مزدوجًا على **`Lancer_Transit_Cadet.bat`**. يجد بايثون
الحقيقي تلقائيًا (يتجاوز كعب متجر مايكروسوفت)، يثبّت ما ينقص، يشغّل الخادم، ويفتح
المتصفح. إن ظهرت صفحة فارغة فانتظر ثوانٍ ثم اضغط F5.

**يدويًا:**
```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
> على ويندوز إن لم يعمل `python` (يفتح المتجر) استخدم المسار الكامل ([القسم 3](#3-تشغيل-بايثون-على-ويندوز-مهم)). شخّص أي «لا نتائج» بـ: `python scripts/diag_search.py`.
- **الواجهة العربية (RTL):** http://127.0.0.1:8000
- **توثيق الـ API التفاعلي (Swagger):** http://127.0.0.1:8000/docs ← أسهل طريقة لتجربة كل المسارات.

الخادم يلتقط قاعدة الجزائر الحقيقية تلقائيًا إن وُجدت (`tariff_dz_2024.sqlite3`).
لتحديد قاعدة أخرى: عيّن متغيّر البيئة `TARIFF_DB`:
```powershell
$env:TARIFF_DB = "D:\transit-cadet\tariff_dz_2024.sqlite3"
```

---

## 9) المستخدمون والأدوار

القراءة (بحث/بطاقة/حاسبة/سؤال) **عامّة**. الكتابة (رفع، تفعيل إصدار، عملاء،
تصاريح) تتطلّب دور **editor** فأعلى. الأدوار: `viewer < editor < admin`.

أنشئ مستخدمًا (يطبع رمز API):
```powershell
python -m app.auth ahmed@agence.dz "motDePasse!" --role admin --db tariff_dz_2024.sqlite3
```
ثم صادِق بإحدى طريقتين:
- ترويسة في كل طلب كتابة: `X-API-Key: <الرمز>`
- أو `POST /auth/login` بـ `{email, password}` → يعيد الرمز.

---

## 10) استخدام الميزات

### أ) سطر الأوامر
```powershell
python prototype.py --db tariff_dz_2024.sqlite3 "هاتف نقال"          # بحث + بطاقة
python prototype.py --db tariff_dz_2024.sqlite3 --cif 1000000 "miel" # + حاسبة التكلفة
```

### ب) الـ API (أمثلة)
أسهل تجربة عبر **/docs**. أمثلة عامّة (PowerShell):
```powershell
# بحث
Invoke-RestMethod "http://127.0.0.1:8000/search?q=قمح"
# البطاقة الكاملة لصنف
Invoke-RestMethod "http://127.0.0.1:8000/items/1726"
# حاسبة التكلفة
Invoke-RestMethod "http://127.0.0.1:8000/calculate?item_id=1726&cif=1000000"
# سؤال قانوني (RAG) مع استشهاد
Invoke-RestMethod "http://127.0.0.1:8000/ask?q=القاعدة العامة للتفسير"

# تسجيل الدخول للحصول على رمز
$tok = (Invoke-RestMethod -Method Post "http://127.0.0.1:8000/auth/login" `
    -ContentType "application/json" -Body '{"email":"ahmed@agence.dz","password":"motDePasse!"}').api_token
$H = @{ "X-API-Key" = $tok }

# إدارة التصاريح
$cl = Invoke-RestMethod -Method Post "http://127.0.0.1:8000/clients" -Headers $H `
    -ContentType "application/json" -Body '{"name":"شركة الاستيراد","nif":"0001234"}'
$decl = Invoke-RestMethod -Method Post "http://127.0.0.1:8000/declarations" -Headers $H `
    -ContentType "application/json" -Body ('{"client_id":' + $cl.id + ',"reference":"DEC-001"}')
Invoke-RestMethod -Method Post "http://127.0.0.1:8000/declarations/$($decl.id)/lines" -Headers $H `
    -ContentType "application/json" -Body '{"item_id":1726,"cif_value":1000000}'
```

---

## 11) تحديث التعريفة (إصدار جديد)

عند صدور قانون مالية/تعريفة جديدة — **دون أي تعديل برمجي**:
1. استورد الكتاب الجديد بإصدار مسوّدة (بلا `--activate`):
   ```powershell
   python -m app.ingestion.dz_tarif_pdf "Tarif-2027.pdf" --code DZ-2027 --db tariff_dz_2024.sqlite3
   ```
2. راجِع وتحقّق من العيّنات، ثم فعّله (يؤرشف القديم ذرّيًا):
   ```powershell
   # عبر API (يتطلب editor):  POST /versions/{id}/activate
   # أو برمجيًا:
   python -c "import sqlite3; from app.ingestion.excel_loader import activate_version; c=sqlite3.connect('tariff_dz_2024.sqlite3'); activate_version(c, 2); c.close()"
   ```
كل الاستعلامات تُرشَّح تلقائيًا على الإصدار النشط، فالتبديل لحظيّ. للاستيراد من
**Excel/CSV** بدل PDF استخدم `python -m app.ingestion.excel_loader …` (انظر `--help`).

---

## 12) النشر على PostgreSQL

للإنتاج (تعدّد مستخدمين، بحث دلالي، أداء):
```powershell
# 1) ثبّت تعريف الاتصال
python -m pip install "psycopg[binary]" pgvector

# 2) شغّل قاعدة PostgreSQL 16 + pgvector (يطبّق المخطط تلقائيًا)
docker compose up -d

# 3) رحّل بيانات الجزائر من SQLite إلى PostgreSQL
python scripts/sqlite_to_postgres.py `
    --sqlite tariff_dz_2024.sqlite3 `
    --pg "postgresql://tariff:tariff@localhost:5432/tariff"

# 4) وجّه التطبيق إلى PostgreSQL في .env
#    DATABASE_URL=postgresql+psycopg://tariff:tariff@localhost:5432/tariff
```
> لم يُختبَر مسار PostgreSQL على هذا الجهاز (لا Docker) — الملفات جاهزة؛ راجِع
> مخرجات الترحيل عند أول تشغيل. المخطط الكامل في [`db/schema_postgres.sql`](../db/schema_postgres.sql).

---

## 13) حلّ المشكلات

| المشكلة | الحل |
|---|---|
| `python` يفتح متجر مايكروسوفت | استخدم المسار الكامل / `py312` ([القسم 3](#3-تشغيل-بايثون-على-ويندوز-مهم)). |
| نصّ عربي مشوّه في الطرفية | `chcp 65001` + *Windows Terminal* (الكود لا ينهار، فقط العرض). |
| `database is locked` | كاتبٌ واحد في SQLite — أوقف الخادم/الاستيراد الآخر وأعد المحاولة. الإنتاج: PostgreSQL. |
| `pdftoppm not found` عند قراءة PDF | طبيعي — لا نستخدمه؛ التحليل عبر `pdfplumber` (نصّ لا صور). |
| فشل `pip install` بخطأ SSL | شبكة متذبذبة — أعد المحاولة، أو ثبّت الحزم واحدةً واحدة. |
| `403` على مسار كتابة | يلزم رمز API بدور editor+ ([القسم 9](#9-المستخدمون-والأدوار)). |
| `503 لا يوجد إصدار نشط` | فعّل إصدارًا: `POST /versions/{id}/activate` أو `activate_version`. |
| الواجهة تعرض بيانات وهمية | لم تُبنَ `tariff_dz_2024.sqlite3` بعد — نفّذ [القسم 6](#6-تحميل-تعريفة-الجزائر-الحقيقية). |

---

## 14) مرجع المسارات (API)

| المسار | الطريقة | الدور | الوظيفة |
|---|---|---|---|
| `/` | GET | عام | الواجهة العربية (RTL) |
| `/docs` | GET | عام | توثيق Swagger التفاعلي |
| `/api/info` | GET | عام | معلومات + مسار القاعدة النشطة |
| `/search?q=&limit=` | GET | عام | بحث بالاسم/الكود |
| `/items/{id}` | GET | عام | البطاقة الجمركية الكاملة |
| `/calculate?item_id=&cif=&quantity=` | GET | عام | حاسبة التكلفة (DD→DAPS/TIC→TVA) |
| `/classify?q=` | GET | عام | **تصنيف ذكي** يفهم وصفًا غامضًا ويستنتج الفئة (يتطلب مفتاح Anthropic) |
| `/ask?q=` | GET | عام | سؤال قانوني (RAG) مع استشهاد |
| `/versions` | GET | عام | قائمة الإصدارات |
| `/versions/{id}/activate` | POST | editor | تفعيل إصدار |
| `/upload` | POST | editor | رفع كتاب تعريفة |
| `/auth/login` · `/auth/me` | POST · GET | عام | تسجيل الدخول / المستخدم الحالي |
| `/clients` | GET · POST | عام · editor | العملاء |
| `/declarations` | GET · POST | عام · editor | التصاريح |
| `/declarations/{id}` | GET | عام | تفاصيل تصريح |
| `/declarations/{id}/lines` | POST | editor | إضافة سطر (يحسب الرسوم) |
| `/declarations/{id}/status` | POST | editor | تغيير الحالة |

---

## 15) بنية المشروع

```
transit-cadet/
├─ prototype.py                 ← نقطة الدخول للنموذج (CLI)
├─ requirements.txt · .env.example · docker-compose.yml
├─ db/  schema_postgres.sql · schema_sqlite.sql
├─ app/
│  ├─ normalize.py · hs_code.py       ← تطبيع عربي/فرنسي + تحليل الكود
│  ├─ search.py                       ← محرك البحث الهجين + البطاقة الجمركية
│  ├─ calculator.py                   ← حاسبة التكلفة (سلسلة الرسوم)
│  ├─ rag.py                          ← استرجاع وإجابة مدعومة بالمصدر
│  ├─ auth.py                         ← المصادقة والأدوار
│  ├─ declarations.py                 ← العملاء والتصاريح
│  ├─ main.py                         ← FastAPI (الواجهة + REST)
│  ├─ config.py · console.py
│  ├─ static/index.html               ← واجهة الويب (RTL)
│  ├─ ingestion/                      ← excel_loader · pdf_extractor · dz_tarif_pdf · dz_legal
│  └─ presets/                        ← algeria · dz_aliases
├─ scripts/  seed_demo.py · sqlite_to_postgres.py
└─ docs/  GUIDE.md (هذا الملف) · algeria.md
```

---

📌 **مبادئ ثابتة:** كل معلومة مقرونة بمصدرها (رقم الصفحة) · مفتاح التحقق يُخزَّن
ولا يُحسب · الأرقام تُؤخذ من الجداول حرفيًا · النظام مساعِدٌ للموظف لا بديلٌ عنه.
للتفاصيل الجزائرية والحدود المعروفة: [`docs/algeria.md`](algeria.md).
