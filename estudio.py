"""
Herramientas de estudio y tesis:
  - Revisión de parecido: compara cada párrafo de tu Word con tus documentos y señala los que se parecen demasiado
    (frases copiadas al pie de la letra o ideas casi iguales), con la fuente, para que los cites o los reescribas.
  - Tarjetas para la sustentación: Jarvis hace de jurado con preguntas sacadas de tus documentos y califica tus
    respuestas.
  - Foto del cuaderno a Word: transcribe una foto (archivo o cámara) y la guarda como .docx.
Todo es local; los informes y transcripciones quedan en Documentos\\Jarvis.
"""

import glob
import json
import os
import re
from datetime import datetime

import numpy as np
import requests

import config
import herramientas as H
from config import CFG
from herramientas import herramienta

biblioteca = None       # jarvis.py la inyecta
CARPETA = os.path.join(os.path.expanduser("~"), "Documents", "Jarvis")
_tarjetas = {"lista": [], "i": 0, "notas": []}


def _salida(sub, titulo):
    carpeta = os.path.join(CARPETA, sub)
    os.makedirs(carpeta, exist_ok=True)
    t = re.sub(r"[^\w\- ]", "", titulo).strip()[:50] or sub
    base = os.path.join(carpeta, f"{t}_{datetime.now():%Y-%m-%d_%H%M}")
    ruta, n = base, 2
    while os.path.exists(ruta + ".docx"):
        ruta, n = f"{base}_{n}", n + 1
    return ruta + ".docx"


def _guardar_docx(markdown, ruta, etiqueta):
    from segundo_plano import _a_docx
    _a_docx(markdown, ruta)
    H._emitir("archivo", titulo=etiqueta, texto=os.path.basename(ruta), archivo=ruta)


def _llm(prompt, formato=None):
    """Llamada directa al modelo (se usa DENTRO de una herramienta, así que no espera turno)."""
    cuerpo = {"model": CFG["modelo_llm"], "stream": False, "think": False, "keep_alive": "15m",
              "messages": [{"role": "user", "content": prompt}],
              "options": {"temperature": 0.4, "num_ctx": 12288}}
    if formato:
        cuerpo["format"] = formato
    r = requests.post(config.ollama("/api/chat"), json=cuerpo, timeout=600)
    r.raise_for_status()
    return r.json()["message"]["content"].strip()


def _sin_biblioteca():
    if biblioteca is None or not len(biblioteca.trozos):
        return "Tu biblioteca de documentos está vacía: pon tus PDFs y apuntes en la carpeta documentos."


# =============================================================================
# REVISIÓN DE PARECIDO
# =============================================================================
def _ngramas(texto, n=8):
    p = re.findall(r"\w+", texto.lower())
    return {" ".join(p[i:i + n]) for i in range(len(p) - n + 1)}


def _ultimo_docx():
    candidatos = [r for r in glob.glob(os.path.join(CARPETA, "**", "*.docx"), recursive=True)
                  if not os.path.basename(r).startswith("~$") and os.sep + "Revisiones" + os.sep not in r]
    return max(candidatos, key=os.path.getmtime) if candidatos else ""


@herramienta("Revisa si los párrafos de un Word (la tesis o un trabajo) se parecen demasiado a los documentos de la "
             "biblioteca: frases copiadas al pie de la letra o ideas casi iguales, con la fuente de cada una. Úsala "
             "para 'revisa si mi tesis tiene plagio', 'revisa el parecido con mis fuentes', '¿copié algo sin citar?'. "
             "Tarda un poco.",
             ruta=("string", "Ruta o nombre del .docx; vacío = el Word más reciente de Documentos\\Jarvis", False))
