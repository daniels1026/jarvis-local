"""
Tareas programadas: órdenes que Jarvis hace solo, una y otra vez.
    "todos los días a las 7 dime el clima y la agenda"
    "cada viernes a las 6 de la tarde respalda mi tesis en D:\\Respaldos"
    "de lunes a viernes a las 8 activa modo estudio"   (puede ser una rutina)
    "cada 2 horas recuérdame tomar agua"

No es un sistema aparte: se guardan en la misma agenda (agenda.json) con "repetir" y "accion", y las vigila el
mismo hilo. Se hacen mientras Jarvis está abierto; si estaba cerrado, al abrirlo hace las que se perdieron en las
últimas 12 horas. Opcional: el Programador de tareas de Windows abre Jarvis a esa hora (pide permiso).
"""

import os
import re
import shutil
import subprocess
import sys
import uuid
from datetime import datetime, timedelta

import agenda
import herramientas as H
from herramientas import herramienta

BASE = os.path.dirname(os.path.abspath(__file__))
DIAS_SEMANA = {"lunes": 0, "martes": 1, "miercoles": 2, "jueves": 3, "viernes": 4, "sabado": 5, "domingo": 6}
LIMITE_RESPALDO_GB = 20


# =============================================================================
# "todos los días", "cada viernes", "de lunes a viernes", "cada 2 horas", "cada mes el 1"
# =============================================================================
def _hora(texto):
    """'a las 7', '7 pm', '18:30', '6 de la tarde' -> 'HH:MM' (o None)."""
    t = agenda._norm(texto)
    suf = r"\s*(am|pm|a\.?\s?m\.?|p\.?\s?m\.?|de la manana|de la tarde|de la noche|del mediodia)?"
    m = (re.search(r"\ba las? (\d{1,2})(?::(\d{2}))?" + suf, t)          # "a las 8", "a la 1 pm"
         or re.search(r"\b(\d{1,2}):(\d{2})" + suf, t)                    # "18:30"
         or re.search(r"\b(\d{1,2})()\s*(am|pm|a\.?\s?m\.?|p\.?\s?m\.?|de la manana|de la tarde|de la noche)", t)
         or re.fullmatch(r"\s*(\d{1,2})()()\s*", t))                      # solo "7"
    if "mediodia" in t and not re.search(r"\d", t):
        return "12:00"
    if "medianoche" in t:
        return "00:00"
    if not m:
        return None
    h, mi, suf = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").replace(".", "").replace(" ", "")
    if suf in ("pm", "delatarde", "delanoche") and h < 12:
        h += 12
    if suf in ("am", "delamanana", "delanoche") and h == 12:
        h = 0
    if not suf and 1 <= h <= 6 and "manana" not in t:       # "a las 3" casi siempre es de la tarde
        h += 12
    return f"{h:02d}:{mi:02d}" if h < 24 and mi < 60 else None


def interpretar_repetir(texto, hora=""):
    """Devuelve el dict 'repetir' de agenda.siguiente() o None si no lo entiende."""
    t = agenda._norm(texto + " " + hora)
    m = re.search(r"cada\s+(\d+|una|un|dos|tres|cuatro|seis|doce)?\s*(hora|horas|minuto|minutos)\b", t)
    if m:
        n = agenda._n(m.group(1) or "1") or 1
        return {"tipo": "horas" if m.group(2).startswith("hora") else "minutos", "cada": int(n)}
    hh = _hora(hora or texto) or "09:00"
    if re.search(r"cada mes|mensual|todos los meses|cada (primero|1|dia \d+) de (cada )?mes", t):
        solo_dia = re.sub(r"\ba las? \d{1,2}(:\d{2})?\s*(am|pm|de la \w+)?|\d{1,2}:\d{2}|\d{1,2}\s*(am|pm)\b", "",
                          agenda._norm(texto))
        d = re.search(r"\b(\d{1,2})\b", solo_dia)
        return {"tipo": "mensual", "dia_mes": int(d.group(1)) if d else 1, "hora": hh}
    if re.search(r"lunes a viernes|entre semana|dias habiles|dias laborales|dias de semana", t):
        return {"tipo": "dias", "dias": [0, 1, 2, 3, 4], "hora": hh}
    if re.search(r"fines? de semana", t):
        return {"tipo": "dias", "dias": [5, 6], "hora": hh}
    dias = sorted({v for k, v in DIAS_SEMANA.items() if re.search(rf"\b{k}s?\b", t)})
    if dias:
        return {"tipo": "dias", "dias": dias, "hora": hh}
    if re.search(r"todos los dias|diario|diariamente|cada dia|cada manana|cada noche|todas las (mananas|noches|tardes)", t):
        return {"tipo": "dias", "dias": list(range(7)), "hora": hh}
    return None


