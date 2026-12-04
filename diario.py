"""
Diario de Jarvis: lo que hiciste con él cada día (pedidos, lo que aprendió de ti y los encargos terminados).
"¿Qué hice ayer?", "¿qué te pedí el lunes?", "borra el diario de hoy". Se guarda en diario/AAAA-MM-DD.jsonl,
solo en este PC (no se sube a GitHub) y con los datos sensibles ocultos. Se apaga con "diario": false en config.
"""

import json
import os
import re
import threading
import unicodedata
from datetime import date, datetime, timedelta

from config import CFG
from herramientas import herramienta
from memoria import ocultar_sensible

CARPETA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "diario")
_lock = threading.Lock()
_DIAS = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
_TIPOS = {"pedido": "Le pediste", "aprendido": "Aprendió", "encargo": "Encargo listo", "nota": "Nota", "aviso": "Te avisó"}


def _norm(t):
    t = unicodedata.normalize("NFD", str(t).lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn").strip()


def _ruta(d):
    return os.path.join(CARPETA, f"{d:%Y-%m-%d}.jsonl")


def registrar(tipo, texto):
    """Apunta algo en el diario de hoy. Nunca falla (el diario no debe romper nada)."""
    if not CFG.get("diario", True):
        return
    texto = ocultar_sensible(re.sub(r"\s+", " ", str(texto or "")).strip())[:400]
    if not texto:
        return
    try:
        with _lock:
            os.makedirs(CARPETA, exist_ok=True)
            with open(_ruta(date.today()), "a", encoding="utf-8") as f:
                f.write(json.dumps({"hora": f"{datetime.now():%H:%M}", "tipo": tipo, "texto": texto},
                                   ensure_ascii=False) + "\n")
    except Exception as e:
        print(f"  [diario] {e}")


def entradas(d):
    try:
        with open(_ruta(d), encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]
    except Exception:
        return []


def a_fecha(dia):
    """'hoy', 'ayer', 'anteayer', 'el lunes', '2026-11-30', '30/11' -> date."""
    s, hoy = _norm(dia or "hoy"), date.today()
    if not s or "hoy" in s:
        return hoy
    if "anteayer" in s or "antier" in s:
        return hoy - timedelta(days=2)
    if "ayer" in s:
        return hoy - timedelta(days=1)
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        return date(*map(int, m.groups()))
    m = re.search(r"(\d{1,2})[/-](\d{1,2})", s)
    if m:
        d = date(hoy.year, int(m.group(2)), int(m.group(1)))
        return d if d <= hoy else d.replace(year=hoy.year - 1)
    for i, n in enumerate(_DIAS):
        if n in s:
            atras = (hoy.weekday() - i) % 7 or 7          # "el lunes" = el lunes pasado
            return hoy - timedelta(days=atras)
    m = re.search(r"hace (\d+) dias?", s)
    if m:
        return hoy - timedelta(days=int(m.group(1)))
    return hoy


def lineas(d):
    return [f"{e['hora']} · {_TIPOS.get(e['tipo'], e['tipo'])}: {e['texto']}" for e in entradas(d)]


@herramienta("Lee el diario de Jarvis: lo que el usuario le pidió, lo que Jarvis aprendió de él y los encargos de un "
             "día. Úsala para '¿qué hice ayer?', '¿qué te pedí el lunes?', 'resúmeme mi día'.",
             dia=("string", "hoy, ayer, anteayer, un día de la semana ('el lunes') o una fecha AAAA-MM-DD", False))
def ver_diario(dia="hoy"):
    d = a_fecha(dia)
    ls = lineas(d)
    if not ls:
        return f"El diario del {d:%d/%m/%Y} está vacío."
    return (f"Diario del {_DIAS[d.weekday()]} {d:%d/%m/%Y} ({len(ls)} entradas):\n" + "\n".join(ls[-60:])
            + "\n\n(Resume en 2 a 4 frases lo importante, agrupando temas; no leas la lista entera.)")


@herramienta("Borra el diario de un día (solo si el usuario lo pide).",
             dia=("string", "hoy, ayer o una fecha AAAA-MM-DD", False))
def borrar_diario(dia="hoy"):
    d = a_fecha(dia)
    with _lock:
        try:
            os.remove(_ruta(d))
            return f"Borré el diario del {d:%d/%m/%Y}."
        except FileNotFoundError:
            return f"No había diario del {d:%d/%m/%Y}."
