"""Visión de JARVIS: mirar la pantalla o una imagen con un modelo de visión local (Ollama)."""

import base64
import io
import os

import requests
from PIL import Image

import config
from config import CFG
MODELO_VISION = CFG["modelo_vision"]
LADO_MAX = 1600

# la interfaz se registra aquí para ocultarse mientras se toma la captura
antes_de_captura = None
despues_de_captura = None


def _a_b64(img):
    img = img.convert("RGB")
    img.thumbnail((LADO_MAX, LADO_MAX))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode()


def capturar_pantalla(monitor=1):
    import time
    import mss
    if antes_de_captura:
        antes_de_captura()
        time.sleep(0.35)
    try:
        with mss.mss() as s:
            mons = s.monitors
            m = mons[monitor] if 0 <= monitor < len(mons) else mons[1]
            shot = s.grab(m)
            return Image.frombytes("RGB", shot.size, shot.rgb)
    finally:
        if despues_de_captura:
            despues_de_captura()


def preguntar(img, pregunta):
    sistema = ("Eres los ojos de un asistente de voz. Describe lo que se ve con precisión y en español. "
               "Si hay texto relevante (errores, títulos, números), cítalo exacto. Sé conciso: máximo 6 frases.")
    cuerpo = {"model": MODELO_VISION, "stream": False, "keep_alive": "2m",
              "options": {"temperature": 0.2, "num_ctx": 8192},
              "messages": [{"role": "system", "content": sistema},
                           {"role": "user", "content": pregunta or "¿Qué se ve en esta imagen?",
                            "images": [_a_b64(img)]}]}
    for think in (False, None):            # algunos modelos no aceptan el parámetro think
        if think is not None:
            cuerpo["think"] = think
        else:
            cuerpo.pop("think", None)
        r = requests.post(config.ollama("/api/chat"), json=cuerpo, timeout=300)
        if r.ok:
            return r.json()["message"]["content"].strip()
    r.raise_for_status()


def ver_pantalla(pregunta, monitor=1):
    return preguntar(capturar_pantalla(monitor), pregunta)


def ver_imagen(ruta, pregunta):
    if not os.path.exists(ruta):
        return f"No existe la imagen {ruta}."
    return preguntar(Image.open(ruta), pregunta)


def transcribir(img):
    """Pasa a texto una foto de un cuaderno, pizarra o documento, conservando su estructura (en Markdown)."""
    sistema = ("Transcribes fotos de apuntes escritos a mano o impresos. Copia TODO el texto exactamente como está, "
               "en su idioma original, sin resumir ni comentar. Usa Markdown sencillo: '# ' para títulos, '- ' para "
               "viñetas, '1. ' para listas numeradas y **negrita** para lo subrayado o resaltado. Las fórmulas "
               "escríbelas en texto plano. Si una palabra no se entiende, pon [?]. Responde solo con la transcripción.")
    img = img.convert("RGB")
    img.thumbnail((2000, 2000))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    cuerpo = {"model": MODELO_VISION, "stream": False, "keep_alive": "2m", "think": False,
              "options": {"temperature": 0, "num_ctx": 12288, "num_predict": 4096},
              "messages": [{"role": "system", "content": sistema},
                           {"role": "user", "content": "Transcribe esta página.",
                            "images": [base64.b64encode(buf.getvalue()).decode()]}]}
    r = requests.post(config.ollama("/api/chat"), json=cuerpo, timeout=600)
    if not r.ok:
        cuerpo.pop("think")
        r = requests.post(config.ollama("/api/chat"), json=cuerpo, timeout=600)
    r.raise_for_status()
    return r.json()["message"]["content"].strip()
