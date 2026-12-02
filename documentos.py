"""
Biblioteca de documentos de JARVIS (búsqueda semántica / RAG, 100% local).

Pon PDFs, Word, TXT, Markdown, etc. en la carpeta  documentos/  y JARVIS los
"lee" (los divide en trozos y calcula embeddings con Ollama). Después puede
responder preguntas sobre ellos citando de qué archivo sale la respuesta.
"""

import hashlib
import json
import math
import os
import re
import shutil
import threading
import time
import unicodedata
from collections import Counter

import numpy as np
import requests

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(BASE, "documentos")
INDICE = os.path.join(BASE, "documentos_indice")      # .npz (vectores) + .json (textos)
import config
from config import CFG
MODELO_EMBED = CFG["modelo_embed"]
EXTENSIONES = {".pdf", ".docx", ".txt", ".md", ".csv", ".json", ".py", ".html", ".htm", ".rtf", ".log"}
TAM_TROZO, SOLAPE = 900, 150
INSTRUCCION = "Instruct: Dada una pregunta, encuentra los fragmentos que la responden\nQuery: "

_lock = threading.Lock()


# -----------------------------------------------------------------------------
# lectura de archivos -> [(página, texto)]
# -----------------------------------------------------------------------------
def leer_archivo(ruta):
    """Devuelve [(ubicación, texto)]. La ubicación sirve para citar: {"pagina": 14} en PDF,
    {"seccion": "Marco teórico"} en Word y Markdown (Word no guarda números de página)."""
    ext = os.path.splitext(ruta)[1].lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        lector = PdfReader(ruta)
        return [({"pagina": i + 1}, p.extract_text() or "") for i, p in enumerate(lector.pages)]
    if ext == ".docx":
        import docx
        d = docx.Document(ruta)
        secciones, titulo, actual = [], None, []
        for p in d.paragraphs:
            estilo = (p.style.name if p.style is not None else "").lower()
            if p.text.strip() and (estilo.startswith(("heading", "título", "titulo", "title"))):
                if "".join(actual).strip():
                    secciones.append(({"seccion": titulo} if titulo else {}, "\n".join(actual)))
                titulo, actual = p.text.strip()[:80], [p.text]
            else:
                actual.append(p.text)
        if "".join(actual).strip():
            secciones.append(({"seccion": titulo} if titulo else {}, "\n".join(actual)))
        tablas = []
        for t in d.tables:
            for fila in t.rows:
                tablas.append(" | ".join(c.text for c in fila.cells))
        if tablas:
            secciones.append(({"seccion": "Tablas"}, "\n".join(tablas)))
        return secciones
    with open(ruta, encoding="utf-8", errors="ignore") as f:
        texto = f.read()
    if ext in (".html", ".htm"):
        texto = re.sub(r"<script.*?</script>|<style.*?</style>", " ", texto, flags=re.S | re.I)
        texto = re.sub(r"<[^>]+>", " ", texto)
    if ext == ".md":                       # dividir por títulos "# ..." para poder citar la sección
        partes = re.split(r"(?m)^(#{1,4}\s+.+)$", texto)
        secciones = [({}, partes[0])] if partes[0].strip() else []
        for i in range(1, len(partes) - 1, 2):
            secciones.append(({"seccion": partes[i].lstrip("# ").strip()[:80]}, partes[i] + "\n" + partes[i + 1]))
        return secciones or [({}, texto)]
    return [({}, texto)]


# -----------------------------------------------------------------------------
# búsqueda por palabras exactas (BM25): encuentra nombres, siglas, códigos y
# términos técnicos que la búsqueda por significado a veces pasa por alto
# -----------------------------------------------------------------------------
_VACIAS = set("""a al algo como con cual cuales cuando de del desde donde el ella ellas ellos en entre era es esa
ese eso esta este esto estos estas fue ha hay la las le les lo los mas me mi mis muy no nos o para pero por que
quien se sea segun ser si sin sobre son su sus tambien te tiene un una uno unos unas y ya yo""".split())


