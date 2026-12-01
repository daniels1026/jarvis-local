"""
Herramientas de JARVIS: lo que puede HACER en el PC.

Para agregar una herramienta nueva basta con escribir una función y ponerle
el decorador @herramienta(...). El modelo la verá automáticamente.
"""

import ctypes
import json
import re
import os
import subprocess
import threading
import time
import unicodedata
import urllib.parse
import webbrowser
from datetime import datetime
from difflib import SequenceMatcher

import psutil

SIMULAR = os.environ.get("JARVIS_SIMULAR") == "1"   # para pruebas: no apaga/cierra nada de verdad

HERRAMIENTAS = {}   # nombre -> (función, esquema)
_avisar = print     # jarvis.py lo reemplaza por la voz (para recordatorios)
_memoria = None     # jarvis.py inyecta el objeto Memoria
_biblioteca = None  # jarvis.py inyecta la Biblioteca de documentos
_confirmar = lambda texto: False   # jarvis.py inyecta cómo pedir confirmación (ventana / voz / consola)
_emitir = lambda tipo, **datos: None  # jarvis.py inyecta su bus de eventos (para la interfaz)

# Rutas que JARVIS nunca lee ni abre: credenciales, claves, contraseñas guardadas del navegador.
_RUTAS_PROHIBIDAS = re.compile(
    r"[\\/](\.ssh|\.aws|\.azure|\.gnupg|\.claude|\.docker|\.kube)([\\/]|$)|"
    r"(^|[\\/])\.env(\.|$)|id_rsa|id_ed25519|\.pem$|\.key$|\.pfx$|\.kdbx$|credentials|"
    r"mcp\.local\.json|Login Data|Cookies|Local State|Web Data|key\d\.db|logins\.json|"
    r"[\\/]Microsoft[\\/](Credentials|Protect)", re.I)


def ruta_prohibida(ruta):
    """True si la ruta apunta a credenciales o datos de acceso (ideas de ethanplusai/adewaskar jarvis)."""
    try:
        r = os.path.abspath(str(ruta))
    except Exception:
        r = str(ruta)
    return bool(_RUTAS_PROHIBIDAS.search(r))


_MSG_PROHIBIDA = ("Esa ruta contiene credenciales o datos de acceso y JARVIS no la abre por seguridad. "
                  "Si el usuario realmente lo necesita, que la abra él mismo.")


def configurar(avisar=None, memoria=None, biblioteca=None, confirmar=None, emitir=None):
    global _avisar, _memoria, _biblioteca, _confirmar, _emitir
    if emitir:
        _emitir = emitir
    if avisar:
        _avisar = avisar
    if memoria:
        _memoria = memoria
    if biblioteca:
        _biblioteca = biblioteca
    if confirmar:
        _confirmar = confirmar


def herramienta(descripcion, **params):
    """params: nombre=("tipo", "descripción", obligatorio[, [enum]])"""
    def deco(fn):
        props, req = {}, []
        for nombre, spec in params.items():
            tipo, desc, obligatorio = spec[:3]
            props[nombre] = {"type": tipo, "description": desc}
            if len(spec) > 3:
                props[nombre]["enum"] = spec[3]
            if obligatorio:
                req.append(nombre)
        HERRAMIENTAS[fn.__name__] = (fn, {
            "type": "function",
            "function": {"name": fn.__name__, "description": descripcion,
                         "parameters": {"type": "object", "properties": props, "required": req}}})
        return fn
    return deco


def esquemas():
    return [e for _, e in HERRAMIENTAS.values()]


def registrar_externa(nombre, descripcion, parametros, fn):
    """Registra una herramienta que viene de fuera (servidores MCP) con su esquema JSON tal cual."""
    HERRAMIENTAS[nombre] = (fn, {"type": "function",
                                 "function": {"name": nombre, "description": descripcion,
                                              "parameters": parametros}})


def ejecutar(nombre, args):
    if nombre not in HERRAMIENTAS:
        return f"Error: no existe la herramienta {nombre}."
    if isinstance(args, str):
        try:
            args = json.loads(args or "{}")
        except Exception:
            args = {}
    try:
        return str(HERRAMIENTAS[nombre][0](**(args or {})))
    except TypeError as e:
        return f"Error en los parámetros: {e}"
    except Exception as e:
        return f"Error al ejecutar {nombre}: {e}"


