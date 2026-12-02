"""
Clima (Open-Meteo: gratis, sin registro ni claves) y resumen del día ("Buenos días, Jarvis").
Solo se envía a internet el nombre de la ciudad configurada.
"""

from datetime import datetime, timedelta

import requests

import config
import herramientas as H
from config import CFG
from herramientas import herramienta

WMO = {0: "despejado", 1: "mayormente despejado", 2: "parcialmente nublado", 3: "nublado", 45: "con niebla",
       48: "con niebla helada", 51: "con llovizna ligera", 53: "con llovizna", 55: "con llovizna fuerte",
       61: "con lluvia ligera", 63: "con lluvia", 65: "con lluvia fuerte", 66: "con lluvia helada",
       67: "con lluvia helada fuerte", 71: "con nevada ligera", 73: "con nieve", 75: "con nevada fuerte",
       77: "con granizo fino", 80: "con chubascos ligeros", 81: "con chubascos", 82: "con chubascos fuertes",
       85: "con chubascos de nieve", 86: "con fuertes chubascos de nieve", 95: "con tormenta",
       96: "con tormenta y granizo", 99: "con tormenta fuerte y granizo"}
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
_cache_geo = {}


def _ubicar(ciudad):
    clave = ciudad.strip().lower()
    if clave not in _cache_geo:
        r = requests.get("https://geocoding-api.open-meteo.com/v1/search",
                         params={"name": ciudad, "count": 1, "language": "es"}, timeout=10).json()
        res = (r.get("results") or [None])[0]
        _cache_geo[clave] = res
    return _cache_geo[clave]


def datos_clima(ciudad):
    lugar = _ubicar(ciudad)
    if not lugar:
        return None
    r = requests.get("https://api.open-meteo.com/v1/forecast", timeout=10, params={
        "latitude": lugar["latitude"], "longitude": lugar["longitude"], "timezone": "auto", "forecast_days": 3,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"}).json()
    return lugar, r


def texto_clima(ciudad, dias=1):
    d = datos_clima(ciudad)
    if not d:
        return f"No encontré la ciudad '{ciudad}'."
    lugar, r = d
    c, dd = r["current"], r["daily"]
    nombre = lugar["name"] + (f", {lugar.get('admin1')}" if lugar.get("admin1") and lugar.get("admin1") != lugar["name"] else "")
    partes = [f"En {nombre} ahora: {round(c['temperature_2m'])} °C (sensación {round(c['apparent_temperature'])} °C), "
              f"{WMO.get(c['weather_code'], 'clima variable')}, humedad {c['relative_humidity_2m']} %, "
              f"viento {round(c['wind_speed_10m'])} km/h."]
    for i, etiqueta in list(enumerate(["Hoy", "Mañana", "Pasado mañana"]))[:max(1, min(3, dias))]:
        lluvia = dd["precipitation_probability_max"][i]
        partes.append(f"{etiqueta}: {WMO.get(dd['weather_code'][i], 'variable')}, máxima "
                      f"{round(dd['temperature_2m_max'][i])} °C y mínima {round(dd['temperature_2m_min'][i])} °C"
                      + (f", {lluvia} % de probabilidad de lluvia." if lluvia is not None else "."))
    return " ".join(partes)


@herramienta("Da el clima actual y el pronóstico (hoy, mañana, pasado mañana) de la ciudad del usuario u otra. "
             "Más rápida y exacta que buscar en internet. Úsala para '¿cómo está el clima?', '¿va a llover?', "
             "'¿hace frío en Medellín?'.",
             ciudad=("string", "Ciudad (vacío = la ciudad configurada del usuario)", False),
             dias=("integer", "Cuántos días de pronóstico (1 a 3)", False))
def clima(ciudad="", dias=2):
    ciudad = ciudad or CFG.get("ciudad") or ""
    if not ciudad:
        return ("No sé en qué ciudad vive el usuario. Pregúntale y luego guárdala con la herramienta "
                "guardar_ciudad.")
    try:
        return texto_clima(ciudad, int(dias or 2))
    except Exception as e:
        return f"No pude consultar el clima (¿hay internet?): {e}"


@herramienta("Guarda la ciudad donde vive el usuario (para el clima y el resumen del día).",
             ciudad=("string", "Nombre de la ciudad, ej: 'Bogotá'", True))
def guardar_ciudad(ciudad):
    try:
        lugar = _ubicar(ciudad)
    except Exception:
        lugar = None
    if not lugar:
        return f"No encontré '{ciudad}'. Pide el nombre de la ciudad de nuevo."
    config.guardar({"ciudad": lugar["name"]})
    return f"Ciudad guardada: {lugar['name']}, {lugar.get('country', '')}."


def resumen(con_clima=True):
    """Texto hablado del resumen del día (fecha, clima, agenda de hoy)."""
    import agenda
    ahora = datetime.now()
    trato = CFG.get("trato") or CFG.get("nombre_usuario") or "señor"
    saludo = "Buenos días" if ahora.hour < 12 else ("Buenas tardes" if ahora.hour < 19 else "Buenas noches")
    partes = [f"{saludo}, {trato}. Hoy es {DIAS[ahora.weekday()]} {ahora.day} de {MESES[ahora.month - 1]}, "
              f"son las {ahora:%H:%M}."]
    if con_clima and CFG.get("ciudad"):
        try:
            d = datos_clima(CFG["ciudad"])
            if d:
                lugar, r = d
                c, dd = r["current"], r["daily"]
                lluvia = dd["precipitation_probability_max"][0]
                partes.append(f"En {lugar['name']} hay {round(c['temperature_2m'])} grados y está "
                              f"{WMO.get(c['weather_code'], 'variable')}; máxima de {round(dd['temperature_2m_max'][0])}"
                              + (f" y {lluvia} por ciento de probabilidad de lluvia." if lluvia else "."))
        except Exception:
            pass
    fin_dia = datetime.combine(ahora.date() + timedelta(days=1), datetime.min.time())
    hoy = agenda.pendientes(ahora, fin_dia)
    if hoy:
        lista = "; ".join(f"a las {c:%H:%M}, {i['texto']}" for c, i in hoy[:5])
        partes.append(f"Para hoy tiene {len(hoy)} pendiente{'s' if len(hoy) > 1 else ''}: {lista}.")
    else:
        partes.append("No tiene nada agendado para hoy.")
    try:                                   # calendario conectado (Outlook / Google por iCal), solo lectura
        import correo_lectura
        if correo_lectura.outlook_configurado() or correo_lectura._cfg().get("calendarios_ical"):
            eventos, _ = correo_lectura.leer_eventos(ahora, fin_dia)
            if eventos:
                lista = "; ".join(("todo el día" if e["todo_el_dia"] else f"a las {e['inicio']:%H:%M}") + f", {e['titulo']}"
                                  for e in eventos[:4])
                partes.append(f"En su calendario: {lista}.")
    except Exception:
        pass
    return " ".join(partes)


@herramienta("Resumen del día: fecha, hora, clima de su ciudad y su agenda de hoy. Úsala cuando el usuario diga "
             "'buenos días', 'resumen del día', '¿qué hay para hoy?', 'ponme al día'.")
def resumen_del_dia():
    return resumen() + "\n\n(Léeselo al usuario tal cual, de forma natural.)"