def _tokens(texto):
    t = unicodedata.normalize("NFD", texto.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return [w for w in re.findall(r"\w+", t) if len(w) > 1 and w not in _VACIAS]


class _BM25:
    def __init__(self, textos, k1=1.4, b=0.75):
        self.k1, self.b = k1, b
        self.docs = [Counter(_tokens(t)) for t in textos]
        self.largos = np.array([sum(d.values()) for d in self.docs], dtype=np.float32)
        self.prom = float(self.largos.mean()) if len(self.docs) else 1.0
        df = Counter(w for d in self.docs for w in d)
        n = len(self.docs)
        self.idf = {w: math.log(1 + (n - c + 0.5) / (c + 0.5)) for w, c in df.items()}

    def puntuar(self, consulta):
        q = [w for w in _tokens(consulta) if w in self.idf]
        s = np.zeros(len(self.docs), dtype=np.float32)
        if not q:
            return s
        norm = self.k1 * (1 - self.b + self.b * self.largos / max(self.prom, 1e-6))
        for i, d in enumerate(self.docs):
            tot = 0.0
            for w in q:
                f = d.get(w)
                if f:
                    tot += self.idf[w] * f * (self.k1 + 1) / (f + norm[i])
            s[i] = tot
        return s


def cita(t):
    """'capitulo2.docx, sección «Marco teórico»' / 'libro.pdf, pág. 14'."""
    c = t["archivo"]
    if t.get("pagina"):
        c += f", pág. {t['pagina']}"
    elif t.get("seccion"):
        c += f", sección «{t['seccion']}»"
    return c


_RECIENTE = re.compile(r"\b(hoy|ayer|esta semana|este mes|reciente|recientes|ultim[oa]s?|último|nuev[oa]s?|"
                       r"lo que escrib[ií]|acabo de)\b", re.I)


def trocear(texto, tam=TAM_TROZO, solape=SOLAPE):
    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto).strip()
    if not texto:
        return []
    trozos, i = [], 0
    while i < len(texto):
        fin = min(len(texto), i + tam)
        if fin < len(texto):   # cortar en un límite natural
            corte = max(texto.rfind("\n\n", i, fin), texto.rfind(". ", i, fin))
            if corte > i + tam // 2:
                fin = corte + 1
        trozos.append(texto[i:fin].strip())
        if fin >= len(texto):
            break
        i = max(fin - solape, i + 1)
    return [t for t in trozos if len(t) > 30]


def _embeddings(textos):
    vecs = []
    for k in range(0, len(textos), 32):
        r = requests.post(config.ollama("/api/embed"), json={"model": MODELO_EMBED, "input": textos[k:k + 32],
                                              "keep_alive": "10m"}, timeout=600)
        r.raise_for_status()
        vecs += r.json()["embeddings"]
    m = np.array(vecs, dtype=np.float32)
    return m / (np.linalg.norm(m, axis=1, keepdims=True) + 1e-9)


