@echo off
REM ============================================================
REM  TRANSEXPERT - تشغيل الخادم في وضع الانتاج | production server
REM  يربط uvicorn بـ 127.0.0.1:8000 (لا يُعرَض للشبكة مباشرة).
REM  نفق Cloudflare هو الذي ينشر المنصة على الانترنت بأمان.
REM ============================================================
setlocal
chcp 65001 >nul
title TRANSEXPERT Server (127.0.0.1:8000)

REM جذر المستودع = المجلد الاب لمجلد deploy
cd /d "%~dp0.."

REM --- اعدادات الانتاج | production hardening ---
set "PRODUCTION=1"
set "SECURITY_HEADERS=1"
set "ENABLE_DOCS=0"

REM --- اختيار بايثون: نفضّل البيئة المعزولة .venv ---
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"

echo.
echo   TRANSEXPERT يعمل الان على http://127.0.0.1:8000
echo   (سينشره نفق Cloudflare على نطاقك. اترك هذه النافذة مفتوحة.)
echo.

"%PY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1

echo.
echo [!] توقف الخادم. اضغط أي مفتاح للاغلاق.
pause >nul
