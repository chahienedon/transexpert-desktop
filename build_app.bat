@echo off
title Transit Cadet - Build
cd /d "%~dp0"

REM ============================================================
REM  Transit Cadet - standalone portable build (PyInstaller)
REM  Output: dist\TransitCadet\TransitCadet.exe (no dependencies)
REM          Output\TransitCadet-Portable-0.1.0.zip
REM          Output\TransitCadet-Setup-0.1.0.exe (WinRAR/Inno if present)
REM  All output is written to build.log
REM ============================================================

if "%~1"=="_run" goto :run

echo Building Transit Cadet... (this can take several minutes)
echo Progress is logged to: "%~dp0build.log"
call "%~f0" _run > "%~dp0build.log" 2>&1
echo.
echo ============== Done. Last log lines: ==============
powershell -NoProfile -Command "Get-Content -LiteralPath '%~dp0build.log' -Tail 25"
echo.
pause
exit /b

:run
setlocal enabledelayedexpansion
echo === BUILD START %DATE% %TIME% ===

REM --- 1) Find the real Python (skip Microsoft Store stub) ---
set "PYEXE="
for /f "delims=" %%I in ('dir /b /s "%LOCALAPPDATA%\Programs\Python\python.exe" 2^>nul') do (
    echo %%~fI | find /i "\Lib\" >nul || if not defined PYEXE set "PYEXE=%%~fI"
)
if not defined PYEXE (
    py -3 -c "import sys" >nul 2>nul && for /f "delims=" %%I in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do set "PYEXE=%%I"
)
if not defined PYEXE (
    for /f "delims=" %%I in ('where python 2^>nul') do (
        echo %%~fI | find /i "\WindowsApps\" >nul || if not defined PYEXE set "PYEXE=%%~fI"
    )
)
if not defined PYEXE (
    echo RESULT:FAIL Python not found. Install Python 3.11+ from python.org
    exit /b 1
)
echo PYTHON: !PYEXE!

REM --- 2) Isolated build venv ---
echo STEP:VENV
if not exist ".build-venv\Scripts\python.exe" (
    "!PYEXE!" -m venv .build-venv
    if errorlevel 1 echo RESULT:FAIL venv creation failed
    if errorlevel 1 exit /b 1
)
set "V=%~dp0.build-venv\Scripts\python.exe"

REM --- 3) Requirements + packaging tools ---
echo STEP:PIP
"!V!" -m pip install --upgrade pip
"!V!" -m pip install -r requirements.txt pyinstaller pywebview
if errorlevel 1 echo RESULT:FAIL pip install failed (check internet)
if errorlevel 1 exit /b 1

REM --- 4) PyInstaller (--onedir) ---
echo STEP:PYINSTALLER
"%~dp0.build-venv\Scripts\pyinstaller.exe" --noconfirm --clean TransitCadet.spec
if errorlevel 1 echo RESULT:FAIL pyinstaller failed
if errorlevel 1 exit /b 1
if not exist "dist\TransitCadet\TransitCadet.exe" echo RESULT:FAIL TransitCadet.exe not produced
if not exist "dist\TransitCadet\TransitCadet.exe" exit /b 1

REM --- 5) Ensure tariff DB next to program (safety) ---
echo STEP:BUNDLE_DB
if exist "dist\TransitCadet\_internal" if exist "tariff_dz_2024.sqlite3" copy /y "tariff_dz_2024.sqlite3" "dist\TransitCadet\_internal\" >nul
if exist "tariff_dz_2024.sqlite3" copy /y "tariff_dz_2024.sqlite3" "dist\TransitCadet\" >nul

REM --- 6) Portable ZIP ---
echo STEP:ZIP
if not exist "Output" mkdir "Output"
powershell -NoProfile -Command "Compress-Archive -Path 'dist\TransitCadet\*' -DestinationPath 'Output\TransitCadet-Portable-0.1.0.zip' -Force"
if exist "Output\TransitCadet-Portable-0.1.0.zip" (echo ZIP:OK) else (echo ZIP:FAIL)

REM --- 7) Inno Setup installer if present ---
echo STEP:INNO
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "!ISCC!" ("!ISCC!" installer\TransitCadet.iss) else (echo INNO:MISSING)

REM --- 8) Self-extracting installer via WinRAR if present ---
echo STEP:SFX
set "RAR="
if exist "%ProgramFiles%\WinRAR\WinRAR.exe" set "RAR=%ProgramFiles%\WinRAR\WinRAR.exe"
if not defined RAR if exist "%ProgramFiles(x86)%\WinRAR\WinRAR.exe" set "RAR=%ProgramFiles(x86)%\WinRAR\WinRAR.exe"
if defined RAR (
    pushd "dist\TransitCadet"
    "!RAR!" a -r -ep1 -sfx -z"%~dp0installer\sfx_config.txt" "%~dp0Output\TransitCadet-Setup-0.1.0.exe" "*"
    popd
    if exist "Output\TransitCadet-Setup-0.1.0.exe" (echo SFX:OK) else (echo SFX:FAIL)
) else (
    echo SFX:MISSING WinRAR not found
)

echo RESULT:OK
echo === BUILD END %DATE% %TIME% ===
exit /b 0
