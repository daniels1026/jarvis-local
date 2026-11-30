@echo off
rem Abre JARVIS con su interfaz gráfica (sin consola)
cd /d "%~dp0"
tasklist /fi "imagename eq ollama.exe" | find /i "ollama.exe" >nul || start "" /min "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" serve
start "" ".venv\Scripts\pythonw.exe" interfaz.py
