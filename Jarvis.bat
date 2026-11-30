@echo off
rem Abre JARVIS con su interfaz gráfica (sin consola)
cd /d "%~dp0"
set OLLAMA_MODELS=%~dp0modelos\ollama
set HF_HOME=%~dp0modelos\huggingface
set OLLAMA_FLASH_ATTENTION=1
set OLLAMA_KV_CACHE_TYPE=q8_0
tasklist /fi "imagename eq ollama.exe" | find /i "ollama.exe" >nul || start "" /min "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" serve
start "" ".venv\Scripts\pythonw.exe" interfaz.py