def revisar_parecido(ruta=""):
    from documentos import _embeddings, cita
    vacio = _sin_biblioteca()
    if vacio:
        return vacio
    if ruta and not os.path.isabs(ruta):
        ruta = os.path.join(CARPETA, ruta if ruta.lower().endswith(".docx") else ruta + ".docx")
    ruta = ruta or _ultimo_docx()
    if not ruta or not os.path.exists(ruta):
        return "No encontré el Word a revisar. Dime su nombre o su ruta completa."
    if H.ruta_prohibida(ruta):
        return H._MSG_PROHIBIDA
    import docx
    parrafos = [p.text.strip() for p in docx.Document(ruta).paragraphs if len(p.text.strip()) >= 120]
    if not parrafos:
        return "Ese Word no tiene párrafos largos que revisar."
    H._avisar(f"Revisando {len(parrafos)} párrafos contra tus documentos.")
    nombre = os.path.basename(ruta)
    propios = np.array([os.path.basename(t["archivo"]) == nombre for t in biblioteca.trozos])
    sim = _embeddings(parrafos) @ biblioteca.vectores.T
    sim[:, propios] = -1                                  # el propio Word (si está en la biblioteca) no cuenta
    hallazgos = []
    for i, p in enumerate(parrafos):
        mios = _ngramas(p)
        mejor = None
        for j in np.argsort(-sim[i])[:5]:
            t = biblioteca.trozos[j]
            comunes = mios & _ngramas(t["texto"])
            if comunes or sim[i, j] >= 0.88:
                mejor = (j, comunes)
                break
        if mejor:
            j, comunes = mejor
            citado = bool(re.search(r"\(\s*[A-ZÁÉÍÓÚ][^()]{1,60},?\s*(\d{4}|s\.\s?f\.)", p))
            hallazgos.append({"n": i + 1, "parrafo": p, "fuente": cita(biblioteca.trozos[j]),
                              "sim": float(sim[i, j]), "literal": len(comunes),
                              "frase": max(comunes, key=len) if comunes else "", "citado": citado})
    if not hallazgos:
        return f"Revisé {len(parrafos)} párrafos de «{nombre}»: ninguno se parece demasiado a tus documentos."
    hallazgos.sort(key=lambda h: (-h["literal"], -h["sim"]))
    md = [f"# Revisión de parecido: {nombre}", f"{datetime.now():%Y-%m-%d %H:%M} · {len(parrafos)} párrafos "
          f"revisados · {len(hallazgos)} para revisar", ""]
    for h in hallazgos:
        tipo = (f"Copia literal ({h['literal']} frases de 8+ palabras iguales)" if h["literal"]
                else f"Idea casi igual (parecido {h['sim']:.0%})")
        md += [f"## Párrafo {h['n']}: {tipo}", f"**Fuente:** {h['fuente']}"
               + ("" if not h["citado"] else " · el párrafo ya tiene una cita"),
               f"- Tu párrafo: {h['parrafo'][:400]}"]
        if h["frase"]:
            md.append(f"- Frase igual: «{h['frase']}…»")
        md += [f"- Qué hacer: {'pon comillas y la cita' if h['literal'] else 'reescríbelo con tus palabras'}"
               + ("" if h["citado"] else " y cita la fuente"), ""]
    salida = _salida("Revisiones", f"Parecido {os.path.splitext(nombre)[0]}")
    _guardar_docx("\n".join(md), salida, "🔍 Revisión de parecido")
    literales = sum(1 for h in hallazgos if h["literal"])
    resumen = "\n".join(f"- Párrafo {h['n']}: {'literal' if h['literal'] else f'parecido {h['sim']:.0%}'} → "
                        f"{h['fuente']}{' (ya citado)' if h['citado'] else ''}" for h in hallazgos[:12])
    return (f"Revisé {len(parrafos)} párrafos de «{nombre}». {len(hallazgos)} se parecen demasiado a tus fuentes "
            f"({literales} con frases copiadas al pie de la letra):\n{resumen}\n\nEl informe completo quedó en "
            f"{salida}.\n(Es una revisión contra TUS documentos, no contra internet.)")


