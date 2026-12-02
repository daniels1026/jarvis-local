"""
Rutinas: varias acciones con una sola frase. Ej: "cuando diga modo estudio, abre Word, pon el volumen en 30
y busca en YouTube música lofi". Luego basta decir "modo estudio". Se guardan en rutinas.json.

Además: el portapapeles ("resume / traduce / corrige lo que copié", "cópialo").
"""

import json
import os
import re
import unicodedata
from difflib import SequenceMatcher

import herramientas as H
from herramientas import herramienta

BASE = os.path.dirname(os.path.abspath(__file__))
RUTA = os.environ.get("JARVIS_RUTINAS") or os.path.join(BASE, "rutinas.json")
MAX_PASOS = 8


def _norm(t):
    t = unicodedata.normalize("NFD", str(t).lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn").strip(" .!¡?¿")


def cargar():
    try:
        with open(RUTA, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _guardar(r):
    with open(RUTA, "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=2)


def nombres():
    return list(cargar())


def _buscar(nombre):
    r = cargar()
    if not r:
        return None, r
    n = _norm(nombre)
    mejor = max(r, key=lambda k: max(SequenceMatcher(None, n, _norm(k)).ratio(), 0.95 if _norm(k) in n else 0))
    ok = max(SequenceMatcher(None, n, _norm(mejor)).ratio(), 0.95 if _norm(mejor) in n else 0) >= 0.6
    return (mejor if ok else None), r


@herramienta("Guarda una rutina: un nombre corto que dispara varias acciones seguidas. Úsala cuando el usuario diga "
             "'cuando diga X, haz A, B y C' o 'crea una rutina…'. Cada paso es una orden en lenguaje natural.",
             nombre=("string", "Nombre de la rutina, ej: 'modo estudio'", True),
             pasos=("string", "Pasos en orden, separados por ';'. Ej: 'abre Word; pon el volumen en 30; "
                              "busca en YouTube música lofi'", True))
def rutina_guardar(nombre, pasos):
    lista = [p.strip() for p in pasos.replace("\n", ";").split(";") if p.strip()][:MAX_PASOS]
    if not lista:
        return "La rutina no tiene pasos."
    r = cargar()
    existente = r.get(nombre.strip().lower())
    if existente and existente != lista and not H._confirmar(
            f"Ya existe la rutina '{nombre}':\n- " + "\n- ".join(existente)
            + "\n\n¿Reemplazarla por estos pasos?\n- " + "\n- ".join(lista)):
        return (f"La rutina '{nombre}' ya existe y el usuario NO autorizó reemplazarla. Si quería ejecutarla, "
                "usa rutina_ejecutar.")
    r[nombre.strip().lower()] = lista
    _guardar(r)
    return f"Rutina '{nombre}' guardada con {len(lista)} pasos: " + "; ".join(lista)


_RELLENO = re.compile(r"^(?:(?:oye|hey|ok)\s+)?(?:jarvis[\s,]*)?(?:por favor\s+)?(?:activa(?:r)?|ejecuta(?:r)?|inicia(?:r)?|"
                      r"empieza|pon|arranca|corre)?\s*(?:la\s+|el\s+)?(?:rutina\s+(?:de\s+|del\s+)?)?", re.I)


def detectar(mensaje):
    """Si el mensaje es el nombre de una rutina ("modo estudio", "Jarvis, activa modo estudio"), devuelve
    (nombre, pasos); si no, None. Así la rutina se ejecuta sin depender de que el modelo elija bien."""
    r = cargar()
    if not r:
        return None
    m = _RELLENO.sub("", _norm(mensaje)).strip(" ,.")
    if not m or len(m.split()) > 6:
        return None
    for nombre, pasos in r.items():
        n = _norm(nombre)
        if m == n or SequenceMatcher(None, m, n).ratio() >= 0.85:
            return nombre, pasos
    return None


def leer_portapapeles():
    import pyperclip
    try:
        return (pyperclip.paste() or "").strip()
    except Exception:
        return ""


MENCIONA_COPIADO = re.compile(r"lo que (te )?(copi|tengo copiad)|portapapeles|lo copiado|texto copiado|lo que acabo de copiar",
                              re.I)


@herramienta("Ejecuta una rutina guardada por su nombre (ej: el usuario dice 'modo estudio' o 'activa la rutina de "
             "la mañana'). Devuelve los pasos: luego ejecútalos TODOS, en orden, con tus herramientas.",
             nombre=("string", "Nombre de la rutina", True))
def rutina_ejecutar(nombre):
    clave, r = _buscar(nombre)
    if not clave:
        return f"No existe la rutina '{nombre}'. Rutinas: {', '.join(r) or 'ninguna'}."
    pasos = r[clave]
    H.MODO["rondas_extra"] = len(pasos) + 1     # que el cerebro tenga rondas para todos los pasos
    return (f"[Instrucciones internas, NO las leas ni las repitas al usuario] Rutina '{clave}': llama AHORA, una "
            "tras otra y sin escribir nada antes, a las herramientas para estos pasos: "
            + " | ".join(pasos) + ". Cuando termines todos, di solo una frase corta confirmando.")


@herramienta("Lista las rutinas guardadas o borra una.",
             accion=("string", "Qué hacer", True, ["listar", "borrar"]),
             nombre=("string", "Rutina a borrar", False))
def rutinas(accion, nombre=""):
    r = cargar()
    if accion == "borrar":
        clave, r = _buscar(nombre)
        if not clave:
            return f"No existe la rutina '{nombre}'."
        del r[clave]
        _guardar(r)
        return f"Rutina '{clave}' borrada."
    if not r:
        return "No hay rutinas guardadas. Ejemplo: 'cuando diga modo estudio, abre Word y pon música lofi'."
    return "\n".join(f"- {k}: {'; '.join(v)}" for k, v in r.items())


# =============================================================================
# PORTAPAPELES
# =============================================================================
@herramienta("Lee el texto que el usuario copió (Ctrl+C). Úsala para 'resume / traduce / corrige / explica lo que "
             "copié', 'mira lo que tengo en el portapapeles'.")
def portapapeles_leer():
    import pyperclip
    t = (pyperclip.paste() or "").strip()
    if not t:
        return "El portapapeles está vacío (o tiene una imagen o un archivo, no texto)."
    return "Texto copiado por el usuario:\n" + t[:8000] + ("\n...(truncado)" if len(t) > 8000 else "")


@herramienta("Copia un texto al portapapeles para que el usuario lo pegue con Ctrl+V (ej: 'cópiame la traducción', "
             "'déjalo en el portapapeles').",
             texto=("string", "Texto a copiar", True))
def portapapeles_copiar(texto):
    import pyperclip
    pyperclip.copy(texto)
    return f"Copiado al portapapeles ({len(texto)} caracteres): ya se puede pegar con Ctrl+V."
