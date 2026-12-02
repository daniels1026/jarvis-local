"""
Voz más natural para Jarvis: Kokoro (modelo ONNX de 82 M parámetros, corre en la CPU, sin internet).

- Voces en español: em_alex (hombre), ef_dora (mujer), em_santa (hombre, grave).
- Archivos: kokoro-v1.0.onnx (~310 MB) y voices-v1.0.bin (~27 MB). Se buscan en modelos/kokoro/ y en JARVIS/
  (la carpeta del Jarvis anterior). Si faltan, se pueden descargar desde Ajustes (con permiso).
- Si Kokoro falla, Jarvis sigue con Piper (la voz de siempre).
"""

import os

import numpy as np

from config import CFG

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(BASE, "modelos", "kokoro")
ARCHIVOS = {"kokoro-v1.0.onnx": 325_532_387, "voices-v1.0.bin": 28_214_398}
URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
VOCES = {"em_alex": "Alex (hombre)", "ef_dora": "Dora (mujer)", "em_santa": "Santa (hombre, grave)"}


def rutas():
    """(modelo, voces) si los archivos existen en modelos/kokoro o en JARVIS/; si no, None."""
    for d in (CARPETA, os.path.join(BASE, "JARVIS")):
        m, v = os.path.join(d, "kokoro-v1.0.onnx"), os.path.join(d, "voices-v1.0.bin")
        if os.path.exists(m) and os.path.exists(v) and os.path.getsize(m) > 100e6:
            return m, v
    return None


def disponible():
    try:
        import kokoro_onnx  # noqa: F401
    except Exception:
        return False
    return rutas() is not None


def cargar():
    from kokoro_onnx import Kokoro
    r = rutas()
    if r is None:
        raise FileNotFoundError("faltan kokoro-v1.0.onnx y voices-v1.0.bin (descárgalos desde Ajustes)")
    return Kokoro(*r)


def sintetizar(kokoro, texto, voz=None, velocidad=None):
    """Texto -> (int16, frecuencia)."""
    voz = voz or CFG.get("voz_kokoro") or "em_alex"
    # velocidad_voz de Piper es "length_scale" (>1 = más lento); en Kokoro es al revés
    vel = velocidad or 1.0 / max(0.5, float(CFG.get("velocidad_voz", 1.0)))
    a, sr = kokoro.create(texto, voice=voz, speed=max(0.6, min(1.6, vel)), lang="es")
    return (np.clip(a, -1, 1) * 32767).astype(np.int16), sr


def descargar(avance=print):
    """Descarga los dos archivos a modelos/kokoro (~350 MB)."""
    import requests
    os.makedirs(CARPETA, exist_ok=True)
    for nombre, tam in ARCHIVOS.items():
        destino = os.path.join(CARPETA, nombre)
        if os.path.exists(destino) and os.path.getsize(destino) == tam:
            continue
        tmp = destino + ".parcial"
        with requests.get(URL + nombre, stream=True, timeout=30) as r:
            r.raise_for_status()
            hecho = 0
            with open(tmp, "wb") as f:
                for trozo in r.iter_content(1 << 20):
                    f.write(trozo)
                    hecho += len(trozo)
                    if hecho % (50 << 20) < (1 << 20):
                        avance(f"Descargando {nombre}: {hecho >> 20} de {tam >> 20} MB")
        os.replace(tmp, destino)
    return rutas() is not None
