"""
Agenda y recordatorios que NO se pierden al cerrar Jarvis (se guardan en agenda.json).

- Entiende fechas en español: "en 20 minutos", "mañana a las 3 de la tarde", "el viernes a las 9",
  "pasado mañana", "15 de diciembre a las 8", "a las 7 pm", "2026-12-24 20:00".
- Avisa en voz alta y con una notificación de Windows cuando llega la hora.
- Si Jarvis estaba cerrado cuando venció algo, lo cuenta al volver a abrirse.
"""

import json
import os
import re
import subprocess
import threading
import time
import unicodedata
import uuid
from datetime import datetime, timedelta
from difflib import SequenceMatcher

import herramientas as H
from herramientas import herramienta

BASE = os.path.dirname(os.path.abspath(__file__))
RUTA = os.environ.get("JARVIS_AGENDA") or os.path.join(BASE, "agenda.json")
_lock = threading.Lock()

DIAS = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
DIAS_ES = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre"]
NUM = {"un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7,
       "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "quince": 15, "veinte": 20, "treinta": 30,
       "cuarenta": 40, "cuarenta y cinco": 45, "media": 0.5}


def _norm(t):
    t = unicodedata.normalize("NFD", str(t).lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn").strip()


def _n(x):
    x = x.strip()
    return float(x) if re.fullmatch(r"\d+([.,]\d+)?", x) else NUM.get(x)


# =============================================================================
# fechas en español
# =============================================================================
def interpretar_cuando(texto, ahora=None):
    """Convierte una expresión en español en datetime. Devuelve None si no la entiende."""
    ahora = (ahora or datetime.now()).replace(second=0, microsecond=0)
    t = _norm(texto)
    t = re.sub(r"\s+", " ", t)

    # 1) ISO: 2026-12-24 20:00
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})(?:[ t](\d{1,2}):(\d{2}))?", t)
    if m:
        y, mo, d = map(int, m.group(1, 2, 3))
        h, mi = (int(m.group(4)), int(m.group(5))) if m.group(4) else (9, 0)
        return datetime(y, mo, d, h, mi)

    # 2) relativo: "en 20 minutos", "en una hora y media", "en media hora", "dentro de 2 dias"
    m = re.search(r"(?:en|dentro de)\s+(\d+(?:[.,]\d+)?|un|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|"
                  r"quince|veinte|treinta|cuarenta|media)\s+(minuto|min|hora|dia|semana)s?(\s+y\s+media)?", t)
    if m:
        cant = _n(m.group(1).replace(",", ".")) or 1
        if m.group(3):
            cant += 0.5
        unidad = {"minuto": "minutes", "min": "minutes", "hora": "hours", "dia": "days", "semana": "weeks"}[m.group(2)]
        return ahora + timedelta(**{unidad: cant})

    # 3) el día
    dia, hay_dia = ahora.date(), False
    # "mañana" = día siguiente, salvo "de la mañana", "por la mañana", "esta mañana" (parte del día)
    if re.search(r"\bpasado manana\b", t):
        dia, hay_dia = ahora.date() + timedelta(days=2), True
    elif re.search(r"(?<!de la )(?<!por la )(?<!esta )\bmanana\b", t):
        dia, hay_dia = ahora.date() + timedelta(days=1), True
    elif re.search(r"\bhoy\b|\besta (tarde|noche|manana)\b", t):
        hay_dia = True
    m = re.search(r"\b(" + "|".join(DIAS) + r")\b", t)
    if m:
        delta = (DIAS.index(m.group(1)) - ahora.weekday()) % 7
        if delta == 0 and "hoy" not in t:      # "el lunes" dicho un lunes = el de la próxima semana
            delta = 7
        dia, hay_dia = ahora.date() + timedelta(days=delta), True
    m = re.search(r"\b(\d{1,2}) de (" + "|".join(MESES) + r")(?: de (\d{4}))?", t)
    if m:
        d, mo = int(m.group(1)), MESES.index(m.group(2)) + 1
        y = int(m.group(3)) if m.group(3) else ahora.year
        cand = datetime(y, mo, d).date()
        if not m.group(3) and cand < ahora.date():
            cand = datetime(y + 1, mo, d).date()
        dia, hay_dia = cand, True
    m = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", t)
    if m and not hay_dia:
        d, mo = int(m.group(1)), int(m.group(2))
        y = int(m.group(3)) if m.group(3) else ahora.year
        y = y + 2000 if y < 100 else y
        dia, hay_dia = datetime(y, mo, d).date(), True

    # 4) la hora
    hora = None
    if re.search(r"\bmediodia\b", t):
        hora = (12, 0)
    elif re.search(r"\bmedianoche\b", t):
        hora = (0, 0)
    m = re.search(r"(?:a las|a la|las|a eso de las)\s+(\d{1,2}|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|"
                  r"once|doce)(?::(\d{2})|\s+y\s+(media|cuarto|\d{1,2}))?"
                  r"(?:\s*(am|pm|a\.?\s?m\.?|p\.?\s?m\.?|de la manana|de la tarde|de la noche|de la madrugada))?", t) \
        or re.search(r"\b(\d{1,2})(?::(\d{2}))?()\s*(am|pm|a\.?\s?m\.?|p\.?\s?m\.?)\b", t) \
        or re.search(r"\b(\d{1,2}):(\d{2})()()\b", t)
    if m:
        h = int(_n(m.group(1)) or 0)
        mi = int(m.group(2)) if m.group(2) else 0
        extra = m.group(3) if m.lastindex and m.lastindex >= 3 else None
        if extra == "media":
            mi = 30
        elif extra == "cuarto":
            mi = 15
        elif extra and extra.isdigit():
            mi = int(extra)
        sufijo = (m.group(4) or "") if m.lastindex and m.lastindex >= 4 else ""
        sufijo = sufijo.replace(".", "").replace(" ", "")
        if sufijo in ("pm", "delatarde", "delanoche") and h < 12:
            h += 12
        elif sufijo in ("am", "delamanana", "delamadrugada") and h == 12:
            h = 0
        elif not sufijo:
            if re.search(r"\b(tarde|noche)\b", t) and h < 12:
                h += 12
            elif 1 <= h <= 6:          # "a las 3" casi siempre es de la tarde
                h += 12
        hora = (h % 24, mi)
    elif re.search(r"\besta noche\b|\bpor la noche\b", t):
        hora = (20, 0)
    elif re.search(r"\besta tarde\b|\bpor la tarde\b", t):
        hora = (15, 0)
    elif re.search(r"\bpor la manana\b|\besta manana\b", t):
        hora = (9, 0)

    if not hay_dia and hora is None:
        return None
    h, mi = hora if hora else (9, 0)
    cuando = datetime.combine(dia, datetime.min.time()).replace(hour=h, minute=mi)
    if not hay_dia and cuando <= ahora:          # solo hora y ya pasó: mañana
        cuando += timedelta(days=1)
    return cuando