def _norm(t):
    t = unicodedata.normalize("NFD", str(t).lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn").strip()


def _parecido(a, b):
    a, b = _norm(a), _norm(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if a in b or b in a:
        return 0.9 - abs(len(a) - len(b)) / 200
    return SequenceMatcher(None, a, b).ratio()


# =============================================================================
# APLICACIONES
# =============================================================================
_APPS = None
_APPS_LOCK = threading.Lock()

# nombres que la gente dice -> nombre en el menú inicio
_ALIAS = {
    "navegador": "chrome", "google": "chrome", "internet": "chrome",
    "word": "word", "excel": "excel", "powerpoint": "powerpoint",
    "archivos": "explorador de archivos", "explorador": "explorador de archivos",
    "configuracion": "configuración", "ajustes": "configuración",
    "calculadora": "calculadora", "notas": "bloc de notas", "bloc de notas": "bloc de notas",
    "administrador de tareas": "administrador de tareas", "steam": "steam",
}


def _cargar_apps():
    global _APPS
    with _APPS_LOCK:
        if _APPS is not None:
            return _APPS
        cmd = ["powershell", "-NoProfile", "-Command",
               "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"]
        try:
            out = subprocess.run(cmd, capture_output=True, timeout=30,
                                 creationflags=subprocess.CREATE_NO_WINDOW).stdout.decode("utf-8", "ignore")
            data = json.loads(out)
            _APPS = [(a["Name"], a["AppID"]) for a in (data if isinstance(data, list) else [data])]
        except Exception:
            _APPS = []
        return _APPS


def precargar_apps():
    threading.Thread(target=_cargar_apps, daemon=True).start()


@herramienta("Abre un programa, aplicación o juego instalado en el PC (Spotify, Chrome, Discord, Word, "
             "Steam, calculadora, un juego, etc.).",
             nombre=("string", "Nombre del programa tal como lo dijo el usuario", True))
def abrir_aplicacion(nombre):
    objetivo = _ALIAS.get(_norm(nombre), nombre)
    apps = _cargar_apps()
    # descartar desinstaladores/manuales
    malos = ("desinstal", "uninstall", "manual", "readme", "help", "ayuda", "faq", "license")
    apps = [a for a in apps if not any(m in _norm(a[0]) for m in malos)]
    if not apps:
        return "No pude leer la lista de aplicaciones."
    mejor = max(apps, key=lambda a: _parecido(objetivo, a[0]))
    puntaje = _parecido(objetivo, mejor[0])
    if puntaje < 0.6:
        parecidas = sorted(apps, key=lambda a: _parecido(objetivo, a[0]), reverse=True)[:3]
        return (f"No encontré '{nombre}' instalado. Lo más parecido: "
                + ", ".join(p[0] for p in parecidas) + ".")
    nombre_app, app_id = mejor
    if SIMULAR:
        return f"[simulado] Abriendo {nombre_app}."
    if app_id.startswith(("http", "steam://")) or os.path.exists(app_id):
        os.startfile(app_id)
    else:
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app_id}"])
    return f"Abriendo {nombre_app}."


_PROTEGIDOS = {"explorer", "svchost", "csrss", "winlogon", "lsass", "services", "system", "smss",
               "wininit", "dwm", "python", "pythonw", "ollama", "ollama app", "claude"}


def _ventanas():
    """[(pid, título)] de las ventanas visibles."""
    from ctypes import wintypes
    u32, res = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        if u32.IsWindowVisible(hwnd):
            n = u32.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                u32.GetWindowTextW(hwnd, buf, n + 1)
                pid = wintypes.DWORD()
                u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                res.append((pid.value, buf.value))
        return True

    u32.EnumWindows(cb, 0)
    return res


@herramienta("Cierra un programa que esté abierto.",
             nombre=("string", "Nombre del programa a cerrar (ej. chrome, spotify, discord)", True))
def cerrar_aplicacion(nombre):
    objetivo = _norm(nombre).replace(".exe", "")
    objetivo = {"navegador": "chrome", "google": "chrome", "word": "winword"}.get(objetivo, objetivo)
    encontrados = {}
    for p in psutil.process_iter(["name", "pid"]):
        base = _norm(p.info["name"] or "").replace(".exe", "")
        if base and base not in _PROTEGIDOS and (objetivo in base or _parecido(objetivo, base) > 0.8):
            encontrados.setdefault(p.info["name"], []).append(p)
    if not encontrados:   # buscar por el título de la ventana (ej. "Calculadora")
        for pid, titulo in _ventanas():
            if objetivo in _norm(titulo) or _parecido(objetivo, titulo) > 0.8:
                try:
                    p = psutil.Process(pid)
                    if _norm(p.name()).replace(".exe", "") not in _PROTEGIDOS:
                        encontrados.setdefault(p.name(), []).append(p)
                except psutil.Error:
                    pass
    if not encontrados:
        return f"No hay ningún programa abierto llamado {nombre}."
    exactos = {n: p for n, p in encontrados.items() if _norm(n).replace(".exe", "") == objetivo}
    if exactos:
        encontrados = exactos
    if SIMULAR:
        return f"[simulado] Cerraría: {', '.join(encontrados)}."
    for procs in encontrados.values():
        for p in procs:
            try:
                p.terminate()
            except Exception:
                pass
    return f"Cerrado: {', '.join(encontrados)}."


# =============================================================================
# WEB
# =============================================================================
_SITIOS = {"youtube": "https://www.youtube.com", "gmail": "https://mail.google.com",
           "correo": "https://mail.google.com", "whatsapp": "https://web.whatsapp.com",
           "netflix": "https://www.netflix.com", "facebook": "https://www.facebook.com",
           "instagram": "https://www.instagram.com", "chatgpt": "https://chatgpt.com",
           "github": "https://github.com", "maps": "https://maps.google.com",
           "mapas": "https://maps.google.com", "traductor": "https://translate.google.com"}


@herramienta("Abre una página web o hace una búsqueda en el navegador (Google o YouTube).",
             que=("string", "URL, nombre de sitio (youtube, gmail, whatsapp...) o texto a buscar", True),
             donde=("string", "Dónde buscar si es una búsqueda", False, ["google", "youtube"]))
def abrir_web(que, donde="google"):
    q = que.strip()
    if _norm(q) in _SITIOS:
        url = _SITIOS[_norm(q)]
    elif q.startswith("http") or ("." in q and " " not in q):
        url = q if q.startswith("http") else "https://" + q
    elif donde == "youtube":
        url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(q)
    else:
        url = "https://www.google.com/search?q=" + urllib.parse.quote(q)
    if not SIMULAR:
        webbrowser.open(url)
    return f"Abierto en el navegador: {url}"


# =============================================================================
# SONIDO Y MÚSICA
# =============================================================================
def _tecla(vk):
    ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
    ctypes.windll.user32.keybd_event(vk, 0, 2, 0)


def _endpoint():
    from pycaw.pycaw import AudioUtilities
    return AudioUtilities.GetSpeakers().EndpointVolume


@herramienta("Controla el volumen general del PC.",
             accion=("string", "Qué hacer", True, ["subir", "bajar", "fijar", "silenciar", "activar_sonido", "consultar"]),
             nivel=("integer", "Porcentaje 0-100 (para 'fijar') o cuánto subir/bajar (por defecto 10)", False))
def volumen(accion, nivel=None):
    if SIMULAR:
        if accion not in ("subir", "bajar", "fijar", "silenciar", "activar_sonido", "consultar"):
            return f"Acción de volumen no válida: {accion}."
        return f"[simulado] volumen {accion} {nivel if nivel is not None else ''}".strip() + "."
    ev = _endpoint()
    actual = round(ev.GetMasterVolumeLevelScalar() * 100)
    if accion == "consultar":
        return f"Volumen al {actual}%{' (silenciado)' if ev.GetMute() else ''}."
    if accion == "silenciar":
        ev.SetMute(1, None)
        return "Sonido silenciado."
    if accion == "activar_sonido":
        ev.SetMute(0, None)
        return f"Sonido activado, volumen al {actual}%."
    if accion not in ("subir", "bajar", "fijar"):
        return f"Acción de volumen no válida: {accion}."
    if accion == "fijar" and nivel is None:
        return "Para fijar el volumen necesito el porcentaje."
    paso = int(nivel) if nivel is not None else 10
    nuevo = {"subir": actual + paso, "bajar": actual - paso, "fijar": paso}[accion]
    nuevo = max(0, min(100, nuevo))
    ev.SetMute(0, None)
    ev.SetMasterVolumeLevelScalar(nuevo / 100, None)
    return f"Volumen al {nuevo}%."


@herramienta("Controla la música o video que esté sonando (Spotify, YouTube, etc.) con las teclas multimedia.",
             accion=("string", "Acción", True, ["pausa", "reproducir", "siguiente", "anterior", "detener"]))
def multimedia(accion):
    vk = {"pausa": 0xB3, "reproducir": 0xB3, "siguiente": 0xB0, "anterior": 0xB1, "detener": 0xB2}.get(accion)
    if vk is None:
        return f"Acción multimedia no válida: {accion}."
    if not SIMULAR:
        _tecla(vk)
    return f"Multimedia: {accion}."


# =============================================================================
# ARCHIVOS
# =============================================================================
_HOME = os.path.expanduser("~")
_CARPETAS = {
    "escritorio": os.path.join(_HOME, "Desktop"), "documentos": os.path.join(_HOME, "Documents"),
    "descargas": os.path.join(_HOME, "Downloads"), "musica": os.path.join(_HOME, "Music"),
    "imagenes": os.path.join(_HOME, "Pictures"), "fotos": os.path.join(_HOME, "Pictures"),
    "videos": os.path.join(_HOME, "Videos"), "usuario": _HOME,
    "disco c": "C:\\",
}
_IGNORAR = {"node_modules", ".git", "appdata", "$recycle.bin", "windows", ".venv", "venv",
            "__pycache__", "program files", "program files (x86)", "programdata", "system volume information"}


# discos del PC (C:, D:, ...): "disco d", "d" -> D:\  (se detectan, nada fijo)
for _letra in "CDEFGHIJ":
    if os.path.exists(f"{_letra}:\\"):
        _CARPETAS[f"disco {_letra.lower()}"] = _CARPETAS[_letra.lower()] = f"{_letra}:\\"
_DISCOS_EXTRA = [f"{l}:\\" for l in "DEFGHIJ" if os.path.exists(f"{l}:\\")]   # además de la carpeta del usuario


@herramienta("Busca archivos o carpetas por nombre en el PC (escritorio, documentos, descargas, otros discos, etc.).",
             nombre=("string", "Parte del nombre del archivo a buscar", True),
             carpeta=("string", "Solo si el usuario dice dónde buscar (escritorio, documentos, descargas, "
                                "disco d...). Si no lo dice, NO incluyas este parámetro: se busca en todas", False))
def buscar_archivos(nombre, carpeta=None):
    objetivo = _norm(nombre)
    if carpeta and _norm(carpeta) in _CARPETAS:
        raices = [_CARPETAS[_norm(carpeta)]]
    elif carpeta and os.path.isdir(carpeta):
        raices = [carpeta]
    else:
        raices = [_CARPETAS[k] for k in ("escritorio", "documentos", "descargas", "musica",
                                          "imagenes", "videos")] + _DISCOS_EXTRA
    resultados, limite = [], time.time() + 6
    for raiz in raices:
        if not os.path.isdir(raiz):
            continue
        for dirpath, dirnames, filenames in os.walk(raiz):
            dirnames[:] = [d for d in dirnames if _norm(d) not in _IGNORAR and not d.startswith(".")]
            for n in dirnames + filenames:
                if objetivo in _norm(n):
                    resultados.append(os.path.join(dirpath, n))
            if len(resultados) >= 15 or time.time() > limite:
                break
        if len(resultados) >= 15 or time.time() > limite:
            break
    if not resultados:
        return f"No encontré archivos que contengan '{nombre}'."
    return "Encontrados:\n" + "\n".join(resultados[:15])


@herramienta("Abre un archivo o carpeta con su programa predeterminado. Acepta una ruta completa o una "
             "carpeta conocida (escritorio, documentos, descargas, música, imágenes, videos, disco d).",
             ruta=("string", "Ruta completa o nombre de carpeta conocida", True))
def abrir_archivo(ruta):
    destino = _CARPETAS.get(_norm(ruta), ruta)
    if ruta_prohibida(destino):
        return _MSG_PROHIBIDA
    if not os.path.exists(destino):
        return f"No existe: {ruta}. Usa buscar_archivos primero para encontrar la ruta exacta."
    os.startfile(destino)
    return f"Abriendo {destino}."


# =============================================================================
# SISTEMA
# =============================================================================
_SPECS = None


def _especificaciones():
    """Modelo del PC: procesador, tarjeta de video, RAM y Windows (se consulta una sola vez)."""
    global _SPECS
    if _SPECS is None:
        ps = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
              "$c=(Get-CimInstance Win32_Processor | Select-Object -First 1).Name; "
              "$g=(Get-CimInstance Win32_VideoController | ForEach-Object Name) -join ' + '; "
              "$o=(Get-CimInstance Win32_OperatingSystem).Caption; "
              "$m=(Get-CimInstance Win32_ComputerSystem); "
              "\"$c|$g|$o|$($m.Manufacturer) $($m.Model)\"")
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=20,
                                 creationflags=subprocess.CREATE_NO_WINDOW).stdout.decode("utf-8", "ignore").strip()
            cpu, gpu, so, equipo = (out.split("|") + ["", "", "", ""])[:4]
        except Exception:
            cpu = gpu = so = equipo = ""
        vram = ""
        try:
            v = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader"],
                               capture_output=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW)
            vram = v.stdout.decode().strip().splitlines()[0]
        except Exception:
            pass
        _SPECS = (f"Procesador: {cpu.strip() or 'desconocido'} ({psutil.cpu_count(logical=False)} núcleos). "
                  f"Tarjeta de video: {gpu or 'desconocida'}{f' ({vram})' if vram else ''}. "
                  f"RAM: {psutil.virtual_memory().total / 2**30:.0f} GB. Sistema: {so}. Equipo: {equipo.strip()}.")
    return _SPECS


