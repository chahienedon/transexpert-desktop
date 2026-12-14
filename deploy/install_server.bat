@echo off
REM ============================================================
REM  TRANSEXPERT - تثبيت الخادم (مرة واحدة) | one-time server setup
REM  1) ينشئ بيئة بايثون معزولة .venv
REM  2) يثبّت المتطلبات
REM  3) ينشئ اول مستخدم مدير
REM ============================================================
setlocal EnableDelayedExpansion
chcp 65001 >nul
title TRANSEXPERT - تثبيت الخادم
cd /d "%~dp0.."

echo(
echo ============================================================
echo   تثبيت خادم TRANSEXPERT
echo ============================================================
echo(

REM --- التحقق من بايثون | check Python ---
where python >nul 2>nul
if errorlevel 1 (
  echo [خطأ] بايثون غير مثبّت على هذا الجهاز.
  echo        ثبّت Python 3.10 أو أحدث من https://www.python.org/downloads/
  echo        وفعّل الخيار "Add python.exe to PATH" أثناء التثبيت، ثم أعد المحاولة.
  pause
  exit /b 1
)

echo [1/3] انشاء بيئة معزولة .venv ...
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  if errorlevel 1 ( echo [خطأ] فشل انشاء .venv & pause & exit /b 1 )
)

echo [2/3] تثبيت المتطلبات (قد يستغرق دقائق) ...
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt
if errorlevel 1 ( echo [خطأ] فشل تثبيت المتطلبات & pause & exit /b 1 )

echo(
echo [3/3] انشاء اول مستخدم مدير (سيُطلب بريد وكلمة مرور) ...
python deploy\create_admin.py

echo(
echo ============================================================
echo   تم التثبيت بنجاح.
echo   الخطوة التالية: deploy\setup_tunnel.bat  (لربط نطاقك)
echo   او لتجربة محلية الان: deploy\start_server.bat
echo ============================================================
pause
