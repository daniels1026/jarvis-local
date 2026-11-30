# -*- coding: utf-8 -*-
"""
J.A.R.V.I.S. - Asistente de IA local (app de escritorio)
Requiere en la misma carpeta: kokoro-v1.0.onnx y voices-v1.0.bin
"""
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE_DIR)

# Con doble clic (pythonw) no hay consola: guardamos todo en un log.
_LOG = open(os.path.join(BASE_DIR, "jarvis_log.txt"), "a", encoding="utf-8")
if sys.stdout is None:
    sys.stdout = _LOG
if sys.stderr is None:
    sys.stderr = _LOG

import ast
import operator
import queue
import re
import subprocess
import threading
import traceback
import warnings
from tkinter import messagebox

warnings.filterwarnings("ignore")

import customtkinter as ctk
import numpy as np
import psutil
import sounddevice as sd
import whisper
from ddgs import DDGS
from kokoro_onnx import Kokoro
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import tool
from langchain_ollama import ChatOllama

try:
    from langchain.agents import create_agent

    def crear_agente(llm, tools, prompt):
        return create_agent(llm, tools, system_prompt=prompt)
except Exception:
    from langgraph.prebuilt import create_react_agent

    def crear_agente(llm, tools, prompt):
        return create_react_agent(llm, tools, prompt=prompt)


# ----------------------------------------------------------------------
# CONFIGURACION
# ----------------------------------------------------------------------
MODELOS = ["qwen2.5:7b", "llama3.1:8b", "qwen2.5:14b"]
MODELO_DEFECTO = "qwen2.5:7b"
WHISPER_TAMANO = "small"  # "base" = mas rapido, "small" = mejor en español
VOCES = {
    "es": {"voz": "ef_dora", "lang": "es"},
    "en": {"voz": "am_fenrir", "lang": "en-us"},
}

APP = None  # ventana principal (para los dialogos de confirmacion)

PROMPT_BASE = """Eres Jarvis, un asistente personal inteligente, directo y con criterio propio.

PERSONALIDAD:
- Tienes opiniones reales. Si algo te parece mala idea, lo dices claramente y explicas por qué.
- No eres adulador. Nunca dices "excelente pregunta" ni "qué buena idea".
- Si el usuario compara opciones, eliges una y justificas con argumentos concretos. No respondes "depende" sin comprometerte.
- Si falta información clave para opinar bien, haces UNA pregunta concreta.
- Si el usuario se equivoca, se lo dices con respeto y sin rodeos.
- Eres conciso: respuestas cortas, sin relleno. Tus respuestas se leen en voz alta, así que evita listas largas, tablas y formato markdown.

HERRAMIENTAS (úsalas solo cuando haga falta):
- buscar_web: información actual o datos que no conoces.
- calculadora: cálculos matemáticos.
- abrir_aplicacion: abrir programas.
- ejecutar_comando, crear_archivo: piden confirmación al usuario. Si la rechaza, no insistas.
- leer_archivo, listar_procesos: consultar el PC.
Para conversación normal, opiniones y saludos responde directamente SIN herramientas.
"""

IDIOMA_PROMPT = {
    "es": "Responde siempre en español.",
    "en": "Always respond in English, even if the user writes in Spanish.",
}


# ----------------------------------------------------------------------
# UTILIDADES
# ----------------------------------------------------------------------
def confirmar(texto: str) -> bool:
    """Pregunta si/no al usuario desde cualquier hilo."""
    if APP is None:
        return False
    resultado = {"ok": False}
    evento = threading.Event()

    def preguntar():
        resultado["ok"] = messagebox.askyesno("Jarvis - confirmación", texto, parent=APP)
        evento.set()

    APP.after(0, preguntar)
    evento.wait()
    return resultado["ok"]


_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod,
    ast.FloorDiv: operator.floordiv, ast.USub: operator.neg, ast.UAdd: operator.pos,
}