@herramienta("Da información del PC: QUÉ computador es (procesador, tarjeta de video, RAM, versión de Windows) y "
             "su estado actual (uso de CPU y RAM, espacio en discos, batería y programas que más memoria consumen). "
             "Úsala si preguntan '¿qué computador tengo?', '¿cómo está mi PC?', '¿qué tarjeta de video tengo?'.")
def info_sistema():
    cpu = psutil.cpu_percent(interval=0.5)
    ram = psutil.virtual_memory()
    partes = [_especificaciones(), f"Uso ahora: CPU al {cpu:.0f}%",
              f"RAM {ram.used / 2**30:.1f} de {ram.total / 2**30:.1f} GB ({ram.percent:.0f}%)"]
    for d in psutil.disk_partitions():
        try:
            u = psutil.disk_usage(d.mountpoint)
            partes.append(f"disco {d.mountpoint[:2]} con {u.free / 2**30:.0f} GB libres de {u.total / 2**30:.0f}")
        except Exception:
            pass
    bat = psutil.sensors_battery()
    if bat:
        partes.append(f"batería {bat.percent:.0f}%{' cargando' if bat.power_plugged else ''}")
    uso = {}
    for p in psutil.process_iter(["name", "memory_info"]):
        try:
            uso[p.info["name"]] = uso.get(p.info["name"], 0) + p.info["memory_info"].rss
        except Exception:
            pass
    top = sorted(uso.items(), key=lambda x: -x[1])[:5]
    partes.append("más RAM: " + ", ".join(f"{n} {m / 2**20:.0f} MB" for n, m in top))
    return "; ".join(partes) + "."


