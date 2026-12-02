"""
Jarvis en el celular: sirve una página web por la red de la casa para usar Jarvis desde el navegador del celular.

- Chat, estado del reactor, botón para hablar con el micrófono del celular (Whisper del PC lo transcribe)
  y la respuesta de voz se reproduce en el celular.
- Protegido con un código (PIN) de 6 dígitos que se muestra en el PC. Una vez emparejado, el celular queda
  recordado (se puede desvincular desde Ajustes).
- Solo acepta conexiones de la red local (192.168.x.x, 10.x.x.x, 172.16-31.x.x). Nunca abras el puerto en el router.
- Usa HTTPS con un certificado propio (los navegadores solo dejan usar el micrófono en páginas seguras): la
  primera vez el celular avisa "la conexión no es privada"; hay que pulsar "Avanzado → Continuar".
"""

import asyncio
import ipaddress
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
import wave
from datetime import datetime, timedelta
from io import BytesIO

import numpy as np

import config
from config import CFG

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.environ.get("JARVIS_MOVIL") or os.path.join(BASE, "modelos", "movil")
RUTA_DISPOSITIVOS = os.path.join(CARPETA, "dispositivos.json")
CERT, LLAVE = os.path.join(CARPETA, "cert.pem"), os.path.join(CARPETA, "llave.pem")
PAGINA = os.path.join(BASE, "ui", "movil.html")
REGLA_FIREWALL = "Jarvis - celular (red local)"

# eventos del núcleo que le interesan al celular (los de animación del micrófono del PC no)
EVENTOS = {"estado", "usuario", "jarvis", "jarvis_inicio", "token", "jarvis_fin", "aviso", "sistema",
           "confirmar", "habla", "habla_fin", "herramienta", "agenda", "memoria", "camara"}

ESTADO = {"activo": False, "url": "", "pin": "", "error": ""}
_nucleo = None
_loop = None
_servidor = None
_clientes = set()              # colas asyncio de cada celular conectado
_audios = {}                   # id -> bytes WAV (las últimas respuestas habladas)
_turno_movil = {"activo": False, "desde": 0.0, "voz_pc": True}
_intentos = {}                 # ip -> [fallos, bloqueado_hasta]
_lock = threading.Lock()


