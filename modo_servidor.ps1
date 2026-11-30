# =============================================================================
#  Modo servidor de J.A.R.V.I.S.: este PC presta su "cerebro" (Ollama + tarjeta de video)
#  a otros PCs de la casa que tengan Jarvis instalado en modo cliente.
#
#  Activar:     modo_servidor.ps1 -Activar   [-SoloIP 192.168.1.50]
#  Desactivar:  modo_servidor.ps1 -Desactivar
#
#  IMPORTANTE: Ollama no tiene contraseña. La regla del firewall solo permite la red local
#  (perfil Privado). NUNCA abras el puerto 11434 en el router ni lo expongas a internet.
# =============================================================================
param([switch]$Activar, [switch]$Desactivar, [string]$SoloIP = "", [switch]$SoloFirewall)

$ErrorActionPreference = "Stop"
$Regla = "Jarvis - cerebro (Ollama) red local"
$Puerto = 11434

function EsAdmin {
    ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
    ).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function IPsLocales {
    # solo adaptadores con puerta de enlace (la red de la casa); descarta VirtualBox, VPN sin ruta, etc.
    Get-NetIPConfiguration -ErrorAction SilentlyContinue |
        Where-Object { $_.IPv4DefaultGateway -and $_.IPv4Address } |
        ForEach-Object {
            $perfil = (Get-NetConnectionProfile -InterfaceIndex $_.InterfaceIndex -ErrorAction SilentlyContinue).NetworkCategory
            foreach ($a in $_.IPv4Address) {
                if ($a.IPAddress -notlike "169.254.*") {
                    [pscustomobject]@{ IP = $a.IPAddress; Adaptador = $_.InterfaceAlias; Perfil = "$perfil" }
                }
            }
        }
}

function ReiniciarOllama {
    Get-Process "ollama app", "ollama" -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep 2
    $exe = $null
    foreach ($c in "$PSScriptRoot\programas\Ollama\ollama.exe", "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe") {
        if (Test-Path $c) { $exe = $c; break }
    }
    if (-not $exe) { throw "No encontré ollama.exe" }
    # el proceso nuevo hereda las variables de usuario actualizadas
    foreach ($v in "OLLAMA_HOST", "OLLAMA_MODELS", "OLLAMA_FLASH_ATTENTION", "OLLAMA_KV_CACHE_TYPE") {
        $val = [Environment]::GetEnvironmentVariable($v, "User")
        if ($val) { Set-Item "env:$v" $val } else { Remove-Item "env:$v" -ErrorAction SilentlyContinue }
    }
    Start-Process $exe -ArgumentList "serve" -WindowStyle Hidden
    for ($i = 0; $i -lt 20; $i++) {
        try { Invoke-RestMethod "http://127.0.0.1:$Puerto/api/version" -TimeoutSec 2 | Out-Null; return } catch { Start-Sleep 1 }
    }
    throw "Ollama no volvió a arrancar"
}

# ---- la regla del firewall necesita permisos de administrador: se pide con UAC ----
if ($SoloFirewall) {
    if ($Activar) {
        Get-NetFirewallRule -DisplayName $Regla -ErrorAction SilentlyContinue | Remove-NetFirewallRule
        $remoto = if ($SoloIP) { $SoloIP } else { "LocalSubnet" }
        New-NetFirewallRule -DisplayName $Regla -Direction Inbound -Protocol TCP -LocalPort $Puerto `
            -Action Allow -Profile Private -RemoteAddress $remoto | Out-Null
    } else {
        Get-NetFirewallRule -DisplayName $Regla -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    }
    exit 0
}

function Firewall([string]$accion) {
    $args2 = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -SoloFirewall -$accion"
    if ($SoloIP) { $args2 += " -SoloIP $SoloIP" }
    if (EsAdmin) { & powershell $args2.Split(" ") }
    else {
        Write-Host "    Windows te pedirá permiso de administrador para la regla del firewall (acepta)." -ForegroundColor Yellow
        $p = Start-Process powershell -ArgumentList $args2 -Verb RunAs -Wait -PassThru
        if ($p.ExitCode -ne 0) { throw "No se pudo cambiar el firewall (¿rechazaste el permiso?)" }
    }
}

if ($Activar) {
    Write-Host "`n==> Activando modo servidor" -ForegroundColor Cyan
    $ips = @(IPsLocales)
    if (-not $ips) { throw "No encontré una conexión de red local." }
    $publicas = $ips | Where-Object { $_.Perfil -eq "Public" }
    if ($publicas) {
        Write-Host "    !! Tu red '$($publicas[0].Adaptador)' está marcada como PÚBLICA. La regla solo funciona en redes" -ForegroundColor Yellow
        Write-Host "       PRIVADAS: Configuración > Red e Internet > (tu red) > Tipo de perfil de red > Privada." -ForegroundColor Yellow
    }
    [Environment]::SetEnvironmentVariable("OLLAMA_HOST", "0.0.0.0:$Puerto", "User")
    Firewall "Activar"
    ReiniciarOllama
    Write-Host "    OK  Modo servidor activo." -ForegroundColor Green
    Write-Host "`n    En el PC de la otra persona, durante la instalación o en AJUSTES, escribe esta dirección:" -ForegroundColor Cyan
    foreach ($i in $ips) { Write-Host ("        {0}   ({1}, red {2})" -f $i.IP, $i.Adaptador, $i.Perfil) -ForegroundColor White }
    Write-Host "`n    Recuerda: este PC debe estar encendido. Ollama no tiene contraseña: NUNCA abras el puerto $Puerto en el router." -ForegroundColor Yellow
}
elseif ($Desactivar) {
    Write-Host "`n==> Desactivando modo servidor" -ForegroundColor Cyan
    [Environment]::SetEnvironmentVariable("OLLAMA_HOST", $null, "User")
    Firewall "Desactivar"
    ReiniciarOllama
    Write-Host "    OK  El cerebro vuelve a ser solo para este PC." -ForegroundColor Green
}
else {
    Write-Host "Uso: modo_servidor.ps1 -Activar [-SoloIP 192.168.1.50]  |  -Desactivar"
    Write-Host "IPs de este PC:"; IPsLocales | Format-Table -AutoSize
}