@herramienta("Apaga, reinicia, suspende o bloquea el PC, o cancela un apagado programado. "
             "Apagar y reiniciar siempre se programan con unos minutos de margen para poder cancelar.",
             accion=("string", "Acción", True, ["apagar", "reiniciar", "suspender", "bloquear", "cancelar"]),
             minutos=("integer", "Minutos de espera para apagar/reiniciar (mínimo 1)", False))
def energia(accion, minutos=1):
    minutos = max(1, int(minutos or 1))
    if SIMULAR:
        return f"[simulado] {accion} en {minutos} min."
    if accion == "apagar":
        subprocess.run(["shutdown", "/s", "/t", str(minutos * 60)], creationflags=subprocess.CREATE_NO_WINDOW)
        return f"El PC se apagará en {minutos} minuto(s). Di 'cancela el apagado' para detenerlo."
    if accion == "reiniciar":
        subprocess.run(["shutdown", "/r", "/t", str(minutos * 60)], creationflags=subprocess.CREATE_NO_WINDOW)
        return f"El PC se reiniciará en {minutos} minuto(s). Di 'cancela el reinicio' para detenerlo."
    if accion == "cancelar":
        r = subprocess.run(["shutdown", "/a"], creationflags=subprocess.CREATE_NO_WINDOW)
        return "Apagado cancelado." if r.returncode == 0 else "No había ningún apagado programado."
    if accion == "bloquear":
        ctypes.windll.user32.LockWorkStation()
        return "PC bloqueado."
    if accion == "suspender":
        threading.Timer(4, lambda: subprocess.run(
            ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])).start()
        return "Suspendiendo el PC en unos segundos."
    return "Acción no reconocida."


