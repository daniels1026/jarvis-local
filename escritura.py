"""
Modo tesis / escritura larga: herramientas para trabajar documentos Word (.docx) por secciones.

- Leer la estructura (títulos y palabras por sección) y leer una sección completa.
- Escribir o reemplazar secciones (siempre con copia de seguridad y pidiendo permiso).
- Revisar una sección (ortografía, estilo académico, coherencia) con un "revisor" dedicado.
- Formatear referencias APA 7 / IEEE a partir de datos reales (nunca las inventa).

Regla de oro: el modelo NUNCA debe inventar referencias, autores, años ni DOI.
"""

import os
import re
import shutil
from datetime import datetime
from difflib import SequenceMatcher

import requests

import herramientas as H
from config import CFG
from herramientas import herramienta

CARPETA_DOCS = os.path.join(os.path.expanduser("~"), "Documents", "Jarvis")
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
ESTILO_TITULO = re.compile(r"^(Heading|Título|Titulo|Title)\s*(\d*)", re.I)


# -----------------------------------------------------------------------------
# utilidades
# -----------------------------------------------------------------------------
def _ruta(nombre):
    if not nombre.lower().endswith(".docx"):
        nombre += ".docx"
    return nombre if os.path.isabs(nombre) else os.path.join(CARPETA_DOCS, nombre)


def _abrir(ruta):
    import docx
    if H.ruta_prohibida(ruta):
        raise PermissionError(H._MSG_PROHIBIDA)
    if not os.path.exists(ruta):
        raise FileNotFoundError(f"No existe {ruta}. Usa buscar_archivos para encontrar la ruta exacta.")
    return docx.Document(ruta)


def _nivel(parrafo):
    m = ESTILO_TITULO.match(parrafo.style.name or "")
    if not m:
        return 0
    return int(m.group(2) or 1) if m.group(1).lower() != "title" else 1


def _secciones(doc):
    """[(indice_parrafo_titulo, nivel, titulo)] en orden."""
    return [(i, _nivel(p), p.text.strip()) for i, p in enumerate(doc.paragraphs) if _nivel(p) and p.text.strip()]


def _buscar_seccion(doc, seccion):
    """Encuentra una sección por número (1, 2.1 = posición) o por parecido del título."""
    secs = _secciones(doc)
    if not secs:
        return None, secs
    s = str(seccion).strip()
    if s.isdigit() and 1 <= int(s) <= len(secs):
        return secs[int(s) - 1], secs
    obj = H._norm(s)
    mejor = max(secs, key=lambda x: max(SequenceMatcher(None, obj, H._norm(x[2])).ratio(),
                                        0.95 if obj and obj in H._norm(x[2]) else 0))
    puntaje = max(SequenceMatcher(None, obj, H._norm(mejor[2])).ratio(), 0.95 if obj in H._norm(mejor[2]) else 0)
    return (mejor if puntaje >= 0.5 else None), secs


def _rango(doc, sec, secs):
    """Índices de párrafos [inicio, fin) del cuerpo de una sección (hasta el siguiente título de igual o mayor nivel)."""
    i0, nivel, _ = sec
    fin = len(doc.paragraphs)
    for j, n, _t in secs:
        if j > i0 and n <= nivel:
            fin = j
            break
    return i0 + 1, fin


def _respaldo(ruta):
    carpeta = os.path.join(os.path.dirname(ruta), "copias_jarvis")
    os.makedirs(carpeta, exist_ok=True)
    base = os.path.splitext(os.path.basename(ruta))[0]
    destino = os.path.join(carpeta, f"{base}_{datetime.now():%Y%m%d_%H%M%S_%f}"[:-3] + ".docx")
    shutil.copy2(ruta, destino)
    return destino


