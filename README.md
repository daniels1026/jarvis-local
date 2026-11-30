# J.A.R.V.I.S. — Asistente de IA 100% local (Fase 3)

Un asistente de voz tipo Jarvis que corre **todo en tu PC**: sin costo por uso, sin límites de mensajes y sin enviar tus conversaciones a ninguna nube. Solo sale a internet cuando tú le pides buscar algo.

## Cómo abrirlo
| Archivo | Qué hace |
|---|---|
| **Jarvis** (acceso directo del escritorio) o **Jarvis.bat** | Abre la interfaz gráfica. Es la forma recomendada. |
| **Jarvis (consola).bat** | Modo voz en una consola, sin ventana. |
| **Jarvis (modo texto).bat** | Le escribes en una consola. |
| **Diagnóstico.bat** | Revisa que todo funcione: Ollama, modelos, voz, micrófono, GPU e internet. |
| **Probar micrófono.bat** | Muestra qué micrófono te escucha. |

### En la ventana
- Di **"Hey Jarvis"** (pronunciado "jei yárvis"), pulsa **Hablar** o presiona la **barra espaciadora**. También puedes escribirle.
- Para **interrumpirlo** mientras habla, di "Hey Jarvis" otra vez. Si después dices "para" o "cállate", vuelve a esperar.
- **■** o **Esc** lo callan. El botón del parlante activa o desactiva la voz.
- **MEMORIA** muestra lo que sabe de ti. **DOCS** abre la carpeta de documentos.
- Antes de ejecutar comandos o crear archivos, aparece una ventana para que **autorices**.
- El reactor cambia de color según lo que hace: 🔵 espera o habla · 🟠 piensa · 🟢 ejecuta una acción.

## Qué puede hacer
| Área | Ejemplos |
|---|---|
| Programas | "Abre Spotify", "cierra la calculadora", "abre Days Gone" |
| Web | "Abre YouTube", "busca en YouTube música para estudiar" |
| **Internet** | "¿A cuánto está el dólar hoy?", "noticias de inteligencia artificial", "¿quién ganó el partido?" |
| **Ver la pantalla** | "Mira mi pantalla, ¿qué error es este?", "¿qué dice aquí?" |
| **Imágenes** | "Analiza la foto C:\…\foto.jpg" |
| **Tus documentos** | "¿Qué dice el contrato sobre el arriendo?", "según mis apuntes…", "aprende el PDF de descargas" |
| Archivos | "Busca mis archivos que se llamen factura", "lee el archivo…", "crea una nota con…" |
| **Comandos** | "¿Cuál es mi IP?" (usa PowerShell y te pide permiso) |
| Calculadora | "¿Cuánto es el 19% de 1.350.000?" |
| Sonido | "Sube el volumen", "ponlo en 30", "pausa la música", "siguiente canción" |
| Sistema | "¿Cómo está mi PC?", "apaga el PC en 10 minutos", "cancela el apagado", "bloquea el PC" |
| Recordatorios | "Recuérdame en 20 minutos sacar la ropa" |
| **Memoria** | "Me llamo…", "recuerda que…", "¿qué sabes de mí?", "olvida lo de…" |
| Opiniones | "¿Python o JavaScript?" Elige una opción y la justifica, sin quedarse en "depende". |

### Documentos (búsqueda en tus archivos)
Pon tus PDF, Word, TXT, Markdown o CSV en la carpeta **`documentos/`** y Jarvis los lee solo al arrancar. También puedes decirle "aprende el documento X". Cuando responde, dice de qué archivo sacó el dato.

### Memoria
- `memoria.json` guarda los datos que sabe de ti, un **resumen** de conversaciones pasadas y las últimas conversaciones.
- **Oculta datos sensibles** antes de guardar: números de tarjeta, contraseñas y claves de API.
- Para borrarla, dile "olvida todo" o borra `memoria.json`.

### Seguridad
- Los comandos de PowerShell y la creación de archivos **siempre piden tu autorización**.
- Apagar y reiniciar esperan al menos 1 minuto, así que puedes cancelar.
- No puede cerrar procesos del sistema, ni a Ollama ni a sí mismo.

## Arquitectura
```
 micrófono → openWakeWord ("Hey Jarvis") → faster-whisper (GPU)
                                              │
 interfaz (pywebview) ◄─ eventos ─ Núcleo ────┤
                                              ▼
              Ollama qwen3:8b + 23 herramientas ──► Piper (voz)
                 │          │           │
           qwen3-vl:4b   embeddings   DuckDuckGo
            (visión)    (documentos)   (internet)
```

| Archivo | Qué es |
|---|---|
| `jarvis.py` | Núcleo: voz, oído, cerebro, bucle principal y diagnóstico |
| `interfaz.py` + `ui/index.html` | Ventana con el reactor animado |
| `herramientas.py` | Todo lo que puede hacer en el PC |
| `memoria.py` | Memoria permanente, resumen y filtro de datos sensibles |
| `documentos.py` | Biblioteca de documentos (búsqueda semántica) |
| `vision.py` | Ver la pantalla y analizar imágenes |

**Agregar una herramienta nueva:** en `herramientas.py`, escribe una función y ponle encima `@herramienta("descripción", parametro=("string", "qué es", True))`. Jarvis la usará solo.

## Modelos (unos 9 GB en total)
| Uso | Modelo |
|---|---|
| Cerebro | `qwen3:8b` |
| Visión | `qwen3-vl:4b` |
| Documentos | `qwen3-embedding:0.6b` |
| Oído | faster-whisper `small` |
| Voz | Piper `es_MX-claude-high` |
| Activación | openWakeWord `hey_jarvis` |

## Ajustes (al inicio de `jarvis.py`)
`MICROFONO`, `UMBRAL_WAKE` (bájalo a 0.3 si no te detecta), `MODELO_WHISPER` (`"medium"` entiende mejor), `MODELO_LLM`, `NOMBRE_USUARIO`, `VELOCIDAD_VOZ`, `BARGE_IN` (interrumpir con "Hey Jarvis").

## Problemas comunes
- **No me escucha:** abre *Diagnóstico.bat* y habla durante la prueba. Si el pico de sonido sale en 0, el micrófono está en mute. Tu audífono MCHOSE tiene supresión de ruido, así que entrega silencio total cuando nadie habla; eso es normal.
- **La ventana no abre:** revisa `jarvis_log.txt`.
- **Tarda la primera vez que mira la pantalla:** carga el modelo de visión en la GPU (unos 30 a 90 segundos). Las siguientes veces es mucho más rápido.

## Instalación en otro PC
```powershell
winget install Ollama.Ollama
ollama pull qwen3:8b; ollama pull qwen3-vl:4b; ollama pull qwen3-embedding:0.6b
py -3.13 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m piper.download_voices es_MX-claude-high --data-dir voces
.venv\Scripts\python jarvis.py --doctor
```

## Créditos e ideas
- Tu Jarvis anterior (`JARVIS/jarvis.pyw`): búsqueda web, calculadora segura, comandos con confirmación y personalidad con criterio propio.
- [chuchote](https://pypi.org/project/chuchote/): interrumpir con la palabra de activación y el comando de diagnóstico.
- [isair/jarvis](https://github.com/isair/jarvis): ocultar datos sensibles antes de guardarlos.
- [PanPenek/JarvisAi](https://github.com/PanPenek/JarvisAi): resumen de conversaciones viejas, interfaz estilo reactor y panel de herramientas.