# =============================================================================
# RECORDATORIOS / TEMPORIZADORES
# =============================================================================
_RECORDATORIOS = []   # (hora_objetivo, mensaje, timer)


@herramienta("Crea un temporizador o recordatorio que JARVIS dirá en voz alta cuando se cumpla el tiempo.",
             minutos=("number", "Dentro de cuántos minutos avisar (puede ser decimal, ej. 0.5)", True),
             mensaje=("string", "Qué recordar", True))
def recordatorio(minutos, mensaje):
    seg = max(1, float(minutos) * 60)
    objetivo = datetime.fromtimestamp(time.time() + seg)

    def disparar():
        _avisar(f"Señor, le recuerdo: {mensaje}")
        _RECORDATORIOS[:] = [r for r in _RECORDATORIOS if r[2] is not t]

    t = threading.Timer(seg, disparar)
    t.daemon = True
    t.start()
    _RECORDATORIOS.append((objetivo, mensaje, t))
    return f"Recordatorio creado para las {objetivo.strftime('%H:%M')}: {mensaje}."


@herramienta("Lista o cancela los recordatorios pendientes.",
             accion=("string", "Acción", True, ["listar", "cancelar_todos"]))
def ver_recordatorios(accion):
    if accion == "cancelar_todos":
        for _, _, t in _RECORDATORIOS:
            t.cancel()
        n = len(_RECORDATORIOS)
        _RECORDATORIOS.clear()
        return f"Cancelados {n} recordatorios."
    if not _RECORDATORIOS:
        return "No hay recordatorios pendientes."
    return "; ".join(f"{h.strftime('%H:%M')}: {m}" for h, m, _ in _RECORDATORIOS)


# =============================================================================
# MEMORIA
# =============================================================================
@herramienta("Guarda en la memoria permanente un dato importante sobre el usuario (nombre, gustos, "
             "cumpleaños, proyectos, personas cercanas, preferencias). Úsala cuando el usuario cuente algo "
             "personal que valga la pena recordar en el futuro o cuando diga 'recuerda que...'.",
             dato=("string", "UN SOLO dato por llamada (si hay varios, llama varias veces), escrito "
                             "como frase completa en tercera persona. Ej: 'Al usuario le gusta el rock'", True))
