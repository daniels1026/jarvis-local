"""
Crear imágenes 100% local (Stable Diffusion Turbo con diffusers). Las imágenes se guardan en imagenes/
y se muestran en la interfaz.

En una tarjeta de 8 GB el cerebro (qwen3:8b) y el generador no caben a la vez: antes de generar se
descargan los modelos de Ollama de la GPU (se recargan solos en la siguiente pregunta).
La primera vez se descarga el modelo de imágenes (~2,5 GB) a modelos/huggingface.
"""

import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime

import requests

import config
import herramientas as H
from config import CFG
from herramientas import herramienta

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(BASE, "imagenes")
_PROHIBIDO = re.compile(r"\b(child|children|kid|kids|minor|minors|teen|teenager|underage|loli|niñ[oa]s?|menor(es)?|"
                        r"adolescente)\b.*\b(nude|naked|sexual|sexy|erotic|desnud[oa]|sexual|er[oó]tic[oa])\b|"
                        r"\b(nude|naked|sexual|sexy|erotic|desnud[oa]|er[oó]tic[oa])\b.*\b(child|children|kid|kids|"
                        r"minor|minors|teen|underage|niñ[oa]s?|menor(es)?|adolescente)\b", re.I)


def _liberar_gpu():
    """Saca los modelos de Ollama de la tarjeta de video (solo si corren en este PC)."""
    if CFG.get("modo_cliente"):
        return
    try:
        cargados = requests.get(config.ollama("/api/ps"), timeout=5).json().get("models", [])
        for m in cargados:
            requests.post(config.ollama("/api/generate"), json={"model": m["name"], "keep_alive": 0}, timeout=30)
    except Exception:
        pass


@herramienta("Crea una imagen nueva a partir de una descripción (ilustraciones, logos, fondos, ideas visuales), "
             "100% local. Tarda entre 10 segundos y un minuto; la primera vez descarga el modelo. "
             "Escribe el prompt en INGLÉS, detallado (sujeto, estilo, colores, iluminación).",
             prompt_ingles=("string", "Descripción detallada de la imagen EN INGLÉS", True),
             evitar=("string", "Qué NO debe aparecer, en inglés (opcional)", False),
             formato=("string", "Forma de la imagen", False, ["cuadrada", "horizontal", "vertical"]))
def generar_imagen(prompt_ingles, evitar="", formato="cuadrada"):
    if _PROHIBIDO.search(prompt_ingles):
        return "No genero ese tipo de imagen."
    import importlib.util
    if not (importlib.util.find_spec("diffusers") and importlib.util.find_spec("torch")):
        return ("La creación de imágenes no está instalada en este PC. Para activarla ejecuta en la carpeta de "
                "Jarvis: powershell -ExecutionPolicy Bypass -File instalar.ps1 -ConImagenes (descarga ~5 GB).")
    modelo = CFG.get("modelo_imagen") or "stabilityai/sd-turbo"
    xl = "xl" in modelo.lower()
    lado = 1024 if xl else 512
    ancho, alto = {"horizontal": (int(lado * 1.5) // 64 * 64, lado), "vertical": (lado, int(lado * 1.5) // 64 * 64)
                   }.get(formato, (lado, lado))
    os.makedirs(CARPETA, exist_ok=True)
    nombre = re.sub(r"[^\w]+", "_", prompt_ingles)[:40].strip("_") or "imagen"
    salida = os.path.join(CARPETA, f"{datetime.now():%Y%m%d_%H%M%S}_{nombre}.png")
    if H.SIMULAR:
        return f"[simulado] imagen {ancho}x{alto} con {modelo}: {prompt_ingles[:80]}"
    primera = not os.path.isdir(os.path.join(os.environ.get("HF_HOME", ""), "hub",
                                             "models--" + modelo.replace("/", "--")))
    H._avisar("Creando la imagen. La primera vez descargo el modelo, puede tardar varios minutos."
              if primera else "Creando la imagen, un momento.")
    _liberar_gpu()
    params = {"modelo": modelo, "prompt": prompt_ingles, "negativo": evitar, "ancho": ancho, "alto": alto,
              "pasos": int(CFG.get("pasos_imagen", 4)), "guia": 0.0, "salida": salida}
    exe = sys.executable
    if exe.lower().endswith("pythonw.exe") and os.path.exists(exe[:-5] + ".exe"):
        exe = exe[:-5] + ".exe"
    t0 = time.time()
    try:
        r = subprocess.run([exe, "-X", "utf8", os.path.join(BASE, "imagen_worker.py"), json.dumps(params)],
                           capture_output=True, timeout=1800, cwd=BASE,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                           env={**os.environ, "PYTHONIOENCODING": "utf-8", "HF_HUB_DISABLE_SYMLINKS_WARNING": "1"})
    except subprocess.TimeoutExpired:
        return "La generación tardó demasiado y se canceló."
    lineas = [l for l in r.stdout.decode("utf-8", "ignore").splitlines() if l.startswith("{")]
    try:
        res = json.loads(lineas[-1])
    except Exception:
        return "No se pudo generar la imagen: " + r.stderr.decode("utf-8", "ignore").strip()[-400:]
    if not res.get("ok"):
        return "No se pudo generar la imagen: " + res.get("error", "")
    H._emitir("imagen", ruta=res["ruta"], titulo=prompt_ingles[:80])
    return (f"Imagen creada en {res['ruta']} ({ancho}x{alto}, {res['dispositivo']}, {time.time() - t0:.0f} s en total). "
            "Ya se muestra en la pantalla.")
