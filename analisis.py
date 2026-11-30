"""
Análisis de datos y estadística: JARVIS escribe código Python (pandas, numpy, scipy, statsmodels,
matplotlib) y lo ejecuta en un proceso aparte, con límite de tiempo, en la carpeta trabajo/.

Cubre la estadística típica de una tesis: descriptivos, prueba t, ANOVA, chi-cuadrado, correlación,
regresión lineal/logística, normalidad. Los gráficos se guardan en trabajo/graficos y se muestran en la
interfaz.

Seguridad: si el código intenta borrar archivos, usar la red, ejecutar programas o escribir fuera de
trabajo/, se pide permiso mostrando el código.
"""

import os
import re
import subprocess
import sys
import time

import herramientas as H
from herramientas import herramienta

BASE = os.path.dirname(os.path.abspath(__file__))
TRABAJO = os.path.join(BASE, "trabajo")
GRAFICOS = os.path.join(TRABAJO, "graficos")
TIEMPO_MAX = 120

_RIESGOSO = re.compile(
    r"subprocess|os\.system|os\.popen|os\.remove|os\.unlink|os\.rmdir|os\.rename|os\.replace|shutil\.(rmtree|move)|"
    r"\.unlink\(|\.rmdir\(|requests|urllib|socket|http\.client|ftplib|smtplib|ctypes|winreg|win32|"
    r"__import__|\beval\(|\bexec\(|importlib|pickle\.load", re.I)
_ESCRIBE = re.compile(r"""(to_csv|to_excel|savefig|\.save|open)\s*\(\s*r?["']([A-Za-z]:[\\/][^"']+)["']""", re.I)

PREAMBULO = r'''
import os, sys, warnings
warnings.filterwarnings("ignore")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
pd.set_option("display.width", 160); pd.set_option("display.max_columns", 30)
plt.rcParams.update({"figure.dpi": 110, "figure.figsize": (8, 5), "axes.grid": True})
_GRAF = os.path.join(os.getcwd(), "graficos")
os.makedirs(_GRAF, exist_ok=True)
def guardar_grafico(nombre="grafico"):
    """Guarda la figura actual en trabajo/graficos y la muestra en la interfaz de JARVIS."""
    import re as _re, time as _t
    nombre = _re.sub(r"[^\w\-]+", "_", str(nombre))[:60] or "grafico"
    ruta = os.path.join(_GRAF, f"{nombre}_{int(_t.time()*1000)%100000}.png")
    plt.tight_layout(); plt.savefig(ruta); plt.close("all")
    print(f"[GRAFICO] {ruta}")
    return ruta
'''


def _pngs():
    if not os.path.isdir(GRAFICOS):
        return set()
    return {os.path.join(GRAFICOS, f) for f in os.listdir(GRAFICOS) if f.lower().endswith(".png")}


@herramienta(
    "Ejecuta código Python para ANALIZAR DATOS y hacer ESTADÍSTICA (pandas, numpy, scipy.stats, statsmodels, "
    "matplotlib). Úsala para: leer CSV/Excel del usuario, estadísticos descriptivos, prueba t, ANOVA, "
    "chi-cuadrado, correlación, regresión lineal o logística, normalidad (Shapiro), tablas y gráficos. "
    "Reglas del código: imprime con print() todo lo que necesites ver; para gráficos usa plt y luego "
    "guardar_grafico('nombre'); la carpeta actual es trabajo/ (guarda ahí los resultados); para leer archivos "
    "del usuario usa su ruta completa. Después explica los resultados en lenguaje sencillo (qué significa el "
    "valor p, el tamaño del efecto, etc.).",
    codigo=("string", "Código Python completo a ejecutar", True),
    objetivo=("string", "Qué se quiere averiguar, en una frase", False))
def analizar_datos(codigo, objetivo=""):
    os.makedirs(GRAFICOS, exist_ok=True)
    rutas = [m.group(2) for m in _ESCRIBE.finditer(codigo)]
    fuera = [r for r in rutas if not os.path.abspath(r).lower().startswith(TRABAJO.lower())]
    prohibidas = [r for r in re.findall(r"""r?["']([A-Za-z]:[\\/][^"']+)["']""", codigo) if H.ruta_prohibida(r)]
    if prohibidas:
        return H._MSG_PROHIBIDA
    motivo = []
    if _RIESGOSO.search(codigo):
        motivo.append("usa funciones que pueden borrar archivos, usar la red o ejecutar programas")
    if fuera:
        motivo.append("escribe archivos fuera de la carpeta trabajo/: " + ", ".join(fuera[:3]))
    if motivo and not H._confirmar("El código de análisis " + " y ".join(motivo) + ".\n\n"
                                   + codigo[:1500] + ("\n…" if len(codigo) > 1500 else "") + "\n\n¿Lo permites?"):
        return "El usuario NO autorizó ese código. Reescríbelo sin esas operaciones."
    script = os.path.join(TRABAJO, "_analisis_actual.py")
    with open(script, "w", encoding="utf-8") as f:
        f.write(PREAMBULO + "\n# ---- código de JARVIS ----\n" + codigo + "\n")
    antes = _pngs()
    H._avisar("Analizando los datos.") if len(codigo) > 400 else None
    try:
        exe = sys.executable
        if exe.lower().endswith("pythonw.exe") and os.path.exists(exe[:-5] + ".exe"):
            exe = exe[:-5] + ".exe"                      # en la interfaz corre pythonw: usar python.exe
        r = subprocess.run([exe, "-X", "utf8", script], cwd=TRABAJO, capture_output=True,
                           timeout=TIEMPO_MAX, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                           env={**os.environ, "PYTHONIOENCODING": "utf-8", "MPLBACKEND": "Agg"})
    except subprocess.TimeoutExpired:
        return f"El análisis tardó más de {TIEMPO_MAX} s y se canceló. Simplifica o usa menos datos."
    salida = r.stdout.decode("utf-8", "ignore")
    error = r.stderr.decode("utf-8", "ignore")
    graficos = sorted(_pngs() - antes)
    for g in graficos:
        H._emitir("imagen", ruta=g, titulo=os.path.basename(g))
    texto = salida.strip()
    if r.returncode != 0:
        ultimo = error.strip().splitlines()[-6:]
        texto += "\n\nERROR (corrige el código y vuelve a intentar):\n" + "\n".join(ultimo)
    lim = 6000
    texto = texto[:lim] + ("\n...(salida truncada)" if len(texto) > lim else "")
    if graficos:
        texto += "\n\nGráficos guardados y mostrados al usuario: " + ", ".join(graficos)
    return texto or "El código se ejecutó sin imprimir nada. Usa print() para ver resultados."