def recordar(dato):
    return _memoria.recordar(dato) if _memoria else "Memoria no disponible."


@herramienta("Borra un dato de la memoria permanente cuando el usuario pide olvidarlo o cuando ya no es cierto.",
             dato=("string", "El dato a olvidar, o 'todo' para borrar toda la memoria", True))
def olvidar(dato):
    return _memoria.olvidar(dato) if _memoria else "Memoria no disponible."


# =============================================================================
# INTERNET  (de tu Jarvis anterior)
# =============================================================================
@herramienta("Busca información actual en internet (noticias, precios, clima, resultados deportivos, "
             "datos que no conoces o que pueden haber cambiado). Devuelve resúmenes de varias páginas.",
             consulta=("string", "Qué buscar, con palabras clave concretas", True),
             tipo=("string", "Tipo de búsqueda", False, ["general", "noticias"]))
def buscar_web(consulta, tipo="general"):
    from ddgs import DDGS
    resultados = []
    for region in ("co-es", "es-es", "wt-wt"):
        try:
            with DDGS() as d:
                if tipo == "noticias":
                    resultados = list(d.news(consulta, region=region, max_results=5))
                else:
                    resultados = list(d.text(consulta, region=region, max_results=5))
        except Exception:
            resultados = []
        if resultados:
            break
    if not resultados:
        return "No encontré resultados en internet para esa búsqueda."
    lineas = []
    for r in resultados:
        fecha = (r.get("date") or "")[:10]
        lineas.append(f"- {r.get('title', '')}{' (' + fecha + ')' if fecha else ''}: {(r.get('body') or '')[:300]}")
    # los resúmenes de buscador casi nunca traen la cifra exacta: leer las primeras páginas
    extractos = []
    for r in resultados[:3]:
        url = r.get("href") or r.get("url")
        if url:
            ex = _extracto_pagina(url, consulta)
            if ex:
                extractos.append(f"[{url.split('/')[2]}] {ex}")
        if len(extractos) >= 2:
            break
    texto = "Resultados:\n" + "\n".join(lineas)
    if extractos:
        texto += "\n\nTexto de las páginas:\n" + "\n\n".join(extractos)
    return texto + ("\n\n(Si el dato exacto no aparece aquí, dilo; NO inventes cifras.)")


def _extracto_pagina(url, consulta, maximo=1200):
    """Descarga una página y devuelve las frases que más tienen que ver con la consulta."""
    import html as _html
    import requests
    try:
        r = requests.get(url, timeout=6, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                                                  "Accept-Language": "es-CO,es;q=0.9"})
        if not r.ok or "html" not in r.headers.get("content-type", ""):
            return ""
        h = re.sub(r"(?is)<(script|style|noscript|svg|header|footer|nav)[^>]*>.*?</\1>", " ", r.text)
        t = _html.unescape(re.sub(r"<[^>]+>", " ", h))
        t = re.sub(r"\s+", " ", t)
    except Exception:
        return ""
    claves = [_norm(w) for w in re.findall(r"\w{4,}", consulta)]
    frases = re.split(r"(?<=[.!?])\s+", t)
    puntuadas = []
    for i, f in enumerate(frases):
        if 20 < len(f) < 400:
            nf = _norm(f)
            p = sum(c in nf for c in claves) + (1.5 if re.search(r"\d", f) else 0)
            if p >= 2:
                puntuadas.append((p, i, f))
    elegidas = sorted(sorted(puntuadas, key=lambda x: -x[0])[:6], key=lambda x: x[1])
    return " ".join(f for _, _, f in elegidas)[:maximo]


# =============================================================================
# CALCULADORA  (de tu Jarvis anterior: evalúa sin ejecutar código)
# =============================================================================
import ast as _ast
import math as _math
import operator as _op

_OPS = {_ast.Add: _op.add, _ast.Sub: _op.sub, _ast.Mult: _op.mul, _ast.Div: _op.truediv,
        _ast.Pow: _op.pow, _ast.Mod: _op.mod, _ast.FloorDiv: _op.floordiv,
        _ast.USub: _op.neg, _ast.UAdd: _op.pos}
_FUNCS = {"sqrt": _math.sqrt, "raiz": _math.sqrt, "sin": _math.sin, "cos": _math.cos, "tan": _math.tan,
          "log": _math.log10, "ln": _math.log, "abs": abs, "round": round, "redondear": round}
_CONST = {"pi": _math.pi, "e": _math.e}


