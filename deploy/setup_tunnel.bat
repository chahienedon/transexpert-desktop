@echo off
REM ============================================================
REM  مشغّل اعداد النفق - يطلب صلاحيات المدير ثم يشغّل PowerShell
REM  Launches setup_tunnel.ps1 as Administrator (needed to
REM  install the cloudflared Windows service).
REM ============================================================
chcp 65001 >nul

REM اذا لم نكن مدير، اعد التشغيل بصلاحيات مدير | self-elevate
net session >nul 2>nul
if errorlevel 1 (
  echo يتطلب هذا الاعداد صلاحيات المدير. سيظهر طلب موافقة...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_tunnel.ps1"
echo.
pause
