"""
Interfaz gráfica de JARVIS (ventana estilo HUD de película).

    pythonw interfaz.py        (o doble clic en "Jarvis.bat")

La ventana es HTML/JS (ui/index.html) dentro de pywebview; el núcleo de JARVIS
corre en un hilo aparte y le manda eventos (estado, texto, nivel de audio...).
"""

import json
import os
import sys
import threading
import traceback

BASE = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE)

# con pythonw no hay consola: todo lo que se imprima va a un log
_LOG = open(os.path.join(BASE, "jarvis_log.txt"), "a", encoding="utf-8", buffering=1)
if sys.stdout is None or not sys.stdout.isatty():
    sys.stdout = _LOG
if sys.stderr is None or not sys.stderr.isatty():
    sys.stderr = _LOG

# --- diagnóstico de cierres inesperados ---
import faulthandler
import time
from datetime import datetime

faulthandler.enable(_LOG, all_threads=True)          # fallos nativos (CUDA, audio...) quedan en el log


def _log_hilo(args):
    print(f"\n[{datetime.now():%H:%M:%S}] ERROR en hilo {args.thread.name if args.thread else '?'}:", file=_LOG)
    traceback.print_exception(args.exc_type, args.exc_value, args.exc_traceback, file=_LOG)


threading.excepthook = _log_hilo

import psutil

_MEDIDAS = {"cpu": 0.0, "gpu": None, "gpu_info": ""}


def _medir():
    """CPU y GPU cada 2 s en su propio hilo. psutil.cpu_percent() sin intervalo, llamado desde hilos distintos,
    devolvía 0; aquí se mide siempre sobre una ventana de 2 s. La GPU (NVIDIA) con nvidia-smi."""
    import subprocess
    sin_gpu = 0
    while True:
        _MEDIDAS["cpu"] = psutil.cpu_percent(interval=2)
        if sin_gpu < 3:
            try:
                out = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total,"
                                      "temperature.gpu", "--format=csv,noheader,nounits"], capture_output=True,
                                     timeout=5, creationflags=subprocess.CREATE_NO_WINDOW).stdout.decode()
                uso, usada, total, temp = [x.strip() for x in out.strip().splitlines()[0].split(",")]
                _MEDIDAS["gpu"] = float(uso)
                _MEDIDAS["gpu_info"] = f"VRAM {float(usada) / 1024:.1f} de {float(total) / 1024:.0f} GB · {temp} °C"
                sin_gpu = 0
            except Exception:
                sin_gpu += 1                     # sin tarjeta NVIDIA: tras 3 fallos deja de intentarlo


threading.Thread(target=_medir, daemon=True, name="medidas").start()
import webview

import config
import jarvis
import vision


