"""
Biblioteca de documentos de JARVIS (búsqueda semántica / RAG, 100% local).

Pon PDFs, Word, TXT, Markdown, etc. en la carpeta  documentos/  y JARVIS los
"lee" (los divide en trozos y calcula embeddings con Ollama). Después puede
responder preguntas sobre ellos citando de qué archivo sale la respuesta.
"""

import hashlib
import json
import os
import re
import shutil
import threading

import numpy as np
import requests

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(BASE, "documentos")
INDICE = os.path.join(BASE, "documentos_indice")      # .npz (vectores) + .json (textos)
OLLAMA_EMBED = "http://127.0.0.1:11434/api/embed"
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
    ext = os.path.splitext(ruta)[1].lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        lector = PdfReader(ruta)
        return [(i + 1, p.extract_text() or "") for i, p in enumerate(lector.pages)]
    if ext == ".docx":
        import docx
        d = docx.Document(ruta)
        partes = [p.text for p in d.paragraphs]
        for t in d.tables:
            for fila in t.rows:
                partes.append(" | ".join(c.text for c in fila.cells))
        return [(None, "\n".join(partes))]
    with open(ruta, encoding="utf-8", errors="ignore") as f:
        texto = f.read()
    if ext in (".html", ".htm"):
        texto = re.sub(r"<script.*?</script>|<style.*?</style>", " ", texto, flags=re.S | re.I)
        texto = re.sub(r"<[^>]+>", " ", texto)
    return [(None, texto)]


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
        r = requests.post(OLLAMA_EMBED, json={"model": MODELO_EMBED, "input": textos[k:k + 32],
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

    def _cargar(self):
        try:
            with open(INDICE + ".json", encoding="utf-8") as f:
                d = json.load(f)
            self.archivos, self.trozos = d["archivos"], d["trozos"]
            self.vectores = np.load(INDICE + ".npz")["v"]
            if len(self.vectores) != len(self.trozos):
                raise ValueError("índice inconsistente")
        except Exception:
            self.archivos, self.trozos = {}, []
            self.vectores = np.zeros((0, 0), dtype=np.float32)

    def _guardar(self):
        np.savez_compressed(INDICE + ".npz", v=self.vectores)
        with open(INDICE + ".json", "w", encoding="utf-8") as f:
            json.dump({"archivos": self.archivos, "trozos": self.trozos}, f, ensure_ascii=False)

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
                    if os.path.splitext(n)[1].lower() in EXTENSIONES and n.upper() != "LEEME.TXT":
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
                    for pag, texto in leer_archivo(actuales[r]):
                        nuevos += [{"archivo": r, "pagina": pag, "texto": t} for t in trocear(texto)]
                    if nuevos:
                        avisar(f"  📄 Leyendo {r} ({len(nuevos)} fragmentos)...")
                        v = _embeddings([f"[{r}] {t['texto']}" for t in nuevos])
                        self.vectores = v if not len(self.vectores) else np.vstack([self.vectores, v])
                        self.trozos += nuevos
                    self.archivos[r] = {"firma": self._firma(actuales[r]), "n": len(nuevos)}
                except Exception as e:
                    avisar(f"  [documentos] no pude leer {r}: {e}")
            if quitar or cambiados:
                self._guardar()
            self.listo = True
            return len(cambiados), len(borrados)

    def buscar(self, pregunta, k=5):
        if not self.trozos:
            return []
        q = _embeddings([INSTRUCCION + pregunta])[0]
        sims = self.vectores @ q
        # mezclar algo de coincidencia literal (nombres, códigos, números)
        palabras = [w for w in re.findall(r"\w{4,}", pregunta.lower())]
        if palabras:
            lit = np.array([sum(w in t["texto"].lower() for w in palabras) / len(palabras)
                            for t in self.trozos], dtype=np.float32)
            sims = sims + 0.15 * lit
        mejores = np.argsort(-sims)[:k]
        return [(float(sims[i]), self.trozos[i]) for i in mejores]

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
