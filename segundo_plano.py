"""
Encargos en segundo plano (idea de isair/jarvis "Background Tasks"):
    "investiga sobre la inteligencia artificial en la educación y hazme un informe"
    "revisa mis documentos y hazme un resumen de todo lo que dicen sobre el marco teórico"

Jarvis lo hace por detrás mientras sigues usándolo, y avisa al terminar. Pasos:
  1. planear: el modelo decide qué buscar (en internet y/o en la biblioteca de documentos)
  2. reunir: busca, lee las páginas y los fragmentos, y numera cada fuente
  3. escribir: redacta el informe citando [1], [2]... (la lista de fuentes la pone el código, no el modelo)
  4. guardar: Documentos\\Jarvis\\Informes\\<tema>_<fecha>.docx (y .md). Nunca reemplaza un archivo.

Solo LEE (internet y tus documentos) y crea un archivo nuevo: no envía, no borra, no toca nada más.
Se puede preguntar cómo va y cancelar. Uno a la vez; los demás esperan en fila.
Cuando le hablas, o en modo juego, espera a que termines para no hacerte esperar a ti.
"""

import json
import os
import queue
import re
import threading
import time
import unicodedata
from datetime import datetime

import requests

import config
import herramientas as H
from config import CFG
from herramientas import herramienta

CARPETA = os.path.join(os.path.expanduser("~"), "Documents", "Jarvis", "Informes")
MAX_FUENTES_WEB = 8

_cola = queue.Queue()
_encargos = []          # todos los de esta sesión: dicts con id, encargo, estado, paso, archivo, cancelar
_lock = threading.Lock()
_hilo = None
biblioteca = None       # jarvis.py la inyecta


# -----------------------------------------------------------------------------
# utilidades
# -----------------------------------------------------------------------------
def _llm(prompt, formato=None, cancelar=None, max_tokens=None):
    """Llamada al modelo sin herramientas. En streaming para poder cancelar a mitad."""
    _esperar_turno(cancelar)
    cuerpo = {"model": CFG["modelo_llm"], "stream": True, "think": False, "keep_alive": "15m",
              "messages": [{"role": "user", "content": prompt}],
              "options": {"temperature": 0.3, "num_ctx": int(CFG.get("contexto_escritura", 20480))}}
    if formato:
        cuerpo["format"] = formato
        cuerpo["options"]["temperature"] = 0
    if max_tokens:
        cuerpo["options"]["num_predict"] = max_tokens
    texto = ""
    with requests.post(config.ollama("/api/chat"), json=cuerpo, stream=True, timeout=600) as r:
        r.raise_for_status()
        for linea in r.iter_lines():
            if cancelar is not None and cancelar.is_set():
                raise _Cancelado()
            if linea:
                texto += json.loads(linea).get("message", {}).get("content", "")
    return texto


class _Cancelado(Exception):
    pass


def _esperar_turno(cancelar):
    """Si el usuario está hablando con Jarvis o jugando, el encargo espera: primero tú."""
    t0 = time.time()
    while (H.MODO.get("ocupado") or H.MODO.get("juego")) and time.time() - t0 < 3600:
        if cancelar is not None and cancelar.is_set():
            raise _Cancelado()
        time.sleep(1)


def _nombre_archivo(titulo):
    t = unicodedata.normalize("NFD", titulo)
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = re.sub(r"[^\w\s-]", "", t).strip().replace(" ", "_")[:60] or "Informe"
    base = os.path.join(CARPETA, f"{t}_{datetime.now():%Y-%m-%d_%H%M}")
    ruta, n = base, 2
    while os.path.exists(ruta + ".docx") or os.path.exists(ruta + ".md"):
        ruta, n = f"{base}_{n}", n + 1
    return ruta


def _a_docx(markdown, ruta):
    """Markdown sencillo (#, ##, -, **negrita**) a Word."""
    import docx
    d = docx.Document()
    for linea in markdown.splitlines():
        s = linea.rstrip()
        if not s.strip():
            continue
        m = re.match(r"^(#{1,4})\s+(.*)", s)
        if m:
            d.add_heading(m.group(2).strip(), level=min(len(m.group(1)), 3) if len(m.group(1)) > 1 else 0)
            continue
        if re.match(r"^\s*[-*•]\s+", s):
            p = d.add_paragraph(style="List Bullet")
            s = re.sub(r"^\s*[-*•]\s+", "", s)
        elif re.match(r"^\s*\d+[.)]\s+", s):
            p = d.add_paragraph(style="List Number")
            s = re.sub(r"^\s*\d+[.)]\s+", "", s)
        else:
            p = d.add_paragraph()
        for i, trozo in enumerate(re.split(r"\*\*(.+?)\*\*", s)):
            if trozo:
                p.add_run(trozo).bold = bool(i % 2)
    d.save(ruta)


