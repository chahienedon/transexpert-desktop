@echo off
REM ============================================================
REM  تشغيل النفق يدويًا (بديل عن الخدمة) | run the tunnel manually
REM  استخدمه فقط اذا لم تُثبَّت خدمة cloudflared، او للتجربة.
REM  اترك النافذة مفتوحة طوال عمل المنصة.
REM ============================================================
setlocal
chcp 65001 >nul
title TRANSEXPERT Cloudflare Tunnel
set "CF=%~dp0cloudflared\cloudflared.exe"
set "CFG=%~dp0cloudflared\config.yml"

if not exist "%CF%"  ( echo [خطأ] cloudflared غير موجود. شغّل setup_tunnel.bat اولًا. & pause & exit /b 1 )
if not exist "%CFG%" ( echo [خطأ] config.yml غير موجود. شغّل setup_tunnel.bat اولًا. & pause & exit /b 1 )

echo تشغيل النفق ... (اتركه مفتوحًا)
"%CF%" --config "%CFG%" tunnel run
pause
