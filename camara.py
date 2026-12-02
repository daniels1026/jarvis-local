"""
Cámara (opcional y APAGADA por defecto, por privacidad).

1. Presencia: detecta si estás frente al PC con un detector de rostros local (YuNet de OpenCV, 230 KB).
   - Cuando te vas (nadie frente a la cámara unos minutos): Jarvis se calla, guarda los avisos y, si quieres,
     silencia el PC.
   - Cuando vuelves: te saluda y te cuenta los avisos que llegaron mientras no estabas.
2. "Mira lo que te muestro": toma UNA foto y la analiza con el modelo de visión local (qwen3-vl).

Privacidad: las imágenes solo viven en la memoria RAM y se descartan; nunca se guardan fotos salvo que lo pidas
("…y guárdala"). Mientras la cámara está encendida la interfaz muestra un indicador rojo. Nada sale del PC.
"""

import os
import threading
import time
from datetime import datetime

import numpy as np

import config
import herramientas as H
from config import CFG
from herramientas import herramienta

BASE = os.path.dirname(os.path.abspath(__file__))
MODELO = os.path.join(BASE, "modelos", "camara", "face_detection_yunet_2023mar.onnx")
URL_MODELO = ("https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/"
              "face_detection_yunet_2023mar.onnx")
CARPETA_FOTOS = os.path.join(BASE, "imagenes")

_nucleo = None
_hilo = None
_parar = threading.Event()
_lock = threading.Lock()
_ultimo_cuadro = None                # último cuadro (solo en RAM) para "mira lo que te muestro"
ESTADO = {"activa": False, "presente": None, "ultima_cara": 0.0, "ausente_desde": None, "error": ""}
_pendientes = []                     # avisos que llegaron mientras no estabas
_restaurar = {}                      # lo que se cambió al irte (voz, volumen) para devolverlo al volver


# =============================================================================
# CÁMARA Y DETECTOR
# =============================================================================
def _emitir(**d):
    H._emitir("camara", **d)


def abrir_camara(indice=None):
    import cv2
    indice = int(CFG.get("camara_indice", 0) if indice is None else indice)
    for api in (cv2.CAP_MSMF, cv2.CAP_DSHOW, cv2.CAP_ANY):
        cap = cv2.VideoCapture(indice, api)
        if cap.isOpened():
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            return cap
        cap.release()
    raise RuntimeError("No encontré ninguna cámara (¿está conectada o la usa otro programa?).")


def _modelo():
    if not os.path.exists(MODELO):
        import requests
        os.makedirs(os.path.dirname(MODELO), exist_ok=True)
        r = requests.get(URL_MODELO, timeout=30)
        r.raise_for_status()
        with open(MODELO, "wb") as f:
            f.write(r.content)
    return MODELO


class Detector:
    """Rostros con YuNet (OpenCV). caras(cuadro_bgr) -> lista de (x, y, w, h, confianza)."""

    def __init__(self, umbral=0.75):
        import cv2
        self.det = cv2.FaceDetectorYN.create(_modelo(), "", (320, 240), umbral, 0.3, 50)

    def caras(self, cuadro):
        import cv2
        h, w = cuadro.shape[:2]
        esc = 320 / max(w, 1)
        peq = cv2.resize(cuadro, (320, max(1, int(h * esc))))
        self.det.setInputSize((peq.shape[1], peq.shape[0]))
        _, res = self.det.detect(peq)
        if res is None:
            return []
        return [(int(r[0] / esc), int(r[1] / esc), int(r[2] / esc), int(r[3] / esc), float(r[-1])) for r in res]


