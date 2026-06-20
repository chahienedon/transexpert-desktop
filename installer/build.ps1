# خطّ بناء Transit Cadet | one-shot build pipeline (Windows)
# يُشغَّل من جذر المستودع:  powershell -ExecutionPolicy Bypass -File installer\build.ps1
# المتطلّبات: Python 3.12 حقيقي، Inno Setup 6، (اختياري) شهادة توقيع Authenticode.
$ErrorActionPreference = "Stop"

# Python الحقيقي (لا stub متجر مايكروسوفت) | the real Python, not the Store stub
$Py = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
if (-not (Test-Path $Py)) { throw "Python غير موجود في $Py — عدّل المسار." }

Write-Host "1/6  بيئة بناء معزولة | isolated build venv"
& $Py -m venv .build-venv
$V = ".\.build-venv\Scripts\python.exe"
& $V -m pip install --upgrade pip
& $V -m pip install -r requirements.txt pyinstaller pywebview

Write-Host "2/6  بذرة التعريفة الموقّعة (.tcu) | signed tariff seed"
# يفترض tariff_dz_2024.sqlite3 + المفتاح الخاصّ لدى الناشر
if (Test-Path "tariff_dz_2024.sqlite3") {
  & $V -m app.update build --src tariff_dz_2024.sqlite3 --code DZ-2024 `
      --private keys\vendor_private.pem --out seed
  & $V -m app.update verify seed\transit-cadet-update-DZ-2024.tcu
  if ($LASTEXITCODE -ne 0) { throw "فشل التحقّق من بذرة التعريفة" }
} else {
  Write-Host "   تحذير: لا تعريفة مصدر — يُبنى بلا بذرة (يطلب التطبيق تحميل تعريفة عند أوّل تشغيل)."
}

Write-Host "3/6  PyInstaller (--onedir)"
& .\.build-venv\Scripts\pyinstaller.exe --noconfirm --clean TransitCadet.spec

Write-Host "4/6  توقيع الـ exe (Authenticode) | sign the exe (optional)"
# أزِل التعليق بعد توفّر الشهادة:
# signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 `
#     /n "Transit Cadet" "dist\TransitCadet\TransitCadet.exe"

Write-Host "5/6  Inno Setup → المُثبِّت | build the installer"
$ISCC = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (Test-Path $ISCC) { & $ISCC installer\TransitCadet.iss }
else { Write-Host "   Inno Setup غير مثبَّت — ثبّته من https://jrsoftware.org/isdl.php" }

Write-Host "6/6  تمّ | done → Output\TransitCadet-Setup-0.1.0.exe"
