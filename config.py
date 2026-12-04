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
    "ciudad": "",
    "negocio": {},                 # nombre, telefono, documento, datos_pago, ciudad (para las facturas)
    "codigo_pais": "57",           # para WhatsApp: celulares sin indicativo se toman de este país                  # para el clima y el resumen del día (solo su nombre sale a internet)
    "resumen_al_iniciar": True,    # la primera vez que se abre en el día, saluda con el resumen
    "ultimo_resumen": "",          # fecha del último resumen automático (lo maneja Jarvis)

    # dónde corre el "cerebro" (Ollama): este PC, u otro PC de la casa que hace de servidor
    "ollama_url": "http://127.0.0.1:11434",
    "modo_cliente": False,         # True = este PC usa el cerebro de otro PC (no necesita GPU)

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
    "motor_voz": "piper",          # "piper" (rápida, la de siempre) | "kokoro" (más natural, en la CPU)
    "voz_kokoro": "em_alex",       # em_alex | ef_dora | em_santa

    # oído
    "microfono": None,             # None = el predeterminado de Windows; o el número que muestra --mics
    "microfono_activo": True,      # False = silenciado (botón "Micrófono" de la interfaz)
    "activacion": "ambos",         # "espanol" (di "Jarvis") | "hey_jarvis" | "ambos" | "entrenado" (modelo propio)
    "umbral_wake_propio": None,    # sensibilidad del modelo entrenado (None = la sugerida por el entrenamiento)
    "umbral_wake": 0.65,            # más alto = menos activaciones falsas con música o Discord
    "barge_in": True,
    "atajo": "ctrl+alt+j",
    "atajo_dictado": "ctrl+alt+d",  # atajo para dictar donde esté el cursor
    "solo_mi_voz": False,          # True = ignora órdenes de otras voces (Ajustes > Que solo obedezca mi voz)
    "voz_huella": "",              # huella de voz del usuario (la crea el registro de voz)
    "volumen_voz": 100,            # volumen de la voz de Jarvis (0 a 150 %), sin tocar el volumen de Windows
    "proactivo": True,             # avisar por su cuenta lo que conviene preparar (fechas especiales, agenda)
    "proactivo_hora": 9,           # desde qué hora del día puede dar la sugerencia diaria
    "horas_silencio": [22, 7],     # de noche los avisos salen en pantalla, sin voz
    "ultima_sugerencia": "",
    "pais": "Colombia",            # para las fechas especiales (Colombia, Argentina, México, España)
    "diario": True,                # diario de Jarvis (diario/AAAA-MM-DD.jsonl, solo en este PC)
    "zotero_carpeta": "",          # vacío = ~/Zotero (donde está zotero.sqlite)
    "escucha_contexto": True,      # recordar unos minutos (solo en la RAM) lo que se habla cerca: "¿tú qué opinas?"
    "contexto_minutos": 3,
    "umbral_hablante": 0.55,      # similitud mínima con tu huella (se ajusta sola al registrarte)         # atajo global para hablarle desde cualquier programa o juego

    # modo juego: al abrir un juego libera la tarjeta de video y deja de escuchar
    "modo_juego": True,
    "juegos_extra": [],            # ejecutables extra a tratar como juego, ej: ["MiJuego.exe"]

    # crear imágenes (diffusers): sd-turbo (512 px, rápido, ~2.5 GB) o sdxl-turbo (1024 px, ~7 GB, tarjeta de 12 GB+)
    "modelo_imagen": "stabilityai/sd-turbo",
    "pasos_imagen": 4,

    # control del PC (mouse y teclado guiados por visión)
    "control_pc": True,
    "control_pc_max_pasos": 15,

    # cámara (APAGADA por defecto): saber si estás frente al PC; "mira lo que te muestro" funciona igual
    "camara": False,
    "camara_indice": 0,
    "camara_ausencia_min": 3,      # minutos sin verte para considerar que te fuiste
    "camara_silenciar_pc": False,  # silenciar el PC cuando te vas (y devolver el sonido al volver)
    "camara_saludar": True,

    # usar Jarvis desde el celular (página web en la red de la casa, con código de emparejamiento)
    "movil": False,
    "movil_puerto": 8765,
    "movil_voz": True,             # la respuesta hablada suena en el celular
    "movil_voz_en_pc": False,      # además, que suene en los parlantes del PC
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
REQUIERE_REINICIO = {"ollama_url", "modo_cliente", "modelo_llm", "modelo_vision", "modelo_embed", "contexto", "modelo_whisper",
                     "whisper_dispositivo", "voz_piper", "velocidad_voz", "microfono", "activacion",
                     "umbral_wake", "barge_in"}


def ollama(ruta="/api/chat"):
    """URL completa de la API de Ollama según la configuración (este PC u otro de la red)."""
    base = (CFG.get("ollama_url") or "http://127.0.0.1:11434").rstrip("/")
    base = base.replace("://localhost", "://127.0.0.1")      # en Windows "localhost" perdía 2 s por llamada
    if not base.startswith("http"):
        base = "http://" + base
    if base.count(":") == 1:                                  # sin puerto -> el de Ollama
        base += ":11434"
    return base + ruta
