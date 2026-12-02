"""
Notas rápidas por voz: "Jarvis, anota que el carro necesita cambio de aceite", "¿qué anoté sobre el carro?",
"mis notas de la tesis", "borra la nota del aceite". Se guardan en notas.json (no se sube a GitHub).
"""

import json
import os
import threading
import unicodedata
from datetime import datetime

from herramientas import herramienta
from memoria import ocultar_sensible

RUTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "notas.json")
_lock = threading.Lock()


def _norm(t):
    t = unicodedata.normalize("NFD", str(t).lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn").strip()


def _cargar():
    try:
        with open(RUTA, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def _guardar(notas):
    tmp = RUTA + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(notas, f, ensure_ascii=False, indent=1)
    os.replace(tmp, RUTA)


def _coincide(n, buscar):
    claves = [w for w in _norm(buscar).split() if len(w) > 2]
    texto = _norm(n["texto"] + " " + n["tema"])
    return not claves or any(c in texto for c in claves)


@herramienta("Guarda una nota rápida del usuario ('anota que…', 'apunta…', 'toma nota de…'). Para datos personales "
             "duraderos sobre él usa recordar; para cosas con hora usa la agenda.",
             texto=("string", "La nota, tal como la dijo", True),
             tema=("string", "Tema corto en 1 o 2 palabras (ej: carro, tesis, compras, ideas, trabajo)", False))
def anotar(texto, tema=""):
    texto = ocultar_sensible((texto or "").strip())
    if not texto:
        return "La nota está vacía."
    with _lock:
        notas = _cargar()
        notas.append({"texto": texto, "tema": (tema or "general").strip().lower()[:30],
                      "fecha": datetime.now().strftime("%Y-%m-%d %H:%M")})
        _guardar(notas)
    return f"Anotado en «{(tema or 'general').lower()}». Ya tienes {len(notas)} notas."


@herramienta("Lee las notas rápidas del usuario: todas, las de un tema, o las que hablan de algo ('¿qué anoté sobre…?').",
             buscar=("string", "Tema o palabras a buscar; vacío = las últimas", False))
def ver_notas(buscar=""):
    notas = [n for n in _cargar() if _coincide(n, buscar)]
    if not notas:
        return "No hay notas" + (f" sobre «{buscar}»." if buscar else " todavía.")
    return "\n".join(f"- [{n['tema']}, {n['fecha'][:10]}] {n['texto']}" for n in notas[-25:])


@herramienta("Borra una nota rápida (la que mejor coincida con lo que dice el usuario).",
             cual=("string", "Palabras de la nota a borrar", True))
def borrar_nota(cual):
    with _lock:
        notas = _cargar()
        claves = [w for w in _norm(cual).split() if len(w) > 2]
        puntaje = lambda n: sum(c in _norm(n["texto"] + " " + n["tema"]) for c in claves)
        if not notas or not claves or max(map(puntaje, notas)) == 0:
            return "No encontré esa nota."
        n = max(reversed(notas), key=puntaje)          # la más reciente entre las que más coinciden
        notas.remove(n)
        _guardar(notas)
    return f"Borré la nota: {n['texto']}"