def describir(cuando, ahora=None):
    ahora = ahora or datetime.now()
    d = (cuando.date() - ahora.date()).days
    dia = {0: "hoy", 1: "mañana", 2: "pasado mañana"}.get(d)
    if dia is None:
        dia = f"el {DIAS_ES[cuando.weekday()]} {cuando.day} de {MESES[cuando.month - 1]}"
        if cuando.year != ahora.year:
            dia += f" de {cuando.year}"
    return f"{dia} a las {cuando:%H:%M}"


# =============================================================================
# almacenamiento
# =============================================================================
def _cargar():
    try:
        with open(RUTA, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def _guardar(items):
    tmp = RUTA + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)
    os.replace(tmp, RUTA)


def pendientes(desde=None, hasta=None):
    items = [i for i in _cargar() if not i.get("avisado")]
    out = []
    for i in items:
        c = datetime.fromisoformat(i["cuando"])
        if (desde is None or c >= desde) and (hasta is None or c < hasta):
            out.append((c, i))
    return sorted(out, key=lambda x: x[0])


# =============================================================================
# notificación de Windows (además de la voz)
# =============================================================================
def notificar_windows(titulo, mensaje):
    ps = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
        "$t = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent("
        "[Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
        "$x = $t.GetElementsByTagName('text');"
        "$x.Item(0).AppendChild($t.CreateTextNode($env:JV_TITULO)) > $null;"
        "$x.Item(1).AppendChild($t.CreateTextNode($env:JV_MSG)) > $null;"
        "$n = [Windows.UI.Notifications.ToastNotification]::new($t);"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
        "'{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe').Show($n)")
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
                         env={**os.environ, "JV_TITULO": titulo, "JV_MSG": mensaje[:200]},
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        pass