def _agregar_markdown(doc, texto, despues_de=None):
    """Escribe texto con un poco de formato: '## título', '- viñeta', '1. lista', párrafos separados por línea vacía.
    Si 'despues_de' es un párrafo, inserta a continuación de él (en orden)."""
    nuevos = []
    bloques = [b.strip() for b in re.split(r"\n\s*\n", texto.strip()) if b.strip()]
    for b in bloques:
        for linea in (b.split("\n") if re.match(r"^(\s*[-*•]|\s*\d+[.)])\s", b) else [b]):
            linea = linea.strip()
            m = re.match(r"^(#{1,4})\s+(.*)", linea)
            if m:
                nuevos.append((linea and m.group(2), f"Heading {min(len(m.group(1)), 4)}"))
            elif re.match(r"^[-*•]\s+", linea):
                nuevos.append((re.sub(r"^[-*•]\s+", "", linea), "List Bullet"))
            elif re.match(r"^\d+[.)]\s+", linea):
                nuevos.append((re.sub(r"^\d+[.)]\s+", "", linea), "List Number"))
            else:
                nuevos.append((re.sub(r"\s*\n\s*", " ", linea), None))
    estilos = {s.name for s in doc.styles}
    ancla = despues_de
    for texto_p, estilo in nuevos:
        estilo = estilo if estilo in estilos else None
        texto_p = re.sub(r"\*\*(.+?)\*\*", r"\1", texto_p)
        if ancla is None:
            doc.add_paragraph(texto_p, style=estilo)
        else:
            nuevo = ancla.insert_paragraph_before("")      # truco: insertar y luego mover detrás del ancla
            ancla._p.addnext(nuevo._p)
            nuevo.text = texto_p
            if estilo:
                nuevo.style = estilo
            ancla = nuevo
    return len(nuevos)


def _palabras(t):
    return len(re.findall(r"\w+", t))


# -----------------------------------------------------------------------------
# herramientas
# -----------------------------------------------------------------------------
@herramienta("Crea un documento Word (.docx) nuevo, por ejemplo para una tesis, informe o ensayo. "
             "Si no dan ruta, se guarda en Documentos\\Jarvis.",
             nombre=("string", "Nombre o ruta del archivo, ej: 'Tesis Maria.docx'", True),
             titulo=("string", "Título del documento", True),
             autor=("string", "Autor, si lo dijo el usuario", False))
def word_crear(nombre, titulo, autor=""):
    import docx
    ruta = _ruta(nombre)
    if H.ruta_prohibida(ruta):
        return H._MSG_PROHIBIDA
    if os.path.exists(ruta):
        return f"Ya existe {ruta}. Usa word_estructura para trabajar sobre él."
    if not H._confirmar(f"Jarvis quiere crear el documento Word:\n{ruta}\n\n¿Lo permite?"):
        return "El usuario NO autorizó crear el documento."
    if H.SIMULAR:
        return f"[simulado] Documento creado: {ruta}"
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    d = docx.Document()
    d.add_heading(titulo, level=0)
    if autor:
        d.add_paragraph(autor)
    d.core_properties.title = titulo
    d.core_properties.author = autor or ""
    d.save(ruta)
    return f"Documento creado: {ruta}"


@herramienta("Muestra la estructura de un documento Word: títulos de capítulos/secciones numerados y "
             "cuántas palabras tiene cada uno. Úsala antes de leer o editar una tesis.",
             ruta=("string", "Ruta del .docx (usa buscar_archivos si no la sabes)", True))
def word_estructura(ruta):
    d = _abrir(ruta)
    secs = _secciones(d)
    total = sum(_palabras(p.text) for p in d.paragraphs)
    if not secs:
        return f"El documento no tiene títulos con estilo de título ({total} palabras en total)."
    lineas = []
    for n, sec in enumerate(secs, 1):
        a, b = _rango(d, sec, secs)
        palabras = sum(_palabras(p.text) for p in d.paragraphs[a:b])
        lineas.append(f"{n}. {'  ' * (sec[1] - 1)}{sec[2]} ({palabras} palabras)")
    return f"{os.path.basename(ruta)} - {total} palabras en total:\n" + "\n".join(lineas)


@herramienta("Lee el texto completo de una sección o capítulo de un documento Word.",
             ruta=("string", "Ruta del .docx", True),
             seccion=("string", "Número (según word_estructura) o título de la sección", True))
def word_leer_seccion(ruta, seccion):
    d = _abrir(ruta)
    sec, secs = _buscar_seccion(d, seccion)
    if not sec:
        return "No encontré esa sección. Secciones: " + "; ".join(f"{i}. {s[2]}" for i, s in enumerate(secs, 1))
    a, b = _rango(d, sec, secs)
    texto = "\n\n".join(p.text for p in d.paragraphs[a:b] if p.text.strip())
    lim = 14000
    return f"[{sec[2]}]\n\n{texto[:lim]}" + ("\n...(sección truncada)" if len(texto) > lim else "")