# =============================================================================
# TARJETAS PARA LA SUSTENTACIÓN
# =============================================================================
def _pregunta_actual():
    t = _tarjetas["lista"][_tarjetas["i"]]
    return f"Pregunta {_tarjetas['i'] + 1} de {len(_tarjetas['lista'])}: {t['pregunta']}"


@herramienta("Prepara la sustentación: Jarvis hace de jurado con preguntas difíciles sacadas de los documentos del "
             "usuario (tesis, artículos) y luego califica sus respuestas. Úsala para 'pregúntame como el jurado', "
             "'hazme tarjetas de estudio de…', 'prepárame para la sustentación'. Haz la pregunta que devuelve y "
             "espera la respuesta del usuario.",
             tema=("string", "Tema o capítulo a preguntar; vacío = la tesis en general", False),
             cantidad=("integer", "Cuántas preguntas (3 a 10)", False))
def tarjetas_sustentacion(tema="", cantidad=5):
    vacio = _sin_biblioteca()
    if vacio:
        return vacio
    cantidad = max(3, min(10, int(cantidad or 5)))
    from documentos import cita
    trozos = [t for _p, t in biblioteca.buscar(tema or "objetivo, metodología, resultados y conclusiones de la tesis",
                                               k=8)]
    if not trozos:
        return f"No encontré nada sobre «{tema}» en tus documentos."
    material = "\n\n".join(f"[{i + 1}] ({cita(t)}) {t['texto'][:900]}"
                           for i, t in enumerate(trozos))
    esquema = {"type": "object", "required": ["tarjetas"], "properties": {"tarjetas": {"type": "array", "items": {
        "type": "object", "required": ["pregunta", "claves", "fuente"],
        "properties": {"pregunta": {"type": "string"}, "claves": {"type": "array", "items": {"type": "string"}},
                       "fuente": {"type": "integer"}}}}}}
    H._avisar("Preparando las preguntas del jurado.")
    datos = json.loads(_llm(
        f"Eres un jurado exigente de una sustentación de tesis. Con este material del estudiante escribe {cantidad} "
        f"preguntas en español como las haría un jurado: por qué esa metodología, limitaciones, cómo se justifica "
        f"un resultado, qué significa un concepto clave, qué aporta el trabajo. Mezcla fáciles y difíciles. Para cada "
        f"una da 'claves' (3 a 5 ideas que debe mencionar una buena respuesta, según el material) y 'fuente' (el "
        f"número del fragmento).\n\nMaterial:\n{material}", esquema))
    lista = [t for t in datos.get("tarjetas", []) if t.get("pregunta")][:cantidad]
    if not lista:
        return "No pude armar preguntas con ese material."
    for t in lista:
        f = int(t.get("fuente") or 1) - 1
        t["fuente"] = cita(trozos[f]) if 0 <= f < len(trozos) else ""
    _tarjetas.update(lista=lista, i=0, notas=[])
    md = [f"# Tarjetas de sustentación{': ' + tema if tema else ''}", ""]
    for n, t in enumerate(lista, 1):
        md += [f"## {n}. {t['pregunta']}"] + [f"- {c}" for c in t["claves"]] + [f"Fuente: {t['fuente']}", ""]
    try:
        _guardar_docx("\n".join(md), _salida("Tarjetas", "Sustentacion " + (tema or "tesis")), "🎓 Tarjetas")
    except Exception as e:
        print(f"  [tarjetas] {e}")
    return (f"Listas {len(lista)} preguntas (también guardadas en Word, en Documentos\\Jarvis\\Tarjetas). "
            f"Haz SOLO esta pregunta y espera la respuesta del usuario; cuando responda, usa evaluar_respuesta.\n"
            + _pregunta_actual())


@herramienta("Califica la respuesta del usuario a la pregunta actual del jurado (después de tarjetas_sustentacion) y "
             "da la siguiente pregunta. Úsala cada vez que el usuario responda una pregunta de la sustentación.",
             respuesta=("string", "Lo que respondió el usuario, completo", True))