# =============================================================================
# PRESENCIA
# =============================================================================
class Presencia:
    """Máquina de estados: presente <-> ausente. Separada de la cámara para poder probarla."""

    def __init__(self, ausencia_s, al_irse, al_volver):
        self.ausencia_s, self.al_irse, self.al_volver = ausencia_s, al_irse, al_volver
        self.presente, self.ultima_cara, self.ausente_desde = None, time.time(), None

    def cuadro(self, hay_cara, ahora=None):
        ahora = ahora or time.time()
        if hay_cara:
            self.ultima_cara = ahora
            if self.presente is False:
                fuera = ahora - (self.ausente_desde or ahora)
                self.presente, self.ausente_desde = True, None
                self.al_volver(fuera)
            elif self.presente is None:
                self.presente = True
        elif self.presente is not False and ahora - self.ultima_cara >= self.ausencia_s:
            self.presente, self.ausente_desde = False, self.ultima_cara
            self.al_irse()


def _al_irse():
    ESTADO.update(presente=False, ausente_desde=time.time())
    print(f"  [cámara] {datetime.now():%H:%M} el usuario se fue")
    _emitir(activa=True, presente=False)
    if _nucleo is None:
        return
    voz = getattr(_nucleo, "voz", None)
    if voz is not None:
        voz.detener()
        _restaurar["voz"] = voz.activa
        voz.activa = False                     # que no hable solo a un cuarto vacío
    if CFG.get("camara_silenciar_pc", False):
        try:
            v = _volumen()
            if not v.GetMute():
                v.SetMute(1, None)
                _restaurar["mute"] = True
        except Exception as e:
            print(f"  [cámara] no pude silenciar: {e}")


def _al_volver(fuera_s):
    ESTADO.update(presente=True, ausente_desde=None)
    print(f"  [cámara] {datetime.now():%H:%M} el usuario volvió ({fuera_s / 60:.0f} min fuera)")
    _emitir(activa=True, presente=True)
    if _nucleo is None:
        return
    voz = getattr(_nucleo, "voz", None)
    if voz is not None and "voz" in _restaurar:
        voz.activa = _restaurar.pop("voz")
    if _restaurar.pop("mute", False):
        try:
            _volumen().SetMute(0, None)
        except Exception:
            pass
    if not CFG.get("camara_saludar", True):
        return
    nombre = _nucleo.nombre() if hasattr(_nucleo, "nombre") else "señor"
    texto = f"Bienvenido de vuelta, {nombre}."
    avisos, _pendientes[:] = _pendientes[:], []
    if avisos:
        texto += (" Mientras no estaba llegó este aviso: " if len(avisos) == 1 else
                  f" Mientras no estaba llegaron {len(avisos)} avisos: ") + "; ".join(avisos[:5]) + "."
    _nucleo.avisar(texto)


def al_evento(tipo, datos):
    """Guarda los avisos (recordatorios…) que llegan mientras el usuario no está, para contárselos al volver."""
    if tipo == "aviso" and ESTADO["presente"] is False and not str(datos.get("texto", "")).startswith("Bienvenido"):
        _pendientes.append(str(datos.get("texto", ""))[:200])
        del _pendientes[:-10]


def _volumen():
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    from ctypes import POINTER, cast
    dev = AudioUtilities.GetSpeakers()
    return cast(dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None), POINTER(IAudioEndpointVolume))


def _bucle():
    global _ultimo_cuadro
    try:
        cap = abrir_camara()
        det = Detector()
    except Exception as e:
        ESTADO.update(activa=False, error=str(e))
        _emitir(activa=False, error=str(e))
        H._emitir("sistema", texto=f"📷 No pude usar la cámara: {e}")
        return
    ESTADO.update(activa=True, error="")
    _emitir(activa=True, presente=None)
    p = Presencia(float(CFG.get("camara_ausencia_min", 3)) * 60, _al_irse, _al_volver)
    try:
        while not _parar.is_set():
            ok, cuadro = cap.read()
            if not ok:
                time.sleep(1)
                continue
            with _lock:
                _ultimo_cuadro = cuadro
            try:
                hay = bool(det.caras(cuadro))
            except Exception:
                hay = False
            if hay:
                ESTADO["ultima_cara"] = time.time()
            p.cuadro(hay)
            _parar.wait(1.0)                   # 1 cuadro por segundo basta y casi no gasta CPU
    finally:
        cap.release()
        with _lock:
            _ultimo_cuadro = None              # nada de imágenes guardadas al apagar
        if ESTADO["presente"] is False:          # se apagó estando "ausente": devolver voz y volumen
            CFG_saludo = CFG.get("camara_saludar", True)
            CFG["camara_saludar"] = False
            try:
                _al_volver(0)
            finally:
                CFG["camara_saludar"] = CFG_saludo
        ESTADO.update(activa=False, presente=None)
        _emitir(activa=False)