# =============================================================================
# RED, CERTIFICADO Y DISPOSITIVOS
# =============================================================================
def ip_local():
    """IP de este PC en la red de la casa (la que usa para salir a internet)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))           # no envía nada: solo elige la interfaz
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def es_red_local(ip):
    try:
        d = ipaddress.ip_address((ip or "").split("%")[0])
        if d.version == 6 and d.ipv4_mapped:
            d = d.ipv4_mapped
        return d.is_private or d.is_loopback or d.is_link_local
    except ValueError:
        return False


def _asegurar_certificado(ip):
    """Crea (o renueva si cambió la IP) un certificado propio para HTTPS en la red local."""
    os.makedirs(CARPETA, exist_ok=True)
    marca = os.path.join(CARPETA, "cert_ip.txt")
    if os.path.exists(CERT) and os.path.exists(LLAVE):
        try:
            if open(marca, encoding="utf-8").read().strip() == ip:
                return
        except Exception:
            pass
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    llave = ec.generate_private_key(ec.SECP256R1())
    nombre = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Jarvis local")])
    alt = [x509.DNSName("localhost"), x509.DNSName(socket.gethostname()),
           x509.IPAddress(ipaddress.ip_address(ip)), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
    ahora = datetime.utcnow()
    cert = (x509.CertificateBuilder().subject_name(nombre).issuer_name(nombre).public_key(llave.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(ahora - timedelta(days=1))
            .not_valid_after(ahora + timedelta(days=825))
            .add_extension(x509.SubjectAlternativeName(alt), critical=False)
            .sign(llave, hashes.SHA256()))
    with open(LLAVE, "wb") as f:
        f.write(llave.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption()))
    with open(CERT, "wb") as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))
    with open(marca, "w", encoding="utf-8") as f:
        f.write(ip)


def _dispositivos():
    try:
        with open(RUTA_DISPOSITIVOS, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _guardar_dispositivos(d):
    os.makedirs(CARPETA, exist_ok=True)
    with open(RUTA_DISPOSITIVOS, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)


def token_valido(token):
    return bool(token) and token in _dispositivos()


def emparejar(pin, ip, nombre=""):
    """Comprueba el PIN (máx. 5 intentos fallidos por IP, luego 5 minutos bloqueado). Devuelve token o error."""
    with _lock:
        fallos, hasta = _intentos.get(ip, [0, 0])
        if time.time() < hasta:
            return None, "Demasiados intentos. Espera 5 minutos."
        if not ESTADO["pin"] or not secrets.compare_digest(str(pin).strip(), ESTADO["pin"]):
            fallos += 1
            _intentos[ip] = [0, time.time() + 300] if fallos >= 5 else [fallos, 0]
            return None, "Código incorrecto."
        _intentos.pop(ip, None)
        token = secrets.token_urlsafe(32)
        d = _dispositivos()
        d[token] = {"nombre": (nombre or "celular")[:60], "ip": ip, "desde": datetime.now().isoformat(timespec="minutes")}
        _guardar_dispositivos(d)
        ESTADO["pin"] = f"{secrets.randbelow(10**6):06d}"     # el PIN usado no sirve otra vez
        _emitir_pc()
        return token, ""


def desvincular_todos():
    _guardar_dispositivos({})
    return "Listo: ningún celular queda emparejado. Para volver a usarlo, ingresa el nuevo código."


def dispositivos():
    return [v for v in _dispositivos().values()]


def qr_svg(texto):
    try:
        import segno
        b = BytesIO()
        segno.make(texto, error="m").save(b, kind="svg", scale=5, dark="#33d6ff", light=None, border=2)
        return b.getvalue().decode("utf-8")
    except Exception:
        return ""


def _emitir_pc():
    if _nucleo is not None:
        import jarvis
        jarvis.emitir("movil", activo=ESTADO["activo"], url=ESTADO["url"], pin=ESTADO["pin"],
                      error=ESTADO["error"], dispositivos=len(_dispositivos()))


# =============================================================================
# FIREWALL (solo perfil Privado, con permiso de administrador que acepta el usuario)
# =============================================================================
def red_es_publica():
    """True si la red actual de Windows está marcada como Pública (el firewall bloquearía al celular)."""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "(Get-NetConnectionProfile | Select-Object -ExpandProperty NetworkCategory) -join ','"],
                           capture_output=True, text=True, timeout=15, creationflags=0x08000000)
        return "Public" in r.stdout and "Private" not in r.stdout
    except Exception:
        return False


def regla_existe(puerto):
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            f"Get-NetFirewallRule -DisplayName '{REGLA_FIREWALL}' -ErrorAction SilentlyContinue | "
                            f"Get-NetFirewallPortFilter | Select-Object -ExpandProperty LocalPort"],
                           capture_output=True, text=True, timeout=15, creationflags=0x08000000)
        return str(puerto) in r.stdout.split()
    except Exception:
        return False


def abrir_firewall(puerto, quitar=False):
    """Lanza movil_firewall.ps1 como administrador (Windows muestra el aviso UAC; el usuario lo acepta)."""
    script = os.path.join(BASE, "movil_firewall.ps1")
    args = f"-NoProfile -ExecutionPolicy Bypass -File \"{script}\" -Puerto {int(puerto)}" + (" -Quitar" if quitar else "")
    if os.environ.get("JARVIS_SIMULAR") == "1":
        return f"(simulado) powershell {args}"
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    f"Start-Process powershell -Verb RunAs -Wait -ArgumentList '{args.replace(chr(39), chr(39) * 2)}'"],
                   timeout=180, creationflags=0x08000000)
    return "ok"


# =============================================================================
# PUENTE CON EL NÚCLEO
# =============================================================================
def al_evento(tipo, datos):
    """Se suscribe a jarvis.emitir: reenvía los eventos a los celulares conectados."""
    if tipo not in EVENTOS:
        return
    if tipo == "jarvis_fin" and _turno_movil["activo"]:
        _turno_movil["activo"] = False
        _restaurar_voz_pc()
        texto = (datos.get("texto") or "").strip()
        if texto and CFG.get("movil_voz", True):
            threading.Thread(target=_voz_para_movil, args=(texto,), daemon=True).start()
    elif tipo == "estado" and datos.get("estado") == "esperando" and _turno_movil["activo"] \
            and time.time() - _turno_movil["desde"] > 3:
        _turno_movil["activo"] = False            # el turno terminó sin respuesta (rutina, error…)
        _restaurar_voz_pc()
    _difundir({"tipo": tipo, **datos})


def _difundir(ev):
    if _loop is None or not _clientes:
        return
    msg = json.dumps(ev, ensure_ascii=False)
    for q in list(_clientes):
        try:
            _loop.call_soon_threadsafe(_poner, q, msg)
        except RuntimeError:
            pass


def _poner(q, msg):
    if q.qsize() < 500:
        q.put_nowait(msg)


def _restaurar_voz_pc():
    if _nucleo is not None and hasattr(_nucleo, "voz"):
        _nucleo.voz.activa = _turno_movil["voz_pc"]


def _empezar_turno_movil():
    if _nucleo is None:
        return
    _nucleo.voz.detener()
    if not _turno_movil["activo"]:
        _turno_movil["voz_pc"] = _nucleo.voz.activa
    _turno_movil.update(activo=True, desde=time.time())
    if not CFG.get("movil_voz_en_pc", False):
        _nucleo.voz.activa = False                 # responde en el celular, no por los parlantes del PC


def sintetizar(texto):
    """Texto -> WAV (bytes) con la misma voz de Jarvis."""
    import jarvis
    voz = _nucleo.voz
    texto = jarvis.sin_muletillas(jarvis.limpiar(jarvis.sin_pseudollamadas(texto)))
    if not texto:
        return b""
    if hasattr(voz, "sintetizar"):
        a, sr = voz.sintetizar(texto)
    else:
        partes, sr = [], 22050
        for c in voz.voz.synthesize(texto, syn_config=voz.cfg):
            partes.append(c.audio_int16_array)
            sr = c.sample_rate
        a = np.concatenate(partes) if partes else np.zeros(0, np.int16)
    b = BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(sr))
        w.writeframes(np.asarray(a, dtype=np.int16).tobytes())
    return b.getvalue()


def _voz_para_movil(texto):
    try:
        wav = sintetizar(texto[:1500])
    except Exception as e:
        print(f"  [movil] voz: {e}")
        return
    if not wav:
        return
    aid = secrets.token_hex(8)
    _audios[aid] = wav
    for k in list(_audios)[:-8]:
        _audios.pop(k, None)
    _difundir({"tipo": "audio", "id": aid})


_whisper_propio = None


def decodificar(datos):
    """Cualquier audio (webm/opus, mp4/aac, ogg, wav…) -> float32 mono 16 kHz, con PyAV."""
    import av
    partes = []
    with av.open(BytesIO(datos)) as c:
        rs = av.AudioResampler(format="s16", layout="mono", rate=16000)
        for frame in c.decode(audio=0):
            partes += [f.to_ndarray().reshape(-1) for f in rs.resample(frame)]
        partes += [f.to_ndarray().reshape(-1) for f in rs.resample(None)]
    if not partes:
        return np.zeros(0, np.float32)
    return np.concatenate(partes).astype(np.float32) / 32768.0


def transcribir(datos):
    """Audio grabado en el celular (webm/opus, mp4/aac, wav…) -> texto, con el Whisper del PC."""
    audio = decodificar(datos)
    if audio.size < 16000 * 0.3:
        return ""
    oido = getattr(_nucleo, "oido", None)
    if oido is not None:
        return oido._transcribir_sin_verificar(audio.astype(np.float32), beam=5)
    global _whisper_propio
    if _whisper_propio is None:                    # el PC no tiene micrófono: Whisper propio, en CPU
        from faster_whisper import WhisperModel
        _whisper_propio = WhisperModel(CFG.get("modelo_whisper", "small"), device="cpu", compute_type="int8")
    segs, _ = _whisper_propio.transcribe(audio, language="es", beam_size=5, vad_filter=True)
    return " ".join(s.text for s in segs).strip()


# =============================================================================
# SERVIDOR WEB (starlette + uvicorn, HTTPS)
# =============================================================================
def _app():
    from starlette.applications import Starlette
    from starlette.middleware import Middleware
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.responses import FileResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
    from starlette.routing import Route

    class SoloRedLocal(BaseHTTPMiddleware):
        async def dispatch(self, request, call_next):
            ip = request.client.host if request.client else ""
            if not es_red_local(ip):
                return PlainTextResponse("Solo red local.", status_code=403)
            r = await call_next(request)
            r.headers["Cache-Control"] = "no-store"
            r.headers["X-Content-Type-Options"] = "nosniff"
            return r

    def _token(request):
        return request.headers.get("x-token") or request.query_params.get("token") or ""

    def _no_autorizado():
        return JSONResponse({"error": "no_autorizado"}, status_code=401)

    async def inicio(request):
        return FileResponse(PAGINA, media_type="text/html; charset=utf-8")

    async def api_emparejar(request):
        try:
            d = await request.json()
        except Exception:
            d = {}
        token, error = emparejar(d.get("pin", ""), request.client.host, d.get("nombre", ""))
        if not token:
            return JSONResponse({"error": error}, status_code=403)
        return JSONResponse({"token": token})

    async def api_estado(request):
        if not token_valido(_token(request)):
            return _no_autorizado()
        listo = _nucleo is not None and hasattr(_nucleo, "cerebro")
        return JSONResponse({"listo": listo, "trato": CFG.get("trato") or "señor"})

    async def api_eventos(request):
        if not token_valido(_token(request)):
            return _no_autorizado()
        q = asyncio.Queue()
        _clientes.add(q)

        async def flujo():
            try:
                yield "retry: 3000\n\n"
                while True:
                    try:
                        msg = await asyncio.wait_for(q.get(), timeout=20)
                        yield f"data: {msg}\n\n"
                    except asyncio.TimeoutError:
                        yield ": ping\n\n"           # mantiene viva la conexión
                    if await request.is_disconnected():
                        break
            finally:
                _clientes.discard(q)
        return StreamingResponse(flujo(), media_type="text/event-stream",
                                 headers={"X-Accel-Buffering": "no"})

    async def api_texto(request):
        if not token_valido(_token(request)):
            return _no_autorizado()
        d = await request.json()
        texto = (d.get("texto") or "").strip()[:4000]
        if texto and _nucleo is not None:
            _empezar_turno_movil()
            _nucleo.entradas.put(("texto", texto))
        return JSONResponse({"ok": bool(texto)})

    async def api_audio(request):
        if not token_valido(_token(request)):
            return _no_autorizado()
        datos = await request.body()
        if len(datos) > 15 * 2**20:
            return JSONResponse({"error": "Audio demasiado largo."}, status_code=413)
        try:
            texto = await asyncio.to_thread(transcribir, datos)
        except Exception as e:
            return JSONResponse({"error": f"No pude leer el audio ({str(e)[:80]})."}, status_code=400)
        if texto and _nucleo is not None:
            _empezar_turno_movil()
            _nucleo.entradas.put(("texto", texto))
        return JSONResponse({"texto": texto})

    async def api_confirmar(request):
        if not token_valido(_token(request)):
            return _no_autorizado()
        d = await request.json()
        if _nucleo is not None:
            _nucleo.responder_confirmacion(str(d.get("id")), bool(d.get("ok")))
        return JSONResponse({"ok": True})

    async def api_detener(request):
        if not token_valido(_token(request)):
            return _no_autorizado()
        if _nucleo is not None:
            _nucleo.voz.detener()
        return JSONResponse({"ok": True})

    async def api_voz(request):
        if not token_valido(_token(request)):
            return _no_autorizado()
        wav = _audios.get(request.path_params["aid"])
        if not wav:
            return Response(status_code=404)
        return Response(wav, media_type="audio/wav")

    rutas = [Route("/", inicio), Route("/api/emparejar", api_emparejar, methods=["POST"]),
             Route("/api/estado", api_estado), Route("/api/eventos", api_eventos),
             Route("/api/texto", api_texto, methods=["POST"]), Route("/api/audio", api_audio, methods=["POST"]),
             Route("/api/confirmar", api_confirmar, methods=["POST"]),
             Route("/api/detener", api_detener, methods=["POST"]), Route("/api/voz/{aid}", api_voz)]
    return Starlette(routes=rutas, middleware=[Middleware(SoloRedLocal)])


def iniciar(nucleo=None):
    """Arranca el servidor en un hilo. Devuelve ESTADO (url, pin)."""
    global _nucleo, _servidor
    _nucleo = nucleo if nucleo is not None else _nucleo
    if ESTADO["activo"]:
        return ESTADO
    import uvicorn
    puerto = int(CFG.get("movil_puerto", 8765))
    ip = ip_local()
    try:
        _asegurar_certificado(ip)
    except Exception as e:
        ESTADO["error"] = f"No pude crear el certificado: {e}"
        return ESTADO
    ESTADO.update(url=f"https://{ip}:{puerto}", pin=f"{secrets.randbelow(10**6):06d}", error="")
    cfg = uvicorn.Config(_app(), host="0.0.0.0", port=puerto, ssl_certfile=CERT, ssl_keyfile=LLAVE,
                         log_level="warning", access_log=False, timeout_graceful_shutdown=1)
    _servidor = uvicorn.Server(cfg)

    def correr():
        global _loop
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        _loop = loop
        try:
            loop.run_until_complete(_servidor.serve())
        except Exception as e:
            ESTADO["error"] = str(e)
        finally:
            ESTADO["activo"] = False
            _emitir_pc()
    threading.Thread(target=correr, daemon=True, name="movil").start()
    for _ in range(50):                            # esperar a que abra el puerto
        if _servidor.started or ESTADO["error"]:
            break
        time.sleep(0.1)
    ESTADO["activo"] = bool(_servidor.started)
    if not ESTADO["activo"] and not ESTADO["error"]:
        ESTADO["error"] = f"No pude abrir el puerto {puerto} (¿otro programa lo usa?)."
    print(f"  [movil] {'en ' + ESTADO['url'] if ESTADO['activo'] else ESTADO['error']}")
    _emitir_pc()
    return ESTADO


def detener():
    if _servidor is not None:
        _servidor.should_exit = True
    ESTADO["activo"] = False
    _emitir_pc()


if __name__ == "__main__":                         # prueba: python movil.py (sin núcleo, solo la página)
    print(iniciar())
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        detener()
        sys.exit(0)