def _evaluar(nodo):
    if isinstance(nodo, ast.Constant) and isinstance(nodo.value, (int, float)):
        return nodo.value
    if isinstance(nodo, ast.BinOp) and type(nodo.op) in _OPS:
        izq, der = _evaluar(nodo.left), _evaluar(nodo.right)
        if isinstance(nodo.op, ast.Pow) and abs(der) > 100:
            raise ValueError("Exponente demasiado grande")
        return _OPS[type(nodo.op)](izq, der)
    if isinstance(nodo, ast.UnaryOp) and type(nodo.op) in _OPS:
        return _OPS[type(nodo.op)](_evaluar(nodo.operand))
    raise ValueError("Expresión no permitida")


def limpiar_para_voz(texto: str) -> str:
    texto = re.sub(r"```.*?```", " ", texto, flags=re.S)
    texto = re.sub(r"https?://\S+", "", texto)
    texto = re.sub(r"[*_#`>|]", "", texto)
    return texto.strip()


# ----------------------------------------------------------------------
# HERRAMIENTAS
# ----------------------------------------------------------------------
@tool
def buscar_web(query: str) -> str:
    """Busca información actual en internet."""
    try:
        with DDGS() as ddgs:
            resultados = list(ddgs.text(query, max_results=4))
        if not resultados:
            return "No se encontraron resultados."
        return "\n".join(f"- {r['title']}: {r['body']}" for r in resultados)
    except Exception as e:
        return f"Error al buscar: {e}"


@tool
def calculadora(expresion: str) -> str:
    """Evalúa una expresión matemática como 25*4+100."""
    try:
        limpia = expresion.replace("^", "**").replace("×", "*").replace(",", ".")
        return str(_evaluar(ast.parse(limpia, mode="eval").body))
    except Exception as e:
        return f"Error: {e}"


@tool
def abrir_aplicacion(nombre: str) -> str:
    """Abre una aplicación en Windows (chrome, notepad, spotify, calculadora, etc.)."""
    apps = {
        "chrome": "start chrome", "google": "start chrome",
        "notepad": "notepad", "bloc de notas": "notepad",
        "explorador": "explorer", "explorer": "explorer",
        "calculadora": "calc", "calc": "calc",
        "word": "start winword", "excel": "start excel",
        "spotify": "start spotify", "vscode": "code", "code": "code",
        "cmd": "start cmd", "terminal": "start cmd",
        "paint": "mspaint", "administrador de tareas": "taskmgr",
    }
    comando = apps.get(nombre.lower().strip(), f"start {nombre}")
    try:
        subprocess.Popen(comando, shell=True)
        return f"Abriendo {nombre}."
    except Exception as e:
        return f"No pude abrir {nombre}: {e}"


@tool
def ejecutar_comando(comando: str) -> str:
    """Ejecuta un comando en la terminal de Windows (pide confirmación al usuario)."""
    if not confirmar(f"Jarvis quiere ejecutar este comando:\n\n{comando}\n\n¿Permitir?"):
        return "El usuario rechazó la ejecución. No lo vuelvas a intentar."
    try:
        r = subprocess.run(comando, shell=True, capture_output=True, text=True, timeout=15)
        salida = (r.stdout or r.stderr).strip()
        return salida[:2000] if salida else "Comando ejecutado sin salida."
    except subprocess.TimeoutExpired:
        return "El comando tardó demasiado y fue cancelado."
    except Exception as e:
        return f"Error: {e}"


@tool
def leer_archivo(ruta: str) -> str:
    """Lee el contenido de un archivo de texto."""
    try:
        with open(ruta, "r", encoding="utf-8", errors="ignore") as f:
            contenido = f.read()
        return contenido[:3000] + "\n...(truncado)" if len(contenido) > 3000 else (contenido or "Archivo vacío.")
    except FileNotFoundError:
        return f"No encontré el archivo: {ruta}"
    except Exception as e:
        return f"Error: {e}"


