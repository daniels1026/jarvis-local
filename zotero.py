"""
Zotero: busca en tu biblioteca de Zotero y arma las referencias en APA (u otro estilo) sin abrir Zotero.
"Busca en Zotero lo de aprendizaje profundo", "dame la referencia APA de Pérez 2021", "¿cuántas fuentes tengo en Zotero?".
Solo LEE: copia zotero.sqlite a una carpeta temporal (Zotero la bloquea mientras está abierto) y nunca la modifica.
"""

import os
import re
import shutil
import sqlite3
import tempfile
import threading
import unicodedata

from config import CFG
from herramientas import herramienta

_lock = threading.Lock()
_cache = {"firma": None, "items": []}
_TIPOS = {"journalArticle": "articulo", "magazineArticle": "articulo", "newspaperArticle": "articulo",
          "conferencePaper": "articulo", "book": "libro", "bookSection": "capitulo", "thesis": "tesis",
          "webpage": "web", "blogPost": "web", "report": "libro", "document": "web"}
_FUENTE = ("publicationTitle", "proceedingsTitle", "bookTitle", "websiteTitle", "university", "publisher",
           "institution", "blogTitle")


def _norm(t):
    t = unicodedata.normalize("NFD", str(t).lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _base():
    carpeta = CFG.get("zotero_carpeta") or os.path.join(os.path.expanduser("~"), "Zotero")
    return os.path.join(carpeta, "zotero.sqlite")


def _leer():
    """Lista de referencias [{tipo, campos, autores}] desde una copia temporal de la base."""
    ruta = _base()
    if not os.path.exists(ruta):
        raise FileNotFoundError(ruta)
    firma = (os.path.getmtime(ruta), os.path.getsize(ruta))
    with _lock:
        if _cache["firma"] == firma:
            return _cache["items"]
        tmp = tempfile.mkdtemp(prefix="jarvis_zotero_")
        try:
            copia = os.path.join(tmp, "zotero.sqlite")
            shutil.copy2(ruta, copia)
            if os.path.exists(ruta + "-wal"):
                shutil.copy2(ruta + "-wal", copia + "-wal")
            con = sqlite3.connect(f"file:{copia}?mode=ro", uri=True)
            try:
                items = {}
                for iid, tipo in con.execute(
                        "SELECT i.itemID, t.typeName FROM items i JOIN itemTypes t ON t.itemTypeID = i.itemTypeID "
                        "WHERE t.typeName NOT IN ('attachment','note','annotation') "
                        "AND i.itemID NOT IN (SELECT itemID FROM deletedItems)"):
                    items[iid] = {"tipo": tipo, "campos": {}, "autores": []}
                for iid, campo, valor in con.execute(
                        "SELECT d.itemID, f.fieldName, v.value FROM itemData d JOIN fields f ON f.fieldID = d.fieldID "
                        "JOIN itemDataValues v ON v.valueID = d.valueID"):
                    if iid in items:
                        items[iid]["campos"][campo] = str(valor)
                for iid, nombre, apellido in con.execute(
                        "SELECT ic.itemID, c.firstName, c.lastName FROM itemCreators ic "
                        "JOIN creators c ON c.creatorID = ic.creatorID ORDER BY ic.itemID, ic.orderIndex"):
                    if iid in items:
                        items[iid]["autores"].append(f"{apellido}, {nombre}".strip(", "))
            finally:
                con.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        lista = [i for i in items.values() if i["campos"].get("title")]
        _cache.update(firma=firma, items=lista)
        return lista


def _anio(i):
    m = re.search(r"\d{4}", i["campos"].get("date", ""))
    return m.group(0) if m else "s.f."


def referencia(i, estilo="APA"):
    from escritura import formatear_referencia
    c = i["campos"]
    fuente = next((c[k] for k in _FUENTE if c.get(k)), "")
    return formatear_referencia(estilo, "; ".join(i["autores"]) or fuente or "Anónimo", _anio(i), c["title"], fuente,
                                tipo=_TIPOS.get(i["tipo"], "articulo"), volumen=c.get("volume", ""),
                                numero=c.get("issue", ""), paginas=c.get("pages", ""), doi=c.get("DOI", ""),
                                url=c.get("url", ""))


def _buscar(consulta="", n=10):
    items = _leer()
    claves = [w for w in _norm(consulta).split() if len(w) > 2]
    if not claves:
        return sorted(items, key=_anio, reverse=True)[:n], len(items)

    def puntaje(i):
        c = i["campos"]
        titulo = _norm(c["title"])
        resto = _norm(" ".join(i["autores"]) + " " + _anio(i) + " " + c.get("abstractNote", "")[:600]
                      + " " + c.get("publicationTitle", ""))
        return sum(3 * (k in titulo) + (k in resto) for k in claves)

    hallados = [i for i in sorted(items, key=puntaje, reverse=True) if puntaje(i) > 0]
    return hallados[:n], len(hallados)


@herramienta("Busca en la biblioteca de Zotero del usuario (sus fuentes de la tesis) y devuelve las referencias ya "
             "formateadas (APA por defecto). Úsala para 'busca en Zotero…', 'dame la referencia de…', "
             "'¿qué tengo en Zotero sobre…?', 'arma la bibliografía de…'.",
             buscar=("string", "Tema, autor, año o palabras del título; vacío = las más recientes", False),
             estilo=("string", "Estilo de cita", False, ["APA", "IEEE", "Vancouver"]))
def buscar_en_zotero(buscar="", estilo="APA"):
    try:
        items, total = _buscar(buscar)
    except FileNotFoundError as e:
        return (f"No encontré la base de Zotero en {e}. Si Zotero guarda sus datos en otra carpeta, ponla en "
                f"Ajustes (zotero_carpeta).")
    except Exception as e:
        return f"No pude leer Zotero: {e}"
    if not items:
        return f"No hay nada en Zotero sobre «{buscar}»." if buscar else "Tu biblioteca de Zotero está vacía."
    refs = "\n".join(f"- {referencia(i, estilo)}" for i in items)
    return (f"{total} referencias coinciden" + (f" (muestro {len(items)})" if total > len(items) else "")
            + f":\n{refs}\n\n(Si lo pidió por voz, di cuántas hay y los títulos principales; las referencias "
              f"completas se muestran en pantalla.)")