# =============================================================================
# vigilante: avisa cuando llega la hora
# =============================================================================
def siguiente(repetir, despues):
    """Próxima vez (> despues) de una tarea repetitiva. repetir = {"tipo": "dias"|"mensual"|"horas"|"minutos",
    "dias": [0..6], "hora": "HH:MM", "dia_mes": n, "cada": n}."""
    tipo = repetir.get("tipo")
    if tipo in ("horas", "minutos"):
        paso = timedelta(hours=repetir.get("cada", 1)) if tipo == "horas" else timedelta(minutes=max(15, repetir.get("cada", 30)))
        return (despues + paso).replace(second=0, microsecond=0)
    h, mi = map(int, repetir.get("hora", "09:00").split(":"))
    base = despues.replace(hour=h, minute=mi, second=0, microsecond=0)
    if tipo == "mensual":
        d = int(repetir.get("dia_mes", 1))
        for k in range(0, 14):
            y, mo = base.year + (base.month - 1 + k) // 12, (base.month - 1 + k) % 12 + 1
            try:
                c = base.replace(year=y, month=mo, day=d)
            except ValueError:                   # el 31 en un mes de 30 días: se salta ese mes
                continue
            if c > despues:
                return c
        return None
    dias = repetir.get("dias") or list(range(7))
    for k in range(0, 8):
        c = base + timedelta(days=k)
        if c > despues and c.weekday() in dias:
            return c
    return None


# lo que hace Jarvis cuando vence una tarea con "accion" (jarvis.py lo reemplaza por el núcleo)
ejecutar_accion = None


def _disparar(i, avisar):
    if i.get("accion") and ejecutar_accion is not None:
        ejecutar_accion(i["accion"])
    else:
        notificar_windows("Jarvis te recuerda", i["texto"])
        avisar(f"Le recuerdo: {i['texto']}")


def _vencer(items, ahora):
    """Marca los vencidos: los de una vez quedan avisados; los repetitivos pasan a su próxima fecha."""
    vencidos = []
    for i in items:
        if i.get("avisado") or datetime.fromisoformat(i["cuando"]) > ahora:
            continue
        vencidos.append(dict(i))
        if i.get("repetir"):
            nueva = siguiente(i["repetir"], ahora)
            if nueva:
                i["cuando"] = nueva.isoformat(timespec="minutes")
                i["ultima"] = ahora.isoformat(timespec="minutes")
                continue
        i["avisado"] = True
    return vencidos


def iniciar_vigilante(avisar):
    """Arranca el hilo que avisa. Devuelve los recordatorios que vencieron con Jarvis cerrado.
    Las tareas repetitivas que se perdieron hace menos de 12 horas se hacen ahora (una vez)."""
    ahora = datetime.now()
    with _lock:
        items = _cargar()
        perdidos = [i for i in _vencer(items, ahora - timedelta(minutes=1))]
        if perdidos:
            _guardar(items)
    ponerse_al_dia = [i for i in perdidos if i.get("repetir")
                      and datetime.fromisoformat(i["cuando"]) >= ahora - timedelta(hours=12)]

    def bucle():
        for i in ponerse_al_dia:
            time.sleep(20)                       # que primero termine el saludo de arranque
            _disparar(i, avisar)
        while True:
            time.sleep(15)
            with _lock:
                items = _cargar()
                vencidos = _vencer(items, datetime.now())
                if vencidos:
                    _guardar(items)
            for i in vencidos:
                try:
                    _disparar(i, avisar)
                except Exception as e:
                    print(f"  [agenda] {e}")

    threading.Thread(target=bucle, daemon=True, name="agenda").start()
    return [i["texto"] for i in perdidos if not i.get("repetir")]


# =============================================================================
# herramientas
# =============================================================================
@herramienta("Crea un recordatorio o evento en la agenda (se guarda aunque se cierre Jarvis) y avisa en voz alta y "
             "con una notificación de Windows cuando llegue la hora. Úsala para 'recuérdame…', 'avísame…', "
             "'tengo una reunión el…', 'pon una alarma…', temporizadores.",
             mensaje=("string", "Qué recordar, breve. Ej: 'Reunión con el profesor'", True),
             cuando=("string", "Cuándo, tal como lo dijo el usuario: 'en 20 minutos', 'mañana a las 3 de la tarde', "
                               "'el viernes a las 9', '15 de diciembre a las 8'", True))
def recordatorio(mensaje, cuando):
    c = interpretar_cuando(cuando)
    if not c:
        return (f"No entendí cuándo: '{cuando}'. Pide al usuario una fecha u hora más clara "
                "(ej: 'mañana a las 3 de la tarde', 'en 20 minutos').")
    if c < datetime.now() - timedelta(minutes=1):
        return f"Esa hora ({describir(c)}) ya pasó. Pide una hora futura."
    with _lock:
        items = _cargar()
        items.append({"id": uuid.uuid4().hex[:8], "texto": mensaje.strip(), "cuando": c.isoformat(timespec="minutes"),
                      "creado": datetime.now().isoformat(timespec="minutes"), "avisado": False})
        _guardar(items)
    H._emitir("agenda", total=len(pendientes()))
    return f"Agendado {describir(c)}: {mensaje}."


