# =============================================================================
#  Jarvis en el celular: regla del firewall para el puerto de la página (solo red de la casa).
#
#  movil_firewall.ps1 -Puerto 8765          crea la regla (perfil Privado, solo la subred local)
#  movil_firewall.ps1 -Puerto 8765 -Quitar  la borra
#
#  Necesita permisos de administrador: Jarvis lo abre con el aviso de Windows (UAC) y tú lo aceptas.
#  NUNCA abras este puerto en el router ni lo expongas a internet.
# =============================================================================
param([int]$Puerto = 8765, [switch]$Quitar)

$Regla = "Jarvis - celular (red local)"
Get-NetFirewallRule -DisplayName $Regla -ErrorAction SilentlyContinue | Remove-NetFirewallRule
if ($Quitar) { Write-Host "Regla quitada."; exit 0 }
New-NetFirewallRule -DisplayName $Regla -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Puerto `
    -Profile Private -RemoteAddress LocalSubnet -Description "Pagina de Jarvis para el celular (solo red local)" | Out-Null
Write-Host "Regla creada: TCP $Puerto, perfil Privado, solo red local."
