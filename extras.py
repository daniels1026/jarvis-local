"""
Extras: leer en voz alta (PDF, Word, texto, portapapeles), Pomodoro para estudiar y resumen de videos de YouTube.
"""

import os
import re
from datetime import datetime, timedelta

import requests

import config
import herramientas as H
from config import CFG
from herramientas import herramienta


# =============================================================================
# LEER EN VOZ ALTA
# =============================================================================
def _fragmentos(texto, tam=320):
    texto = re.sub(r"\s+", " ", texto).strip()
    frases = re.split(r"(?<=[.!?;:])\s+", texto)
    out, actual = [], ""
    for f in frases:
        if len(actual) + len(f) < tam:
            actual = (actual + " " + f).strip()
        else:
            if actual:
                out.append(actual)
            actual = f
    if actual:
        out.append(actual)
    return out


@herramienta("Lee en voz alta un documento (PDF, Word, TXT), un capítulo/sección de un Word, lo que el usuario "
             "copió o un texto. Úsala para 'léeme el PDF…', 'léeme el capítulo 2 de mi tesis', 'lee en voz alta lo "
             "que copié'. Se detiene con 'para', el botón Callar o Esc.",
             fuente=("string", "Ruta del archivo, 'portapapeles', o el texto a leer", True),
             seccion=("string", "Número o título del capítulo/sección (solo Word), opcional", False),
             desde_pagina=("integer", "Página desde la que empezar (solo PDF), opcional", False))
def leer_en_voz_alta(fuente, seccion="", desde_pagina=1):
    import documentos
    if _norm(fuente) in ("portapapeles", "lo que copie", "lo copiado"):
        import rutinas
        texto = rutinas.leer_portapapeles()
        origen = "el texto copiado"
    elif os.path.exists(fuente):
        if H.ruta_prohibida(fuente):
            return H._MSG_PROHIBIDA
        if seccion and fuente.lower().endswith(".docx"):
            import escritura
            texto = escritura.word_leer_seccion(fuente, seccion)
            if texto.startswith("No encontré"):
                return texto
            texto = texto.split("\n", 1)[-1]
        else:
            partes = documentos.leer_archivo(fuente)
            if desde_pagina and int(desde_pagina) > 1:
                partes = [p for p in partes if (p[0] or 1) >= int(desde_pagina)]
            texto = "\n".join(t for _, t in partes)
        origen = os.path.basename(fuente) + (f", sección {seccion}" if seccion else "")
    else:
        texto, origen = fuente, "el texto"
    texto = (texto or "").strip()
    if not texto:
        return "No hay texto para leer (¿el PDF es escaneado? En ese caso usa analizar_imagen)."
    partes = _fragmentos(texto[:30000])
    minutos = max(1, round(len(texto[:30000]) / 900))
    H._leer_voz(partes)
    return (f"Leyendo en voz alta {origen}: {len(partes)} fragmentos, unos {minutos} min. "
            "(No agregues explicación: responde solo 'Leyendo.')")


def _norm(t):
    import unicodedata
    t = unicodedata.normalize("NFD", str(t).lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn").strip()


# =============================================================================
# POMODORO
# =============================================================================
@herramienta("Inicia un Pomodoro para estudiar o trabajar: ciclos de trabajo y descanso con avisos de voz y "
             "notificación (por defecto 25 min de trabajo y 5 de descanso, 4 ciclos).",
             trabajo=("integer", "Minutos de trabajo por ciclo", False),
             descanso=("integer", "Minutos de descanso", False),
             ciclos=("integer", "Cuántos ciclos", False),
             tarea=("string", "En qué va a trabajar (opcional)", False))
def pomodoro(trabajo=25, descanso=5, ciclos=4, tarea=""):
    import agenda
    trabajo, descanso, ciclos = max(5, int(trabajo or 25)), max(1, int(descanso or 5)), max(1, min(8, int(ciclos or 4)))
    pomodoro_cancelar(silencioso=True)
    t = datetime.now()
    sufijo = f" ({tarea})" if tarea else ""
    for i in range(1, ciclos + 1):
        t += timedelta(minutes=trabajo)
        if i < ciclos:
            agenda.agregar(f"Pomodoro: descanso de {descanso} minutos. Llevas {i} de {ciclos}{sufijo}", t)
            t += timedelta(minutes=descanso)
            agenda.agregar(f"Pomodoro: a trabajar, ciclo {i + 1} de {ciclos}{sufijo}", t)
        else:
            agenda.agregar(f"Pomodoro terminado: {ciclos} ciclos completos{sufijo}. Toma un descanso largo", t)
    return (f"Pomodoro iniciado: {ciclos} ciclos de {trabajo} min con descansos de {descanso} min. "
            f"Termina a las {t:%H:%M}. Para cancelar: 'cancela el pomodoro'.")


@herramienta("Cancela el Pomodoro en curso (borra sus avisos pendientes).")
def pomodoro_cancelar(silencioso=False):
    import agenda
    n = agenda.borrar_si(lambda i: i["texto"].startswith("Pomodoro"))
    return "" if silencioso else (f"Pomodoro cancelado ({n} avisos borrados)." if n else "No había un Pomodoro en curso.")


# =============================================================================
# YOUTUBE
# =============================================================================
def _id_video(url):
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else (url if re.fullmatch(r"[A-Za-z0-9_-]{11}", url or "") else None)


def _resumir_trozo(texto, enfoque):
    r = requests.post(config.ollama("/api/chat"), json={
        "model": CFG["modelo_llm"], "stream": False, "think": False, "keep_alive": "15m",
        "options": {"temperature": 0.2, "num_ctx": int(H.ctx_actual())},
        "messages": [{"role": "user", "content": "Resume en español, en 5 a 8 viñetas concretas (datos, ideas, pasos), "
                      f"esta parte de la transcripción de un video{' con foco en: ' + enfoque if enfoque else ''}:\n\n{texto}"}]},
        timeout=600)
    r.raise_for_status()
    return r.json()["message"]["content"].strip()


@herramienta("Resume un video de YouTube a partir de sus subtítulos (sin verlo). Úsala para 'resúmeme este video', "
             "'¿de qué trata este video de YouTube?', 'saca los puntos clave de…'.",
             url=("string", "Enlace del video de YouTube", True),
             enfoque=("string", "En qué fijarse (opcional), ej: 'los pasos de la receta'", False))
def resumir_youtube(url, enfoque=""):
    vid = _id_video(url)
    if not vid:
        return "Ese enlace no parece de un video de YouTube."
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        t = YouTubeTranscriptApi().fetch(vid, languages=["es", "es-419", "es-ES", "en"])
        texto = " ".join(s.text for s in t).replace("\n", " ")
    except Exception as e:
        return (f"No pude obtener los subtítulos del video (puede que no tenga, o que YouTube los bloquee): "
                f"{type(e).__name__}.")
    if len(texto) <= 14000:
        return (f"Transcripción del video ({len(texto)} caracteres). Resúmela para el usuario"
                f"{' con foco en ' + enfoque if enfoque else ''}:\n\n{texto}")
    H._avisar("Es un video largo, lo resumo por partes.")
    partes = [texto[i:i + 12000] for i in range(0, min(len(texto), 96000), 12000)]
    resumenes = [_resumir_trozo(p, enfoque) for p in partes]
    return (f"Resúmenes parciales del video (en orden, {len(partes)} partes). Únelos en un resumen final claro:\n\n"
            + "\n\n".join(f"Parte {i}:\n{r}" for i, r in enumerate(resumenes, 1)))
