@echo off
rem Presta el cerebro de este PC (Ollama + tarjeta de video) a otros PCs de la casa.
rem Pide permiso de administrador SOLO para crear la regla del firewall (red local, perfil Privado).
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0modo_servidor.ps1" -Activar %*
pause
