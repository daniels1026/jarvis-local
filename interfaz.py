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

import psutil
import webview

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

    def stats(self):
        ram = psutil.virtual_memory()
        return {"cpu": psutil.cpu_percent(), "ram": ram.percent,
                "memoria": len(self._nucleo.memoria.datos) if self._nucleo and hasattr(self._nucleo, "memoria") else 0,
                "docs": len(self._nucleo.biblioteca.archivos) if self._nucleo and hasattr(self._nucleo, "biblioteca") else 0}

    def abrir_carpeta(self, cual):
        rutas = {"documentos": os.path.join(BASE, "documentos"), "proyecto": BASE}
        os.startfile(rutas.get(cual, BASE))

    def ver_memoria(self):
        if self._nucleo and hasattr(self._nucleo, "memoria"):
            return [d["texto"] for d in self._nucleo.memoria.datos]
        return []

    # ---- de Python hacia la página ----
    def evento(self, tipo, datos):
        ev = {"tipo": tipo, **datos}
        with self._lock:
            if not self._js_listo:
                self._pendientes.append(ev)
                return
        self._enviar(ev)

    def _enviar(self, ev):
        try:
            self._ventana.evaluate_js(f"window.jarvisEvento && window.jarvisEvento({json.dumps(ev, ensure_ascii=False)})")
        except Exception:
            pass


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

    ventana = webview.create_window(
        "J.A.R.V.I.S.", url=os.path.join(BASE, "ui", "index.html"), js_api=api,
        width=1180, height=760, min_size=(380, 560), background_color="#03070c")
    api._ventana = ventana

    # ocultar la ventana mientras JARVIS toma una captura de pantalla
    vision.antes_de_captura = lambda: ventana.minimize()
    vision.despues_de_captura = lambda: ventana.restore()

    def al_iniciar():
        threading.Thread(target=arrancar_nucleo, args=(api,), daemon=True).start()

    webview.start(al_iniciar, debug="--debug" in sys.argv)
    os._exit(0)


if __name__ == "__main__":
    main()
