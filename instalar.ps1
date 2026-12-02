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
    [switch]$SinDiagnostico,    # no correr el diagnóstico al final
    [switch]$Cliente,           # usar el cerebro de OTRO PC de la casa (este PC no necesita tarjeta de video)
    [string]$Servidor = "",     # IP del PC servidor, ej: 192.168.1.156
    [switch]$Local,             # forzar cerebro propio (no preguntar)
    [switch]$ConImagenes,       # instalar la creación de imágenes aunque no haya tarjeta NVIDIA
    [switch]$SinImagenes        # no instalar la creación de imágenes (ahorra ~5 GB)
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

# ---- ¿cerebro propio o el de otro PC de la casa (modo cliente)? ----
if (-not $Cliente -and -not $Local -and -not $Servidor -and $vramMB -lt 4000) {
    Write-Host "`n    Este PC no tiene una tarjeta de video adecuada. Si en la casa hay otro PC con Jarvis en" -ForegroundColor Yellow
    Write-Host "    'modo servidor', este puede usar su cerebro (mucho más rápido)." -ForegroundColor Yellow
    $r = Read-Host "    ¿Usar el cerebro de otro PC de la casa? (s/n)"
    if ($r -match "^[sS]") { $Cliente = $true }
}
if ($Servidor) { $Cliente = $true }
$ollamaUrl = "http://127.0.0.1:11434"
if ($Cliente) {
    if (-not $Servidor) { $Servidor = Read-Host "    Escribe la IP del PC servidor (la muestra 'Activar modo servidor.bat', ej: 192.168.1.156)" }
    $ollamaUrl = if ($Servidor -match "^https?://") { $Servidor.TrimEnd("/") } else { "http://$($Servidor.Trim()):11434" }
    try { $tags = Invoke-RestMethod "$ollamaUrl/api/tags" -TimeoutSec 6 }
    catch { Falla "No pude conectar con $ollamaUrl. En el otro PC ejecuta 'Activar modo servidor.bat' y revisa que ambos estén en la misma red." }
    $hay = @($tags.models | ForEach-Object { $_.name })
    $llm = @("qwen3:14b", "qwen3:8b", "qwen3:4b", "qwen3:1.7b") | Where-Object { $hay -contains $_ } | Select-Object -First 1
    $vis = @($hay | Where-Object { $_ -like "qwen3-vl*instruct*" }) + @($hay | Where-Object { $_ -like "qwen3-vl*" }) | Select-Object -First 1
    $emb = $hay | Where-Object { $_ -like "*embedding*" } | Select-Object -First 1
    if (-not $llm) { Falla "El servidor no tiene ningún modelo qwen3. Instala Jarvis completo en ese PC primero." }
    if ($vis) { } else { $vis = "qwen3-vl:4b-instruct" }
    if ($emb) { $embed = $emb }
    if ($vramMB -lt 4000) { $whisper = "base" }
    $SinModelos = $true
    Bien "Modo cliente: el cerebro está en $ollamaUrl ($llm). Este PC solo pone la voz, el oído y tus archivos."
}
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
if ($Cliente) { Bien "Modo cliente: no hace falta Ollama en este PC" } else {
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
}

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

# creación de imágenes (PyTorch + diffusers, ~5 GB): por defecto solo con tarjeta NVIDIA de 6 GB o más
$imagenes = $ConImagenes -or ((-not $SinImagenes) -and $vramMB -ge 6000)
if ($imagenes) {
    Write-Host "    Instalando la creación de imágenes (PyTorch con CUDA y diffusers, varios GB)..."
    if ($vramMB -ge 4000) { & $vpy -m pip install -q torch --index-url https://download.pytorch.org/whl/cu128 }
    else { & $vpy -m pip install -q torch }
    & $vpy -m pip install -q diffusers transformers accelerate
    # Smart App Control de Windows 11 bloquea versiones muy nuevas de 'regex': usar una conocida
    & $vpy -m pip install -q "regex==2025.11.3"
    if ($LASTEXITCODE) { Aviso "No se pudo instalar la creación de imágenes; el resto de Jarvis funciona igual." }
    else { Bien "Creación de imágenes instalada (el modelo, ~2,5 GB, se descarga la primera vez que la uses)" }
} else { Aviso "Creación de imágenes no instalada (sin tarjeta NVIDIA de 6 GB). Actívala con: instalar.ps1 -ConImagenes" }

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
# modelos de "Hey Jarvis": a veces GitHub devuelve una página de error en vez del archivo -> verificar y reintentar
$oww = @"
import os, time, openwakeword
d = os.path.join(os.path.dirname(openwakeword.__file__), "resources", "models")
for intento in range(4):
    if os.path.isdir(d):
        for f in os.listdir(d):
            if os.path.getsize(os.path.join(d, f)) < 50000:
                os.remove(os.path.join(d, f))          # archivo dañado (página de error)
    ok = os.path.isdir(d) and os.path.exists(os.path.join(d, "hey_jarvis_v0.1.onnx")) and         all(os.path.getsize(os.path.join(d, f)) >= 50000 for f in os.listdir(d))
    if ok:
        print("    modelos de activación verificados")
        break
    openwakeword.utils.download_models(["hey_jarvis"])
    time.sleep(2)
else:
    print("    AVISO: no se pudo descargar 'Hey Jarvis'; Jarvis usará solo 'Jarvis' en español")
"@
$oww | & $vpy -
& $vpy -c "from faster_whisper import WhisperModel; WhisperModel('$whisper', device='cpu', compute_type='int8')"
Bien "Voz, activación y Whisper listos"

# -----------------------------------------------------------------------------
Paso "7/8  Configuración"
# -----------------------------------------------------------------------------
$dispositivo = if ($vramMB -ge 4000) { "auto" } else { "cpu" }
$modoCliente = if ($Cliente) { "True" } else { "False" }
$modeloImagen = if ($vramMB -ge 12000) { "stabilityai/sdxl-turbo" } else { "stabilityai/sd-turbo" }
$cfg = @"
import config
c = config.guardar({"modelo_imagen": "$modeloImagen", "modelo_llm": "$llm", "modelo_vision": "$vis", "modelo_embed": "$embed",
                    "modelo_whisper": "$whisper", "whisper_dispositivo": "$dispositivo", "contexto": $ctx,
                    "ollama_url": "$ollamaUrl", "modo_cliente": $modoCliente})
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