# -----------------------------------------------------------------------------
# el trabajo
# -----------------------------------------------------------------------------
def _planear(e):
    esquema = {"type": "object", "required": ["titulo", "consultas_web", "consultas_documentos"],
               "properties": {"titulo": {"type": "string"},
                              "consultas_web": {"type": "array", "items": {"type": "string"}},
                              "consultas_documentos": {"type": "array", "items": {"type": "string"}}}}
    prompt = (f"Fecha de hoy: {datetime.now():%Y-%m-%d}. El usuario encargó este trabajo:\n«{e['encargo']}»\n\n"
              "Planea la investigación. Devuelve:\n"
              "- titulo: título corto del informe (máx. 8 palabras)\n"
              "- consultas_web: de 3 a 5 búsquedas distintas y concretas para internet (en el idioma que dé mejores "
              "resultados), que juntas cubran el tema" + ("" if e["web"] else " (DEBE ser una lista vacía)") + "\n"
              "- consultas_documentos: de 2 a 4 preguntas para buscar en los documentos personales del usuario"
              + ("" if e["docs"] else " (DEBE ser una lista vacía)"))
    plan = json.loads(_llm(prompt, formato=esquema, cancelar=e["cancelar"]))
    if not e["web"]:
        plan["consultas_web"] = []
    if not e["docs"]:
        plan["consultas_documentos"] = []
    plan["consultas_web"] = [q for q in plan.get("consultas_web", []) if q.strip()][:5]
    plan["consultas_documentos"] = [q for q in plan.get("consultas_documentos", []) if q.strip()][:4]
    return plan


def _reunir_web(e, consultas):
    from ddgs import DDGS
    fuentes, vistas = [], set()
    for q in consultas:
        if e["cancelar"].is_set():
            raise _Cancelado()
        e["paso"] = f"buscando en internet: {q}"
        resultados = []
        for region in ("co-es", "es-es", "wt-wt"):
            try:
                with DDGS() as d:
                    resultados = list(d.text(q, region=region, max_results=5))
            except Exception:
                resultados = []
            if resultados:
                break
        leidas = 0
        for r in resultados:
            url = r.get("href") or r.get("url")
            if not url or url in vistas or H.ruta_prohibida(url):
                continue
            vistas.add(url)
            texto = H._extracto_pagina(url, q, maximo=1800) or (r.get("body") or "")
            if len(texto) < 120:
                continue
            fuentes.append({"tipo": "web", "titulo": (r.get("title") or url)[:120], "url": url, "texto": texto})
            leidas += 1
            if leidas >= 2 or len(fuentes) >= MAX_FUENTES_WEB:
                break
        if len(fuentes) >= MAX_FUENTES_WEB:
            break
    return fuentes


def _reunir_docs(e, consultas):
    if not biblioteca or not biblioteca.trozos:
        return []
    from documentos import cita
    fuentes, vistos = [], set()
    for q in consultas:
        if e["cancelar"].is_set():
            raise _Cancelado()
        e["paso"] = f"buscando en tus documentos: {q}"
        _esperar_turno(e["cancelar"])
        for _, t in biblioteca.buscar(q, k=4):
            clave = (t["archivo"], t["texto"][:60])
            if clave in vistos:
                continue
            vistos.add(clave)
            fuentes.append({"tipo": "doc", "titulo": cita(t), "url": "", "texto": t["texto"]})
    return fuentes[:10]


