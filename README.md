# J.A.R.V.I.S. — Asistente de IA 100% local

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
- Llámalo diciendo **"Jarvis"** u **"Oye Jarvis"** en español. También puedes decirlo todo en una frase: **"Jarvis, abre Spotify"**. Funciona además **"Hey Jarvis"**, o pulsar **Hablar** o la **barra espaciadora**. También puedes escribirle.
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

### Cómo funciona "Jarvis" en español
openWakeWord solo trae "Hey Jarvis" en inglés. Para que entienda **"Jarvis"** en español, Whisper (en la GPU) escucha cada frase corta que dices y busca el nombre. Reconoce variantes como "yarvis", "harvis" o "jarbis". Si después del nombre dijiste una orden, la ejecuta de inmediato. Se elige en `ACTIVACION` dentro de `jarvis.py`:
- `"ambos"` (por defecto): "Jarvis" en español y también "Hey Jarvis".
- `"espanol"`: solo "Jarvis".
- `"hey_jarvis"`: solo openWakeWord. Gasta menos GPU, pero solo entiende "Hey Jarvis".

Para interrumpirlo mientras habla se sigue usando "Hey Jarvis".

## Herramientas externas (MCP)
Jarvis puede conectarse a **servidores MCP**, el estándar abierto que usan Claude y otros asistentes. Cada servidor le agrega herramientas nuevas, y se configuran en **`mcp.local.json`**. Ese archivo se crea solo copiando la plantilla `mcp.json`, lleva tus claves y **nunca se sube a GitHub**.

| Servidor | Estado | Qué le permite |
|---|---|---|
| `web` | ✅ activo | Leer páginas web completas ("lee esta página y resúmela") |
| `spotify` | apagado | Buscar canciones, poner playlists, ver qué suena |
| `github` | apagado | Tus repositorios, issues y pull requests |
| `casa` | apagado | Domótica con Home Assistant: luces, enchufes, sensores |

