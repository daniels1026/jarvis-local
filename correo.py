"""
Correos: redactar, crear borradores y (opcionalmente) enviar.

- correo_borrador: crea un BORRADOR que el usuario revisa y envía él mismo. Usa Outlook (clásico) si
  está instalado; si no, crea un archivo .eml que se abre con el programa de correo predeterminado.
  No necesita contraseñas. Es lo recomendado.
- correo_enviar: envía de verdad. Requiere que el propio usuario configure su cuenta en correo.local.json
  (archivo local que NO se sube a GitHub; para Gmail usar una "contraseña de aplicación", nunca la normal),
  o usa Outlook clásico si está abierto. SIEMPRE pide confirmación mostrando destinatario, asunto y texto.
"""

import json
import os
import re
from datetime import datetime
from email.message import EmailMessage

import herramientas as H
from herramientas import herramienta

BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG_CORREO = os.path.join(BASE, "correo.local.json")
CARPETA = os.path.join(os.path.expanduser("~"), "Documents", "Jarvis", "correos")
EJEMPLO = {
    "_ayuda": "Configura aquí TU cuenta para que Jarvis pueda enviar correos. Para Gmail: activa la "
              "verificación en 2 pasos y crea una 'contraseña de aplicación' en myaccount.google.com/apppasswords "
              "(NUNCA pongas tu contraseña normal). Este archivo no se sube a GitHub.",
    "activo": False,
    "servidor": "smtp.gmail.com",
    "puerto": 587,
    "usuario": "tu_correo@gmail.com",
    "contrasena_aplicacion": "",
    "nombre_remitente": "",
    "_ayuda_lectura": "Para que Jarvis LEA tu bandeja (solo lectura) pon leer_correo en true. Para tu calendario, pega en "
                      "calendarios_ical la 'dirección secreta en formato iCal' de Google Calendar (ver README).",
    "leer_correo": False,
    "imap_servidor": "",
    "calendarios_ical": [],
}
_CORREO = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$")


def _destinatarios(para):
    lista = [p.strip() for p in re.split(r"[,;]", para or "") if p.strip()]
    malos = [p for p in lista if not _CORREO.match(p)]
    return lista, malos


def _adjuntos(adjuntos):
    rutas = [a.strip() for a in re.split(r"[;\n]", adjuntos or "") if a.strip()]
    for r in rutas:
        if H.ruta_prohibida(r):
            raise PermissionError(H._MSG_PROHIBIDA)
        if not os.path.exists(r):
            raise FileNotFoundError(f"No existe el adjunto {r}")
    return rutas


def _outlook():
    try:
        import win32com.client
        return win32com.client.Dispatch("Outlook.Application")
    except Exception:
        return None


def _vista(para, asunto, cuerpo, adj):
    return (f"Para: {para}\nAsunto: {asunto}\n" + (f"Adjuntos: {', '.join(adj)}\n" if adj else "")
            + "\n" + cuerpo[:1500] + ("…" if len(cuerpo) > 1500 else ""))


@herramienta("Crea un BORRADOR de correo para que el usuario lo revise y lo envíe él mismo (recomendado). "
             "Se abre en Outlook o en su programa de correo. Úsala cuando pida escribir, redactar o preparar un correo.",
             para=("string", "Correo(s) del destinatario separados por coma (vacío si no lo dijo)", False),
             asunto=("string", "Asunto", True),
             cuerpo=("string", "Texto completo del correo, con saludo y despedida", True),
             adjuntos=("string", "Rutas de archivos a adjuntar separadas por ';' (opcional)", False))