def _escribir(e, plan, fuentes):
    e["paso"] = f"escribiendo el informe con {len(fuentes)} fuentes"
    material = "\n\n".join(f"[{i}] {f['titulo']}{' — ' + f['url'] if f['url'] else ''}\n{f['texto'][:1800]}"
                           for i, f in enumerate(fuentes, 1))
    prompt = (f"Escribe en español un informe titulado «{plan['titulo']}» que responda a este encargo del "
              f"usuario:\n«{e['encargo']}»\n\n"
              "Usa SOLO la información de las fuentes de abajo. Después de cada dato pon el número de su fuente "
              "entre corchetes, así: [2]. Si las fuentes no alcanzan para algo, dilo claramente; NO inventes datos, "
              "cifras, autores ni fechas.\n"
              "Formato Markdown: '# título', luego '## Resumen' (3 a 5 frases), 2 a 5 secciones '## ...' con el "
              "desarrollo, y '## Conclusiones'. NO escribas la lista de fuentes (la agrego yo).\n\n"
              f"FUENTES:\n{material}")
    texto = _llm(prompt, cancelar=e["cancelar"], max_tokens=3000)
    texto = re.sub(r"(?is)<think>.*?</think>", "", texto).strip()
    texto = re.split(r"(?im)^#{1,3}\s*(fuentes|referencias|bibliograf[ií]a)\s*$", texto)[0].rstrip()
    if not texto.startswith("#"):
        texto = f"# {plan['titulo']}\n\n{texto}"
    lista = "\n".join(f"{i}. {f['titulo']}" + (f" — {f['url']}" if f["url"] else " (tus documentos)")
                      for i, f in enumerate(fuentes, 1))
    pie = (f"\n\n## Fuentes\n{lista}\n\n_Informe hecho por Jarvis (IA local) el {datetime.now():%d/%m/%Y %H:%M}. "
           "Verifica los datos importantes en las fuentes antes de usarlos._\n")
    return texto + pie


def _trabajar(e):
    e["estado"], e["inicio"] = "trabajando", time.time()
    e["paso"] = "planeando qué buscar"
    plan = _planear(e)
    e["titulo"] = plan.get("titulo") or e["encargo"][:60]
    fuentes = _reunir_docs(e, plan["consultas_documentos"]) + _reunir_web(e, plan["consultas_web"])
    if not fuentes:
        raise RuntimeError("no encontré información (sin resultados en internet ni en tus documentos)")
    informe = _escribir(e, plan, fuentes)
    os.makedirs(CARPETA, exist_ok=True)
    ruta = _nombre_archivo(e["titulo"])
    with open(ruta + ".md", "w", encoding="utf-8") as f:
        f.write(informe)
    try:
        _a_docx(informe, ruta + ".docx")
        e["archivo"] = ruta + ".docx"
    except Exception as ex:
        print(f"  [segundo plano] no pude crear el Word ({ex}); queda en Markdown")
        e["archivo"] = ruta + ".md"
    e["fuentes"] = len(fuentes)


def _bucle():
    while True:
        e = _cola.get()
        if e["cancelar"].is_set():
            continue
        try:
            H._emitir("encargo", id=e["id"], estado="trabajando", texto=e["encargo"])
            _trabajar(e)
            e["estado"], e["paso"] = "listo", ""
            mins = max(1, round((time.time() - e["inicio"]) / 60))
            H._emitir("encargo", id=e["id"], estado="listo", texto=e["titulo"], archivo=e["archivo"])
            import diario
            diario.registrar("encargo", f'{e["titulo"]} → {e["archivo"]}')
            H._avisar(f"Terminé el encargo: {e['titulo']}. Usé {e['fuentes']} fuentes y tardé unos {mins} minutos. "
                      f"Está en Documentos, carpeta Jarvis, Informes.")
        except _Cancelado:
            e["estado"], e["paso"] = "cancelado", ""
            H._emitir("encargo", id=e["id"], estado="cancelado", texto=e["encargo"])
        except Exception as ex:
            e["estado"], e["paso"], e["error"] = "error", "", str(ex)[:200]
            H._emitir("encargo", id=e["id"], estado="error", texto=e["encargo"])
            H._avisar(f"No pude terminar el encargo «{e['encargo'][:60]}»: {str(ex)[:120]}.")
            print(f"  [segundo plano] error: {ex}")


def encargar(encargo, web=True, docs=True):
    global _hilo
    with _lock:
        if _hilo is None or not _hilo.is_alive():
            _hilo = threading.Thread(target=_bucle, daemon=True, name="segundo-plano")
            _hilo.start()
        e = {"id": len(_encargos) + 1, "encargo": encargo.strip(), "web": web, "docs": docs,
             "estado": "en fila", "paso": "", "titulo": "", "archivo": "", "cancelar": threading.Event(),
             "creado": time.time()}
        _encargos.append(e)
    _cola.put(e)
    return e


