# TRANSEXPERT — نظام التعريفة الجمركية والترانزيت

تطبيق سطح مكتب (Windows) وواجهة ويب لتسيير **التعريفة الجمركية الجزائرية** على مستوى
**10 أرقام**، مع حساب الكلفة الحقيقية للاستيراد، تسيير الوكالة، والتحديث الموقّع للتعريفة.

**TRANSEXPERT** — desktop and web application for the **Algerian customs tariff**
(10-digit HS codes), landed-cost calculation, agency management and signed
tariff updates.

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)

---

## المزايا | Features

| الميزة | Description |
| --- | --- |
| **بحث ذكي في التعريفة** | بحث بالعربية والفرنسية مع تصحيح إملائي (fuzzy) على 10 أرقام HS |
| **حساب الكلفة** | القيمة CIF ← الرسوم (0/5/15/30%) ← الرسوم الإضافية ← TVA (19/9/0%) ← الكلفة النهائية |
| **اتفاقيات التفضيل** | أسعار تفضيلية للاتفاقيات (EU_ASSOC، GAFTA…) مع التحقق من شهادة المنشأ |
| **تسيير الوكالة** | ملفات، عملاء، وثائق، فواتير، تدقيق كامل للعمليات (audit) |
| **عزل الوكالات** | تعدد الوكالات (multi-tenant) مع فصل قاعدة بيانات التعريفة عن قاعدة الوكالة |
| **تحديث موقّع** | حزم تحديث التعريفة موقّعة بـ **Ed25519** ومحمية بترخيص (license-gated) |
| **تطبيق سطح مكتب** | حزمة Windows جاهزة (PyInstaller + pywebview) مع مثبّت |
| **ثلاث لغات** | واجهة عربية (RTL) وفرنسية وإنجليزية |

## البداية السريعة | Quick start

النموذج الأولي يعمل بـ Python فقط (مكتبة قياسية، دون أي تثبيت):

```bash
python prototype.py                  # وضع تفاعلي
python prototype.py "smartphone"
python prototype.py 8703             # البحث برمز التعريفة
python prototype.py "huil dolive"    # البحث الفرنسي
```

> **ملاحظة للترميز:** استخدم *Windows Terminal* مع `chcp 65001` لعرض العربية
> بشكل صحيح.

التطبيق الكامل (واجهة ويب + استيراد PDF/Excel):

```bash
pip install -r requirements.txt
# ثم شغّل السيرفر — راجع docs/GUIDE.md
```

## البنية التقنية | Stack

| الطبقة | التقنية |
| --- | --- |
| **API** | Python 3.11+ · **FastAPI** + Pydantic · OpenAPI |
| **قاعدة البيانات** | **SQLite** محلياً · **PostgreSQL 16 + pgvector** في الإنتاج |
| **استيراد البيانات** | pandas/openpyxl (Excel) · pdfplumber/Camelot (PDF) |
| **التوقيع** | Ed25519 (`cryptography`) لحزم تحديث التعريفة |
| **سطح المكتب** | pywebview + PyInstaller |
| **النشر** | Docker / docker-compose · VPS (Caddy) |

## المستودع | Repository layout

```
transexpert/
├── app/                 # التطبيق (FastAPI، الواجهة، سطح المكتب)
├── db/                  # مخطط قاعدة البيانات وسكربتات التوليد
├── deploy/              # نشر VPS، Cloudflare tunnel، Docker
├── docs/                # التوثيق الكامل (انظر أدناه)
├── installer/           # مثبّت Windows
├── saas-mvp/            # نموذج SaaS
├── scripts/  seed/      # أدوات وبيانات أولية
├── prototype.py         # النموذج المبدئي (stdlib فقط)
└── requirements.txt
```

## التوثيق | Documentation

| الملف | المحتوى |
| --- | --- |
| [`docs/GUIDE.md`](docs/GUIDE.md) | دليل المستخدم الكامل |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | المعمارية والقرارات التقنية |
| [`docs/DEV_GUIDE.md`](docs/DEV_GUIDE.md) | دليل المطوّر |
| [`docs/TECH_DOCS.md`](docs/TECH_DOCS.md) | المرجع التقني |
| [`docs/SECURITY.md`](docs/SECURITY.md) | الأمن وحماية المعطيات (Loi 18-07) |
| [`docs/UPDATES.md`](docs/UPDATES.md) | نظام التحديث الموقّع |
| [`docs/INSTALLER.md`](docs/INSTALLER.md) | بناء المثبّت |
| [`docs/COMMERCIAL.md`](docs/COMMERCIAL.md) | النموذج التجاري |
| [`docs/algeria.md`](docs/algeria.md) | مرجع التعريفة الجزائرية |

## الأمن | Security

- المفتاح الخاص لتوقيع التحديثات (`keys/vendor_private.pem`) **لا يُرفع أبداً**؛
  يُرفع المفتاح العام فقط (`app/keys/vendor_public.pem`).
- `.env`، قواعد البيانات المحلية (`*.sqlite3`, `*.db`) ومخرجات البناء مستثناة.
- كل عملية على التعريفة مسجّلة في سجل تدقيق قابل للمراجعة.

## الترخيص | License

**GNU General Public License v3.0** — انظر [LICENSE](LICENSE).