def describir_repetir(r):
    if r["tipo"] == "horas":
        return "cada hora" if r["cada"] == 1 else f"cada {r['cada']} horas"
    if r["tipo"] == "minutos":
        return f"cada {r['cada']} minutos"
    if r["tipo"] == "mensual":
        return f"cada mes el día {r['dia_mes']} a las {r['hora']}"
    d = r.get("dias") or []
    if len(d) == 7:
        cuando = "todos los días"
    elif d == [0, 1, 2, 3, 4]:
        cuando = "de lunes a viernes"
    elif d == [5, 6]:
        cuando = "los fines de semana"
    else:
        cuando = "cada " + " y ".join(agenda.DIAS_ES[i] for i in d)
    return f"{cuando} a las {r['hora']}"


def tareas():
    return [i for i in agenda._cargar() if i.get("repetir") and not i.get("avisado")]


# =============================================================================
# Programador de tareas de Windows (opcional): abre Jarvis a la hora si está cerrado
# =============================================================================
def _schtasks_args(r, nombre):
    lanzador = os.path.join(BASE, "abrir_si_cerrado.pyw")
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    tr = f'"{pyw}" "{lanzador}"'
    h, mi = map(int, r.get("hora", "09:00").split(":"))
    antes = (datetime(2000, 1, 1, h, mi) - timedelta(minutes=2)).strftime("%H:%M")   # 2 min antes: que alcance a abrir
    a = ["schtasks", "/Create", "/F", "/TN", nombre, "/TR", tr, "/ST", antes]
    if r["tipo"] == "mensual":
        return a + ["/SC", "MONTHLY", "/D", str(r["dia_mes"])]
    if r["tipo"] == "dias" and len(r["dias"]) < 7:
        nombres = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
        return a + ["/SC", "WEEKLY", "/D", ",".join(nombres[d] for d in r["dias"])]
    if r["tipo"] == "dias":
        return a + ["/SC", "DAILY"]
    return None                                   # cada X horas: solo con Jarvis abierto


def _windows_crear(r, ident):
    args = _schtasks_args(r, f"Jarvis - tarea {ident}")
    if args is None:
        return "las tareas 'cada X horas' solo corren con Jarvis abierto"
    if H.SIMULAR:
        return "(simulado) " + " ".join(args[:4])
    p = subprocess.run(args, capture_output=True, text=True, timeout=30, creationflags=0x08000000)
    return "ok" if p.returncode == 0 else (p.stderr or p.stdout).strip()[:200]


def _windows_borrar(ident):
    if H.SIMULAR:
        return
    subprocess.run(["schtasks", "/Delete", "/F", "/TN", f"Jarvis - tarea {ident}"], capture_output=True,
                   timeout=30, creationflags=0x08000000)


# =============================================================================
# HERRAMIENTAS
# =============================================================================
_ES_ORDEN = re.compile(r"(?i)\s*(dime|di|lee|léeme|abre|cierra|respalda|haz|pon|activa|desactiva|busca|revisa|"
                       r"consulta|cuéntame|resume|resúmeme|reproduce|muestra|apaga|enciende|modo)\b")


@herramienta("Programa una tarea REPETITIVA que Jarvis hará solo: 'todos los días a las 7 dime el clima y la agenda', "
             "'cada viernes a las 6 pm respalda mi tesis en D:\\Respaldos', 'de lunes a viernes a las 8 activa modo "
             "estudio', 'cada 2 horas recuérdame tomar agua'. Para un recordatorio de UNA sola vez usa recordatorio.",
             que=("string", "La orden a ejecutar, como la diría el usuario. Ej: 'dime el clima y mi agenda', "
                            "'respalda D:\\Tesis en D:\\Respaldos', 'modo estudio'", True),
             repetir=("string", "Cada cuánto: 'todos los días', 'cada viernes', 'de lunes a viernes', 'cada mes el 1', "
                                "'cada 2 horas'", True),
             hora=("string", "A qué hora, como lo dijo: 'a las 7', '6 de la tarde', '18:30' (vacío si es 'cada X horas')",
                   False),
             solo_recordar=("boolean", "True SOLO si es un recordatorio para el usuario (ej: 'tomar agua', 'sacar la basura'). "
                                      "False si Jarvis debe hacer algo (dime, lee, abre, respalda, pon...)", False),
             abrir_jarvis=("boolean", "True si el usuario pidió que Windows abra Jarvis a esa hora aunque esté cerrado",
                           False))