def iniciar(nucleo=None):
    """Enciende la detección de presencia (solo si el usuario la activó)."""
    global _nucleo, _hilo
    if nucleo is not None:
        _nucleo = nucleo
    if _hilo is not None and _hilo.is_alive():
        return
    _parar.clear()
    _hilo = threading.Thread(target=_bucle, daemon=True, name="camara")
    _hilo.start()


def detener():
    _parar.set()


# =============================================================================
# HERRAMIENTAS
# =============================================================================
def tomar_foto():
    """Un cuadro de la cámara (BGR). Si la presencia está activa, reutiliza su cuadro; si no, abre y cierra la cámara."""
    with _lock:
        if _ultimo_cuadro is not None:
            return _ultimo_cuadro.copy()
    _emitir(activa=True, foto=True)
    try:
        cap = abrir_camara()
        try:
            cuadro = None
            fin = time.time() + 3
            while time.time() < fin:            # los primeros cuadros salen oscuros (auto-exposición)
                ok, c = cap.read()
                if ok:
                    cuadro = c
            if cuadro is None:
                raise RuntimeError("La cámara no entregó imagen.")
            return cuadro
        finally:
            cap.release()
    finally:
        if not ESTADO["activa"]:
            _emitir(activa=False)


@herramienta("Toma UNA foto con la cámara del PC y la analiza. Úsala cuando el usuario diga 'mira lo que te muestro', "
             "'¿qué tengo en la mano?', 'mira esto', 'lee este papel'. La foto no se guarda salvo que pida guardarla.",
             pregunta=("string", "Qué quiere saber de lo que muestra", True),
             guardar=("boolean", "True solo si el usuario pidió guardar la foto", False))
def mirar_camara(pregunta, guardar=False):
    import cv2
    from PIL import Image
    import vision
    try:
        cuadro = tomar_foto()
    except Exception as e:
        return f"No pude usar la cámara: {e}"
    img = Image.fromarray(cv2.cvtColor(cuadro, cv2.COLOR_BGR2RGB))
    extra = ""
    if guardar:
        os.makedirs(CARPETA_FOTOS, exist_ok=True)
        ruta = os.path.join(CARPETA_FOTOS, f"camara_{datetime.now():%Y%m%d_%H%M%S}.jpg")
        img.save(ruta, quality=90)
        H._emitir("imagen", ruta=ruta, titulo="Foto de la cámara")
        extra = f"\n(Foto guardada en {ruta})"
    try:
        return vision.preguntar(img, pregunta) + extra
    finally:
        del img, cuadro                         # sin copia en disco salvo que lo pidiera


@herramienta("Enciende o apaga la detección de presencia con la cámara (saluda al volver, se calla al irte). "
             "Encenderla siempre pide permiso.",
             activar=("boolean", "True = encender, False = apagar", True))
def camara_presencia(activar):
    if activar:
        if not H._confirmar("¿Enciendo la cámara para saber si estás frente al PC?\n"
                            "Las imágenes no se guardan ni salen del PC; verás un indicador rojo mientras esté encendida."):
            return "El usuario no autorizó encender la cámara."
        config.guardar({"camara": True})
        iniciar()
        time.sleep(2)
        return ESTADO["error"] and f"No pude encender la cámara: {ESTADO['error']}" or \
            "Detección de presencia encendida (indicador rojo en la interfaz)."
    config.guardar({"camara": False})
    detener()
    return "Cámara apagada."