def evaluar_respuesta(respuesta):
    if not _tarjetas["lista"] or _tarjetas["i"] >= len(_tarjetas["lista"]):
        return "No hay una sustentación en curso. Pide primero las tarjetas (tarjetas_sustentacion)."
    t = _tarjetas["lista"][_tarjetas["i"]]
    esquema = {"type": "object", "required": ["nota", "bien", "falto"],
               "properties": {"nota": {"type": "integer"}, "bien": {"type": "string"}, "falto": {"type": "string"}}}
    ev = json.loads(_llm(
        f"Eres jurado de tesis. Pregunta: {t['pregunta']}\nIdeas que debía cubrir: {'; '.join(t['claves'])}\n"
        f"Respuesta del estudiante (transcrita de voz): «{respuesta}»\n\nCalifica de 1 a 5 (5 = cubre las ideas con "
        f"seguridad). En 'bien' di en una frase qué estuvo bien; en 'falto', en una o dos frases qué le faltó o "
        f"cómo decirlo mejor. Sé justo y concreto.", esquema))
    nota = max(1, min(5, int(ev.get("nota") or 1)))
    _tarjetas["notas"].append(nota)
    _tarjetas["i"] += 1
    texto = f"Nota {nota}/5. Bien: {ev.get('bien', '')} Faltó: {ev.get('falto', '')} (Fuente: {t['fuente']})"
    if _tarjetas["i"] < len(_tarjetas["lista"]):
        return texto + "\n\nSiguiente — haz esta pregunta y espera:\n" + _pregunta_actual()
    prom = sum(_tarjetas["notas"]) / len(_tarjetas["notas"])
    return texto + f"\n\nFin de la práctica: promedio {prom:.1f}/5. Dale un consejo final corto."


# =============================================================================
# FOTO DEL CUADERNO A WORD
# =============================================================================
@herramienta("Pasa a Word una foto de apuntes (cuaderno, pizarra, hoja impresa): transcribe el texto con el modelo de "
             "visión y lo guarda como .docx en Documentos\\Jarvis\\Cuaderno. Sin ruta, toma la foto con la cámara. "
             "Úsala para 'pasa esta foto del cuaderno a Word', 'transcribe mis apuntes', 'escanea esta hoja'.",
             ruta=("string", "Ruta de la imagen; vacío = tomar foto con la cámara", False),
             titulo=("string", "Título corto para el documento (ej: Cálculo clase 3)", False))
def cuaderno_a_word(ruta="", titulo=""):
    import vision
    from PIL import Image
    if ruta:
        if H.ruta_prohibida(ruta):
            return H._MSG_PROHIBIDA
        if not os.path.exists(ruta):
            return f"No existe la imagen {ruta}."
        img = Image.open(ruta)
    else:
        import cv2
        import camara
        H._avisar("Muéstrame la hoja a la cámara. Tomo la foto en tres segundos.")
        try:
            img = Image.fromarray(cv2.cvtColor(camara.tomar_foto(), cv2.COLOR_BGR2RGB))
        except Exception as e:
            return f"No pude usar la cámara: {e}"
    H._avisar("Transcribiendo la página, dame unos segundos.")
    texto = vision.transcribir(img)
    if len(texto.strip()) < 5:
        return "No logré leer texto en la imagen. Prueba con más luz y la hoja más cerca."
    titulo = (titulo or "Apuntes").strip()
    salida = _salida("Cuaderno", titulo)
    md = texto if texto.lstrip().startswith("#") else f"# {titulo}\n\n{texto}"
    _guardar_docx(md, salida, "📷 Cuaderno en Word")
    return (f"Listo: transcribí {len(texto.split())} palabras y lo guardé en {salida}. Revisa las marcas [?], son "
            f"palabras que no se entendían.\nInicio: {texto[:300]}")