# -----------------------------------------------------------------------------
# herramientas para el modelo
# -----------------------------------------------------------------------------
@herramienta("Hace un trabajo LARGO en segundo plano mientras el usuario sigue usando a Jarvis, y avisa al terminar: "
             "investigar un tema y hacer un informe, juntar lo que dicen sus documentos sobre algo, comparar opciones "
             "con fuentes. Úsala cuando pida 'investiga… y hazme un informe', 'hazlo en segundo plano', 'avísame "
             "cuando termines', o un trabajo que requiere muchas búsquedas. NO la uses para preguntas rápidas.",
             encargo=("string", "El trabajo completo, con todos los detalles que dio el usuario", True),
             buscar_en_internet=("boolean", "Buscar en internet (por defecto sí)", False),
             buscar_en_documentos=("boolean", "Buscar en los documentos del usuario (por defecto sí)", False))
def encargo_en_segundo_plano(encargo, buscar_en_internet=True, buscar_en_documentos=True):
    if not encargo or len(encargo.strip()) < 8:
        return "Falta saber qué hay que investigar. Pregúntale al usuario el tema."
    si = lambda v: not (v is False or str(v).strip().lower() in ("false", "no", "0"))
    e = encargar(encargo, web=si(buscar_en_internet), docs=si(buscar_en_documentos))
    antes = sum(1 for x in _encargos if x["estado"] in ("en fila", "trabajando") and x is not e)
    H._emitir("sistema", texto=f"⏳ Encargo #{e['id']} en segundo plano: {e['encargo'][:80]}")
    return (f"Encargo #{e['id']} recibido" + (f" (hay {antes} antes en la fila)" if antes else "") +
            ". Lo hago en segundo plano y aviso al terminar; suele tardar entre 3 y 10 minutos. "
            "Dile al usuario en UNA frase que ya empezaste y que puede seguir usándote.")


@herramienta("Dice cómo van los encargos en segundo plano (qué está haciendo, cuáles terminaron y dónde quedaron).")
def estado_encargos():
    if not _encargos:
        return "No hay encargos en segundo plano."
    lineas = []
    for e in _encargos[-6:]:
        nombre = e["titulo"] or e["encargo"][:60]
        if e["estado"] == "trabajando":
            mins = int((time.time() - e.get("inicio", time.time())) / 60)
            lineas.append(f"#{e['id']} «{nombre}»: trabajando hace {mins} min, ahora {e['paso']}.")
        elif e["estado"] == "listo":
            lineas.append(f"#{e['id']} «{nombre}»: listo, en {e['archivo']}.")
        elif e["estado"] == "error":
            lineas.append(f"#{e['id']} «{nombre}»: falló ({e.get('error', '')}).")
        else:
            lineas.append(f"#{e['id']} «{nombre}»: {e['estado']}.")
    return "\n".join(lineas)


@herramienta("Cancela un encargo en segundo plano (el que está trabajando, o uno por su número).",
             numero=("integer", "Número del encargo; si no lo dice, el que está en curso", False))
def cancelar_encargo(numero=None):
    vivos = [e for e in _encargos if e["estado"] in ("en fila", "trabajando")]
    if numero:
        vivos = [e for e in vivos if e["id"] == int(numero)]
    else:
        vivos = [e for e in vivos if e["estado"] == "trabajando"] or vivos[:1]
    if not vivos:
        return "No hay ningún encargo en curso para cancelar."
    for e in vivos:
        e["cancelar"].set()
        if e["estado"] == "en fila":
            e["estado"] = "cancelado"
    return "Cancelado: " + ", ".join(f"#{e['id']} «{e['titulo'] or e['encargo'][:50]}»" for e in vivos) + "."


@herramienta("Abre el último informe que terminó un encargo en segundo plano.")
def abrir_ultimo_informe():
    listos = [e for e in _encargos if e["estado"] == "listo" and os.path.exists(e["archivo"])]
    if not listos:
        return "Todavía no hay informes terminados en esta sesión."
    os.startfile(listos[-1]["archivo"])
    return f"Abrí «{listos[-1]['titulo']}»."
