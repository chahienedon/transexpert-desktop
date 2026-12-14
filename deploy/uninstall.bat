@echo off
REM ============================================================
REM  ازالة النشر: خدمة النفق + مهمة التشغيل التلقائي للخادم
REM  Removes the cloudflared service and the server autostart task.
REM  (لا يحذف بياناتك ولا التطبيق.)
REM ============================================================
chcp 65001 >nul

net session >nul 2>nul
if errorlevel 1 (
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)

set "CF=%~dp0cloudflared\cloudflared.exe"

echo ازالة خدمة النفق ...
if exist "%CF%" "%CF%" service uninstall

echo ازالة مهمة التشغيل التلقائي للخادم ...
schtasks /Delete /TN "TransexpertServer" /F 2>nul

echo(
echo تمت الازالة. لم يُحذف اي من بياناتك او ملفات التطبيق.
pause
