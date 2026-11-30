@echo off
rem Instala JARVIS: doble clic aquí. Todo queda dentro de esta carpeta.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar.ps1" %*
pause
