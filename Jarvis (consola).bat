@echo off
chcp 65001 >nul
title J.A.R.V.I.S.
cd /d "%~dp0"
set OLLAMA_MODELS=%~dp0modelos\ollama
set HF_HOME=%~dp0modelos\huggingface
set OLLAMA_FLASH_ATTENTION=1
set OLLAMA_KV_CACHE_TYPE=q8_0
set PYTHONIOENCODING=utf-8
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
rem Asegura que Ollama esté corriendo
tasklist /fi "imagename eq ollama.exe" | find /i "ollama.exe" >nul || start "" /min "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" serve
".venv\Scripts\python.exe" jarvis.py %*
pause
