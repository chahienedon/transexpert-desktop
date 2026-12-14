@echo off
REM ============================================================
REM  تشغيل خادم TRANSEXPERT تلقائيًا عند بدء الجهاز
REM  Registers a scheduled task so the uvicorn server starts on logon.
REM  (نفق cloudflared يعمل كخدمة مستقلة تبدأ عند الاقلاع.)
REM ============================================================
chcp 65001 >nul

net session >nul 2>nul
if errorlevel 1 (
  echo يتطلب صلاحيات المدير. سيظهر طلب موافقة...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)

set "SVR=%~dp0start_server.bat"

schtasks /Create /TN "TransexpertServer" /TR "cmd /c start \"\" /min \"%SVR%\"" /SC ONLOGON /RL HIGHEST /F
if errorlevel 1 (
  echo [خطأ] فشل تسجيل المهمة.
  pause
  exit /b 1
)

echo(
echo تم تسجيل التشغيل التلقائي: سيبدأ الخادم عند تسجيل الدخول الى ويندوز.
echo لبدء الخادم الان دون اعادة تشغيل:
echo     schtasks /Run /TN "TransexpertServer"
echo(
choice /C YN /M "هل تريد تشغيل الخادم الان"
if errorlevel 2 goto :end
schtasks /Run /TN "TransexpertServer"
echo تم تشغيل الخادم في نافذة مصغّرة.
:end
echo(
pause
