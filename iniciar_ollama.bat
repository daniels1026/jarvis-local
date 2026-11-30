@echo off
rem Prepara las rutas de JARVIS y arranca Ollama si no está corriendo (lo usan los demás .bat)
if not defined OLLAMA_MODELS set OLLAMA_MODELS=%~dp0modelos\ollama
if not defined HF_HOME set HF_HOME=%~dp0modelos\huggingface
set OLLAMA_FLASH_ATTENTION=1
set OLLAMA_KV_CACHE_TYPE=q8_0
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
set "OLLAMA_EXE="
if exist "%~dp0programas\Ollama\ollama.exe" set "OLLAMA_EXE=%~dp0programas\Ollama\ollama.exe"
if not defined OLLAMA_EXE if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA_EXE=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if not defined OLLAMA_EXE set "OLLAMA_EXE=ollama"
tasklist /fi "imagename eq ollama.exe" | find /i "ollama.exe" >nul || start "" /min "%OLLAMA_EXE%" serve