class Api:
    """Funciones que la página puede llamar con  pywebview.api.<nombre>(...)"""

    def __init__(self):
        self._nucleo = None
        self._ventana = None
        self._pendientes = []
        self._js_listo = False
        self._lock = threading.Lock()

    # ---- de la página hacia Python ----
    def listo(self):
        with self._lock:
            self._js_listo = True
            pendientes, self._pendientes = self._pendientes, []
        for ev in pendientes:
            self._enviar(ev)
        return True

    def enviar(self, texto):
        texto = (texto or "").strip()
        if texto and self._nucleo:
            self._nucleo.voz.detener()
            self._nucleo.entradas.put(("texto", texto))

    def hablar(self):
        if self._nucleo:
            self._nucleo.voz.detener()
            self._nucleo.entradas.put(("hablar", None))

    def regenerar(self):
        if self._nucleo:
            self._nucleo.voz.detener()
            self._nucleo.entradas.put(("regenerar", None))

    def reunion(self, activar):
        import juegos
        return juegos.reunion(bool(activar))

    def detener(self):
        if self._nucleo:
            self._nucleo.voz.detener()

    def voz(self, activa):
        if self._nucleo:
            self._nucleo.voz.activa = bool(activa)
            if not activa:
                self._nucleo.voz.detener()

    def confirmar(self, cid, ok):
        if self._nucleo:
            self._nucleo.responder_confirmacion(cid, ok)

    def volumen_voz(self, nivel=None):
        """Lee o cambia el volumen de la voz de Jarvis (0-150)."""
        if nivel is not None:
            config.guardar({"volumen_voz": max(0, min(150, int(nivel)))})
        return int(config.CFG.get("volumen_voz", 100))

    def stats(self):
        ram = psutil.virtual_memory()
        return {"cpu": _MEDIDAS["cpu"], "gpu": _MEDIDAS["gpu"], "gpu_info": _MEDIDAS["gpu_info"], "ram": ram.percent,
                "memoria": len(self._nucleo.memoria.datos) if self._nucleo and hasattr(self._nucleo, "memoria") else 0,
                "docs": len(self._nucleo.biblioteca.archivos) if self._nucleo and hasattr(self._nucleo, "biblioteca") else 0,
                "agenda": len(__import__("agenda").pendientes())}

    def abrir_ruta(self, ruta):
        """Abre una imagen, gráfico, documento citado o informe mostrado en el chat (solo de las carpetas
        de Jarvis, y nunca algo que se ejecute)."""
        r = os.path.abspath(str(ruta))
        permitidas = [os.path.join(BASE, d) for d in ("trabajo", "imagenes", "documentos")] + \
                     [os.path.join(os.path.expanduser("~"), "Documents", "Jarvis")]
        ejecutable = os.path.splitext(r)[1].lower() in (".py", ".pyw", ".bat", ".cmd", ".ps1", ".exe", ".vbs",
                                                       ".js", ".jse", ".wsf", ".msi", ".lnk", ".scr", ".hta")
        if not ejecutable and any(r.lower().startswith(p.lower() + os.sep) for p in permitidas) and os.path.exists(r):
            os.startfile(r)

    def abrir_carpeta(self, cual):
        rutas = {"documentos": os.path.join(BASE, "documentos"), "proyecto": BASE}
        os.startfile(rutas.get(cual, BASE))

    # ---- Jarvis en el celular ----
    def movil_info(self):
        import movil
        e = dict(movil.ESTADO)
        e["qr"] = movil.qr_svg(e["url"]) if e.get("activo") else ""
        e["dispositivos"] = len(movil.dispositivos())
        e["puerto"] = int(config.CFG.get("movil_puerto", 8765))
        if e.get("activo"):
            e["regla"] = movil.regla_existe(e["puerto"])
            e["publica"] = movil.red_es_publica()
        return e

    def movil_activar(self, activo):
        import movil
        config.guardar({"movil": bool(activo)})
        if activo:
            movil.iniciar(self._nucleo)
        else:
            movil.detener()
        return self.movil_info()

    def movil_firewall(self):
        """Crea la regla del firewall (solo red privada). Windows pide permiso de administrador: lo acepta el usuario."""
        import movil
        movil.abrir_firewall(int(config.CFG.get("movil_puerto", 8765)))
        return self.movil_info()

    def movil_desvincular(self):
        import movil
        return movil.desvincular_todos()

    # ---- traductor en vivo ----
    def traductor(self, activo):
        import traductor
        if activo:
            traductor.iniciar(self._nucleo)
        else:
            traductor.detener()
        return bool(activo)

    # ---- cámara (opcional) ----
    def camara_activar(self, activo):
        import camara
        config.guardar({"camara": bool(activo)})
        if activo:
            camara.iniciar(self._nucleo)
        else:
            camara.detener()
        return True

    # ---- voz natural (Kokoro) ----
    def voces_info(self):
        import voz_natural
        return {"kokoro": voz_natural.disponible(), "voces": voz_natural.VOCES,
                "tamano_mb": sum(voz_natural.ARCHIVOS.values()) >> 20}

    def voz_probar(self, motor, voz):
        """Dice una frase de prueba con la voz elegida (sin guardar nada)."""
        if not (self._nucleo and hasattr(self._nucleo, "voz")):
            return False
        antes = (config.CFG.get("motor_voz"), config.CFG.get("voz_kokoro"))
        config.CFG["motor_voz"], config.CFG["voz_kokoro"] = motor, voz
        try:
            v = self._nucleo.voz
            v._kokoro_fallo = False
            a, sr = v.sintetizar(f"Hola, {self._nucleo.nombre()}. Así sonaría mi voz.")
            import sounddevice as sd
            from jarvis import aplicar_volumen
            sd.play(aplicar_volumen(a), sr)
            return True
        finally:
            config.CFG["motor_voz"], config.CFG["voz_kokoro"] = antes

    def voz_descargar_kokoro(self):
        """Descarga Kokoro (~340 MB) a modelos/kokoro. Lo pide el usuario con el botón de Ajustes."""
        import voz_natural
        try:
            ok = voz_natural.descargar(lambda t: self.evento("sistema", {"texto": t}))
            return {"ok": ok, "mensaje": "Voz natural descargada." if ok else "No se pudo descargar."}
        except Exception as e:
            return {"ok": False, "mensaje": f"No se pudo descargar: {e}"}

    # ---- "que solo obedezca mi voz" ----
    def voz_estado(self):
        import voz_propia
        return {"disponible": voz_propia.disponible(), "activo": voz_propia.activo(),
                "grabadas": voz_propia.contar(), "frases": voz_propia.FRASES}

    def voz_registro(self, empezar):
        """Durante el registro Jarvis no escucha (para no ejecutar las frases que se leen)."""
        if empezar:
            self._mic_antes = jarvis.Oido.activo
            jarvis.Oido.activo = False
        else:
            jarvis.Oido.activo = getattr(self, "_mic_antes", True)
        return True

    def voz_grabar(self, indice):
        import voz_propia
        return voz_propia.grabar(int(indice))

    def voz_entrenar(self):
        import voz_propia
        r = voz_propia.entrenar()
        self.voz_registro(False)
        return r

    def voz_borrar(self):
        import voz_propia
        return voz_propia.borrar()

    def ver_agenda(self):
        import agenda
        return [f"{agenda.describir(c)}: {i['texto']}" for c, i in agenda.pendientes()][:40]

    def ver_diario(self):
        import diario
        from datetime import date, timedelta
        hoy = date.today()
        salida = []
        for d, nombre in ((hoy, "Hoy"), (hoy - timedelta(days=1), "Ayer")):
            ls = diario.lineas(d)
            if ls:
                salida += [f"— {nombre} ({d:%d/%m})"] + ls[::-1][:80]
        return salida

    def borrar_diario(self):
        import diario
        return diario.borrar_diario("hoy")

    def ver_memoria(self):
        if self._nucleo and hasattr(self._nucleo, "memoria"):
            return [d["texto"] for d in self._nucleo.memoria.datos]
        return []

    def microfono(self, activo):
        """Silenciar / activar el micrófono (con el micrófono apagado solo escucha si se pulsa Hablar)."""
        jarvis.Oido.activo = bool(activo)
        config.guardar({"microfono_activo": bool(activo)})
        if self._nucleo:
            # despertar el bucle para que actualice el texto de estado
            self._nucleo.entradas.put(("refrescar", None))

    def modo_escritura(self, activo):
        if self._nucleo:
            self._nucleo.modo_escritura(activo)
            if activo:
                self._nucleo.voz.detener()

    # ---- configuración (asistente de primer arranque y botón AJUSTES) ----
    def obtener_config(self):
        return dict(config.CFG)

    def microfonos(self):
        import sounddevice as sd
        vistos, lista = set(), [{"id": None, "nombre": "Predeterminado de Windows"}]
        for i, d in enumerate(sd.query_devices()):
            if d["max_input_channels"] > 0 and d["name"] not in vistos and "asignador" not in d["name"].lower():
                vistos.add(d["name"])
                lista.append({"id": i, "nombre": d["name"]})
        return lista

    def probar_servidor(self, direccion):
        """Prueba la conexión con el cerebro de otro PC. Devuelve modelos sugeridos si responde."""
        import requests
        d = (direccion or "").strip()
        if not d:
            return {"ok": False, "error": "Escribe la IP del otro PC (ej: 192.168.1.156)."}
        viejo = config.CFG.get("ollama_url")
        config.CFG["ollama_url"] = d
        url = config.ollama("")
        config.CFG["ollama_url"] = viejo
        try:
            nombres = [m["name"] for m in requests.get(url + "/api/tags", timeout=5).json().get("models", [])]
        except Exception:
            return {"ok": False, "error": f"No responde {url}. En ese PC ejecuta 'Activar modo servidor.bat' y "
                                          "revisa que ambos estén en la misma red."}
        llm = next((m for m in ("qwen3:14b", "qwen3:8b", "qwen3:4b", "qwen3:1.7b") if m in nombres), None)
        vis = next((m for m in nombres if m.startswith("qwen3-vl") and "instruct" in m),
                   next((m for m in nombres if m.startswith("qwen3-vl")), None))
        emb = next((m for m in nombres if "embedding" in m), None)
        if not llm:
            return {"ok": False, "error": "Ese PC responde, pero no tiene modelos qwen3 instalados."}
        return {"ok": True, "url": url, "modelo_llm": llm, "modelo_vision": vis, "modelo_embed": emb,
                "mensaje": f"Conectado a {url}: cerebro {llm}."}

    def guardar_config(self, cambios):
        """Guarda; devuelve si hace falta reiniciar para que todo se aplique."""
        antes = dict(config.CFG)
        nuevo = config.guardar({**cambios, "configurado": True})
        if self._nucleo and hasattr(self._nucleo, "voz"):
            self._nucleo.voz.activa = bool(nuevo.get("voz_activa", True))
        cambiados = {k for k in cambios if antes.get(k) != nuevo.get(k)}
        return {"reiniciar": bool(cambiados & config.REQUIERE_REINICIO)}

    def reiniciar(self):
        """Abre una instancia nueva de JARVIS y cierra esta (para aplicar micrófono, modelos...)."""
        import subprocess
        pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        subprocess.Popen([pyw if os.path.exists(pyw) else sys.executable, os.path.join(BASE, "interfaz.py")],
                         cwd=BASE)
        threading.Timer(0.5, lambda: os._exit(0)).start()

    # ---- de Python hacia la página ----
    def evento(self, tipo, datos):
        if tipo == "subtitulo":                       # van a la ventanita del traductor, no al chat
            _subtitulo(datos)
            return
        ev = {"tipo": tipo, **datos}
        with self._lock:
            if not self._js_listo:
                self._pendientes.append(ev)
                return
        self._enviar(ev)

    def _enviar(self, ev):
        """Pone el evento en una cola: un hilo aparte lo entrega a la ventana. Así, si la ventana se cuelga,
        el núcleo de JARVIS no se queda bloqueado esperándola."""
        if getattr(self, "_muerta", False):
            return
        if not hasattr(self, "_cola_ui"):
            import queue
            self._cola_ui = queue.Queue()
            threading.Thread(target=self._entregar, daemon=True).start()
        if self._cola_ui.qsize() > 300 and ev.get("tipo") in ("mic", "token", "habla"):
            return                                    # ventana atrasada: descartar lo que es solo animación
        self._cola_ui.put(ev)

    def _entregar(self):
        while True:
            ev = self._cola_ui.get()
            try:
                self._ventana.evaluate_js(
                    f"window.jarvisEvento && window.jarvisEvento({json.dumps(ev, ensure_ascii=False)})")
            except Exception:
                pass