def _eval(n):
    if isinstance(n, _ast.Constant) and isinstance(n.value, (int, float)):
        return n.value
    if isinstance(n, _ast.Name) and n.id in _CONST:
        return _CONST[n.id]
    if isinstance(n, _ast.BinOp) and type(n.op) in _OPS:
        a, b = _eval(n.left), _eval(n.right)
        if isinstance(n.op, _ast.Pow) and abs(b) > 100:
            raise ValueError("exponente demasiado grande")
        return _OPS[type(n.op)](a, b)
    if isinstance(n, _ast.UnaryOp) and type(n.op) in _OPS:
        return _OPS[type(n.op)](_eval(n.operand))
    if isinstance(n, _ast.Call) and isinstance(n.func, _ast.Name) and n.func.id in _FUNCS:
        return _FUNCS[n.func.id](*[_eval(a) for a in n.args])
    raise ValueError("expresión no permitida")


@herramienta("Calcula expresiones matemáticas exactas (porcentajes, divisiones, potencias, raíces). "
             "Úsala siempre que haya cuentas con números grandes o decimales.",
             expresion=("string", "Expresión, ej: 1350000*12, (45/60)*100, sqrt(144), 2^10", True))
def calculadora(expresion):
    limpia = expresion.replace("^", "**").replace("×", "*").replace("÷", "/")
    # porcentajes: "15% de 80000", "15 por ciento de 80000", "15%" -> fracciones
    limpia = re.sub(r"([\d.,]+)\s*([+-])\s*([\d.,]+)\s*(?:%|por\s*ciento)", r"(\1*(1\2\3/100))", limpia, flags=re.I)
    limpia = re.sub(r"([\d.,]+)\s*(?:%|por\s*ciento)\s*(?:de|del)\s*([\d.,]+)", r"(\1/100*\2)", limpia, flags=re.I)
    limpia = re.sub(r"([\d.,]+)\s*(?:%|por\s*ciento)", r"(\1/100)", limpia, flags=re.I)
    limpia = re.sub(r"(?i)\bpor\b", "*", limpia).replace(" de ", "*")
    limpia = re.sub(r"(?<=\d)\s*x\s*(?=\d)", "*", limpia)          # 15 x 23
    limpia = re.sub(r"(\d)[.,](\d{3})(?=[.,]\d{3}|\D|$)", r"\1\2", limpia)   # 1.350.000 / 1,350,000
    limpia = re.sub(r"(\d)[.,](\d{3})(?=[.,]\d{3}|\D|$)", r"\1\2", limpia)
    limpia = limpia.replace(",", ".")
    r = _eval(_ast.parse(limpia, mode="eval").body)
    if isinstance(r, float):
        r = round(r, 6)
        if r.is_integer():
            r = int(r)
    return f"{expresion} = {r}"


# =============================================================================
# ARCHIVOS: leer / crear  (de tu Jarvis anterior)
# =============================================================================
@herramienta("Lee el contenido de un archivo (txt, md, py, csv, json, pdf, docx) para resumirlo o "
             "responder sobre él. Si no sabes la ruta exacta, usa antes buscar_archivos.",
             ruta=("string", "Ruta completa del archivo", True))
def leer_archivo(ruta):
    import documentos
    if ruta_prohibida(ruta):
        return _MSG_PROHIBIDA
    if not os.path.exists(ruta):
        return f"No encontré el archivo {ruta}."
    texto = "\n".join(t for _, t in documentos.leer_archivo(ruta)).strip()
    if not texto:
        return "El archivo está vacío o no tiene texto legible."
    return texto[:6000] + ("\n...(truncado)" if len(texto) > 6000 else "")


@herramienta("Crea o sobrescribe un archivo de texto (notas, listas, código). Pide confirmación al usuario. "
             "Si no dan ruta, se guarda en el Escritorio.",
             nombre=("string", "Nombre o ruta del archivo, ej: lista_compras.txt", True),
             contenido=("string", "Texto completo a guardar", True))
def crear_archivo(nombre, contenido):
    ruta = nombre if os.path.isabs(nombre) else os.path.join(_CARPETAS["escritorio"], nombre)
    if ruta_prohibida(ruta):
        return _MSG_PROHIBIDA
    aviso = " (YA EXISTE y se reemplazará)" if os.path.exists(ruta) else ""
    if not _confirmar(f"Jarvis quiere escribir el archivo {ruta}{aviso}. ¿Lo permite?"):
        return "El usuario NO autorizó crear el archivo. No insistas."
    if SIMULAR:
        return f"[simulado] Archivo creado: {ruta}"
    os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(contenido)
    return f"Archivo creado: {ruta}"


@herramienta("Ejecuta un comando de PowerShell en el PC y devuelve su salida. Úsalo para tareas del sistema "
             "que ninguna otra herramienta cubre (ej. ver la IP, listar una carpeta, info de red). "
             "SIEMPRE pide confirmación al usuario antes de ejecutarse.",
             comando=("string", "Comando de PowerShell", True))
