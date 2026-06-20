@echo off
chcp 65001 >nul
title Transit Cadet - Serveur local
cd /d "D:\transit-cadet"
setlocal enabledelayedexpansion

REM ============================================================
REM  Transit Cadet - lanceur robuste
REM  Trouve le VRAI Python (pas le stub Microsoft Store) ou
REM  les dependances sont installees, puis demarre le serveur.
REM ============================================================

set "PYEXE="

REM --- 1) Installation Python connue (winget user-scope), en ignorant
REM        les copies internes de venv (...\Lib\venv\...) ---
for /f "delims=" %%I in ('dir /b /s "%LOCALAPPDATA%\Programs\Python\python.exe" 2^>nul') do (
    echo %%~fI | find /i "\Lib\" >nul || if not defined PYEXE set "PYEXE=%%~fI"
)

REM --- 2) Lanceur "py" si present ---
if not defined PYEXE (
    py -3 -c "import sys" >nul 2>nul && for /f "delims=" %%I in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do set "PYEXE=%%I"
)

REM --- 3) "python" du PATH, en EXCLUANT le stub WindowsApps ---
if not defined PYEXE (
    for /f "delims=" %%I in ('where python 2^>nul') do (
        echo %%~fI | find /i "\WindowsApps\" >nul || if not defined PYEXE set "PYEXE=%%~fI"
    )
)

if not defined PYEXE (
    echo.
    echo [ERREUR] Python introuvable.
    echo Installez Python 3.11+ depuis https://www.python.org/downloads/
    echo en cochant "Add python.exe to PATH", puis relancez ce fichier.
    echo.
    pause
    exit /b 1
)

echo ================================================================
echo   Transit Cadet  -  systeme de tarifs douaniers
echo   Python : !PYEXE!
echo ================================================================

REM --- Base : la vraie tarif DZ si elle existe, sinon la demo ---
if exist "D:\transit-cadet\tariff_dz_2024.sqlite3" (
    set "TARIFF_DB=D:\transit-cadet\tariff_dz_2024.sqlite3"
) else (
    set "TARIFF_DB=D:\transit-cadet\tariff_demo.sqlite3"
)
echo   Base   : !TARIFF_DB!
echo ================================================================

REM --- Verifier FastAPI / Uvicorn, installer si absents ---
"!PYEXE!" -c "import fastapi, uvicorn" >nul 2>nul
if errorlevel 1 (
    echo Installation des dependances ^(fastapi, uvicorn^)...
    "!PYEXE!" -m pip install --quiet -r requirements.txt
    if errorlevel 1 (
        echo [ERREUR] Echec d'installation des dependances ^(reseau ?^). Reessayez.
        pause
        exit /b 1
    )
)

REM --- Ouvrir le navigateur une fois le serveur pret ---
start "" cmd /c "timeout /t 5 >nul & start http://127.0.0.1:8000"

echo.
echo Ouverture de http://127.0.0.1:8000 dans votre navigateur...
echo Si la page est vide, patientez quelques secondes puis rafraichissez (F5).
echo Laissez cette fenetre OUVERTE pendant l'utilisation.
echo Pour arreter : fermez la fenetre ou Ctrl+C.
echo.
"!PYEXE!" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
