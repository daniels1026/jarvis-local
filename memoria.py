"""Memoria persistente de JARVIS: datos sobre el usuario + historial de conversación."""

import json
import os
import re
import threading
import unicodedata
from datetime import datetime
from difflib import SequenceMatcher

RUTA = os.environ.get("JARVIS_MEMORIA") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "memoria.json")
_lock = threading.Lock()

# datos que NUNCA deben quedar guardados en disco
_SENSIBLE = [
    (re.compile(r"\b(?:\d[ -]?){13,19}\b"), "[número oculto]"),                        # tarjetas / cuentas
    (re.compile(r"(?i)\b(contraseña|contrasena|clave|password|pin)((?:\s+\w+){0,3}?)\s*(es|:)\s*\S+"),
     r"\1\2 \3 [oculta]"),
    (re.compile(r"(?i)\b(sk|pk|ghp|xox[bp])[-_][A-Za-z0-9_\-]{12,}"), "[clave oculta]"),  # API keys
]


def ocultar_sensible(texto):
    for patron, reemplazo in _SENSIBLE:
        texto = patron.sub(reemplazo, texto)
    return texto


def _norm(t):
    t = unicodedata.normalize("NFD", t.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn").strip()


class Memoria:
    def __init__(self, ruta=RUTA, max_historial=20):
        self.ruta = ruta
        self.max_historial = max_historial
        self.datos = []        # [{"texto": str, "fecha": "YYYY-MM-DD"}]
        self.historial = []    # mensajes {"role", "content"}
        self.resumen = ""      # resumen de conversaciones anteriores que ya salieron del historial
        self._cargar()

    # ---------------- persistencia ----------------
    def _cargar(self):
        if not os.path.exists(self.ruta):
            return
        try:
            with open(self.ruta, encoding="utf-8") as f:
                d = json.load(f)
            self.datos = d.get("datos", [])
            self.historial = d.get("historial", [])
            self.resumen = d.get("resumen", "")
        except Exception as e:
            print(f"  [memoria] no pude leer {self.ruta}: {e}")

    def guardar(self):
        with _lock:
            tmp = self.ruta + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"datos": self.datos, "resumen": self.resumen,
                           "historial": self.historial[-self.max_historial:]},
                          f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.ruta)

    # ---------------- datos del usuario ----------------
    def recordar(self, texto):
        texto = ocultar_sensible(texto.strip().rstrip("."))
        if not texto:
            return "No había nada que recordar."
        n = _norm(texto)
        for d in self.datos:
            if SequenceMatcher(None, _norm(d["texto"]), n).ratio() > 0.85:
                d["texto"], d["fecha"] = texto, datetime.now().strftime("%Y-%m-%d")
                self.guardar()
                return f"Actualizado en memoria: {texto}"
        self.datos.append({"texto": texto, "fecha": datetime.now().strftime("%Y-%m-%d")})
        self.guardar()
        return f"Guardado en memoria: {texto}"

    def olvidar(self, texto):
        n = _norm(texto)
        if n in ("todo", "todo lo que sabes", "toda la memoria"):
            k = len(self.datos)
            self.datos = []
            self.guardar()
            return f"Memoria borrada ({k} datos)."
        puntaje = lambda d: max(SequenceMatcher(None, _norm(d["texto"]), n).ratio(),
                                1.0 if n in _norm(d["texto"]) else 0.0)
        candidatos = sorted(self.datos, key=puntaje, reverse=True)
        if not candidatos or puntaje(candidatos[0]) < 0.45:
            return "No encontré ese dato en la memoria."
        borrado = candidatos[0]
        self.datos.remove(borrado)
        self.guardar()
        return f"Olvidado: {borrado['texto']}"

    def como_texto(self):
        if not self.datos:
            return "(todavía no sabes nada guardado sobre el usuario)"
        return "\n".join(f"- {d['texto']} (desde {d['fecha']})" for d in self.datos)

    # ---------------- historial ----------------
    def agregar_mensajes(self, mensajes):
        """Guarda un turno completo (usuario, llamadas a herramientas, resultados y respuesta).
        Guardar también las llamadas enseña al modelo a seguir usándolas en vez de inventar.
        Devuelve los mensajes que salieron del historial (para resumirlos)."""
        mensajes = [{**m, "content": ocultar_sensible(m.get("content") or "")} for m in mensajes]
        antes = self.historial + mensajes
        self.historial = self.recientes(self.max_historial, antes)
        self.guardar()
        return antes[:len(antes) - len(self.historial)]

    def recientes(self, n, lista=None):
        """Últimos ~n mensajes, empezando siempre en un mensaje del usuario."""
        h = (self.historial if lista is None else lista)[-n:]
        while h and h[0].get("role") != "user":
            h = h[1:]
        return h
