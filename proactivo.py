"""
Jarvis proactivo: hace cosas sin que se lo pidas, como una buena secretaria.

1. VIGILANCIAS: "avísame si sale otra función de U2", "vigila esta página y avísame cuando haya cupo el domingo",
   "avísame si el portátil baja de 3 millones". Jarvis sigue mirando en segundo plano (internet o una página) cada
   cierto tiempo y te avisa SOLO cuando hay algo nuevo que cumple lo que pediste. Avisa; no compra ni reserva.
2. SUGERENCIAS: una vez al día mira tu agenda, tu calendario, las fechas especiales que vienen (Día de la Madre,
   Amor y Amistad, Navidad…) y lo que sabe de ti, y si hay algo que conviene hacer con tiempo (un regalo, una
   reserva, preparar algo) te lo dice por su cuenta: "El domingo es el Día de la Madre, ¿ya tienes el regalo?".

Todo lo piensa el modelo local. A internet solo sale para las vigilancias que tú pediste. Respeta el modo juego/
reunión (guarda los avisos para después) y las horas de silencio (de noche avisa en pantalla, sin voz).
"""

import hashlib
import json
import os
import re
import threading
import time
import unicodedata
import uuid
from datetime import date, datetime, timedelta

import requests

import config
import herramientas as H
from config import CFG
from herramientas import herramienta

RUTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "proactivo.json")
_lock = threading.Lock()
nucleo = None                   # jarvis.py lo inyecta (para hablar, la memoria y el historial)
_pendientes = []                # avisos guardados mientras juegas o estás en reunión