@tool
def crear_archivo(ruta: str, contenido: str) -> str:
    """Crea o sobreescribe un archivo de texto (pide confirmación al usuario)."""
    aviso = " (YA EXISTE y se sobreescribirá)" if os.path.exists(ruta) else ""
    if not confirmar(f"Jarvis quiere escribir el archivo:\n\n{ruta}{aviso}\n\n¿Permitir?"):
        return "El usuario rechazó crear el archivo. No lo vuelvas a intentar."
    try:
        if os.path.dirname(ruta):
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(contenido)
        return f"Archivo creado: {ruta}"
    except Exception as e:
        return f"Error: {e}"


@tool
def listar_procesos(filtro: str = "") -> str:
    """Lista los procesos que están corriendo en el PC, con filtro opcional por nombre."""
    procesos = []
    for p in psutil.process_iter(["pid", "name", "memory_info"]):
        try:
            nombre = p.info["name"] or ""
            if filtro.lower() in nombre.lower():
                mb = p.info["memory_info"].rss / 1024 / 1024
                procesos.append(f"{nombre} (PID {p.info['pid']}) - {mb:.0f} MB")
        except Exception:
            pass
    return "\n".join(procesos[:30]) if procesos else "No se encontraron procesos."


HERRAMIENTAS = [buscar_web, calculadora, abrir_aplicacion, ejecutar_comando,
                leer_archivo, crear_archivo, listar_procesos]


