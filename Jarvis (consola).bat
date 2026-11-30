@echo off
chcp 65001 >nul
title J.A.R.V.I.S.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Jarvis no esta instalado todavia. Ejecuta primero Instalar.bat
    pause
    exit /b 1
)
set PYTHONIOENCODING=utf-8
call "%~dp0iniciar_ollama.bat"
".venv\Scripts\python.exe" jarvis.py %*
pause
