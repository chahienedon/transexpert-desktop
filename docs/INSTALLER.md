# مُثبِّت ويندوز لـ Transit Cadet | Windows Installer Plan

> الجمهور: موظّف وكالة عبور غير تقنيّ، على جهاز **بلا Python**. الهدف: نقرة
> مزدوجة → نافذة تطبيق سطح مكتب، بلا نافذة `cmd` سوداء، بلا `D:\transit-cadet`،
> وبلا أن يمسح أيّ **تحديث تعريفة** بيانات العملاء.

**المعمارية الموصى بها:** `PyInstaller (--onedir)` + `pywebview` (نافذة) +
`Inno Setup` (تثبيت per-user) + توقيع `Authenticode`.

نستبدل بهذا المُثبِّت ملفَّ `Lancer_Transit_Cadet.bat` كلّيًّا: الـ `.bat`
الحاليّ يبحث عن Python حقيقي، يثبّت `requirements.txt` عبر الشبكة، ويشغّل
`uvicorn app.main:app` على منفذ `8000` ثابت ثم يفتح المتصفّح. كلّ هذه الافتراضات
(Python مثبَّت، شبكة، منفذ حرّ، مسار `D:\`) تسقط عند المستخدم النهائي.

---

## 1. ⚠️ شرط مسبق حرِج — فصل قاعدة التعريفة (قراءة) عن قاعدة بيانات الوكالة (كتابة)

> ✅ **تمّ التنفيذ.** هذا الفصل أصبح مُطبَّقًا في الكود: قاعدة التعريفة (`TARIFF_DB`،
> للقراءة) منفصلة عن قاعدة بيانات الوكالة (`AGENCY_DB`، للكتابة، في
> `app/config.py::agency_db_path` و`app/paths.py`). `get_conn` يتّصل بقاعدة الوكالة
> ويصِل التعريفة للقراءة (`ATTACH … AS tariff`). جداول `client/declaration/app_user`
> تعيش في قاعدة الوكالة فقط، فلا يمسّها تحديثُ التعريفة. الترقية من قاعدة مدمجة قديمة:
> `python -m scripts.migrate_split`. أُضيف أيضًا عزل الوكالات (`agency_id`). يبقى من هذا
> القسم *تثبيت* هذه القواعد في المثبّت (المسارات أدناه) — أمّا الفصل المنطقيّ فمكتمل.

### المشكلة الجوهرية (التي حُلّت)

سابقًا كان **كلّ شيء في ملفّ SQLite واحد**. التعريفة موسومة بـ `version_id` (الجداول
`tariff_version, tariff_item, duty_rate, preference_measure, restriction,
legal_note, rag_chunk …` — أنشئت من `db/schema_sqlite.sql`). أمّا بيانات
الوكالة الحسّاسة (PII) فتُنشأ **وقت التشغيل** في **نفس الملفّ**:

| الجدول | يُنشأ في | يحوي |
|---|---|---|
| `app_user` | `auth.ensure_users_table()` | حسابات + بصمات كلمات السرّ + بصمات الرموز |
| `client` | `declarations.ensure_tables()` | اسم، **NIF (الرقم الجبائي)**، عنوان، اتّصال |
| `declaration`, `declaration_line` | `declarations.ensure_tables()` | تصاريح العملاء + تفصيل الرسوم |
| `audit_log` | `db/schema_sqlite.sql` | أثر التدقيق |

سلسلة التحديث في `app/update.py` **لا تستبدل الملفّ** (هذا تصميم سليم: تعليق
الدالّة `apply_package` ينصّ صراحةً أنّ `client/declaration/app_user` *لا تُمسّ*).
لكن خطر المُثبِّت مختلف: لو وضعنا ملفّ القاعدة **داخل مجلّد البرنامج**
(`{app}` في Inno)، فإنّ أيّ **إعادة تثبيت/ترقية للتطبيق** ستدهس الملفّ وتمحو
العملاء. الفصل الماديّ يحمي من هذا السيناريو، لا من `apply_package`.

### القاعدة الذهبية (المعماريّة المستهدَفة)

ملفّان منفصلان، في موقعين بصلاحيّات مختلفة:

| | الملفّ | الموقع | الصلاحية | يُحدَّث بـ |
|---|---|---|---|---|
| **تعريفة (قراءة)** | `tariff_dz_2024.sqlite3` | `{app}\db\` داخل مجلّد البرنامج | للقراءة فقط (read-only) | `app/update.py apply` (يضيف `version_id` جديدًا) ثمّ إعادة تثبيت التطبيق |
| **وكالة (كتابة)** | `agency.sqlite3` | `%LOCALAPPDATA%\TransitCadet\data\` | قراءة/كتابة | لا يُلمس أبدًا من المُثبِّت |

> ملاحظة دقيقة وصادقة: اليوم `declaration.version_id` يشير إلى
> `tariff_version(id)`، و`declaration_line.tariff_item_id` يشير إلى
> `tariff_item(id)` — وكلاهما في **نفس الملفّ**. بعد الفصل يصبحان مرجعين
> **منطقيّين عبر حدّ ATTACH** (SQLite لا يفرض FK عبر قواعد مرفقة). هذا مقبول:
> الكود يقرأ هذه القيم ولا يعتمد على `PRAGMA foreign_key_check` بينها. نبقي
> `version_id` المخزَّن كـ **رقم الإصدار النشط لحظة إنشاء التصريح** (ثبات
> تاريخيّ مرغوب)، ونتجنّب أيّ FK مفروض يربط القاعدتين.

### خطوات التنفيذ الملموسة

**(أ) مسارات مشتقّة (انظر القسم 2):** ندخل وحدة `app/paths.py` جديدة تشتقّ:
- `TARIFF_DB = <program_dir>\db\tariff_dz_2024.sqlite3` (read-only)
- `AGENCY_DB = %LOCALAPPDATA%\TransitCadet\data\agency.sqlite3` (read/write)

**(ب) فتح التعريفة للقراءة فقط** — في `app/main.py`، الدالّة `get_conn()`
حاليًّا تفتح `DB_PATH` للكتابة وتفعّل WAL. نفصلها إلى اتّصالين:

```python
# قراءة فقط: قاعدة التعريفة (URI mode=ro يمنع أيّ كتابة عرضيّة)
def tariff_conn() -> sqlite3.Connection:
    uri = f"file:{TARIFF_DB.as_posix()}?mode=ro&immutable=1"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn

# قراءة/كتابة: قاعدة الوكالة، مع إرفاق التعريفة باسم tariff
def agency_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(AGENCY_DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("ATTACH DATABASE ? AS tariff", (TARIFF_DB.as_posix(),))
    return conn
```

**(ج) توجيه الاستعلامات:**
- مسارات القراءة فقط (`/search, /items, /calculate, /classify, /ask, /versions`)
  → `tariff_conn()`. لا تكتب شيئًا، فلا حاجة لـ WAL ولا لقفل ملفّ التعريفة.
- مسارات الكتابة (`/clients, /declarations, /auth/*, /upload`) → `agency_conn()`؛
  جداول التعريفة المرجعيّة تُقرأ عبر بادئة `tariff.` (مثلاً
  `SELECT … FROM tariff.tariff_item WHERE id=?`). تبقى `app_user, client,
  declaration, declaration_line, audit_log` في `agency.sqlite3`.

> تبسيط عمليّ للمرحلة الأولى: إن كان توجيه كلّ استعلام مكلفًا الآن، يمكن البدء
> بـ **اتّصال واحد على `agency.sqlite3` مع `ATTACH` للتعريفة read-only**، ثمّ
> تأهيل الاستعلامات تدريجيًّا ببادئة `tariff.`. المكسب الأمني (لا كتابة على ملفّ
> التعريفة) يتحقّق فور جعل إرفاق التعريفة `mode=ro`.

**(د) تفاعل هذا مع `app/update.py apply`:** أمر `apply` يعمل على **ملفّ
التعريفة فقط** (`--db <program_dir>\db\tariff_dz_2024.sqlite3`). بما أنّ الملفّ
read-only أثناء تشغيل التطبيق، يجب أن يُطبَّق التحديث **والتطبيق متوقّف** (أو في
نافذة صيانة): المُشغّل يُغلق `uvicorn`، يفكّ الإرفاق، يشغّل `apply_package`
(الذي يأخذ نسخة احتياطيّة عبر `backup_db` ثمّ يدمج تحت `version_id` جديد ذرّيًّا)،
ثمّ يُعيد التشغيل. **قاعدة الوكالة لا تُفتح إطلاقًا أثناء `apply`** — صفر خطر على
PII. هذا يحفظ الثوابت: العمود الفقري `tariff_version` يستقبل إصدارًا جديدًا بلا
تغيير كود، وكلّ صفّ يبقى موسومًا بمصدره.

---

## 2. إزالة المسار الثابت `D:\transit-cadet` — اشتقاق المسارات + bootstrap أوّل تشغيل

`app/config.py` يحسب `ROOT = Path(__file__).resolve().parent.parent` ويعلّق
كثيرًا على `ROOT / "tariff_demo.sqlite3"` و`ROOT / "license.tcl"`. تحت
PyInstaller `--onedir` يصبح `__file__` داخل المجلّد المؤقّت/المجمَّد، و**الكتابة
بجوار الـ exe ممنوعة** في تثبيت per-machine. الحلّ: مصدر حقيقة واحد للمسارات.

أنشئ `app/paths.py`:

```python
"""اشتقاق المسارات | path resolution (frozen-aware)."""
from __future__ import annotations
import os, sys
from pathlib import Path

def _frozen() -> bool:
    return bool(getattr(sys, "frozen", False))

def program_dir() -> Path:
    # مجلّد البرنامج (للقراءة): بجوار الـ exe عند التجميد، وإلا جذر المستودع
    if _frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent

def resource_dir() -> Path:
    # الموارد المحزومة (datas): _MEIPASS عند onefile، أو program_dir عند onedir
    return Path(getattr(sys, "_MEIPASS", program_dir()))

def user_data_dir() -> Path:
    base = Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    d = base / "TransitCadet"
    (d / "data").mkdir(parents=True, exist_ok=True)
    (d / "logs").mkdir(parents=True, exist_ok=True)
    return d

TARIFF_DB = program_dir() / "db" / "tariff_dz_2024.sqlite3"
AGENCY_DB = user_data_dir() / "data" / "agency.sqlite3"
DOTENV    = user_data_dir() / ".env"
LICENSE   = user_data_dir() / "license.tcl"
```

ثمّ في `app/config.py` اربط القيم بهذه الدوالّ بدل `ROOT`:
- `_load_dotenv(...)` يقرأ من `paths.DOTENV` (قابل للتعديل من المستخدم) قبل
  `ROOT / ".env"`.
- `LICENSE_FILE` افتراضيًّا `paths.LICENSE`.
- `VENDOR_PUBLIC_KEY` من `paths.resource_dir() / "app" / "keys" /
  "vendor_public.pem"` (مورد محزوم، read-only).
- `active_sqlite_path()` يُرجِع `paths.TARIFF_DB` بدل البحث في `ROOT`.

**bootstrap أوّل تشغيل** (دالّة `ensure_bootstrap()` تُستدعى من `desktop.py`
قبل رفع الخادم):
1. إن غاب `AGENCY_DB`: أنشئه وشغّل `auth.ensure_users_table(conn)` و
   `declarations.ensure_tables(conn)` (الجداول تُنشأ بـ `IF NOT EXISTS`، فآمن).
2. إن غاب `DOTENV`: انسخ `.env.example` المحزوم إليه (المستخدم يضيف
   `GEMINI_API_KEY` و`UPDATE_CHANNEL` لاحقًا عبر شاشة الإعدادات).
3. إن غاب `TARIFF_DB`: اعرض رسالة "ثبّت إصدار التعريفة" (يأتي عبر `.tcu` —
   انظر القسم 7)؛ التطبيق يعمل لكن `/search` يُرجع `503 لا يوجد إصدار تعريفة نشط`
   من `active_version_id()`.
4. إنشاء **أوّل admin** إن كان `app_user` فارغًا (شاشة في `desktop.py`، القسم 3).

> لا نشحن `tariff_dz_2024.sqlite3` *داخل* القاعدة الكاملة. نشحن **حزمة `.tcu`
> الموقّعة** للإصدار الأوّل ضمن الموارد، ونطبّقها وقت أوّل تشغيل عبر
> `update.apply_package(seed.tcu, TARIFF_DB)`. هكذا حتى البذرة الأولى تمرّ بنفس
> التحقّق الموقَّع (Ed25519 + SHA-256) ولا يوجد "حقيقة بلا مصدر".

---

## 3. مُشغّل سطح المكتب `app/desktop.py`

نافذة `pywebview` تستضيف الواجهة (`app/static/index.html` تُخدَم من جذر
FastAPI). نرفع `uvicorn` على **منفذ حرّ** (نطلب من النظام منفذًا عبر
`bind(("127.0.0.1", 0))`) بدل `8000` الثابت في الـ `.bat`. نستفتي `/api/info`
الموجود فعلاً في `app/main.py` كفحص جاهزيّة.

```python
"""مُشغّل سطح المكتب | desktop launcher (pywebview + embedded uvicorn)."""
from __future__ import annotations
import atexit, socket, threading, time, urllib.request, sys
import uvicorn, webview

from app import paths
from app.config import settings


def _free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))           # 0 = اطلب منفذًا حرًّا من النظام
    port = s.getsockname()[1]
    s.close()
    return port


def _wait_ready(base: str, timeout: float = 30.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(base + "/api/info", timeout=1) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.25)
    return False


class _Server:
    def __init__(self, port: int):
        cfg = uvicorn.Config("app.main:app", host="127.0.0.1", port=port,
                             log_level="warning", access_log=False)
        self.server = uvicorn.Server(cfg)
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def start(self): self.thread.start()
    def stop(self):
        self.server.should_exit = True
        self.thread.join(timeout=5)


def _ensure_first_run() -> bool:
    """يجهّز قاعدة الوكالة و.env؛ يُرجع True إن لزم إنشاء أوّل admin."""
    import sqlite3
    from app import auth, declarations
    paths.user_data_dir()                       # ينشئ data/ و logs/
    conn = sqlite3.connect(paths.AGENCY_DB)
    try:
        auth.ensure_users_table(conn)
        declarations.ensure_tables(conn)
        n = conn.execute("SELECT COUNT(*) FROM app_user").fetchone()[0]
    finally:
        conn.close()
    return n == 0


def _create_first_admin(email: str, password: str) -> None:
    import sqlite3
    from app import auth
    conn = sqlite3.connect(paths.AGENCY_DB)
    try:
        auth.create_user(conn, email, password, role="admin")
    finally:
        conn.close()


def main() -> None:
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    needs_admin = _ensure_first_run()

    srv = _Server(port)
    srv.start()
    atexit.register(srv.stop)                   # إغلاق نظيف للخادم عند الخروج
    if not _wait_ready(base):
        webview.create_window("Transit Cadet — خطأ بدء التشغيل",
                              html="<h2 dir='rtl'>تعذّر بدء الخادم المحلّي.</h2>")
        webview.start()
        return

    if needs_admin:
        # شاشة إنشاء أوّل مدير (admin) عند أوّل تشغيل
        api = _AdminSetupAPI(base)
        win = webview.create_window("Transit Cadet — إعداد أوّل مدير",
                                    html=_ADMIN_SETUP_HTML, js_api=api, width=560, height=520)
        api.window = win
        webview.start()
    else:
        webview.create_window("Transit Cadet — التعريفة الجمركية", base,
                              width=1280, height=860, min_size=(1024, 700))
        webview.start()                          # يحجب حتى يُغلق المستخدم النافذة → atexit


class _AdminSetupAPI:
    """جسر JS↔Python لشاشة إنشاء أوّل admin."""
    def __init__(self, base: str):
        self.base, self.window = base, None
    def create_admin(self, email: str, password: str) -> dict:
        if not email or len(password) < 8:
            return {"ok": False, "error": "بريد صالح وكلمة سرّ ≥ 8 محارف"}
        _create_first_admin(email, password)
        self.window.load_url(self.base)          # انتقل للواجهة الرئيسة
        return {"ok": True}


_ADMIN_SETUP_HTML = """
<!doctype html><html dir="rtl" lang="ar"><meta charset="utf-8">
<body style="font-family:system-ui;max-width:480px;margin:40px auto">
  <h2>مرحبًا بك في Transit Cadet</h2>
  <p>أنشئ حساب المدير الأوّل (admin):</p>
  <input id="email" type="email" placeholder="البريد الإلكتروني" style="width:100%;padding:8px;margin:6px 0">
  <input id="pw" type="password" placeholder="كلمة السرّ (≥ 8)" style="width:100%;padding:8px;margin:6px 0">
  <button onclick="go()" style="padding:10px 20px;margin-top:10px">إنشاء وبدء</button>
  <p id="err" style="color:#c00"></p>
  <script>
    async function go(){
      const r = await window.pywebview.api.create_admin(
        document.getElementById('email').value, document.getElementById('pw').value);
      if(!r.ok) document.getElementById('err').textContent = r.error;
    }
  </script>
</body></html>
"""


if __name__ == "__main__":
    main()
```

ملاحظات: `webview.start()` يحجب الخيط الرئيس؛ عند إغلاق النافذة يعود التنفيذ
ويُطلَق `atexit` فيُغلق `uvicorn` نظيفًا. لا نافذة `cmd` (نبني exe بوضع
windowed/noconsole في الـ `.spec`). المنفذ الحرّ يمنع تعارض "العنوان مستخدَم"
لو فتح المستخدم نسختين.

---

## 4. هيكل PyInstaller `.spec`

`--onedir` (مجلّد، لا `--onefile`) — أسرع إقلاعًا، وأودَع مع SmartScreen، ويسهّل
على Inno وضعه. أنشئ `TransitCadet.spec`:

```python
# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules, collect_data_files

block_cipher = None

hiddenimports = (
    collect_submodules("uvicorn")          # workers/loops/protocols تُحمَّل ديناميكيًّا
    + collect_submodules("anyio")
    + ["pdfplumber", "pdfminer.six", "rapidfuzz",
       "httpx", "cryptography",
       "uvicorn.logging", "uvicorn.loops.auto",
       "uvicorn.protocols.http.auto", "uvicorn.protocols.websockets.auto",
       "uvicorn.lifespan.on"]
)

datas = [
    ("db/schema_sqlite.sql", "db"),                        # يحتاجه update.py لبناء/دمج الإصدار
    ("app/static",           "app/static"),               # الواجهة RTL + الخطوط
    ("app/keys/vendor_public.pem", "app/keys"),           # مفتاح التحقّق من التحديثات
    (".env.example",         "."),                        # قالب bootstrap لأوّل تشغيل
    ("seed/transit-cadet-update-DZ-2024.tcu", "seed"),    # بذرة التعريفة الموقّعة (القسم 2)
] + collect_data_files("pdfplumber")

a = Analysis(
    ["app/desktop.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    excludes=["tkinter", "torch", "sentence_transformers",  # ثقيلة وغير مطلوبة للتشغيل
              "psycopg", "psycopg2"],                       # PostgreSQL غير مستخدَم في النسخة المحلّية
    cipher=block_cipher, noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="TransitCadet",
    console=False,                 # بلا نافذة سوداء
    icon="installer/transit_cadet.ico",
    version="installer/version_info.txt",   # FileVersion/CompanyName لـ Authenticode
)
coll = COLLECT(
    exe, a.binaries, a.zipfiles, a.datas,
    name="TransitCadet",           # → dist/TransitCadet/
)
```

> دقائق مهمّة: `pdfplumber/pdfminer.six` و`rapidfuzz` و`uvicorn` تُحمَّل بعض
> وحداتها ديناميكيًّا فتفوتها التحليل الساكن — لذا hidden-imports صريحة. نستبعد
> `torch/sentence_transformers/psycopg` لأنّ النسخة المحلّية تعمل بـ SQLite
> والبحث الضبابي (`rapidfuzz`)؛ التضمين الدلالي وPostgreSQL مساران اختياريّان لا
> يُحزَمان. نحزم `vendor_public.pem` فقط (المفتاح **العامّ**)؛ المفتاح الخاصّ
> يبقى لدى الناشر ولا يُشحن أبدًا.

---

## 5. هيكل Inno Setup `.iss`

تثبيت **per-user إلى `{localappdata}`** (لا يحتاج صلاحيّات مدير → أودَع مع
SmartScreen، ويتوافق مع موقع بيانات الوكالة في نفس الشجرة). أنشئ
`installer/TransitCadet.iss`:

```ini
#define AppName        "Transit Cadet"
#define AppVersion     "0.1.0"
#define AppPublisher   "Transit Cadet"
#define AppExe         "TransitCadet.exe"

[Setup]
AppId={{8E2A6C1F-2D5B-4C9A-9E13-TRANSITCADET01}}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\TransitCadet\app
DisableProgramGroupPage=yes
PrivilegesRequired=lowest             ; per-user، بلا UAC
OutputBaseFilename=TransitCadet-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=installer\transit_cadet.ico
SignTool=signtool                     ; يوقّع المُثبِّت نفسه (انظر القسم 6)

[Languages]
Name: "ar"; MessagesFile: "compiler:Languages\Arabic.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Files]
; ناتج PyInstaller --onedir بأكمله
Source: "dist\TransitCadet\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Transit Cadet"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\Transit Cadet";  Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "إنشاء اختصار على سطح المكتب"; Flags: unchecked

[Run]
Filename: "{app}\{#AppExe}"; Description: "تشغيل Transit Cadet"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; نحذف ملفّات البرنامج فقط؛ بيانات الوكالة في {localappdata}\TransitCadet\data تبقى
Type: filesandordirs; Name: "{app}"
```

> جوهري: `[Files]` تكتب إلى `{app}` (`…\TransitCadet\app`) فقط. بيانات الوكالة
> في `…\TransitCadet\data` **خارج** `{app}`، فلا تمسّها إعادة التثبيت ولا إلغاء
> التثبيت (لاحظ `[UninstallDelete]` يحذف `{app}` وحده). هذا يحقّق الفصل من
> القسم 1 على مستوى المُثبِّت.

---

## 6. توقيع Authenticode (يُفضّل EV) لتفادي SmartScreen

بلا توقيع، يعرض Windows "ناشر غير معروف" ويحجب SmartScreen التطبيق — كارثيّ مع
موظّف غير تقنيّ. وقّع **شيئين**: الـ exe الناتج عن PyInstaller، ثمّ المُثبِّت
الناتج عن Inno (Inno يستدعي `SignTool` تلقائيًّا عبر سطر `SignTool=` أعلاه).

شهادة **EV (Extended Validation)** على رمز/HSM تبني سمعة SmartScreen فورًا؛
شهادة OV العاديّة تحتاج وقتًا/تنزيلات لبناء السمعة.

أمر `signtool` (من Windows SDK)، توقيع + ختم زمنيّ RFC-3161:

```bat
signtool sign ^
  /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 ^
  /n "Transit Cadet" ^
  "dist\TransitCadet\TransitCadet.exe"

:: تحقّق
signtool verify /pa /v "dist\TransitCadet\TransitCadet.exe"
```

سجّل `signtool` في Inno (قائمة Tools → Configure Sign Tools)، باسم `signtool`
مطابقًا لسطر `SignTool=signtool`:

```
signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 /n "Transit Cadet" $f
```

> هذا توقيع **ثنائيّ التشغيل** ومنفصل تمامًا عن توقيع **حزم التحديث** (Ed25519
> في `app/_signing.py`): الأوّل يثبت أصالة المُثبِّت لويندوز/المستخدم؛ الثاني
> يثبت أصالة *محتوى التعريفة* للتطبيق. كلاهما مطلوب وكلاهما يحمي ثابتًا مختلفًا.

---

## 7. ربط قناة التحديث + فحص النسخة عند الإقلاع + زرّ "تحقّق من التحديثات"

البنية موجودة فعلاً: `settings.UPDATE_CHANNEL` (في `config.py`)، و
`update.check_channel(channel, db)` يقارن أحدث `version_code` بالنشط محليًّا، و
المسار `GET /admin/update/status` في `main.py` يُرجع `local` + `channel`
(يتطلّب `admin`).

**(أ) الإعداد:** شاشة الإعدادات (admin) تكتب `UPDATE_CHANNEL=<url>` إلى
`%LOCALAPPDATA%\TransitCadet\.env` — رابط `latest.json` يحوي
`{version_code, download_url, published_at}`.

**(ب) فحص عند الإقلاع:** بعد جاهزيّة الخادم في `desktop.py`، استدعِ بخيط خلفيّ
`update.check_channel(settings.UPDATE_CHANNEL, paths.TARIFF_DB)`؛ إن
`update_available` اعرض شارة "تحديث متاح" في الواجهة (banner). لا تنزّل تلقائيًّا
— القرار للـ admin (والترخيص قد يمنع، عبر بوّابة `_licensing_gate`).

**(ج) زرّ "تحقّق من التحديثات":** في `app/static/index.html`، زرّ في لوحة الـ
admin يستدعي `GET /admin/update/status` (بترويسة `X-API-Key`) ويعرض
`channel.latest` مقابل `local.active.code`. التطبيق الفعليّ للحزمة المنزَّلة يمرّ
بـ `update.apply_package` **والتطبيق متوقّف** (نافذة صيانة، القسم 1-د): المُشغّل
يُغلق الخادم، يطبّق، يُعيد التشغيل — حفاظًا على read-only لملفّ التعريفة وعلى
ذرّيّة التفعيل.

> هذا يصون الثوابت الأربعة: العمود الفقري `tariff_version` يستقبل الإصدار
> الجديد كصفّ جديد (لا تغيير كود)؛ كلّ صفّ يحمل صفحة مصدره عبر `.tcu`؛
> `check_key` يُنسخ حرفيًّا ضمن `_copy_table` ولا يُحسب؛ والأرقام تبقى في جداول
> القاعدة، يسردها الـ LLM ولا يولّدها.

---

## 8. خطّ بناء `build.ps1` + اختبار على جهاز نظيف

أنشئ `installer/build.ps1`:

```powershell
# خطّ بناء Transit Cadet | one-shot build pipeline
$ErrorActionPreference = "Stop"
$Py = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"  # Python حقيقي، لا stub المتجر

Write-Host "1/6  بيئة بناء معزولة"
& $Py -m venv .build-venv
& .\.build-venv\Scripts\python.exe -m pip install --upgrade pip
& .\.build-venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller pywebview

Write-Host "2/6  بذرة التعريفة الموقّعة (.tcu)"
# يفترض وجود tariff_dz_2024.sqlite3 ومفتاح خاصّ لدى الناشر
& .\.build-venv\Scripts\python.exe -m app.update build `
    --src tariff_dz_2024.sqlite3 --code DZ-2024 `
    --private keys\vendor_private.pem --out seed
& .\.build-venv\Scripts\python.exe -m app.update verify seed\transit-cadet-update-DZ-2024.tcu
if ($LASTEXITCODE -ne 0) { throw "فشل التحقّق من بذرة التعريفة" }

Write-Host "3/6  PyInstaller (--onedir)"
& .\.build-venv\Scripts\pyinstaller.exe --noconfirm --clean TransitCadet.spec

Write-Host "4/6  توقيع الـ exe (Authenticode)"
signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 `
    /n "Transit Cadet" "dist\TransitCadet\TransitCadet.exe"

Write-Host "5/6  Inno Setup (يوقّع المُثبِّت)"
& "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" installer\TransitCadet.iss

Write-Host "6/6  تمّ → Output\TransitCadet-Setup-0.1.0.exe"
```

**اختبار على جهاز نظيف (Windows Sandbox أو VM بلا Python):**

| # | خطوة | المتوقَّع |
|---|---|---|
| 1 | شغّل `TransitCadet-Setup-*.exe` | لا تحذير "ناشر غير معروف" (التوقيع يعمل) |
| 2 | ثبّت (per-user، بلا UAC) | يُنشأ `%LOCALAPPDATA%\TransitCadet\app` |
| 3 | شغّل من اختصار قائمة ابدأ | تفتح نافذة pywebview، **بلا** نافذة `cmd` |
| 4 | أوّل تشغيل | شاشة إنشاء أوّل admin → الواجهة RTL |
| 5 | تحقّق من المسارات | `…\TransitCadet\data\agency.sqlite3` موجود؛ التعريفة في `…\app\db\` |
| 6 | بحث `/search` | يعمل (إصدار التعريفة المبذور نشط) |
| 7 | أنشئ عميلًا + تصريحًا | يُكتبان في `agency.sqlite3` لا في ملفّ التعريفة |
| 8 | طبّق `.tcu` جديدًا ثمّ افتح | إصدار جديد نشط، **والعميل/التصريح باقيان** ← يثبت الفصل |
| 9 | أعد التثبيت فوق نفسه | بيانات الوكالة تبقى (Inno لا يمسّ `…\data`) |
| 10 | تأكّد أنّ ملفّ التعريفة read-only أثناء التشغيل | محاولة كتابة تفشل؛ `apply` يعمل فقط والخادم متوقّف |
| 11 | اقطع الشبكة وشغّل | يعمل دون اتّصال (لا تثبيت `pip` وقت التشغيل، عكس الـ `.bat`) |

---

### ملحق: ملفّات جديدة يستلزمها هذا المخطّط

| الملفّ | الغرض |
|---|---|
| `app/paths.py` | مصدر الحقيقة للمسارات (frozen-aware) — القسم 2 |
| `app/desktop.py` | مُشغّل pywebview + uvicorn مضمَّن — القسم 3 |
| `TransitCadet.spec` | وصفة PyInstaller — القسم 4 |
| `installer/TransitCadet.iss` | سكربت Inno Setup — القسم 5 |
| `installer/build.ps1` | خطّ البناء — القسم 8 |
| `installer/transit_cadet.ico`, `version_info.txt` | أيقونة + بيانات الإصدار للتوقيع |
| `seed/transit-cadet-update-DZ-2024.tcu` | بذرة التعريفة الموقّعة (مبنيّة من `app.update build`) |

وتعديلات على: `app/config.py` (ربط `paths`), `app/main.py` (`tariff_conn` read-only
+ `agency_conn` بـ ATTACH), `app/static/index.html` (شارة التحديث + زرّ admin).
