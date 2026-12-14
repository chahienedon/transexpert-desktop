@echo off
REM TRANSEXPERT Cloud — تشغيل الخادم الحقيقي | run the real server
setlocal
chcp 65001 >nul
title TRANSEXPERT Cloud
cd /d "%~dp0"

where python >nul 2>nul || ( echo [خطأ] ثبّت Python 3.10+ من python.org ثم أعد المحاولة. & pause & exit /b 1 )

if not exist ".venv\Scripts\python.exe" (
  echo [+] انشاء بيئة معزولة وتثبيت المتطلبات ...
  python -m venv .venv
  call ".venv\Scripts\activate.bat"
  python -m pip install --upgrade pip >nul
  python -m pip install -r requirements.txt
) else (
  call ".venv\Scripts\activate.bat"
)

echo.
echo   TRANSEXPERT Cloud يعمل على http://127.0.0.1:8000
echo   افتح الرابط في متصفّحك. اترك هذه النافذة مفتوحة.
echo.
python server.py
pause