def ejecutar_comando(comando):
    if not _confirmar(f"Jarvis quiere ejecutar este comando:\n\n{comando}\n\n¿Lo permite?"):
        return "El usuario NO autorizó el comando. No lo vuelvas a intentar."
    if SIMULAR:
        return f"[simulado] ejecutado: {comando}"
    try:
        cmd = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + comando
        r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True,
                           timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
        salida = (r.stdout or r.stderr).decode("utf-8", "ignore").strip()
        return salida[:3000] if salida else "Comando ejecutado sin salida."
    except subprocess.TimeoutExpired:
        return "El comando tardó demasiado (más de 30 s) y fue cancelado."


# =============================================================================
# VISIÓN
# =============================================================================
@herramienta("Mira la pantalla del PC y responde sobre lo que se ve (un error, una página, un juego, un "
             "documento abierto...). Úsala cuando el usuario diga 'mira mi pantalla', '¿qué es esto?', "
             "'lee esto', '¿qué dice aquí?'. Tarda unos segundos.",
             pregunta=("string", "Qué quiere saber el usuario sobre la pantalla", True))
def ver_pantalla(pregunta):
    import vision
    _avisar("Un momento, observando la pantalla.")
    return ("Lo que se ve en la pantalla: " + vision.ver_pantalla(pregunta)
            + "\n\n(Responde a la pregunta del usuario en 1 a 3 frases, solo con lo relevante.)")


@herramienta("Analiza un archivo de imagen (foto, captura, meme, documento escaneado) y responde sobre él.",
             ruta=("string", "Ruta completa de la imagen", True),
             pregunta=("string", "Qué quiere saber el usuario sobre la imagen", True))
def analizar_imagen(ruta, pregunta):
    import vision
    if ruta_prohibida(ruta):
        return _MSG_PROHIBIDA
    _avisar("Analizando la imagen.")
    return (vision.ver_imagen(ruta, pregunta)
            + "\n\n(Responde a la pregunta del usuario en 1 a 3 frases, solo con lo relevante.)")


# =============================================================================
# DOCUMENTOS (biblioteca personal)
# =============================================================================
@herramienta("Busca la respuesta en los documentos personales del usuario (PDFs, apuntes, contratos, "
             "facturas, libros guardados en su biblioteca). Úsala cuando pregunte por algo que podría estar "
             "en sus documentos o diga 'según mis apuntes', 'en el contrato', 'en el PDF'.",
             pregunta=("string", "La pregunta, con palabras clave", True))
def consultar_documentos(pregunta):
    if not _biblioteca:
        return "La biblioteca de documentos no está disponible."
    if not _biblioteca.trozos:
        return "La biblioteca está vacía: no hay documentos guardados todavía."
    res = _biblioteca.buscar(pregunta, k=5)
    partes = [f"[{t['archivo']}{', pág. ' + str(t['pagina']) if t['pagina'] else ''}] {t['texto']}"
              for s, t in res if s > 0.25]
    if not partes:
        return "No encontré nada relacionado en los documentos."
    return ("Fragmentos de los documentos (responde SOLO con base en ellos y di de qué archivo sale):\n\n"
            + "\n\n---\n\n".join(partes))


@herramienta("Agrega un archivo a la biblioteca de documentos para poder consultarlo después.",
             ruta=("string", "Ruta completa del archivo (usa buscar_archivos si no la sabes)", True))
def aprender_documento(ruta):
    if not _biblioteca:
        return "La biblioteca de documentos no está disponible."
    if ruta_prohibida(ruta):
        return _MSG_PROHIBIDA
    _avisar("Leyendo el documento, esto puede tardar un poco.")
    return _biblioteca.agregar(ruta)


@herramienta("Lista los documentos que hay en la biblioteca personal.")
def listar_documentos():
    return _biblioteca.listar() if _biblioteca else "La biblioteca no está disponible."


# =============================================================================
# INTERFAZ  (idea de adewaskar/jarvis: que la voz pueda cambiar el aspecto del HUD)
# =============================================================================
_TEMAS = {"azul": [51, 214, 255], "rojo": [255, 70, 85], "verde": [77, 255, 160], "morado": [180, 120, 255],
          "dorado": [255, 196, 70], "naranja": [255, 140, 50], "blanco": [225, 235, 245], "rosa": [255, 105, 190]}


@herramienta("Cambia el color de la interfaz gráfica de JARVIS (el reactor y los detalles).",
             color=("string", "Color del tema", True, list(_TEMAS)))
def tema_interfaz(color):
    c = _TEMAS.get(_norm(color))
    if not c:
        return f"No tengo el color {color}. Disponibles: {', '.join(_TEMAS)}."
    _emitir("tema", rgb=c, nombre=_norm(color))
    return f"Interfaz en color {_norm(color)}."


# =============================================================================
# MODO (normal / escritura): lo cambia la interfaz; lo leen el cerebro y las herramientas
# =============================================================================
MODO = {"escritura": False}


def ctx_actual():
    """Tokens de contexto según el modo (en escritura se trabaja con textos largos)."""
    from config import CFG
    return int(CFG["contexto_escritura"] if MODO["escritura"] else CFG["contexto"])