def correo_borrador(asunto, cuerpo, para="", adjuntos=""):
    lista, malos = _destinatarios(para)
    if malos:
        return f"Estos destinatarios no parecen correos válidos: {', '.join(malos)}"
    adj = _adjuntos(adjuntos)
    if H.SIMULAR:
        return f"[simulado] Borrador para {para or '(sin destinatario)'}: {asunto}"
    ol = _outlook()
    if ol:
        try:
            m = ol.CreateItem(0)
            m.To, m.Subject, m.Body = "; ".join(lista), asunto, cuerpo
            for a in adj:
                m.Attachments.Add(os.path.abspath(a))
            m.Save()
            m.Display(False)
            return "Borrador creado y abierto en Outlook (también quedó en Borradores). Revísalo y envíalo tú."
        except Exception:
            pass
    # sin Outlook: archivo .eml que abre el programa de correo predeterminado
    msg = EmailMessage()
    msg["To"] = ", ".join(lista)
    msg["Subject"] = asunto
    msg["X-Unsent"] = "1"                     # Outlook/Thunderbird lo abren como borrador editable
    msg.set_content(cuerpo)
    for a in adj:
        with open(a, "rb") as f:
            msg.add_attachment(f.read(), maintype="application", subtype="octet-stream",
                               filename=os.path.basename(a))
    os.makedirs(CARPETA, exist_ok=True)
    nombre = re.sub(r"[^\w\- ]+", "", asunto)[:50].strip() or "correo"
    ruta = os.path.join(CARPETA, f"{datetime.now():%Y%m%d_%H%M} {nombre}.eml")
    with open(ruta, "wb") as f:
        f.write(bytes(msg))
    try:
        os.startfile(ruta)
    except Exception:
        pass
    return f"Borrador guardado en {ruta} y abierto en tu programa de correo. Revísalo y envíalo tú."


@herramienta("ENVÍA un correo de verdad. Úsala SOLO si el usuario dijo explícitamente 'envíalo'. Siempre pide "
             "confirmación mostrando destinatario, asunto y texto. Si el envío no está configurado, crea un borrador.",
             para=("string", "Correo(s) del destinatario separados por coma", True),
             asunto=("string", "Asunto", True),
             cuerpo=("string", "Texto completo del correo", True),
             adjuntos=("string", "Rutas de adjuntos separadas por ';' (opcional)", False))
def correo_enviar(para, asunto, cuerpo, adjuntos=""):
    lista, malos = _destinatarios(para)
    if not lista or malos:
        return f"Destinatario inválido: {', '.join(malos) or '(vacío)'}"
    adj = _adjuntos(adjuntos)
    if not os.path.exists(CONFIG_CORREO):
        with open(CONFIG_CORREO, "w", encoding="utf-8") as f:
            json.dump(EJEMPLO, f, ensure_ascii=False, indent=2)
    with open(CONFIG_CORREO, encoding="utf-8") as f:
        cfg = json.load(f)
    smtp_listo = cfg.get("activo") and cfg.get("usuario") and cfg.get("contrasena_aplicacion")
    ol = None if smtp_listo else _outlook()
    if not smtp_listo and not ol:
        r = correo_borrador(asunto, cuerpo, para, adjuntos)
        return ("El envío directo no está configurado (ver correo.local.json en la carpeta de Jarvis), así que "
                "dejé un borrador para que lo envíes tú. " + r)
    if not H._confirmar("Jarvis quiere ENVIAR este correo" + (" desde Outlook" if ol else f" desde {cfg['usuario']}")
                        + ":\n\n" + _vista(", ".join(lista), asunto, cuerpo, adj) + "\n\n¿Lo envío?"):
        return "El usuario NO autorizó enviar el correo. No insistas; ofrece dejarlo como borrador."
    if H.SIMULAR:
        return f"[simulado] Enviado a {', '.join(lista)}: {asunto}"
    if ol:
        m = ol.CreateItem(0)
        m.To, m.Subject, m.Body = "; ".join(lista), asunto, cuerpo
        for a in adj:
            m.Attachments.Add(os.path.abspath(a))
        m.Send()
        return f"Correo enviado con Outlook a {', '.join(lista)}."
    import smtplib
    msg = EmailMessage()
    msg["From"] = f"{cfg.get('nombre_remitente') or ''} <{cfg['usuario']}>".strip()
    msg["To"] = ", ".join(lista)
    msg["Subject"] = asunto
    msg.set_content(cuerpo)
    for a in adj:
        with open(a, "rb") as f:
            msg.add_attachment(f.read(), maintype="application", subtype="octet-stream",
                               filename=os.path.basename(a))
    with smtplib.SMTP(cfg.get("servidor", "smtp.gmail.com"), int(cfg.get("puerto", 587)), timeout=30) as s:
        s.starttls()
        s.login(cfg["usuario"], cfg["contrasena_aplicacion"])
        s.send_message(msg)
    return f"Correo enviado a {', '.join(lista)} desde {cfg['usuario']}."