Para activar uno, pon tus datos en `mcp.local.json`, cambia `"activo": false` a `true` y reinicia Jarvis. **Las claves las creas tú**:
- **Spotify:** entra a [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard) y crea una app con *Redirect URI* `http://127.0.0.1:8888/callback`. Copia el *Client ID* y el *Client Secret* en `SPOTIFY_CLIENT_ID` / `SPOTIFY_CLIENT_SECRET`. La primera vez se abrirá el navegador para autorizar.
- **GitHub:** en [github.com/settings/personal-access-tokens](https://github.com/settings/personal-access-tokens), crea un token *fine-grained* con permisos solo sobre los repositorios que quieras. Pégalo después de `Bearer `.
- **Home Assistant:** en tu Home Assistant agrega la integración **"Model Context Protocol Server"**. Luego, en tu perfil, crea un *token de acceso de larga duración* y pégalo después de `Bearer `. Ajusta la URL si tu servidor no es `homeassistant.local`.

Puedes agregar cualquier otro servidor MCP:
- **Local:** `"comando"` + `"args"` + `"env"`.
- **Remoto:** `"url"` + `"headers"`.

Opciones útiles:
- `"herramientas": [...]` limita qué herramientas carga. Un modelo de 8B se confunde con demasiadas, así que se cargan como máximo 25 por servidor.
- `"confirmar"`: `"escritura"` (por defecto) pide permiso antes de crear, borrar, enviar o publicar algo; también acepta `"siempre"` o `"nunca"`.
- `"argumentos_fijos"` fuerza valores en una herramienta, por ejemplo leer páginas completas.

### Seguridad
- Los comandos de PowerShell, la creación de archivos y las herramientas MCP que modifican cosas **siempre piden tu autorización**.
- Apagar y reiniciar esperan al menos 1 minuto, así que puedes cancelar.
- No puede cerrar procesos del sistema, ni a Ollama ni a sí mismo.

## Arquitectura
```
 micrófono → "Jarvis" (Whisper) / "Hey Jarvis" (openWakeWord) → faster-whisper (GPU)
                                              │
 interfaz (pywebview) ◄─ eventos ─ Núcleo ────┤
                                              ▼
              Ollama qwen3:8b + 23 herramientas + MCP ──► Piper (voz)
                 │          │           │          │
           qwen3-vl:4b   embeddings   DuckDuckGo  servidores MCP
            (visión)    (documentos)   (internet)  (web, Spotify, GitHub, casa)
```

| Archivo | Qué es |
|---|---|
| `jarvis.py` | Núcleo: voz, oído, cerebro, bucle principal y diagnóstico |
| `interfaz.py` + `ui/index.html` | Ventana con el reactor animado |
| `herramientas.py` | Todo lo que puede hacer en el PC |
| `memoria.py` | Memoria permanente, resumen y filtro de datos sensibles |
| `documentos.py` | Biblioteca de documentos (búsqueda semántica) |
| `vision.py` | Ver la pantalla y analizar imágenes |
| `mcp_cliente.py` + `mcp.json` | Conexión con servidores MCP |

**Agregar una herramienta nueva:** en `herramientas.py`, escribe una función y ponle encima `@herramienta("descripción", parametro=("string", "qué es", True))`. Jarvis la usará solo.

## Modelos (unos 9 GB en total, guardados en `D:\IA LOCAL\modelos`)
Todo lo descargable vive en la carpeta **`modelos/`** del proyecto, no en C:. Esa carpeta no se sube a GitHub. Contiene:
- `modelos/ollama`: modelos de Ollama (variable `OLLAMA_MODELS`).
- `modelos/huggingface`: Whisper (`HF_HOME`).
- `modelos/pip-cache`: caché de pip (`PIP_CACHE_DIR`).

Los `.bat` fijan esas rutas al arrancar.

**Rendimiento** (ya configurado):
- Jarvis usa un contexto de 12.288 tokens (`CONTEXTO`). El valor de Ollama por defecto (4.096) no alcanzaba ni para las herramientas.
- Ollama corre con `OLLAMA_FLASH_ATTENTION=1` y `OLLAMA_KV_CACHE_TYPE=q8_0`, para que el modelo quepa entero en una GPU de 8 GB.
- Se conecta a `127.0.0.1` y no a `localhost`: en Windows, "localhost" perdía 2 segundos en cada llamada.

| Uso | Modelo |
|---|---|
| Cerebro | `qwen3:8b` |
| Visión | `qwen3-vl:4b` |
| Documentos | `qwen3-embedding:0.6b` |
| Oído | faster-whisper `small` |
| Voz | Piper `es_MX-claude-high` |
| Activación | openWakeWord `hey_jarvis` |

## Ajustes (al inicio de `jarvis.py`)
`ACTIVACION` (`"ambos"`, `"espanol"` o `"hey_jarvis"`), `MICROFONO`, `UMBRAL_WAKE` (bájalo a 0.3 si "Hey Jarvis" no te detecta), `CONTEXTO`, `MODELO_WHISPER` (`"medium"` entiende mejor), `MODELO_LLM`, `NOMBRE_USUARIO`, `VELOCIDAD_VOZ`, `BARGE_IN` (interrumpir con "Hey Jarvis").

## Problemas comunes
- **No me escucha:** abre *Diagnóstico.bat* y habla durante la prueba. Si el pico de sonido sale en 0, el micrófono está en mute. Tu audífono MCHOSE tiene supresión de ruido, así que entrega silencio total cuando nadie habla; eso es normal.
- **La ventana no abre:** revisa `jarvis_log.txt`.
- **Tarda la primera vez que mira la pantalla:** carga el modelo de visión en la GPU (unos 30 a 90 segundos). Las siguientes veces es mucho más rápido.

## Instalación en otro PC
```powershell
winget install Ollama.Ollama
$env:OLLAMA_MODELS = "$PWD\modelos\ollama"   # descargar los modelos dentro del proyecto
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