@herramienta("Escribe en un documento Word: agrega una sección nueva al final o reemplaza el contenido de una "
             "existente. Antes guarda una copia de seguridad y pide permiso. El contenido admite '## Subtítulo', "
             "'- viñeta' y párrafos separados por una línea vacía.",
             ruta=("string", "Ruta del .docx", True),
             titulo=("string", "Título de la sección (nueva o existente)", True),
             contenido=("string", "Texto completo de la sección", True),
             modo=("string", "'agregar' una sección nueva al final o 'reemplazar' el cuerpo de una existente",
                   False, ["agregar", "reemplazar"]),
             nivel=("integer", "Nivel del título: 1 = capítulo, 2 = sección, 3 = subsección", False))
def word_escribir_seccion(ruta, titulo, contenido, modo="agregar", nivel=1):
    d = _abrir(ruta)
    nivel = max(1, min(int(nivel or 1), 4))
    sec, secs = _buscar_seccion(d, titulo) if modo == "reemplazar" else (None, _secciones(d))
    if modo == "reemplazar" and not sec:
        return "No encontré esa sección para reemplazarla. Usa word_estructura para ver los títulos."
    accion = f"reemplazar el contenido de '{sec[2]}'" if sec else f"agregar la sección '{titulo}'"
    vista = contenido[:600] + ("…" if len(contenido) > 600 else "")
    if not H._confirmar(f"Jarvis quiere {accion} en:\n{ruta}\n({_palabras(contenido)} palabras; se guarda una "
                        f"copia de seguridad antes)\n\n{vista}\n\n¿Lo permite?"):
        return "El usuario NO autorizó modificar el documento."
    if H.SIMULAR:
        return f"[simulado] {accion} ({_palabras(contenido)} palabras)"
    copia = _respaldo(ruta)
    if sec:
        a, b = _rango(d, sec, secs)
        for p in list(d.paragraphs[a:b]):
            p._element.getparent().remove(p._element)
        n = _agregar_markdown(d, contenido, despues_de=d.paragraphs[sec[0]])
    else:
        d.add_heading(titulo, level=nivel)
        n = _agregar_markdown(d, contenido)
    d.save(ruta)
    return f"Listo: {accion} ({n} párrafos). Copia de seguridad: {copia}"


@herramienta("Revisa a fondo una sección de un documento Word y devuelve observaciones concretas: ortografía y "
             "gramática, estilo académico, claridad, coherencia y afirmaciones que necesitan una cita. No modifica "
             "el archivo.",
             ruta=("string", "Ruta del .docx", True),
             seccion=("string", "Número o título de la sección", True),
             enfoque=("string", "Qué revisar", False, ["todo", "ortografia", "estilo", "coherencia", "citas"]))
def word_revisar_seccion(ruta, seccion, enfoque="todo"):
    texto = word_leer_seccion(ruta, seccion)
    if texto.startswith("No encontré"):
        return texto
    foco = {"ortografia": "solo ortografía, puntuación y gramática",
            "estilo": "solo estilo académico, registro formal, claridad y repeticiones",
            "coherencia": "solo coherencia y orden de las ideas, transiciones y contradicciones",
            "citas": "solo afirmaciones que necesitan respaldo bibliográfico y citas mal formateadas",
            }.get(enfoque, "ortografía, gramática, estilo académico, claridad, coherencia y afirmaciones sin cita")
    prompt = (f"Eres un revisor académico riguroso en español. Revisa el texto y enfócate en: {foco}.\n"
              "Devuelve una lista numerada de observaciones. En cada una: la frase original entre comillas, el "
              "problema y una propuesta de corrección. Máximo 15 observaciones, las más importantes primero. "
              "No inventes referencias ni datos: si algo necesita cita, di 'necesita cita' sin proponer autores.\n\n"
              f"TEXTO:\n{texto}")
    r = requests.post(OLLAMA_URL, json={
        "model": CFG["modelo_llm"], "stream": False, "think": False, "keep_alive": "30m",
        "options": {"temperature": 0.2, "num_ctx": int(H.ctx_actual())},
        "messages": [{"role": "user", "content": prompt}]}, timeout=600)
    r.raise_for_status()
    return "Revisión de la sección:\n" + r.json()["message"]["content"].strip()


