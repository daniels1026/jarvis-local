# =============================================================================
#  Instalador de J.A.R.V.I.S. (asistente de IA 100% local)
#  Uso: doble clic en "Instalar.bat"  (o:  powershell -ExecutionPolicy Bypass -File instalar.ps1)
#
#  Todo se instala DENTRO de esta carpeta (modelos, Python del proyecto, voces, cachés),
#  así que pon la carpeta en el disco que tenga más espacio libre (se necesitan ~15 GB).
# =============================================================================
param(
    [switch]$SinModelos,        # no descargar modelos de Ollama (para pruebas)
    [switch]$SinAccesoDirecto,  # no crear el acceso directo del escritorio
    [switch]$SinDiagnostico     # no correr el diagnóstico al final
)

$ErrorActionPreference = "Stop"
$Raiz = $PSScriptRoot
Set-Location $Raiz
$Host.UI.RawUI.WindowTitle = "Instalando J.A.R.V.I.S."

function Paso($t)  { Write-Host "`n==> $t" -ForegroundColor Cyan }
function Bien($t)  { Write-Host "    OK  $t" -ForegroundColor Green }
function Aviso($t) { Write-Host "    !!  $t" -ForegroundColor Yellow }
function Falla($t) { Write-Host "`n    ERROR: $t" -ForegroundColor Red; Read-Host "Presiona Enter para salir"; exit 1 }

Write-Host @"

   J . A . R . V . I . S .   -   instalador
   Carpeta: $Raiz
"@ -ForegroundColor Cyan

# -----------------------------------------------------------------------------
Paso "1/8  Revisando tu PC"
# -----------------------------------------------------------------------------
$ramGB = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB)
$vramMB = 0; $gpu = "ninguna NVIDIA"
$smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if ($smi) {
    try {
        $linea = (& nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits | Select-Object -First 1)
        $partes = $linea -split ","
        $gpu = $partes[0].Trim(); $vramMB = [int]$partes[1].Trim()
    } catch { }
}
$unidad = (Get-Item $Raiz).PSDrive
$libreGB = [math]::Round($unidad.Free / 1GB)
Bien "RAM: $ramGB GB | Tarjeta de video: $gpu ($([math]::Round($vramMB/1024)) GB) | Libre en $($unidad.Name): $libreGB GB"
if ($libreGB -lt 15) { Aviso "Quedan menos de 15 GB libres en $($unidad.Name):. Puede no alcanzar para los modelos." }

# modelos según la tarjeta de video
if ($vramMB -ge 12000)     { $llm = "qwen3:14b"; $vis = "qwen3-vl:8b-instruct"; $whisper = "small"; $ctx = 12288 }
elseif ($vramMB -ge 7000)  { $llm = "qwen3:8b";  $vis = "qwen3-vl:4b-instruct"; $whisper = "small"; $ctx = 12288 }
elseif ($vramMB -ge 4000)  { $llm = "qwen3:4b";  $vis = "qwen3-vl:2b-instruct"; $whisper = "small"; $ctx = 8192 }
else {
    Aviso "Sin tarjeta NVIDIA con 4 GB o más: Jarvis funcionará, pero lento (todo en el procesador)."
    if ($ramGB -ge 16) { $llm = "qwen3:4b" } else { $llm = "qwen3:1.7b" }
    $vis = "qwen3-vl:2b-instruct"; $whisper = "base"; $ctx = 8192
}
$embed = "qwen3-embedding:0.6b"
Bien "Modelos elegidos: cerebro $llm, visión $vis, oído whisper-$whisper"

