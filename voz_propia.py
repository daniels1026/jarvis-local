"""
"Que solo obedezca mi voz": reconocimiento de hablante 100% local.

Registro: el usuario lee unas frases; se calcula su "huella de voz" (embedding de 256 números con el modelo
WeSpeaker ResNet34 vía sherpa-onnx, ~26 MB en modelos/voz). Luego, cada orden que Jarvis oye se compara con
esa huella: si no se parece lo suficiente, se ignora (televisor, música, Discord, otras personas).
"""

import glob
import os
import shutil
import threading
import urllib.request
import wave

import numpy as np

import config
from config import CFG

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(BASE, "modelos", "voz")
MUESTRAS = os.path.join(CARPETA, "mis_muestras")
HUELLA = os.path.join(CARPETA, "mi_huella.npy")
MODELO = os.path.join(CARPETA, "wespeaker_en_voxceleb_resnet34.onnx")
URL_MODELO = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/"
              "wespeaker_en_voxceleb_resnet34.onnx")
SR = 16000
FRASES = ["Jarvis, abre Spotify y pon música tranquila.",
          "Hola Jarvis, ¿qué tengo pendiente para hoy?",
          "Recuérdame mañana a las tres llamar al cliente.",
          "¿Cuánto vendí esta semana y quién me debe?",
          "Jarvis, mándale un mensaje a Ana por WhatsApp.",
          "Pon el volumen en treinta y abre el navegador."]
_lock = threading.Lock()
_estado = {"ext": None, "huella": None, "mtime": None}


def disponible():
    try:
        import sherpa_onnx  # noqa: F401
        return True
    except Exception:
        return False


def _extractor():
    import sherpa_onnx
    if _estado["ext"] is None:
        if not os.path.exists(MODELO):
            os.makedirs(CARPETA, exist_ok=True)
            urllib.request.urlretrieve(URL_MODELO, MODELO + ".tmp")
            os.replace(MODELO + ".tmp", MODELO)
        cfg = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=MODELO, num_threads=2)
        _estado["ext"] = sherpa_onnx.SpeakerEmbeddingExtractor(cfg)
    return _estado["ext"]


def huella_de(audio_f32):
    ext = _extractor()
    s = ext.create_stream()
    s.accept_waveform(SR, np.asarray(audio_f32, dtype=np.float32))
    s.input_finished()
    e = np.array(ext.compute(s), dtype=np.float32)
    return e / (np.linalg.norm(e) + 1e-9)


def _leer_wav(ruta):
    with wave.open(ruta, "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768


# =============================================================================
# registro
# =============================================================================
def grabar(indice, segundos=4.0):
    """Graba al usuario leyendo FRASES[indice]. Devuelve {ok, n, pico, mensaje}."""
    import sounddevice as sd
    os.makedirs(MUESTRAS, exist_ok=True)
    audio = sd.rec(int(segundos * SR), samplerate=SR, channels=1, dtype="int16", device=CFG.get("microfono"))
    sd.wait()
    audio = audio[:, 0]
    pico = int(np.abs(audio).max())
    if pico < 400:
        return {"ok": False, "pico": pico, "n": contar(),
                "mensaje": "No te escuché bien (¿micrófono en mute?). Repite la frase un poco más fuerte."}
    with wave.open(os.path.join(MUESTRAS, f"frase_{int(indice) + 1:02d}.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(audio.tobytes())
    return {"ok": True, "pico": pico, "n": contar(), "mensaje": "Grabado."}


def contar():
    return len(glob.glob(os.path.join(MUESTRAS, "*.wav")))


def entrenar():
    """Calcula la huella de voz con las muestras grabadas y un umbral a la medida."""
    clips = sorted(glob.glob(os.path.join(MUESTRAS, "*.wav")))
    if len(clips) < 4:
        return {"ok": False, "mensaje": f"Faltan grabaciones: tienes {len(clips)} de al menos 4."}
    try:
        hs = [huella_de(_leer_wav(c)) for c in clips]
    except Exception as e:
        return {"ok": False, "mensaje": f"No pude calcular tu huella de voz: {e}"}
    huella = np.mean(hs, axis=0)
    huella /= np.linalg.norm(huella)
    propias = [float(np.dot(huella, h)) for h in hs]
    # umbral: un margen por debajo de lo parecida que es tu voz consigo misma (entre 0,45 y 0,70)
    umbral = round(max(0.45, min(0.70, float(np.mean(propias)) - 0.20)), 3)
    os.makedirs(CARPETA, exist_ok=True)
    np.save(HUELLA, huella)
    config.guardar({"voz_huella": HUELLA, "umbral_hablante": umbral, "solo_mi_voz": True})
    _estado["mtime"] = None
    return {"ok": True, "umbral": umbral,
            "mensaje": f"¡Listo! Desde ahora solo obedezco tu voz (consistencia {np.mean(propias):.2f}, umbral {umbral})."}


def borrar():
    shutil.rmtree(MUESTRAS, ignore_errors=True)
    try:
        os.remove(HUELLA)
    except OSError:
        pass
    config.guardar({"voz_huella": "", "solo_mi_voz": False})
    _estado["huella"] = None
    return {"ok": True, "mensaje": "Huella de voz borrada: vuelvo a obedecer a cualquier voz."}


# =============================================================================
# uso: ¿esta orden la dijo el usuario?
# =============================================================================
def activo():
    return bool(CFG.get("solo_mi_voz")) and bool(CFG.get("voz_huella")) and os.path.exists(CFG.get("voz_huella"))


def es_el_usuario(audio_f32):
    """(True/False, similitud). Si no hay huella registrada, siempre True."""
    if not activo():
        return True, 1.0
    with _lock:
        ruta = CFG["voz_huella"]
        m = os.path.getmtime(ruta)
        if _estado["mtime"] != m:
            _estado["huella"], _estado["mtime"] = np.load(ruta), m
        try:
            sim = float(np.dot(_estado["huella"], huella_de(audio_f32)))
        except Exception:
            return True, 1.0                      # ante un error, no bloquear al usuario
    return sim >= float(CFG.get("umbral_hablante", 0.55)), sim
