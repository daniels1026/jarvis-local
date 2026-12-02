"""
Traductor en vivo: escucha el AUDIO DEL PC (videos, reuniones, series, juegos) y muestra subtítulos traducidos al
español en una ventanita flotante siempre visible.

- Captura el sonido que sale por los parlantes (WASAPI loopback, librería soundcard): no usa el micrófono.
- Whisper (el mismo de Jarvis) transcribe y detecta el idioma; si no es español, el cerebro local lo traduce.
- Se enciende con el botón 🌐 de la interfaz o por voz ("Jarvis, traduce lo que suena", "apaga el traductor").
- Nada sale del PC. Retraso típico: 2 a 4 segundos detrás del audio.
"""

import queue
import re
import threading
import time

import numpy as np
import requests

import config
import herramientas as H
from config import CFG
from herramientas import herramienta

SR = 16000
_activo = threading.Event()
_hilos = []
_nucleo = None
_whisper = None
ESTADO = {"activo": False, "idioma": "", "lineas": 0, "error": ""}

# la interfaz se registra aquí para mostrar / cerrar la ventana de subtítulos
abrir_ventana = None
cerrar_ventana = None

IDIOMAS = {"en": "inglés", "pt": "portugués", "fr": "francés", "de": "alemán", "it": "italiano", "ja": "japonés",
           "ko": "coreano", "zh": "chino", "ru": "ruso", "es": "español"}


def _mostrar(original, traduccion, idioma):
    H._emitir("subtitulo", original=original, texto=traduccion, idioma=IDIOMAS.get(idioma, idioma))
    if abrir_ventana is None:
        print(f"  [{idioma}] {original}\n  [es] {traduccion}")


# =============================================================================
# CAPTURA DEL AUDIO DEL SISTEMA
# =============================================================================
def _hablando_jarvis():
    voz = getattr(_nucleo, "voz", None)
    return bool(voz is not None and voz.cola.unfinished_tasks)


def _capturar(cola):
    import soundcard as sc
    from scipy.signal import resample_poly
    try:
        parlante = sc.default_speaker()
        mic = sc.get_microphone(id=str(parlante.name), include_loopback=True)
    except Exception as e:
        ESTADO["error"] = f"No pude escuchar el audio del PC: {e}"
        H._emitir("sistema", texto="🌐 " + ESTADO["error"])
        _activo.clear()
        return
    bloque = 0.25                                       # segundos por lectura
    voz, silencio, umbral = [], 0.0, 0.004
    with mic.recorder(samplerate=48000, channels=1, blocksize=1024) as rec:
        while _activo.is_set():
            a = rec.record(numframes=int(48000 * bloque))
            a = resample_poly(a.mean(axis=1) if a.ndim > 1 else a, 1, 3).astype(np.float32)
            if _hablando_jarvis():                       # no traducir la propia voz de Jarvis
                voz, silencio = [], 0.0
                continue
            rms = float(np.sqrt(np.mean(a ** 2))) if a.size else 0.0
            if rms > umbral:
                voz.append(a)
                silencio = 0.0
            elif voz:
                voz.append(a)
                silencio += bloque
            dur = len(voz) * bloque
            # cortar en una pausa (0.5 s) o a los 7 s aunque sigan hablando, para que el subtítulo no se atrase
            if voz and (silencio >= 0.5 or dur >= 7):
                if dur - silencio >= 0.6:
                    cola.put(np.concatenate(voz))
                voz, silencio = [], 0.0


# =============================================================================
# TRANSCRIBIR Y TRADUCIR
# =============================================================================
def _modelo_whisper():
    global _whisper
    oido = getattr(_nucleo, "oido", None)
    if oido is not None:
        return oido.whisper
    if _whisper is None:
        from faster_whisper import WhisperModel
        try:
            _whisper = WhisperModel(CFG.get("modelo_whisper", "small"), device="cuda", compute_type="float16")
        except Exception:
            _whisper = WhisperModel(CFG.get("modelo_whisper", "small"), device="cpu", compute_type="int8")
    return _whisper


def transcribir(audio):
    """-> (texto, idioma)"""
    segs, info = _modelo_whisper().transcribe(audio, beam_size=1, vad_filter=True, condition_on_previous_text=False)
    texto = " ".join(s.text.strip() for s in segs if s.no_speech_prob < 0.6 and s.avg_logprob > -1.0).strip()
    return texto, info.language


def traducir(texto, idioma, contexto=()):
    """Traduce al español con el cerebro local (mismo modelo y contexto que Jarvis: no recarga nada)."""
    previo = ("Frases anteriores (solo como contexto): " + " / ".join(contexto) + "\n") if contexto else ""
    cuerpo = {"model": CFG.get("modelo_llm"), "stream": False, "think": False, "keep_alive": "30m",
              "options": {"temperature": 0.2, "num_ctx": int(CFG.get("contexto", 12288))},
              "messages": [{"role": "system", "content": "Eres un traductor de subtítulos. Traduce al español natural "
                                                         "de Latinoamérica. Responde SOLO con la traducción, sin "
                                                         "comillas ni explicaciones."},
                           {"role": "user", "content": f"{previo}Traduce del {IDIOMAS.get(idioma, idioma)}: {texto}"}]}
    r = requests.post(config.ollama("/api/chat"), json=cuerpo, timeout=60)
    r.raise_for_status()
    t = r.json()["message"]["content"]
    return re.sub(r"(?s)<think>.*?</think>", "", t).strip().strip('"«»')


def _procesar(cola):
    contexto = []
    while _activo.is_set():
        try:
            audio = cola.get(timeout=0.5)
        except queue.Empty:
            continue
        while cola.qsize() > 2:                            # muy atrasado: saltar al audio más reciente
            audio = cola.get_nowait()
        try:
            texto, idioma = transcribir(audio)
            if not texto or len(re.findall(r"\w{2,}", texto)) == 0:
                continue
            ESTADO["idioma"] = idioma
            trad = texto if idioma == "es" else traducir(texto, idioma, contexto[-2:])
            contexto.append(texto)
            ESTADO["lineas"] += 1
            _mostrar(texto, trad, idioma)
        except Exception as e:
            print(f"  [traductor] {e}")


def iniciar(nucleo=None):
    global _nucleo
    if nucleo is not None:
        _nucleo = nucleo
    if _activo.is_set():
        return True
    _activo.set()
    ESTADO.update(activo=True, error="", lineas=0)
    cola = queue.Queue()
    _hilos[:] = [threading.Thread(target=_capturar, args=(cola,), daemon=True, name="traductor-oido"),
                 threading.Thread(target=_procesar, args=(cola,), daemon=True, name="traductor")]
    for h in _hilos:
        h.start()
    if abrir_ventana:
        abrir_ventana()
    H._emitir("traductor", activo=True)
    return True


def detener():
    _activo.clear()
    ESTADO["activo"] = False
    if cerrar_ventana:
        cerrar_ventana()
    H._emitir("traductor", activo=False)


@herramienta("Enciende o apaga el traductor en vivo: escucha el audio que suena en el PC (videos, reuniones, series) "
             "y muestra subtítulos en español en una ventanita siempre visible. Úsala para 'traduce lo que suena', "
             "'pon subtítulos', 'apaga el traductor'.",
             activar=("boolean", "True = encender, False = apagar", True))
def traductor_en_vivo(activar):
    if activar:
        iniciar()
        time.sleep(1)
        return ESTADO["error"] or "Traductor encendido: los subtítulos aparecen en la ventanita de abajo."
    detener()
    return "Traductor apagado."