@herramienta("Muestra la agenda: recordatorios y eventos pendientes. Úsala para '¿qué tengo hoy?', "
             "'¿qué tengo mañana?', '¿qué recordatorios tengo?', 'mi agenda de la semana'.",
             periodo=("string", "Qué mostrar", False, ["hoy", "mañana", "semana", "todo"]))
def ver_agenda(periodo="todo"):
    hoy = datetime.combine(datetime.now().date(), datetime.min.time())
    rangos = {"hoy": (datetime.now() - timedelta(minutes=1), hoy + timedelta(days=1)),
              "mañana": (hoy + timedelta(days=1), hoy + timedelta(days=2)),
              "manana": (hoy + timedelta(days=1), hoy + timedelta(days=2)),
              "semana": (datetime.now(), hoy + timedelta(days=7))}
    desde, hasta = rangos.get(_norm(periodo or "todo"), (None, None))
    lista = pendientes(desde, hasta)
    calendario = _calendario(desde, hasta) if desde else ""
    if not lista and not calendario:
        return {"hoy": "No tiene nada más pendiente para hoy.", "mañana": "No tiene nada agendado para mañana.",
                "semana": "No tiene nada en los próximos 7 días."}.get(periodo, "La agenda está vacía.")
    texto = "\n".join(f"- {describir(c)}: {i['texto']}" for c, i in lista[:25]) or "Agenda de Jarvis: nada."
    return texto + calendario


def _calendario(desde, hasta):
    """Eventos del calendario conectado (Outlook / Google por iCal, solo lectura), si hay uno."""
    try:
        import correo_lectura as C
        if not (C.outlook_configurado() or C._cfg().get("calendarios_ical")):
            return ""
        eventos, avisos = C.leer_eventos(desde, hasta)
        lineas = [f"- {e['inicio']:%d/%m} (todo el día)" if e["todo_el_dia"] else f"- {describir(e['inicio'])}"
                  for e in eventos[:25]]
        lineas = [f"{l}: {e['titulo']}{' (' + e['lugar'] + ')' if e['lugar'] else ''} [{e['fuente']}]"
                  for l, e in zip(lineas, eventos)]
        if not lineas and not avisos:
            return "\nCalendario: sin eventos."
        return ("\n" + C.AVISO_EXTERNO + "Calendario:\n" + "\n".join(lineas)
                + ("\nAvisos: " + "; ".join(avisos) if avisos else ""))
    except Exception as e:
        return f"\n(No pude leer el calendario: {e})"


@herramienta("Borra un recordatorio o evento de la agenda (o todos).",
             que=("string", "Texto del recordatorio a borrar, o 'todo' para vaciar la agenda", True))
def borrar_recordatorio(que):
    with _lock:
        items = _cargar()
        vivos = [i for i in items if not i.get("avisado")]
        if _norm(que) in ("todo", "todos", "toda la agenda"):
            if not vivos:
                return "La agenda ya está vacía."
            if not H._confirmar(f"¿Borrar los {len(vivos)} recordatorios pendientes de la agenda?"):
                return "El usuario no autorizó vaciar la agenda."
            _guardar([i for i in items if i.get("avisado")])
            return f"Borrados {len(vivos)} recordatorios."
        if not vivos:
            return "No hay recordatorios pendientes."
        mejor = max(vivos, key=lambda i: max(SequenceMatcher(None, _norm(que), _norm(i["texto"])).ratio(),
                                             0.9 if _norm(que) in _norm(i["texto"]) else 0))
        if max(SequenceMatcher(None, _norm(que), _norm(mejor["texto"])).ratio(),
               0.9 if _norm(que) in _norm(mejor["texto"]) else 0) < 0.45:
            return "No encontré ese recordatorio. " + ver_agenda("todo")
        items = [i for i in items if i["id"] != mejor["id"]]
        _guardar(items)
    H._emitir("agenda", total=len(pendientes()))
    return f"Borrado: {mejor['texto']} ({describir(datetime.fromisoformat(mejor['cuando']))})."


def agregar(mensaje, cuando):
    """Agrega un recordatorio con fecha exacta (lo usan Pomodoro y otras herramientas)."""
    with _lock:
        items = _cargar()
        items.append({"id": uuid.uuid4().hex[:8], "texto": mensaje, "cuando": cuando.isoformat(timespec="minutes"),
                      "creado": datetime.now().isoformat(timespec="minutes"), "avisado": False})
        _guardar(items)


def borrar_si(condicion):
    """Borra los recordatorios pendientes que cumplan la condición. Devuelve cuántos borró."""
    with _lock:
        items = _cargar()
        quedan = [i for i in items if i.get("avisado") or not condicion(i)]
        n = len(items) - len(quedan)
        if n:
            _guardar(quedan)
    return n
