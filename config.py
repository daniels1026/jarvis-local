"""
Configuración de JARVIS.

Todo lo personalizable vive en  config.json  (se crea solo la primera vez y NO se sube a GitHub).
El instalador y el asistente de primer arranque de la interfaz lo rellenan; también se puede
editar a mano. Si falta una clave, se usa el valor por defecto de aquí.
"""

import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))
RUTA = os.environ.get("JARVIS_CONFIG") or os.path.join(BASE, "config.json")

POR_DEFECTO = {
    "configurado": False,          # False = la interfaz muestra el asistente de primer arranque
    "nombre_usuario": "",          # cómo se llama quien lo usa
    "trato": "señor",              # cómo lo llama JARVIS: "señor", "señora", su nombre, "jefe"...
    "idioma": "es",

    # modelos (el instalador los elige según la tarjeta de video)
    "modelo_llm": "qwen3:8b",
    "modelo_vision": "qwen3-vl:4b-instruct",
    "modelo_embed": "qwen3-embedding:0.6b",
    "contexto": 12288,             # tokens de trabajo del modelo en modo normal
    "contexto_escritura": 20480,   # en modo escritura/tesis (documentos largos)
    "modelo_whisper": "small",     # tiny / base / small / medium / large-v3-turbo
    "whisper_dispositivo": "auto", # auto / cuda / cpu

    # voz
    "voz_piper": "es_MX-claude-high",
    "velocidad_voz": 0.95,
    "voz_activa": True,

    # oído
    "microfono": None,             # None = el predeterminado de Windows; o el número que muestra --mics
    "activacion": "ambos",         # "espanol" (di "Jarvis") | "hey_jarvis" | "ambos"
    "umbral_wake": 0.5,
    "barge_in": True,

    # control del PC (mouse y teclado guiados por visión)
    "control_pc": True,
    "control_pc_max_pasos": 15,
}


def cargar():
    cfg = dict(POR_DEFECTO)
    if os.path.exists(RUTA):
        try:
            with open(RUTA, encoding="utf-8") as f:
                cfg.update(json.load(f))
        except Exception as e:
            print(f"  [config] no pude leer {RUTA}: {e} (uso valores por defecto)")
    return cfg


def guardar(cambios):
    """Mezcla 'cambios' con lo guardado y lo escribe. Devuelve la configuración completa."""
    actual = {}
    if os.path.exists(RUTA):
        try:
            with open(RUTA, encoding="utf-8") as f:
                actual = json.load(f)
        except Exception:
            actual = {}
    actual.update({k: v for k, v in cambios.items() if k in POR_DEFECTO})
    tmp = RUTA + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(actual, f, ensure_ascii=False, indent=2)
    os.replace(tmp, RUTA)
    nuevo = cargar()
    CFG.clear()
    CFG.update(nuevo)       # los módulos que leen CFG ven el cambio al instante
    return CFG


CFG = {}
CFG.update(cargar())

# lo que solo se aplica al reiniciar (el resto, como el trato o la voz, cambia al momento)
REQUIERE_REINICIO = {"modelo_llm", "modelo_vision", "modelo_embed", "contexto", "modelo_whisper",
                     "whisper_dispositivo", "voz_piper", "velocidad_voz", "microfono", "activacion",
                     "umbral_wake", "barge_in"}
