"""
WhatsApp: enviar mensajes (y facturas/imágenes) a clientes o contactos, y leer el chat abierto.

- Usa WhatsApp de escritorio si está instalado (protocolo whatsapp://); si no, WhatsApp Web en el navegador
  (hay que haber iniciado sesión una vez escaneando el QR).
- SIEMPRE muestra destinatario, texto y adjunto y pide permiso antes de enviar.
- Para todo lo demás en WhatsApp (buscar un chat por nombre, responder en un grupo…) Jarvis usa controlar_pc.
- No es para envíos masivos: WhatsApp bloquea cuentas que mandan mensajes automáticos en cantidad.
"""

import os
import re
import subprocess
import time
import urllib.parse
import webbrowser

import herramientas as H
from config import CFG
from herramientas import herramienta


def _tiene_escritorio():
    try:
        import winreg
        winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "whatsapp").Close()
        return True
    except Exception:
        return False


def normalizar_telefono(t):
    d = re.sub(r"\D", "", t or "")
    if not d:
        return ""
    pais = str(CFG.get("codigo_pais") or "57")
    if len(d) == 10 and not d.startswith(pais):        # celular local (ej. Colombia 3001234567)
        d = pais + d
    return d


def copiar_imagen(ruta):
    """Pone una imagen en el portapapeles de Windows (para pegarla en el chat con Ctrl+V)."""
    import win32clipboard
    from PIL import Image
    import io
    img = Image.open(ruta).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, "BMP")
    datos = buf.getvalue()[14:]                          # DIB = BMP sin la cabecera de archivo
    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32clipboard.CF_DIB, datos)
    finally:
        win32clipboard.CloseClipboard()


def _esperar_chat(timeout=35):
    """Espera a que el chat esté listo (caja para escribir) en WhatsApp. Devuelve True si la encontró."""
    import uiautomation as auto
    import control_pc
    fin = time.time() + timeout
    while time.time() < fin:
        if control_pc.activar_ventana("WhatsApp"):
            v = control_pc.ventana_activa()
            if v:
                for c, _p in auto.WalkControl(v, maxDepth=40):
                    try:
                        if c.ControlTypeName in ("EditControl", "DocumentControl", "GroupControl") and \
                                re.search(r"escrib|mensaje|type a message|message", c.Name or "", re.I) and \
                                not c.IsOffscreen and c.ControlTypeName != "GroupControl":
                            return True
                    except Exception:
                        continue
        time.sleep(1.5)
    return False


@herramienta("Envía un mensaje de WhatsApp (y opcionalmente una imagen, como una factura) a un cliente o contacto, "
             "por su nombre (de la lista de clientes) o por número. Siempre pide confirmación mostrando a quién y "
             "qué se envía. Úsala para 'mándale por WhatsApp a Ana…', 'envíale la factura a Pedro'.",
             destino=("string", "Nombre del cliente o número de celular", True),
             mensaje=("string", "Texto completo del mensaje", True),
             imagen=("string", "Ruta de una imagen a adjuntar (ej. la factura), opcional", False),
             solo_borrador=("boolean", "true = dejar el mensaje escrito sin enviarlo, para que el usuario lo envíe", False))
def whatsapp_enviar(destino, mensaje, imagen="", solo_borrador=False):
    import ventas
    tel, nombre = "", destino
    if re.sub(r"\D", "", destino) and len(re.sub(r"\D", "", destino)) >= 7:
        tel = normalizar_telefono(destino)
    else:
        c = ventas.buscar_cliente(destino)
        if c:
            nombre, tel = c["nombre"], normalizar_telefono(c.get("telefono", ""))
        if not tel:
            return (f"No tengo el WhatsApp de '{destino}'. Pídele al usuario el número y guárdalo con "
                    "cliente_guardar.")
    if imagen and (H.ruta_prohibida(imagen) or not os.path.exists(imagen)):
        return f"No encontré la imagen {imagen}."
    vista = (f"Para: {nombre} (+{tel})\n" + (f"Adjunto: {os.path.basename(imagen)}\n" if imagen else "")
             + f"\n{mensaje[:1200]}")
    if not H._confirmar(("Jarvis quiere DEJAR ESCRITO (sin enviar) este WhatsApp" if solo_borrador
                         else "Jarvis quiere ENVIAR este WhatsApp") + ":\n\n" + vista + "\n\n¿Lo permites?"):
        return "El usuario NO autorizó el WhatsApp. No insistas."
    if H.SIMULAR:
        return f"[simulado] WhatsApp a {nombre} (+{tel}): {mensaje[:60]}" + (" + imagen" if imagen else "")
    import pyautogui
    import vision
    texto = urllib.parse.quote(mensaje)
    if _tiene_escritorio():
        os.startfile(f"whatsapp://send?phone={tel}&text={texto}")
    else:
        webbrowser.open(f"https://web.whatsapp.com/send?phone={tel}&text={texto}")
    if vision.antes_de_captura:
        vision.antes_de_captura()                  # que la ventana de Jarvis no tape WhatsApp
    H._avisar("Abriendo el chat en WhatsApp.")
    if not _esperar_chat():
        return ("Abrí WhatsApp, pero no pude confirmar que el chat cargó (¿sesión iniciada en WhatsApp Web? "
                "¿número correcto?). El mensaje quedó escrito: revísalo y envíalo tú.")
    time.sleep(1.5)
    if imagen:
        copiar_imagen(imagen)
        pyautogui.hotkey("ctrl", "v")              # aparece la vista previa de la imagen con el texto
        time.sleep(2.5)
    if solo_borrador:
        return f"Mensaje para {nombre} escrito en WhatsApp, sin enviar: el usuario lo revisa y lo envía."
    pyautogui.press("enter")
    time.sleep(1.5)
    return f"WhatsApp enviado a {nombre} (+{tel})" + (" con la imagen adjunta." if imagen else ".")


@herramienta("Lee los mensajes visibles del chat abierto en WhatsApp (escritorio o Web). Úsala para '¿qué me "
             "escribió Ana?', 'lee el último mensaje', antes de proponer una respuesta a un cliente.")
def whatsapp_leer():
    import control_pc
    r = control_pc.leer_ventana("WhatsApp")
    if r.startswith("No encontré"):
        return "WhatsApp no está abierto. Ábrelo (o WhatsApp Web) en el chat que quieres que lea."
    return r