def _norm(t):
    t = unicodedata.normalize("NFD", str(t).lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn").strip()


def _cargar():
    try:
        with open(RUTA, encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        d = {}
    d.setdefault("vigilancias", [])
    d.setdefault("sugeridas", {})
    return d


def _guardar(d):
    tmp = RUTA + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, RUTA)


def _llm(prompt, esquema):
    r = requests.post(config.ollama("/api/chat"), timeout=300, json={
        "model": CFG["modelo_llm"], "stream": False, "think": False, "keep_alive": "10m", "format": esquema,
        "options": {"temperature": 0, "num_ctx": 8192}, "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    return json.loads(r.json()["message"]["content"])


# =============================================================================
# AVISAR (con buenos modales)
# =============================================================================
def _silencio():
    ini, fin = (CFG.get("horas_silencio") or [22, 7])[:2]
    h = datetime.now().hour
    return (ini <= h or h < fin) if ini > fin else (ini <= h < fin)


def _avisar(texto, titulo="Jarvis"):
    """Habla (o solo pantalla de noche), notificación de Windows, diario e historial para poder responder."""
    if H.MODO.get("juego"):
        _pendientes.append((texto, titulo))
        return
    try:
        import agenda
        agenda.notificar_windows(titulo, texto)
    except Exception:
        pass
    if nucleo is None or _silencio():
        H._emitir("aviso", texto=texto)
    else:
        nucleo.avisar(texto)
    try:
        import diario
        diario.registrar("aviso", texto)
    except Exception:
        pass
    # al historial: así "sí, hazlo" o "no, ya lo compré" tienen sentido en la siguiente pregunta
    try:
        nucleo.memoria.agregar_mensajes([{"role": "assistant", "content": f"(Aviso por iniciativa propia) {texto}"}])
        nucleo.memoria.guardar()
    except Exception:
        pass


# =============================================================================
# VIGILANCIAS
# =============================================================================
def _texto_pagina(url):
    import html as _html
    r = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                                               "Accept-Language": "es-CO,es;q=0.9"})
    r.raise_for_status()
    h = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", r.text)
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def _evidencia(v):
    """Lo que se ve ahora: el texto relevante de la página, o lo que sale en internet sobre el tema."""
    if v.get("url"):
        t = _texto_pagina(v["url"])
        claves = [_norm(w) for w in re.findall(r"\w{4,}", v["que"] + " " + v["condicion"])]
        frases = [f for f in re.split(r"(?<=[.!?])\s+|\s{2,}", t) if 10 < len(f) < 500]
        utiles = [f for f in frases if sum(c in _norm(f) for c in claves) >= 1 or re.search(r"\d", f)]
        return " | ".join(utiles)[:5000] or t[:5000]
    from ddgs import DDGS
    with DDGS() as d:
        res = list(d.news(v["que"], max_results=8) or [])
        try:
            res += list(d.text(v["que"], max_results=5) or [])
        except Exception:
            pass
    return "\n".join(f"- {r.get('date', '')[:10]} {r.get('title', '')}: {r.get('body', '')[:250]} "
                     f"({r.get('url') or r.get('href', '')})" for r in res)[:5000]


def _revisar(v):
    """Revisa una vigilancia. Devuelve el texto del aviso si hay novedad, o None."""
    ev = _evidencia(v)
    huella = hashlib.sha1(ev.encode()).hexdigest()
    if not ev or huella == v.get("huella"):
        return None                               # nada cambió: ni siquiera molesta al modelo
    ya = "\n".join(f"- {a}" for a in v.get("avisos", [])[-5:]) or "(ninguno)"
    r = _llm(f"Hoy es {datetime.now():%A %Y-%m-%d %H:%M}. El usuario pidió vigilar: «{v['que']}» y que le avisen "
             f"cuando: «{v['condicion']}».\nYa se le avisó de esto (NO lo repitas):\n{ya}\n\nLo que se ve ahora "
             f"({'página ' + v['url'] if v.get('url') else 'búsqueda en internet'}):\n{ev}\n\n"
             f"¿Hay algo NUEVO que cumpla claramente la condición? Si es dudoso, viejo o ya avisado: cumple=false. "
             f"Si sí: 'aviso' es una frase corta para decirle en voz alta (qué, cuándo, dónde) y 'enlace' la URL "
             f"donde hacerlo, si la hay.",
             {"type": "object", "required": ["cumple", "aviso"],
              "properties": {"cumple": {"type": "boolean"}, "aviso": {"type": "string"},
                             "enlace": {"type": "string"}}})
    v["huella"] = huella                          # solo si el modelo sí la revisó (si falló, se reintenta)
    if not r.get("cumple") or not (r.get("aviso") or "").strip():
        return None
    enlace = (r.get("enlace") or "").strip()
    return r["aviso"].strip() + (f" ({enlace})" if enlace.startswith("http") else "")


def _ciclo_vigilancias():
    ahora = time.time()
    with _lock:
        d = _cargar()
        tocan = [v for v in d["vigilancias"] if v["estado"] == "activa"
                 and ahora - v.get("ultima", 0) >= v["cada"] * 60]
    for v in tocan:
        if H.MODO.get("ocupado") or H.MODO.get("juego"):
            return                                # primero tú: se revisa en la próxima vuelta
        aviso, error = None, ""
        try:
            aviso = _revisar(v)
        except Exception as e:
            error = str(e)[:150]
        with _lock:
            d = _cargar()
            real = next((x for x in d["vigilancias"] if x["id"] == v["id"]), None)
            if real is None or real["estado"] != "activa":
                continue                          # la cancelaron mientras se revisaba
            real.update(ultima=time.time(), huella=v.get("huella"), error=error)
            if aviso:
                real.setdefault("avisos", []).append(aviso)
                if not real.get("seguir"):
                    real["estado"] = "cumplida"
            if datetime.now().isoformat() > real["hasta"] and real["estado"] == "activa":
                real["estado"] = "vencida"
            _guardar(d)
        if aviso:
            _avisar(f"🔔 {aviso}", "Jarvis: novedad en lo que vigilo")


@herramienta("Deja a Jarvis VIGILANDO algo en segundo plano y avisando solo cuando pase: 'avísame si sale otra función "
             "de U2', 'avísame si se libera cupo en esta página', 'avísame cuando baje el precio de…', 'sigue "
             "pendiente de…'. Revisa internet (o una página concreta) cada cierto tiempo. Solo avisa; no compra ni "
             "reserva. NO la uses para buscar algo ahora ('busca', 'rastrea', '¿qué está pasando con…?'): para eso "
             "es buscar_web.",
             que=("string", "Qué buscar o vigilar, como búsqueda de internet (ej: 'U2 nueva función Bogotá 2027')", True),
             condicion=("string", "Cuándo avisar, en palabras del usuario (ej: 'que anuncien una función nueva')", True),
             url=("string", "Página concreta a vigilar, si el usuario dio una", False),
             cada_minutos=("integer", "Cada cuánto revisar (mínimo 10; por defecto 30)", False),
             dias=("integer", "Durante cuántos días vigilar (por defecto 7)", False),
             seguir=("boolean", "True = seguir vigilando después del primer aviso", False))
def vigilar(que, condicion, url="", cada_minutos=30, dias=7, seguir=False):
    # el modelo a veces "vigila" cuando el usuario pidió buscar algo YA ("haz un rastreo de…"): eso es buscar_web
    pedido = _norm(H.MODO.get("pregunta", ""))
    if pedido and not _PIDE_AVISO.search(pedido):
        return ("NO creé ninguna vigilancia: el usuario no pidió que le avises en el futuro, quiere la información "
                "AHORA. Llama a buscar_web (tipo noticias si es actualidad) y respóndele con lo que encuentres.")
    with _lock:
        repetida = next((v for v in _activas() if _norm(v["que"]) == _norm(que)), None)
    if repetida:
        return f"Ya estaba vigilando «{repetida['que']}»; no la dupliqué."
    if url and not re.match(r"https?://", url):
        url = "https://" + url
    v = {"id": uuid.uuid4().hex[:6], "que": que.strip(), "condicion": condicion.strip(), "url": url.strip(),
         "cada": max(10, int(cada_minutos or 30)), "seguir": bool(seguir), "estado": "activa",
         "hasta": (datetime.now() + timedelta(days=max(1, min(60, int(dias or 7))))).isoformat(),
         "creada": f"{datetime.now():%Y-%m-%d %H:%M}", "avisos": [], "ultima": 0}
    with _lock:
        d = _cargar()
        d["vigilancias"].append(v)
        _guardar(d)
    H._emitir("vigilancia", texto=f"{que} → {condicion}")
    return (f"Listo, vigilo «{que}» cada {v['cada']} minutos durante {dias or 7} días y te aviso si: "
            f"{condicion}. (Primera revisión en un minuto.)")


_PIDE_AVISO = re.compile(r"avis|vigil|pendiente|notific|alert|estate atento|sigue (mirando|buscando|revisando)|"
                         r"fijate|cuando (salga|haya|baje|suba|abran|publiquen|anuncien|se libere)|"
                         r"si (sale|hay|baja|sube|abren|publican|anuncian|se libera)|me (dices|cuentas) (si|cuando)")


def _activas():
    return [v for v in _cargar()["vigilancias"] if v["estado"] == "activa"]


@herramienta("Lista o cancela lo que Jarvis está vigilando en segundo plano ('¿qué estás vigilando?', 'ya no vigiles "
             "lo de U2', 'cancela todas las vigilancias').",
             accion=("string", "ver o cancelar", True, ["ver", "cancelar"]),
             cual=("string", "Palabras de la vigilancia a cancelar, o 'todas'", False))
def vigilancias(accion="ver", cual=""):
    with _lock:
        d = _cargar()
        activas = [v for v in d["vigilancias"] if v["estado"] == "activa"]
        if accion == "cancelar":
            claves = [w for w in _norm(cual).split() if len(w) > 1 and w not in ("lo", "de", "la", "el")]
            todas = "toda" in _norm(cual)
            quitar = [v for v in activas if todas or (claves and any(c in _norm(v["que"] + " " + v["condicion"])
                                                                      for c in claves))]
            for v in quitar:
                v["estado"] = "cancelada"
            d["vigilancias"] = [v for v in d["vigilancias"] if v["estado"] == "activa"] + \
                [v for v in d["vigilancias"] if v["estado"] != "activa"][-30:]
            _guardar(d)
            return ("Dejé de vigilar: " + "; ".join(v["que"] for v in quitar)) if quitar else \
                "No encontré esa vigilancia."
    if not activas:
        return "No estoy vigilando nada ahora."
    return "Estoy vigilando:\n" + "\n".join(
        f"- {v['que']} → avisar cuando {v['condicion']} (cada {v['cada']} min, hasta {v['hasta'][:10]}"
        + (f"; ya avisé {len(v['avisos'])} vez/veces" if v.get("avisos") else "")
        + (f"; último error: {v['error']}" if v.get("error") else "") + ")" for v in activas)


# =============================================================================
# SUGERENCIAS (agenda + fechas especiales + lo que sabe de ti)
# =============================================================================
def _enesimo(anio, mes, dia_semana, n):
    """n-ésimo día de la semana (0=lunes) del mes."""
    d = date(anio, mes, 1)
    d += timedelta(days=(dia_semana - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def fechas_especiales(anio, pais=None):
    pais = _norm(pais or CFG.get("pais") or "colombia")
    f = {date(anio, 2, 14): "San Valentín", date(anio, 3, 8): "Día de la Mujer", date(anio, 10, 31): "Halloween",
         date(anio, 12, 24): "Nochebuena", date(anio, 12, 31): "Fin de año",
         _enesimo(anio, 6, 6, 3): "Día del Padre"}
    if "argentin" in pais:
        f.update({_enesimo(anio, 10, 6, 3): "Día de la Madre", date(anio, 7, 20): "Día del Amigo"})
    elif "mexic" in pais:
        f.update({date(anio, 5, 10): "Día de las Madres"})
    elif "espan" in pais:
        f.pop(_enesimo(anio, 6, 6, 3))
        f.update({_enesimo(anio, 5, 6, 1): "Día de la Madre", date(anio, 3, 19): "Día del Padre"})
    else:   # Colombia (y por defecto)
        f.update({_enesimo(anio, 5, 6, 2): "Día de la Madre", _enesimo(anio, 9, 5, 3): "Amor y Amistad",
                  date(anio, 12, 7): "Noche de Velitas"})
    return f


def _contexto_semana():
    hoy, ahora = date.today(), datetime.now()
    partes = []
    try:
        import agenda
        ag = [f"- {agenda.describir(c)}: {i['texto']}" for c, i in agenda.pendientes(ahora, ahora + timedelta(days=7))
              if not i.get("repetir")]
        if ag:
            partes.append("Agenda de Jarvis:\n" + "\n".join(ag[:20]))
    except Exception:
        pass
    try:
        import correo_lectura
        evs, _ = correo_lectura.leer_eventos(ahora, ahora + timedelta(days=7))
        if evs:
            partes.append("Calendario:\n" + "\n".join(f"- {e['inicio']:%a %d/%m %H:%M}: {e.get('titulo', '')}"
                                                       for e in evs[:20]))
    except Exception:
        pass
    especiales = {**fechas_especiales(hoy.year), **fechas_especiales(hoy.year + 1)}
    prox = [f"- {d:%A %d/%m} ({(d - hoy).days} días): {n}" for d, n in sorted(especiales.items())
            if 0 <= (d - hoy).days <= 10]
    if prox:
        partes.append("Fechas especiales próximas:\n" + "\n".join(prox))
    try:
        datos = [d["texto"] for d in nucleo.memoria.datos][-60:]
        if datos:
            partes.append("Lo que sabes del usuario:\n" + "\n".join(f"- {t}" for t in datos))
    except Exception:
        pass
    return "\n\n".join(partes)


def sugerencias(forzar=False):
    """Pide al modelo 0 a 2 avisos útiles. Devuelve [(clave, texto)] nuevos (no repetidos)."""
    contexto = _contexto_semana()
    if not contexto.strip():
        return []
    with _lock:
        ya = _cargar()["sugeridas"]
    r = _llm(f"Hoy es {datetime.now():%A %d/%m/%Y %H:%M}. Eres Jarvis, el asistente personal del usuario, y actúas "
             f"como una buena secretaria: te adelantas a lo que él olvidaría.\n\n{contexto}\n\n"
             f"Propón de 0 a 2 avisos que de verdad valga la pena darle HOY porque conviene actuar con tiempo: "
             f"comprar un regalo, reservar (los sitios se llenan en fechas especiales), preparar un documento o una "
             f"presentación, salir antes, confirmar algo. Cada aviso: una o dos frases naturales, hablándole de tú ('tu mamá', nunca 'el usuario'), que "
             f"terminen ofreciendo ayuda concreta ('¿quieres que te busque…?', '¿te lo recuerdo el sábado?'). "
             f"'clave' = identificador corto del motivo (ej: 'dia-madre-2027'). Ya diste estas claves, NO las "
             f"repitas: {', '.join(ya) or '(ninguna)'}.\nSi no hay nada realmente útil, devuelve la lista vacía: "
             f"es mejor no molestar.",
             {"type": "object", "required": ["avisos"], "properties": {"avisos": {"type": "array", "items": {
                 "type": "object", "required": ["clave", "texto"],
                 "properties": {"clave": {"type": "string"}, "texto": {"type": "string"}}}}}})
    nuevos = [(a["clave"].strip().lower(), a["texto"].strip()) for a in r.get("avisos", [])
              if a.get("clave") and a.get("texto") and a["clave"].strip().lower() not in ya][:2]
    if nuevos:
        with _lock:
            d = _cargar()
            hoy = date.today().isoformat()
            d["sugeridas"].update({c: hoy for c, _ in nuevos})
            limite = (date.today() - timedelta(days=400)).isoformat()      # olvidar claves de hace más de un año
            d["sugeridas"] = {c: f for c, f in d["sugeridas"].items() if f >= limite}
            _guardar(d)
    return nuevos


@herramienta("Revisa la agenda, el calendario, las fechas especiales que vienen y lo que Jarvis sabe del usuario, y "
             "dice qué conviene preparar con tiempo. Úsala para '¿qué debería tener en cuenta esta semana?', "
             "'¿se me olvida algo?', '¿qué viene?'.")
def que_se_me_olvida():
    try:
        nuevos = sugerencias(forzar=True)
    except Exception as e:
        return f"No pude revisar: {e}"
    if not nuevos:
        return "Revisé tu agenda, tu calendario y las fechas que vienen: no veo nada nuevo que debas preparar."
    return "\n".join(f"- {t}" for _, t in nuevos)


@herramienta("Activa o desactiva el modo proactivo: que Jarvis avise por su cuenta de lo que conviene preparar "
             "(fechas especiales, agenda). Las vigilancias pedidas siguen funcionando aparte.",
             activar=("boolean", "True para activarlo, False para que no sugiera nada solo", True))
def modo_proactivo(activar=True):
    config.guardar({"proactivo": bool(activar)})
    CFG["proactivo"] = bool(activar)
    return ("Listo: te avisaré por mi cuenta de lo que convenga preparar." if activar
            else "Listo: ya no te sugeriré nada por mi cuenta (lo que me pidas vigilar, sí).")


# =============================================================================
# BUCLE
# =============================================================================
def _bucle():
    time.sleep(90)                                       # que termine el saludo de arranque
    while True:
        try:
            if _pendientes and not H.MODO.get("juego"):
                for texto, titulo in _pendientes[:]:
                    _pendientes.remove((texto, titulo))
                    _avisar(texto, titulo)
            _ciclo_vigilancias()
            hoy = date.today().isoformat()
            if (CFG.get("proactivo", True) and CFG.get("ultima_sugerencia") != hoy
                    and datetime.now().hour >= int(CFG.get("proactivo_hora", 9)) and not _silencio()
                    and not (H.MODO.get("ocupado") or H.MODO.get("juego"))):
                config.guardar({"ultima_sugerencia": hoy})
                CFG["ultima_sugerencia"] = hoy
                for _c, texto in sugerencias():
                    _avisar(texto, "Jarvis: una sugerencia")
                    time.sleep(8)
        except Exception as e:
            print(f"  [proactivo] {e}")
        time.sleep(60)


def iniciar(n):
    global nucleo
    nucleo = n
    threading.Thread(target=_bucle, daemon=True, name="proactivo").start()