# ---- ventanita flotante de subtítulos (traductor en vivo) ----
_sub = {"ventana": None}


class ApiSubtitulos:
    def traductor(self, activo):
        import traductor
        if not activo:
            traductor.detener()


def _abrir_subtitulos():
    if _sub["ventana"] is not None:
        return
    try:
        pantalla = webview.screens[0]
        ancho, alto = min(1000, pantalla.width - 80), 130
        x, y = (pantalla.width - ancho) // 2, pantalla.height - alto - 70
    except Exception:
        ancho, alto, x, y = 900, 130, None, None
    v = webview.create_window("Subtítulos - Jarvis", url=os.path.join(BASE, "ui", "subtitulos.html"),
                              js_api=ApiSubtitulos(), width=ancho, height=alto, x=x, y=y, frameless=True,
                              on_top=True, easy_drag=True, background_color="#03070c")

    def al_cerrar():
        _sub["ventana"] = None
        import traductor
        if traductor.ESTADO["activo"]:
            traductor.detener()
    v.events.closed += al_cerrar
    _sub["ventana"] = v


def _cerrar_subtitulos():
    v, _sub["ventana"] = _sub["ventana"], None
    if v is not None:
        threading.Thread(target=lambda: v.destroy(), daemon=True).start()


def _subtitulo(datos):
    v = _sub["ventana"]
    if v is not None:
        js = f"window.subtitulo && window.subtitulo({json.dumps(datos, ensure_ascii=False)})"
        threading.Thread(target=lambda: v.evaluate_js(js), daemon=True).start()