def tarea_programar(que, repetir, hora="", solo_recordar=False, abrir_jarvis=False):
    r = interpretar_repetir(repetir, hora or "")
    if not r:
        return (f"No entendí cada cuánto: '{repetir}'. Pide algo como 'todos los días', 'cada viernes', "
                "'de lunes a viernes' o 'cada 2 horas'.")
    que = que.strip().rstrip(".")
    if solo_recordar and _ES_ORDEN.match(que):   # "dime el clima" es algo que Jarvis hace, no un recordatorio
        solo_recordar = False
    primera = agenda.siguiente(r, datetime.now())
    resumen = f"{describir_repetir(r)}: {'recordarte ' if solo_recordar else ''}«{que}»"
    if not H._confirmar(f"¿Programo esta tarea?\n{resumen}\nPrimera vez: {agenda.describir(primera)}."
                        + ("\nAdemás Windows abrirá Jarvis a esa hora si está cerrado." if abrir_jarvis else "")):
        return "El usuario no autorizó la tarea programada."
    ident = uuid.uuid4().hex[:8]
    item = {"id": ident, "texto": que, "cuando": primera.isoformat(timespec="minutes"), "repetir": r,
            "creado": datetime.now().isoformat(timespec="minutes"), "avisado": False}
    if not solo_recordar:
        item["accion"] = que
    with agenda._lock:
        items = agenda._cargar()
        items.append(item)
        agenda._guardar(items)
    H._emitir("agenda", total=len(agenda.pendientes()))
    extra = ""
    if abrir_jarvis:
        res = _windows_crear(r, ident)
        extra = " Windows abrirá Jarvis a esa hora." if res == "ok" or res.startswith("(simulado)") else \
            f" (No pude crearla en el Programador de tareas de Windows: {res}.)"
    return f"Tarea programada {resumen}. La primera será {agenda.describir(primera)}.{extra}"


@herramienta("Lista o borra las tareas programadas (repetitivas).",
             accion=("string", "Qué hacer", True, ["listar", "borrar"]),
             que=("string", "Texto de la tarea a borrar (o 'todas')", False))
def tareas_programadas(accion, que=""):
    lista = tareas()
    if accion == "listar":
        if not lista:
            return "No hay tareas programadas."
        return "\n".join(f"- {describir_repetir(i['repetir'])}: {i['texto']} (próxima: "
                         f"{agenda.describir(datetime.fromisoformat(i['cuando']))})" for i in lista)
    if not lista:
        return "No hay tareas programadas para borrar."
    if agenda._norm(que) in ("todas", "todo"):
        borrar = lista
    else:
        mejor = max(lista, key=lambda i: H._parecido(que, i["texto"]))
        if H._parecido(que, mejor["texto"]) < 0.45:
            return f"No encontré una tarea parecida a '{que}'. Tareas: " + "; ".join(i["texto"] for i in lista)
        borrar = [mejor]
    ids = {i["id"] for i in borrar}
    agenda.borrar_si(lambda i: i.get("id") in ids)
    for i in ids:
        _windows_borrar(i)
    H._emitir("agenda", total=len(agenda.pendientes()))
    return "Borrada: " + "; ".join(i["texto"] for i in borrar) + "."


@herramienta("Hace una COPIA DE SEGURIDAD de un archivo o carpeta en otra carpeta (ej: 'respalda mi tesis en "
             "D:\\Respaldos'). Nunca borra ni reemplaza nada: cada copia queda en una carpeta nueva con la fecha.",
             origen=("string", "Archivo o carpeta a respaldar (ruta completa)", True),
             destino=("string", "Carpeta donde guardar las copias (ruta completa)", True))
def respaldar(origen, destino):
    origen, destino = os.path.abspath(os.path.expandvars(origen.strip('"'))), os.path.abspath(os.path.expandvars(destino.strip('"')))
    if H.ruta_prohibida(origen) or H.ruta_prohibida(destino):
        return H._MSG_PROHIBIDA
    if not os.path.exists(origen):
        return f"No existe {origen}. Pide al usuario la ruta exacta."
    if (destino + os.sep).lower().startswith(origen.rstrip(os.sep).lower() + os.sep):
        return "La carpeta de respaldos no puede estar dentro de lo que se respalda."
    if os.path.isdir(origen):
        total = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(origen) for f in fs
                    if os.path.exists(os.path.join(r, f)))
    else:
        total = os.path.getsize(origen)
    if total > LIMITE_RESPALDO_GB * 2**30:
        return f"Son {total / 2**30:.1f} GB: más de {LIMITE_RESPALDO_GB} GB no lo respaldo automáticamente."
    libre = shutil.disk_usage(os.path.splitdrive(destino)[0] + os.sep if os.path.splitdrive(destino)[0] else destino).free
    if total > libre * 0.9:
        return f"No hay espacio: hacen falta {total / 2**30:.1f} GB y quedan {libre / 2**30:.1f} GB."
    nombre = os.path.basename(origen.rstrip(os.sep)) or "respaldo"
    sello = datetime.now().strftime("%Y-%m-%d_%H%M")
    final = os.path.join(destino, f"{os.path.splitext(nombre)[0]}_{sello}")
    n = 1
    while os.path.exists(final + (os.path.splitext(nombre)[1] if os.path.isfile(origen) else "")):
        final = os.path.join(destino, f"{os.path.splitext(nombre)[0]}_{sello}_{n}")
        n += 1
    os.makedirs(destino, exist_ok=True)
    if os.path.isdir(origen):
        shutil.copytree(origen, final, ignore=shutil.ignore_patterns("~$*", "*.tmp"))
    else:
        final += os.path.splitext(nombre)[1]
        shutil.copy2(origen, final)
    return f"Respaldo listo: {final} ({total / 2**20:.1f} MB)."