# -----------------------------------------------------------------------------
# biblioteca
# -----------------------------------------------------------------------------
class Biblioteca:
    def __init__(self):
        os.makedirs(CARPETA, exist_ok=True)
        self.archivos = {}            # ruta_rel -> {"firma":..., "n": trozos}
        self.trozos = []              # [{"archivo", "pagina", "texto"}]
        self.vectores = np.zeros((0, 0), dtype=np.float32)
        self.listo = False
        self._cargar()

    VERSION = 2     # 2: secciones de Word/Markdown para citar y fecha de cada archivo

    def _cargar(self):
        try:
            with open(INDICE + ".json", encoding="utf-8") as f:
                d = json.load(f)
            if d.get("version") != self.VERSION:
                raise ValueError("índice de una versión anterior: se vuelve a leer todo")
            self.archivos, self.trozos = d["archivos"], d["trozos"]
            self.vectores = np.load(INDICE + ".npz")["v"]
            if len(self.vectores) != len(self.trozos):
                raise ValueError("índice inconsistente")
        except Exception:
            self.archivos, self.trozos = {}, []
            self.vectores = np.zeros((0, 0), dtype=np.float32)
        self._bm25 = _BM25([t["texto"] for t in self.trozos])

    def _guardar(self):
        np.savez_compressed(INDICE + ".npz", v=self.vectores)
        with open(INDICE + ".json", "w", encoding="utf-8") as f:
            json.dump({"version": self.VERSION, "archivos": self.archivos, "trozos": self.trozos},
                      f, ensure_ascii=False)

    @staticmethod
    def _firma(ruta):
        st = os.stat(ruta)
        return hashlib.md5(f"{st.st_size}-{st.st_mtime}".encode()).hexdigest()

    def sincronizar(self, avisar=print):
        """Indexa archivos nuevos o cambiados y quita los borrados."""
        with _lock:
            actuales = {}
            for raiz, _, nombres in os.walk(CARPETA):
                for n in nombres:
                    if os.path.splitext(n)[1].lower() in EXTENSIONES and n.upper() != "LEEME.TXT" \
                            and not n.startswith("~$"):           # ~$archivo.docx: temporal de Word abierto
                        ruta = os.path.join(raiz, n)
                        actuales[os.path.relpath(ruta, CARPETA)] = ruta
            cambiados = [r for r, ruta in actuales.items()
                         if self.archivos.get(r, {}).get("firma") != self._firma(ruta)]
            borrados = [r for r in self.archivos if r not in actuales]
            quitar = set(cambiados) | set(borrados)
            if quitar:
                keep = [i for i, t in enumerate(self.trozos) if t["archivo"] not in quitar]
                self.trozos = [self.trozos[i] for i in keep]
                self.vectores = self.vectores[keep] if len(self.vectores) else self.vectores
                for r in quitar:
                    self.archivos.pop(r, None)
            for r in cambiados:
                try:
                    nuevos = []
                    for ubic, texto in leer_archivo(actuales[r]):
                        nuevos += [{"archivo": r, **ubic, "texto": t} for t in trocear(texto)]
                    if nuevos:
                        avisar(f"  📄 Leyendo {r} ({len(nuevos)} fragmentos)...")
                        v = _embeddings([f"[{r}{' · ' + t['seccion'] if t.get('seccion') else ''}] {t['texto']}"
                                         for t in nuevos])
                        self.vectores = v if not len(self.vectores) else np.vstack([self.vectores, v])
                        self.trozos += nuevos
                    self.archivos[r] = {"firma": self._firma(actuales[r]), "n": len(nuevos),
                                        "fecha": os.path.getmtime(actuales[r])}
                except Exception as e:
                    avisar(f"  [documentos] no pude leer {r}: {e}")
            if quitar or cambiados:
                self._guardar()
                self._bm25 = _BM25([t["texto"] for t in self.trozos])
            self.listo = True
            return len(cambiados), len(borrados)

    def buscar(self, pregunta, k=5):
        """Búsqueda mixta: por significado (embeddings) + por palabras exactas (BM25), fusionadas por
        posición (RRF), con un empujón a lo más reciente. Devuelve solo fragmentos relevantes:
        [(puntaje, trozo)] de mayor a menor."""
        if not self.trozos:
            return []
        q = _embeddings([INSTRUCCION + pregunta])[0]
        cos = self.vectores @ q
        bm = self._bm25.puntuar(pregunta)
        bm_norm = bm / bm.max() if bm.max() > 0 else bm
        n = len(self.trozos)
        rango_cos = np.empty(n)
        rango_cos[np.argsort(-cos)] = np.arange(n)
        rango_bm = np.empty(n)
        rango_bm[np.argsort(-bm)] = np.arange(n)
        fusion = 1 / (60 + rango_cos) + np.where(bm > 0, 1 / (60 + rango_bm), 0)
        # recencia: un empujón pequeño siempre (la versión nueva de un capítulo gana a la vieja)
        # y uno fuerte si la pregunta habla de "esta semana", "lo último", "hoy"...
        ahora = time.time()
        edad = np.array([(ahora - self.archivos.get(t["archivo"], {}).get("fecha", ahora - 3e7)) / 86400
                         for t in self.trozos])
        pide_reciente = bool(_RECIENTE.search(pregunta))
        fusion = fusion * (1 + (0.6 if pide_reciente else 0.08) * np.exp(-edad / (7 if pide_reciente else 60)))
        if re.search(r"\bhoy\b", pregunta, re.I) and (edad <= 1).any():
            fusion = np.where(edad <= 1, fusion, fusion * 0.3)
        elif re.search(r"\besta semana\b", pregunta, re.I) and (edad <= 7).any():
            fusion = np.where(edad <= 7, fusion, fusion * 0.3)
        # relevante: contiene las palabras buscadas, o su significado se acerca al del mejor fragmento
        # (los de relleno quedan 0,2+ por debajo del mejor y solo confundirían las citas)
        relevante = (cos >= max(0.3, float(cos.max()) - 0.15)) | (bm_norm >= 0.6)
        orden = [i for i in np.argsort(-fusion) if relevante[i]][:k]
        return [(float(fusion[i]), self.trozos[i]) for i in orden]

    # ---- vigilar la carpeta: al guardar un archivo, la biblioteca se actualiza sola ----
    def vigilar(self, al_cambiar=None, cada=20):
        def firmas():
            out = {}
            for raiz, _, nombres in os.walk(CARPETA):
                for nm in nombres:
                    if os.path.splitext(nm)[1].lower() in EXTENSIONES and not nm.startswith("~$"):
                        ruta = os.path.join(raiz, nm)
                        try:
                            st = os.stat(ruta)
                            out[ruta] = (st.st_size, st.st_mtime)
                        except OSError:
                            pass
            return out

        def bucle():
            antes = firmas()
            while True:
                time.sleep(cada)
                try:
                    ahora = firmas()
                    if ahora == antes:
                        continue
                    # si algo se está copiando o guardando todavía, esperar a la próxima vuelta
                    if any(time.time() - m < 5 for _, m in ahora.values()):
                        continue
                    antes = ahora
                    n, b = self.sincronizar(avisar=print)
                    if (n or b) and al_cambiar:
                        al_cambiar(n, b)
                except Exception as e:
                    print(f"  [documentos] vigilancia: {e}")
        threading.Thread(target=bucle, daemon=True, name="vigilar-documentos").start()

    def agregar(self, ruta):
        if not os.path.exists(ruta):
            return f"No existe el archivo {ruta}."
        if os.path.splitext(ruta)[1].lower() not in EXTENSIONES:
            return f"No sé leer archivos {os.path.splitext(ruta)[1]}."
        destino = os.path.join(CARPETA, os.path.basename(ruta))
        if os.path.abspath(ruta) != os.path.abspath(destino):
            shutil.copy2(ruta, destino)
        n, _ = self.sincronizar()
        nombre = os.path.basename(ruta)
        return f"Documento '{nombre}' agregado a la biblioteca ({self.archivos.get(nombre, {}).get('n', 0)} fragmentos)."

    def listar(self):
        if not self.archivos:
            return "La biblioteca está vacía. Pon archivos en la carpeta 'documentos' o pídeme que aprenda uno."
        return "Documentos: " + "; ".join(f"{r} ({d['n']} fragmentos)" for r, d in self.archivos.items())

    def ruta_absoluta(self, archivo):
        return os.path.join(CARPETA, archivo)