def arrancar_nucleo(api):
    try:
        api._nucleo.ejecutar()
    except Exception:
        traceback.print_exc()
        api.evento("sistema", {"texto": "Error grave en el núcleo. Revisa jarvis_log.txt"})
    finally:
        if not api._nucleo.activo:
            try:
                api._ventana.destroy()
            except Exception:
                pass


def main():
    api = Api()
    api._nucleo = jarvis.Nucleo(modo="ui", con_voz=True)
    jarvis.suscribir(api.evento)
    import movil
    jarvis.suscribir(movil.al_evento)              # Jarvis en el celular (si está activado)

    ventana = webview.create_window(
        "J.A.R.V.I.S.", url=os.path.join(BASE, "ui", "index.html"), js_api=api,
        width=1180, height=760, min_size=(380, 560), background_color="#03070c")
    api._ventana = ventana

    # ocultar la ventana mientras JARVIS toma una captura de pantalla
    vision.antes_de_captura = lambda: ventana.minimize()
    vision.despues_de_captura = lambda: ventana.restore()
    import traductor
    traductor.abrir_ventana, traductor.cerrar_ventana = _abrir_subtitulos, _cerrar_subtitulos

    # ¿la cerró el usuario (botón X) o se cayó sola?
    estado = {"cerrada_por_usuario": False}

    def al_cerrar():
        estado["cerrada_por_usuario"] = True
    ventana.events.closing += al_cerrar

    def vigilar_ram():
        """Anota en el log cuando la RAM del PC está casi llena (causa típica de cierres)."""
        ultimo = 0
        while True:
            time.sleep(30)
            m = psutil.virtual_memory()
            if m.percent >= 92 and time.time() - ultimo > 300:
                ultimo = time.time()
                propia = psutil.Process().memory_info().rss / 2**30
                print(f"\n[{datetime.now():%H:%M:%S}] [!] RAM del PC al {m.percent:.0f}% "
                      f"({m.available / 2**30:.1f} GB libres; Jarvis usa {propia:.1f} GB)", file=_LOG)

    def reabrir(motivo):
        """Abre una instancia nueva de JARVIS y termina esta (máx. 3 veces seguidas)."""
        reinicios = int(os.environ.get("JARVIS_REINICIOS", "0"))
        m = psutil.virtual_memory()
        print(f"\n[{datetime.now():%H:%M:%S}] [!] {motivo} (RAM del PC al {m.percent:.0f}%, "
              f"{m.available / 2**30:.1f} GB libres). Reapertura {reinicios + 1}/3.", file=_LOG)
        if reinicios < 3:
            import subprocess
            pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
            subprocess.Popen([pyw if os.path.exists(pyw) else sys.executable, os.path.join(BASE, "interfaz.py")],
                             cwd=BASE, env={**os.environ, "JARVIS_REINICIOS": str(reinicios + 1)})
        os._exit(0)

    def vigilar_ventana():
        """Si el motor de la ventana (WebView2) se cae -típico con la RAM llena- la ventana queda negra:
        se detecta porque deja de responder y se reabre JARVIS."""
        time.sleep(45)                                   # dejar que arranque
        fallas = 0
        while True:
            time.sleep(15)
            res = {}

            def probar():
                try:
                    res["v"] = ventana.evaluate_js("1+1")
                except Exception as e:
                    res["e"] = e
            t = threading.Thread(target=probar, daemon=True)
            t.start()
            t.join(10)
            fallas = 0 if res.get("v") == 2 else fallas + 1
            if fallas >= 2:
                api._muerta = True
                reabrir("La ventana dejó de responder (se cayó su motor WebView2)")

    def al_iniciar():
        if config.CFG.get("movil"):
            threading.Thread(target=movil.iniciar, args=(api._nucleo,), daemon=True).start()
        threading.Thread(target=arrancar_nucleo, args=(api,), daemon=True).start()
        threading.Thread(target=vigilar_ram, daemon=True).start()
        threading.Thread(target=vigilar_ventana, daemon=True).start()

    print(f"\n[{datetime.now():%H:%M:%S}] Ventana abierta. RAM libre: "
          f"{psutil.virtual_memory().available / 2**30:.1f} GB", file=_LOG)
    webview.start(al_iniciar, debug="--debug" in sys.argv)

    # la ventana terminó: si no fue el usuario ni "adiós Jarvis", se cayó -> reabrir (máx. 3 veces seguidas)
    if not estado["cerrada_por_usuario"] and api._nucleo.activo:
        reabrir("La ventana se cerró sola")
    else:
        print(f"\n[{datetime.now():%H:%M:%S}] Ventana cerrada por el usuario.", file=_LOG)
    os._exit(0)


if __name__ == "__main__":
    main()
