@echo off
rem Deja de prestar el cerebro de este PC: quita la regla del firewall y vuelve a escuchar solo en este PC.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0modo_servidor.ps1" -Desactivar
pause