# rutas de descargas: todo dentro del proyecto (salvo que ya existan en otro lado)
$dirModelos = Join-Path $Raiz "modelos"
New-Item -ItemType Directory -Force "$dirModelos\huggingface", "$dirModelos\pip-cache", "$Raiz\programas", "$Raiz\voces" | Out-Null
$ollamaModels = [Environment]::GetEnvironmentVariable("OLLAMA_MODELS", "User")
if ($ollamaModels -and (Test-Path $ollamaModels)) {
    Bien "Reutilizando modelos de Ollama ya descargados en $ollamaModels"
} else {
    $ollamaModels = "$dirModelos\ollama"
    New-Item -ItemType Directory -Force $ollamaModels | Out-Null
    [Environment]::SetEnvironmentVariable("OLLAMA_MODELS", $ollamaModels, "User")
}
foreach ($par in @(@("OLLAMA_FLASH_ATTENTION", "1"), @("OLLAMA_KV_CACHE_TYPE", "q8_0"))) {
    [Environment]::SetEnvironmentVariable($par[0], $par[1], "User")
}
if (-not [Environment]::GetEnvironmentVariable("HF_HOME", "User")) {
    [Environment]::SetEnvironmentVariable("HF_HOME", "$dirModelos\huggingface", "User")
}
$env:OLLAMA_MODELS = $ollamaModels; $env:OLLAMA_FLASH_ATTENTION = "1"; $env:OLLAMA_KV_CACHE_TYPE = "q8_0"
# si ya hay cachés configuradas (otra instalación), se reutilizan para no descargar dos veces
$hf = [Environment]::GetEnvironmentVariable("HF_HOME", "User")
$env:HF_HOME = if ($hf -and (Test-Path $hf)) { $hf } else { "$dirModelos\huggingface" }
$pipc = [Environment]::GetEnvironmentVariable("PIP_CACHE_DIR", "User")
$env:PIP_CACHE_DIR = if ($pipc -and (Test-Path $pipc)) { $pipc } else { "$dirModelos\pip-cache" }
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"; $env:PYTHONIOENCODING = "utf-8"

# -----------------------------------------------------------------------------
Paso "2/8  Python"
# -----------------------------------------------------------------------------
$py = $null
foreach ($v in "3.13", "3.12", "3.11") {
    try { $p = (& py "-$v" -c "import sys; print(sys.executable)" 2>$null); if ($LASTEXITCODE -eq 0 -and $p) { $py = $p.Trim(); break } } catch { }
}
if (-not $py -and (Test-Path "$Raiz\programas\Python312\python.exe")) { $py = "$Raiz\programas\Python312\python.exe" }
if (-not $py) {
    Aviso "No encontré Python 3.11-3.13. Lo instalo dentro del proyecto (programas\Python312)..."
    winget install --id Python.Python.3.12 -e --silent --accept-source-agreements --accept-package-agreements --location "$Raiz\programas\Python312"
    $py = "$Raiz\programas\Python312\python.exe"
    if (-not (Test-Path $py)) { Falla "No se pudo instalar Python. Instálalo desde python.org (3.12) y vuelve a ejecutar." }
}
Bien "Python: $py"

# -----------------------------------------------------------------------------
Paso "3/8  Ollama (el motor que corre los modelos)"
# -----------------------------------------------------------------------------
$ollama = $null
foreach ($c in "$Raiz\programas\Ollama\ollama.exe", "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe") {
    if (Test-Path $c) { $ollama = $c; break }
}
if (-not $ollama) { $cmd = Get-Command ollama -ErrorAction SilentlyContinue; if ($cmd) { $ollama = $cmd.Source } }
if (-not $ollama) {
    Aviso "Instalando Ollama dentro del proyecto (programas\Ollama)..."
    winget install --id Ollama.Ollama -e --silent --accept-source-agreements --accept-package-agreements --location "$Raiz\programas\Ollama"
    foreach ($c in "$Raiz\programas\Ollama\ollama.exe", "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe") { if (Test-Path $c) { $ollama = $c; break } }
    if (-not $ollama) { Falla "No se pudo instalar Ollama. Descárgalo de ollama.com y vuelve a ejecutar." }
}
Bien "Ollama: $ollama"
function OllamaVivo { try { Invoke-RestMethod "http://127.0.0.1:11434/api/version" -TimeoutSec 3 | Out-Null; $true } catch { $false } }
if (-not (OllamaVivo)) {
    Start-Process $ollama -ArgumentList "serve" -WindowStyle Hidden
    for ($i = 0; $i -lt 20 -and -not (OllamaVivo); $i++) { Start-Sleep 1 }
}
if (-not (OllamaVivo)) { Falla "Ollama no arrancó." }
Bien "Ollama en marcha"