@herramienta("Formatea una referencia bibliográfica en APA 7 o IEEE a partir de sus datos. Úsala SOLO con datos "
             "reales que dio el usuario, que estén en sus documentos o que salieron de buscar_web. Nunca inventes.",
             estilo=("string", "Norma", True, ["APA", "IEEE"]),
             autores=("string", "Autores separados por ';' en forma 'Apellido, Nombre' (ej: 'García, Ana; Pérez, Luis')", True),
             anio=("string", "Año de publicación", True),
             titulo=("string", "Título del trabajo", True),
             fuente=("string", "Revista, editorial, sitio web o institución", True),
             tipo=("string", "Tipo de documento", False, ["articulo", "libro", "web", "tesis", "capitulo"]),
             volumen=("string", "Volumen (artículos)", False),
             numero=("string", "Número o issue (artículos)", False),
             paginas=("string", "Páginas, ej: 23-45", False),
             doi=("string", "DOI, si tiene", False),
             url=("string", "URL, si es web o no tiene DOI", False))
def formatear_referencia(estilo, autores, anio, titulo, fuente, tipo="articulo", volumen="", numero="",
                         paginas="", doi="", url=""):
    lista = [a.strip() for a in re.split(r";|\s+y\s+|\s+&\s+", autores) if a.strip()]

    def iniciales(nombres):
        return " ".join(f"{n[0]}." for n in re.split(r"[\s-]+", nombres.strip()) if n)

    def partes(a):
        if "," in a:
            ap, no = a.split(",", 1)
        else:
            trozos = a.split()
            ap, no = (trozos[-1], " ".join(trozos[:-1])) if len(trozos) > 1 else (a, "")
        return ap.strip(), no.strip()

    enlace = f"https://doi.org/{doi.strip()}" if doi and not doi.startswith("http") else (doi or url or "")
    if estilo.upper() == "APA":
        fmt = [f"{ap}, {iniciales(no)}".rstrip(", ") for ap, no in map(partes, lista)]
        if len(fmt) == 1:
            aut = fmt[0]
        elif len(fmt) <= 20:
            aut = ", ".join(fmt[:-1]) + ", & " + fmt[-1]
        else:
            aut = ", ".join(fmt[:19]) + ", . . . " + fmt[-1]
        if tipo == "libro":
            ref = f"{aut} ({anio}). *{titulo}*. {fuente}."
        elif tipo == "web":
            ref = f"{aut} ({anio}). *{titulo}*. {fuente}."
        elif tipo == "tesis":
            ref = f"{aut} ({anio}). *{titulo}* [Tesis]. {fuente}."
        else:
            vol = f", *{volumen}*" if volumen else ""
            num = f"({numero})" if numero else ""
            pag = f", {paginas}" if paginas else ""
            ref = f"{aut} ({anio}). {titulo}. *{fuente}*{vol}{num}{pag}."
        return (ref + (f" {enlace}" if enlace else "")).replace("..", ".")
    # IEEE
    fmt = [f"{iniciales(no)} {ap}".strip() for ap, no in map(partes, lista)]
    if len(fmt) == 1:
        aut = fmt[0]
    elif len(fmt) == 2:
        aut = f"{fmt[0]} and {fmt[1]}"
    elif len(fmt) <= 6:
        aut = ", ".join(fmt[:-1]) + ", and " + fmt[-1]
    else:
        aut = fmt[0] + " et al."
    if tipo == "libro":
        ref = f"{aut}, *{titulo}*. {fuente}, {anio}."
    elif tipo == "web":
        ref = f"{aut}, \"{titulo},\" {fuente}, {anio}. [En línea]. Disponible: {url or enlace}"
        return ref
    else:
        vol = f", vol. {volumen}" if volumen else ""
        num = f", no. {numero}" if numero else ""
        pag = f", pp. {paginas}" if paginas else ""
        ref = f"{aut}, \"{titulo},\" *{fuente}*{vol}{num}{pag}, {anio}."
    return ref + (f" doi: {doi}" if doi and not doi.startswith("http") else (f" {enlace}" if enlace else ""))
