# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec لـ Transit Cadet (نسخة سطح المكتب) | desktop build spec.

البناء: pyinstaller --noconfirm --clean TransitCadet.spec  →  dist/TransitCadet/
يبني نسخة --onedir (مجلّد): أسرع إقلاعًا وأودَع مع SmartScreen من --onefile.
نقطة الدخول app/desktop.py (نافذة pywebview + uvicorn مضمَّن).
"""
import os
from PyInstaller.utils.hooks import collect_submodules, collect_data_files

block_cipher = None

hiddenimports = (
    collect_submodules("uvicorn")          # العمّال/الحلقات/البروتوكولات تُحمَّل ديناميكيًّا
    + collect_submodules("anyio")
    + collect_submodules("app")             # app.main يُحمَّل بالاسم في uvicorn → احزم كلّ الحزمة
    + ["pdfplumber", "pdfminer.six", "rapidfuzz", "httpx", "cryptography",
       "uvicorn.logging", "uvicorn.loops.auto",
       "uvicorn.protocols.http.auto", "uvicorn.protocols.websockets.auto",
       "uvicorn.lifespan.on"]
)

# الموارد المحزومة (تُضاف فقط إن وُجدت كي لا يفشل البناء) | bundle data if present
_maybe = [
    ("db/schema_sqlite.sql", "db"),                     # يحتاجه update.py لبناء/دمج الإصدار
    ("app/static", "app/static"),                       # الواجهة RTL + الخطوط
    ("app/keys/vendor_public.pem", "app/keys"),         # مفتاح التحقّق من التحديثات (العامّ فقط)
    (".env.example", "."),                              # قالب bootstrap لأوّل تشغيل
    ("seed/transit-cadet-update-DZ-2024.tcu", "seed"),  # بذرة التعريفة الموقّعة (build.ps1 ينشئها)
    ("tariff_dz_2024.sqlite3", "."),                    # قاعدة التعريفة الحقيقية (تعمل دون اتّصال)
    ("tariff_demo.sqlite3", "."),                       # قاعدة العرض التجريبية (احتياط)
]
datas = [(src, dst) for src, dst in _maybe if os.path.exists(src)]
datas += collect_data_files("pdfplumber")

_icon = "installer/transit_cadet.ico"
_ver = "installer/version_info.txt"

a = Analysis(
    ["app/desktop.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    excludes=["tkinter", "torch", "sentence_transformers", "psycopg", "psycopg2"],
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="TransitCadet",
    console=False,                          # بلا نافذة سوداء | windowed
    icon=(_icon if os.path.exists(_icon) else None),
    version=(_ver if os.path.exists(_ver) else None),
)
coll = COLLECT(exe, a.binaries, a.zipfiles, a.datas, name="TransitCadet")