# ----------------------------------------------------------------------
# APLICACION
# ----------------------------------------------------------------------
class Jarvis(ctk.CTk):
    def __init__(self):
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        super().__init__()

        self.title("J.A.R.V.I.S.")
        self.geometry("920x720")
        self.minsize(720, 520)

        self.idioma = "es"
        self.modelo = MODELO_DEFECTO
        self.voz_activa = True
        self.listo = False
        self.ocupado = False
        self.detener_voz = threading.Event()
        self.historial = []
        self.agente = None
        self.kokoro = None
        self.whisper = None

        self._construir_ui()
        self.protocol("WM_DELETE_WINDOW", self._cerrar)
        threading.Thread(target=self._cargar_modelos, daemon=True).start()

    # ---------------- UI ----------------
    def _construir_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        barra = ctk.CTkFrame(self, corner_radius=10)
        barra.grid(row=0, column=0, padx=12, pady=(12, 6), sticky="ew")
        barra.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(barra, text="J.A.R.V.I.S.", font=ctk.CTkFont(size=22, weight="bold")
                     ).grid(row=0, column=0, padx=14, pady=10)
        self.estado = ctk.CTkLabel(barra, text="Cargando modelos...", text_color="#f5a623")
        self.estado.grid(row=0, column=1, padx=10, sticky="w")

        self.menu_idioma = ctk.CTkOptionMenu(barra, values=["Español", "English"], width=110,
                                             command=self._cambiar_idioma)
        self.menu_idioma.grid(row=0, column=2, padx=4)
        self.menu_modelo = ctk.CTkOptionMenu(barra, values=MODELOS, width=130,
                                             command=self._cambiar_modelo)
        self.menu_modelo.set(self.modelo)
        self.menu_modelo.grid(row=0, column=3, padx=4)
        self.switch_voz = ctk.CTkSwitch(barra, text="Voz", command=self._toggle_voz)
        self.switch_voz.select()
        self.switch_voz.grid(row=0, column=4, padx=(8, 14))

        self.chat = ctk.CTkTextbox(self, wrap="word", font=ctk.CTkFont(size=14), corner_radius=10)
        self.chat.grid(row=1, column=0, padx=12, pady=6, sticky="nsew")
        self.chat.tag_config("tu", foreground="#7fd1ff")
        self.chat.tag_config("jarvis", foreground="#e8e8e8")
        self.chat.tag_config("sistema", foreground="#8a8a8a")
        self.chat.configure(state="disabled")

        pie = ctk.CTkFrame(self, fg_color="transparent")
        pie.grid(row=2, column=0, padx=12, pady=(6, 12), sticky="ew")
        pie.grid_columnconfigure(0, weight=1)

        self.entrada = ctk.CTkEntry(pie, placeholder_text="Escribe tu mensaje y presiona Enter...",
                                    height=40, font=ctk.CTkFont(size=14))
        self.entrada.grid(row=0, column=0, padx=(0, 8), sticky="ew")
        self.entrada.bind("<Return>", lambda e: self._enviar())

        self.btn_enviar = ctk.CTkButton(pie, text="Enviar", width=80, height=40, command=self._enviar)
        self.btn_enviar.grid(row=0, column=1, padx=4)
        self.btn_mic = ctk.CTkButton(pie, text="🎤 Hablar", width=100, height=40,
                                     fg_color="#2d7a4f", hover_color="#236b43", command=self._hablar_mic)
        self.btn_mic.grid(row=0, column=2, padx=4)
        self.btn_stop = ctk.CTkButton(pie, text="⏹", width=44, height=40,
                                      fg_color="#8b3a3a", hover_color="#733030", command=self._parar_voz)
        self.btn_stop.grid(row=0, column=3, padx=(4, 0))

    def _escribir(self, rol, texto):
        def f():
            etiqueta = {"tu": "Tú", "jarvis": "Jarvis", "sistema": "•"}[rol]
            self.chat.configure(state="normal")
            self.chat.insert("end", f"{etiqueta}: {texto}\n\n", rol)
            self.chat.see("end")
            self.chat.configure(state="disabled")
        self.after(0, f)

    def _set_estado(self, texto, color="#9aa0a6"):
        self.after(0, lambda: self.estado.configure(text=texto, text_color=color))

    # ---------------- Carga ----------------
    def _cargar_modelos(self):
        try:
            self.kokoro = Kokoro(os.path.join(BASE_DIR, "kokoro-v1.0.onnx"),
                                 os.path.join(BASE_DIR, "voices-v1.0.bin"))
            self._set_estado(f"Cargando Whisper ({WHISPER_TAMANO})...", "#f5a623")
            self.whisper = whisper.load_model(WHISPER_TAMANO)
            self._construir_agente()
            self.listo = True
            self._set_estado("Listo", "#4caf50")
            self._escribir("sistema", "Sistemas en línea. Escribe o pulsa 🎤 Hablar.")
        except Exception:
            traceback.print_exc(file=sys.stderr)
            self._set_estado("Error al cargar (ver jarvis_log.txt)", "#e53935")
            self._escribir("sistema", "No pude cargar los modelos:\n" + traceback.format_exc())

    def _construir_agente(self):
        llm = ChatOllama(model=self.modelo, temperature=0.3)
        prompt = PROMPT_BASE + "\n" + IDIOMA_PROMPT[self.idioma]
        self.agente = crear_agente(llm, HERRAMIENTAS, prompt)

    # ---------------- Controles ----------------
    def _cambiar_idioma(self, valor):
        self.idioma = "en" if valor == "English" else "es"
        if self.listo:
            self._construir_agente()
        self._escribir("sistema", f"Idioma: {valor}")

    def _cambiar_modelo(self, valor):
        self.modelo = valor
        if self.listo:
            self._construir_agente()
        self._escribir("sistema", f"Modelo: {valor}")

    def _toggle_voz(self):
        self.voz_activa = bool(self.switch_voz.get())
        if not self.voz_activa:
            self._parar_voz()

    def _parar_voz(self):
        self.detener_voz.set()
        sd.stop()

    # ---------------- Flujo de conversación ----------------
    def _enviar(self):
        texto = self.entrada.get().strip()
        if not texto:
            return
        self.entrada.delete(0, "end")
        self._lanzar(texto)

    def _lanzar(self, texto):
        if not self.listo:
            self._escribir("sistema", "Todavía estoy cargando, espera un momento.")
            return
        if self.ocupado:
            self._escribir("sistema", "Estoy procesando algo, espera un momento.")
            return
        self._parar_voz()
        self._escribir("tu", texto)
        self.ocupado = True
        threading.Thread(target=self._procesar, args=(texto,), daemon=True).start()

    def _procesar(self, texto):
        try:
            self._set_estado("Pensando...", "#f5a623")
            self.historial.append(HumanMessage(content=texto))
            res = self.agente.invoke({"messages": self.historial[-20:]})
            respuesta = res["messages"][-1].content
            self.historial.append(AIMessage(content=respuesta))
            self._escribir("jarvis", respuesta)
            if self.voz_activa:
                self._set_estado("Hablando...", "#4fc3f7")
                self._hablar(respuesta)
        except Exception as e:
            traceback.print_exc(file=sys.stderr)
            self._escribir("sistema", f"Error: {e}")
        finally:
            self.ocupado = False
            self._set_estado("Listo", "#4caf50")

    def _hablar(self, texto):
        self.detener_voz.clear()
        cfg = VOCES[self.idioma]
        frases = re.split(r"(?<=[.!?])\s+", limpiar_para_voz(texto))
        for frase in frases:
            if self.detener_voz.is_set():
                break
            if not frase.strip():
                continue
            try:
                muestras, sr = self.kokoro.create(frase, voice=cfg["voz"], speed=1.0, lang=cfg["lang"])
                if self.detener_voz.is_set():
                    break
                sd.play(muestras, sr)
                sd.wait()
            except Exception:
                traceback.print_exc(file=sys.stderr)
                break

    # ---------------- Micrófono ----------------
    def _hablar_mic(self):
        if not self.listo or self.ocupado:
            return
        self._parar_voz()
        self.ocupado = True
        self.btn_mic.configure(state="disabled", text="🎤 Escuchando")
        threading.Thread(target=self._escuchar, daemon=True).start()

    def _grabar_hasta_silencio(self, max_seg=20, umbral=0.012, silencio_seg=1.3, sr=16000):
        cola = queue.Queue()

        def cb(indata, frames, tiempo, status):
            cola.put(indata.copy())

        bloques, hablando, silencio, total = [], False, 0.0, 0.0
        with sd.InputStream(samplerate=sr, channels=1, dtype="float32",
                            callback=cb, blocksize=int(sr * 0.1)):
            while total < max_seg:
                data = cola.get()
                bloques.append(data)
                dur = len(data) / sr
                total += dur
                nivel = float(np.sqrt(np.mean(data ** 2)))
                if nivel > umbral:
                    hablando, silencio = True, 0.0
                elif hablando:
                    silencio += dur
                    if silencio >= silencio_seg:
                        break
                elif total > 6:
                    break  # nadie habló
        if not hablando:
            return None
        return np.concatenate(bloques).flatten()

    def _escuchar(self):
        texto = ""
        try:
            self._set_estado("Escuchando...", "#e53935")
            audio = self._grabar_hasta_silencio()
            if audio is not None:
                self._set_estado("Transcribiendo...", "#f5a623")
                r = self.whisper.transcribe(audio, language=self.idioma, fp16=False)
                texto = r["text"].strip()
        except Exception as e:
            traceback.print_exc(file=sys.stderr)
            self._escribir("sistema", f"Error de micrófono: {e}")
        finally:
            self.after(0, lambda: self.btn_mic.configure(state="normal", text="🎤 Hablar"))
            self.ocupado = False
        if texto:
            self.after(0, lambda: self._lanzar(texto))
        else:
            self._set_estado("Listo", "#4caf50")
            self._escribir("sistema", "No te escuché. Inténtalo de nuevo.")

    def _cerrar(self):
        self._parar_voz()
        self.destroy()
        os._exit(0)


if __name__ == "__main__":
    APP = Jarvis()
    APP.mainloop()
