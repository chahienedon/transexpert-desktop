# 📦 بناء مُثبِّت Transit Cadet لويندوز

ملفّات تحويل التطبيق إلى **مُثبِّت سطح مكتب** (`.exe`) لموظّفٍ غير تقنيّ.
المرجع الكامل والشرح: [`../docs/INSTALLER.md`](../docs/INSTALLER.md).

## الملفّات
| الملف | الدور |
|---|---|
| [`../app/desktop.py`](../app/desktop.py) | مُشغّل سطح المكتب: uvicorn على منفذ حرّ + نافذة pywebview + إعداد أوّل مدير. |
| [`../TransitCadet.spec`](../TransitCadet.spec) | وصفة PyInstaller (`--onedir`) لتجميع Python + التطبيق في مجلّد. |
| `TransitCadet.iss` | سكربت Inno Setup: مُثبِّت per-user إلى `%LOCALAPPDATA%` (بلا UAC). |
| `version_info.txt` | مورد نسخة الـ exe (CompanyName/FileVersion…). |
| `build.ps1` | خطّ بناء بنقرة: venv → بذرة `.tcu` → PyInstaller → توقيع → Inno. |
| `transit_cadet.ico` | **أضِفه أنت** (أيقونة 256×256). الـ spec يعمل بدونه (بلا أيقونة). |

## البناء السريع
```powershell
# من جذر المستودع
powershell -ExecutionPolicy Bypass -File installer\build.ps1
# الناتج: Output\TransitCadet-Setup-0.1.0.exe
```

## المتطلّبات
- Python 3.12 (حقيقي، لا stub المتجر).
- [Inno Setup 6](https://jrsoftware.org/isdl.php).
- (موصى به) شهادة توقيع **Authenticode EV** لتفادي حظر SmartScreen — انظر القسم 6 في `docs/INSTALLER.md`.

> 🔑 التوقيعان منفصلان: توقيع **المُثبِّت** (Authenticode، لويندوز) ≠ توقيع **حزم
> التحديث** (Ed25519، في `app/_signing.py`). المفتاح الخاصّ للتحديثات لا يُشحن أبدًا.