# -----------------------------------------------------------------------------
Paso "4/8  Entorno de Python y librerías (unos minutos)"
# -----------------------------------------------------------------------------
if (-not (Test-Path "$Raiz\.venv\Scripts\python.exe")) { & $py -m venv "$Raiz\.venv"; if ($LASTEXITCODE) { Falla "No se pudo crear el entorno .venv" } }
$vpy = "$Raiz\.venv\Scripts\python.exe"
& $vpy -m pip install --upgrade pip -q
$req = Get-Content "$Raiz\requirements.txt"
if ($vramMB -lt 4000) { $req = $req | Where-Object { $_ -notmatch "^nvidia-" } }   # sin NVIDIA no hace falta CUDA
$tmpReq = Join-Path $env:TEMP "jarvis_requirements.txt"; $req | Set-Content $tmpReq -Encoding UTF8
& $vpy -m pip install -r $tmpReq -q
if ($LASTEXITCODE) { Falla "Falló la instalación de librerías (revisa tu conexión a internet)." }
Bien "Librerías instaladas"

# -----------------------------------------------------------------------------
Paso "5/8  Modelos de IA (la primera vez tarda: son varios GB)"
# -----------------------------------------------------------------------------
if ($SinModelos) { Aviso "Omitido (-SinModelos)" } else {
    $yaHay = (& $ollama list) -join "`n"
    foreach ($m in $llm, $vis, $embed) {
        if ($yaHay -match [regex]::Escape($m)) { Bien "$m ya estaba" ; continue }
        Write-Host "    Descargando $m ..."
        & $ollama pull $m
        if ($LASTEXITCODE) { Falla "No se pudo descargar $m" }
    }
}

# -----------------------------------------------------------------------------
Paso "6/8  Voz en español, palabra de activación y oído"
# -----------------------------------------------------------------------------
if (-not (Test-Path "$Raiz\voces\es_MX-claude-high.onnx")) {
    & $vpy -m piper.download_voices es_MX-claude-high --data-dir "$Raiz\voces"
}
& $vpy -c "import openwakeword; openwakeword.utils.download_models(['hey_jarvis'])"
& $vpy -c "from faster_whisper import WhisperModel; WhisperModel('$whisper', device='cpu', compute_type='int8')"
Bien "Voz, activación y Whisper listos"

# -----------------------------------------------------------------------------
Paso "7/8  Configuración"
# -----------------------------------------------------------------------------
$dispositivo = if ($vramMB -ge 4000) { "auto" } else { "cpu" }
$cfg = @"
import config
c = config.guardar({"modelo_llm": "$llm", "modelo_vision": "$vis", "modelo_embed": "$embed",
                    "modelo_whisper": "$whisper", "whisper_dispositivo": "$dispositivo", "contexto": $ctx})
print("    config.json listo (nombre y trato se piden al abrir Jarvis)")
"@
$cfg | & $vpy -
if (-not $SinAccesoDirecto) {
    $esc = [Environment]::GetFolderPath("Desktop")
    $sh = New-Object -ComObject WScript.Shell
    $lnk = $sh.CreateShortcut("$esc\Jarvis.lnk")
    $lnk.TargetPath = "$Raiz\Jarvis.bat"; $lnk.WorkingDirectory = $Raiz; $lnk.WindowStyle = 7
    $lnk.IconLocation = "$Raiz\.venv\Scripts\pythonw.exe,0"; $lnk.Description = "J.A.R.V.I.S."
    $lnk.Save()
    Bien "Acceso directo 'Jarvis' creado en el escritorio"
}

# -----------------------------------------------------------------------------
Paso "8/8  Diagnóstico"
# -----------------------------------------------------------------------------
if ($SinDiagnostico) { Aviso "Omitido (-SinDiagnostico)" } else { & $vpy "$Raiz\jarvis.py" --doctor }

Write-Host "`n   Listo. Abre Jarvis con el acceso directo del escritorio (o Jarvis.bat)." -ForegroundColor Green
Write-Host "   La primera vez te preguntará tu nombre y cómo quieres que te llame.`n" -ForegroundColor Green
