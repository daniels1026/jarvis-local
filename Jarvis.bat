@echo off
rem Abre JARVIS con su interfaz gráfica (sin consola)
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo Jarvis no esta instalado todavia. Ejecuta primero Instalar.bat
    pause
    exit /b 1
)
call "%~dp0iniciar_ollama.bat"
start "" ".venv\Scripts\pythonw.exe" interfaz.py
