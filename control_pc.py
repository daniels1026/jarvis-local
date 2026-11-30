"""
Control del PC guiado por visión ("usar el computador como una persona").

Bucle:  captura de pantalla -> el modelo de visión decide UNA acción (clic, escribir, tecla, scroll)
        -> se ejecuta con el mouse/teclado -> nueva captura para verificar -> ... (máximo N pasos)

Seguridad (obligatoria):
  - Pide permiso ANTES de empezar cada tarea.
  - Tecla de pánico: Esc, o llevar el mouse a una esquina de la pantalla, detiene todo al instante.
  - Nunca escribe contraseñas, números de tarjeta ni datos de pago (y rechaza tareas de ese tipo).
  - Todo queda registrado en bitacora_pc.txt.
Limitación honesta: con un modelo de visión de 4B la puntería es limitada; funciona mejor en tareas
simples y con ventanas grandes y claras.
"""

import base64
import ctypes
import io
import json
import os
import re
import time
from datetime import datetime

import requests

import herramientas as H
from config import CFG
from herramientas import herramienta

BASE = os.path.dirname(os.path.abspath(__file__))
BITACORA = os.path.join(BASE, "bitacora_pc.txt")
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
LADO = 1280                      # la captura se reduce a este ancho para el modelo

_TAREA_PROHIBIDA = re.compile(r"contrase|password|clave|pin\b|tarjeta|cvv|c[oó]digo de seguridad|pago|pagar|"
                              r"transfer|banco|bancaria|nequi|daviplata|paypal|comprar|compra|cripto|bitcoin", re.I)
_TECLAS_OK = re.compile(r"^(enter|tab|esc|escape|space|backspace|delete|up|down|left|right|home|end|pageup|"
                        r"pagedown|f\d{1,2}|win|(ctrl|alt|shift|win)(\+[a-z0-9]+|\+(tab|enter|f\d{1,2}|"
                        r"left|right|up|down|delete|esc))+)$", re.I)

ESQUEMA = {
    "type": "object",
    "properties": {
        "accion": {"type": "string", "enum": ["click", "doble_click", "click_derecho", "escribir", "tecla",
                                              "scroll", "esperar", "terminado", "imposible"]},
        "x": {"type": "integer", "description": "0-1000, horizontal"},
        "y": {"type": "integer", "description": "0-1000, vertical"},
        "texto": {"type": "string", "description": "texto a escribir o tecla/atajo (ej: enter, ctrl+s)"},
        "razon": {"type": "string"},
    },
    "required": ["accion", "x", "y", "texto", "razon"],
}


def _log(texto):
    with open(BITACORA, "a", encoding="utf-8") as f:
        f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {texto}\n")


def _panico():
    """True si el usuario pulsó Esc o llevó el mouse a una esquina."""
    import pyautogui
    if ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000:
        return "presionaste Esc"
    x, y = pyautogui.position()
    w, h = pyautogui.size()
    if (x <= 2 or x >= w - 3) and (y <= 2 or y >= h - 3):
        return "llevaste el mouse a una esquina"
    return None


def _captura():
    import mss
    from PIL import Image
    with mss.mss() as s:
        m = s.monitors[1]
        shot = s.grab(m)
        img = Image.frombytes("RGB", shot.size, shot.rgb)
    img.thumbnail((LADO, LADO))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=80)
    return base64.b64encode(buf.getvalue()).decode(), (m["left"], m["top"], m["width"], m["height"])


def _decidir(tarea, historial, img_b64):
    pasos = "\n".join(f"{i}. {h}" for i, h in enumerate(historial, 1)) or "(ninguno todavía)"
    prompt = (f"Controlas un PC con Windows usando mouse y teclado. TAREA: {tarea}\n\n"
              f"Pasos ya hechos:\n{pasos}\n\n"
              "Mira la captura de pantalla actual y decide la SIGUIENTE acción, solo una. Para clics da x,y del "
              "centro del elemento en escala 0-1000 relativa a la imagen (0,0 = arriba a la izquierda). "
              "Para escribir, primero haz clic en el campo de texto. Si la tarea ya se ve terminada en la pantalla, "
              "responde 'terminado'. Si no se puede hacer, 'imposible'. Nunca escribas contraseñas ni datos de pago.\n"
              "Responde SIEMPRE con x, y (usa 0 si la acción no necesita posición), texto (vacío si no aplica) "
              "y razon de máximo 12 palabras.")
    for intento in range(2):
        r = requests.post(OLLAMA_URL, json={
            "model": CFG["modelo_vision"], "stream": False, "think": False, "keep_alive": "5m", "format": ESQUEMA,
            "options": {"temperature": 0.1 + 0.3 * intento, "num_ctx": 8192, "num_predict": 1500},
            "messages": [{"role": "user", "content": prompt, "images": [img_b64]}]}, timeout=300)
        r.raise_for_status()
        contenido = (r.json().get("message", {}).get("content") or "").strip()
        try:
            a = json.loads(contenido)
            if a.get("accion"):
                return a
        except ValueError:
            pass
    raise RuntimeError("el modelo de visión no dio una acción válida")


def _ejecutar(a, area):
    """Ejecuta una acción. Devuelve una descripción de lo que hizo."""
    import pyautogui
    import pyperclip
    izq, arr, ancho, alto = area
    acc = a.get("accion")
    x = izq + int(max(0, min(1000, int(a.get("x") or 500))) * ancho / 1000)
    y = arr + int(max(0, min(1000, int(a.get("y") or 500))) * alto / 1000)
    # nunca dejar el mouse justo en una esquina (es la señal de pánico)
    x = min(max(x, izq + 5), izq + ancho - 6)
    y = min(max(y, arr + 5), arr + alto - 6)
    if acc in ("click", "doble_click", "click_derecho"):
        pyautogui.moveTo(x, y, duration=0.3)
        {"click": pyautogui.click, "doble_click": pyautogui.doubleClick,
         "click_derecho": pyautogui.rightClick}[acc]()
        return f"{acc} en ({x}, {y})"
    if acc == "escribir":
        texto = (a.get("texto") or "")[:500]
        from memoria import ocultar_sensible
        if ocultar_sensible(texto) != texto or _TAREA_PROHIBIDA.search(texto):
            raise PermissionError("el texto parecía una contraseña o dato sensible; no se escribe")
        pyperclip.copy(texto)                  # pegar en vez de teclear: soporta tildes y ñ
        pyautogui.hotkey("ctrl", "v")
        return f"escribió «{texto[:60]}»"
    if acc == "tecla":
        tecla = (a.get("texto") or "").strip().lower().replace(" ", "")
        if not _TECLAS_OK.match(tecla):
            raise ValueError(f"tecla no permitida: {tecla}")
        partes = tecla.replace("escape", "esc").split("+")
        pyautogui.hotkey(*partes) if len(partes) > 1 else pyautogui.press(partes[0])
        return f"tecla {tecla}"
    if acc == "scroll":
        pyautogui.moveTo(x, y, duration=0.2)
        pyautogui.scroll(-500 if (a.get("texto") or "abajo") != "arriba" else 500)
        return f"scroll {(a.get('texto') or 'abajo')}"
    if acc == "esperar":
        time.sleep(1.5)
        return "esperó"
    return acc


@herramienta("Controla el mouse y el teclado del PC para hacer una tarea en pantalla, como lo haría una persona "
             "(hacer clic en botones, escribir en un programa, navegar menús). Úsala SOLO cuando el usuario pida "
             "explícitamente que hagas algo en la pantalla y no exista otra herramienta más directa. Pide permiso "
             "antes de empezar. Nunca para contraseñas, pagos ni compras.",
             tarea=("string", "Qué hay que lograr, con detalle (ej: 'en el Bloc de notas abierto, escribe hola')", True))
def controlar_pc(tarea):
    if not CFG.get("control_pc", True):
        return "El control del PC está desactivado en AJUSTES."
    if _TAREA_PROHIBIDA.search(tarea):
        return ("Por seguridad no controlo el PC para contraseñas, pagos, compras ni datos bancarios. "
                "Eso debe hacerlo el usuario.")
    max_pasos = int(CFG.get("control_pc_max_pasos", 15))
    if not H._confirmar(f"Jarvis quiere controlar tu MOUSE y TECLADO para:\n\n{tarea}\n\n"
                        f"Máximo {max_pasos} pasos. Para detenerlo en cualquier momento: presiona Esc "
                        f"o lleva el mouse a una esquina de la pantalla.\n\n¿Lo permites?"):
        return "El usuario NO autorizó controlar el PC."
    import pyautogui
    pyautogui.FAILSAFE = True                    # esquina superior izquierda = excepción inmediata
    pyautogui.PAUSE = 0.15
    import vision
    _log(f"=== TAREA: {tarea}")
    H._avisar("Tomo el control. Presiona Escape para detenerme.")
    time.sleep(2.5)                              # dejar que termine de hablar y que el usuario suelte el mouse
    if vision.antes_de_captura:
        vision.antes_de_captura()                # minimizar la ventana de JARVIS
    historial, resultado = [], None
    try:
        for paso in range(1, max_pasos + 1):
            motivo = _panico()
            if motivo:
                resultado = f"Detenido porque {motivo} (paso {paso})."
                break
            img, area = _captura()
            a = _decidir(tarea, historial, img)
            _log(f"paso {paso}: {json.dumps(a, ensure_ascii=False)}")
            H._emitir("estado", estado="accion", texto=f"Control del PC · paso {paso}: {a.get('accion')}")
            if a.get("accion") == "terminado":
                resultado = f"Tarea terminada en {paso - 1} pasos."
                break
            if a.get("accion") == "imposible":
                resultado = f"No pude completarla: {a.get('razon', '')}"
                break
            if H.SIMULAR:
                hecho = f"[simulado] {a.get('accion')} {a.get('x', '')},{a.get('y', '')} {a.get('texto', '')}"
            else:
                hecho = _ejecutar(a, area)
            historial.append(f"{hecho} ({a.get('razon', '')[:80]})")
            time.sleep(0.9)                      # dar tiempo a que la pantalla reaccione
        else:
            resultado = f"Llegué al máximo de {max_pasos} pasos sin confirmar que terminó."
    except pyautogui.FailSafeException:
        resultado = "Detenido: llevaste el mouse a la esquina (freno de emergencia)."
    except Exception as e:
        resultado = f"Me detuve por un error: {e}"
    finally:
        if vision.despues_de_captura:
            vision.despues_de_captura()
        _log(f"=== RESULTADO: {resultado}")
    pasos = "; ".join(historial[-8:])
    return f"{resultado} Acciones: {pasos or 'ninguna'}. (Bitácora completa en bitacora_pc.txt)"
