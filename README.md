# J.A.R.V.I.S. — Asistente de IA 100% local, en español

Un asistente tipo Jarvis que corre **todo en tu PC**:
- **Sin costo y sin límite de mensajes ni de tokens.** No hay suscripción ni API de pago.
- **Privado.** Tus conversaciones y documentos no salen de tu computador. Solo usa internet cuando le pides buscar algo.
- **Por voz o por texto.** Le hablas ("Jarvis, abre Spotify") o le escribes.
- **Te ayuda a escribir.** Tiene un modo para tesis y documentos largos en Word.
- **Usa el PC como una persona.** Mueve el mouse y escribe, siempre con tu permiso.

> **Siendo honestos:** un modelo local de 8B es útil y gratis, pero razona y escribe peor que los grandes modelos en la nube, como Claude o ChatGPT. Úsalo como un asistente que ayuda, no como uno que decide: **revisa siempre lo que escribe**, sobre todo en una tesis.

---

## Instalación (paso a paso, sin experiencia previa)

**Necesitas:**
- Windows 10 u 11.
- Unos **15 GB libres** en el disco donde pongas la carpeta.
- Internet durante la instalación.
- Ideal: una tarjeta de video **NVIDIA con 6 GB o más**. Sin ella también funciona, pero lento.

1. **Descarga el proyecto.** En esta página de GitHub, pulsa el botón verde **Code → Download ZIP** y descomprímelo en el disco con más espacio, por ejemplo `D:\Jarvis`. Si tienes Git, también sirve `git clone https://github.com/daniels1026/jarvis-local`.
2. **Instala.** Abre la carpeta y haz **doble clic en `Instalar.bat`**. Si Windows muestra "Windows protegió su PC", pulsa *Más información → Ejecutar de todas formas*. El instalador hace todo solo:
   - Revisa tu PC y **elige los modelos según tu tarjeta de video**: 4 GB → `qwen3:4b` · 8 GB → `qwen3:8b` · 12 GB o más → `qwen3:14b`.
   - Instala Python y Ollama si no los tienes, **dentro de la carpeta del proyecto**.
   - Descarga los modelos de IA, la voz en español y el reconocimiento de voz. Es lo más lento: varios GB.
   - Crea el acceso directo **Jarvis** en el escritorio y revisa que todo funcione. Durante esa revisión te pide hablar al micrófono.
3. **Ábrelo** con el acceso directo **Jarvis**. La primera vez te pregunta tu nombre, cómo quieres que te llame ("señor", tu nombre…), qué micrófono usar y si puede controlar el mouse. Todo eso se cambia después en **AJUSTES**.

**Todo queda dentro de la carpeta**:
- `modelos/`: modelos de IA y cachés.
- `programas/`: Python y Ollama, si los instaló.
- `voces/`: la voz en español.

Para desinstalar, borra la carpeta y el acceso directo.

---

## 🏠 Usar Jarvis desde otro PC de la casa (un PC hace de servidor)
Si en la casa hay un PC con buena tarjeta de video, los demás pueden usar su "cerebro" sin tener GPU:
- **En el otro PC** (el cliente) corren la ventana, la voz, el oído, las herramientas y **sus propios archivos**.
- **En el servidor** solo se procesa la IA (Ollama).

**En el PC servidor (el que tiene la tarjeta de video):**
1. Instala Jarvis normalmente.
2. Si Windows tiene esa red como **Pública**, cámbiala a **Privada**: *Configuración → Red e Internet → tu red → Tipo de perfil de red → Privada*. Así la regla solo abre la red de la casa.
3. Doble clic en **`Activar modo servidor.bat`**. Windows pedirá permiso de administrador **solo para crear la regla del firewall**: acepta.
4. Anota la IP que muestra al final (ej: `192.168.1.156`).

**En el PC cliente:**
1. Descarga el proyecto y ejecuta `Instalar.bat`. Si no tiene tarjeta de video, el instalador pregunta si quieres usar el cerebro de otro PC: responde **s** y escribe la IP del servidor. También puedes ejecutar `powershell -ExecutionPolicy Bypass -File instalar.ps1 -Servidor 192.168.1.156`. En este modo **no se descargan los modelos grandes**, solo la voz y el oído (unos 2 GB).
2. O bien, en un Jarvis ya instalado: **AJUSTES → Cerebro → Otro PC de la casa**, escribe la IP y pulsa **Probar**.

**Ten en cuenta:**
- El servidor debe estar **encendido**, con Ollama abierto.
- **Comparten la tarjeta de video.** Si alguien juega en el servidor, Jarvis irá más lento, y atiende una petición a la vez.
- Las conversaciones viajan por la red de la casa hasta el servidor, pero **no se guardan allá**: la memoria y los documentos quedan en el PC de cada uno.
- ⚠️ **Ollama no tiene contraseña.** La regla del firewall solo permite la red local. **Nunca abras el puerto 11434 en el router** ni lo expongas a internet.
- Para dejar de compartir: **`Desactivar modo servidor.bat`**.

---

## Cómo se usa

| Archivo | Qué hace |
|---|---|
| **Jarvis** (escritorio) o **Jarvis.bat** | Abre la interfaz. Es lo recomendado. |
| **Jarvis (modo texto).bat** | Le escribes en una consola. |
| **Jarvis (consola).bat** | Modo voz sin ventana. |
| **Diagnóstico.bat** | Revisa Ollama, modelos, voz, micrófono, GPU e internet. |
| **Probar micrófono.bat** | Muestra qué micrófono te escucha. |

### En la ventana
- **Para llamarlo**, di **"Jarvis"** u **"Oye Jarvis"**, o dilo todo junto: **"Jarvis, abre Spotify"**. También funcionan "Hey Jarvis", el botón **Hablar**, la **barra espaciadora** o escribirle.
- **Para callarlo**, di "Hey Jarvis" mientras habla, pulsa **■** o la tecla **Esc**. El botón del parlante apaga la voz.
- **✎ Escritura** activa el modo tesis o documentos largos (ver abajo).
- **MEMORIA** muestra lo que sabe de ti, **DOCS** abre tu biblioteca de documentos y **AJUSTES** abre la configuración.
- El reactor cambia de color: 🔵 espera o habla · 🟠 piensa · 🟢 ejecuta algo. Puedes decirle "pon la interfaz en rojo".

## Qué puede hacer
| Área | Ejemplos |
|---|---|
| Programas | "Abre Spotify", "cierra la calculadora" |
| Internet | "¿A cuánto está el dólar hoy?", "lee esta página y resúmela", "noticias de IA" |
| Ver la pantalla | "Mira mi pantalla, ¿qué error es este?" |
| **Usar el PC** | "En el Bloc de notas escribe la lista del mercado", "abre la configuración de sonido" |
| **Tesis y Word** | "Muéstrame la estructura de mi tesis", "revisa la ortografía del capítulo 2", "formatea en APA este libro…" |
| Tus documentos | "¿Qué dice mi contrato sobre el arriendo?", "según mis apuntes…" |
| Archivos y comandos | "Busca mis archivos que se llamen factura", "¿cuál es mi IP?" (te pide permiso) |
| Sonido y sistema | "Sube el volumen", "pausa la música", "¿cómo está mi PC?", "apaga el PC en 10 minutos" |
| Recordatorios | "Recuérdame en 20 minutos sacar la ropa" |
| Memoria | "Me llamo…", "recuerda que…", "¿qué sabes de mí?", "olvida lo de…" |
| Opiniones | "¿Python o JavaScript?" Elige una y la justifica. |

---

## ✎ Modo tesis / escritura larga
Pulsa **Escritura**. En este modo Jarvis:
- **Responde largo y estructurado**, en pantalla y sin leerlo en voz alta.
- Usa **más memoria de trabajo** (20.480 tokens, ajustable en `contexto_escritura`) para textos largos.
- **Trabaja tu documento Word por secciones:**
  - `word_estructura`: capítulos y palabras por sección.
  - `word_leer_seccion`: lee un capítulo completo.
  - `word_escribir_seccion`: agrega o reemplaza una sección. **Siempre pide permiso y guarda antes una copia de seguridad** en `copias_jarvis/`, junto al documento.
  - `word_revisar_seccion`: un revisor dedicado señala ortografía, estilo académico, coherencia y afirmaciones que necesitan cita.
- **Arma referencias APA 7 o IEEE** con reglas fijas a partir de datos reales (autor, año, título, revista…).
- Para tus fuentes, pon tus PDF y artículos en **`documentos/`**. Jarvis los lee y te dice de qué archivo sale cada dato.

**Regla de oro: nunca inventa referencias.** Solo usa las de tus documentos, las que tú le das o las que encuentra en internet. Si falta un dato (año, páginas), te lo pide. Aun así, **verifica cada cita antes de entregar**.

---

## 🖱 Control del PC (como lo haría una persona)
Jarvis toma una captura de pantalla y el modelo de visión decide la siguiente acción (clic, escribir, tecla o scroll). La ejecuta, vuelve a mirar y repite hasta terminar, con un máximo de 15 pasos.

**Seguridad:**
- **Pide permiso antes de empezar cada tarea.**
- **Freno de emergencia:** presiona **Esc** o lleva el mouse a **una esquina** de la pantalla.
- **Nunca** escribe contraseñas ni datos de pago, y rechaza tareas de compras, bancos o claves.
- Todo queda anotado en `bitacora_pc.txt`.
- Se puede desactivar en AJUSTES.

**Limitación honesta:** con un modelo de visión de 4B la puntería es limitada. Funciona bien en tareas simples, como escribir en un programa o pulsar un botón visible. En tareas largas o con muchos elementos pequeños, puede equivocarse.

---

## Herramientas externas (MCP)
Jarvis se conecta a **servidores MCP**, el estándar abierto que usan Claude y otros asistentes. Se configuran en **`mcp.local.json`**, un archivo que se crea solo, guarda tus claves y **no se sube a GitHub**.

| Servidor | Estado | Para qué |
|---|---|---|
| `web` | ✅ activo | Leer páginas web completas |
| `spotify` | apagado | Buscar y poner canciones o playlists |
| `github` | apagado | Repositorios, issues y pull requests |
| `casa` | apagado | Domótica con Home Assistant |

Para activar uno, pon tus datos, cambia `"activo"` a `true` y reinicia Jarvis. **Las claves las creas tú**:
- **Spotify:** entra a [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard) y crea una app con *Redirect URI* `http://127.0.0.1:8888/callback`. Copia el *Client ID* y el *Client Secret*.
- **GitHub:** crea un token *fine-grained* en [github.com/settings/personal-access-tokens](https://github.com/settings/personal-access-tokens) y pégalo después de `Bearer `.
- **Home Assistant:** agrega la integración **"Model Context Protocol Server"**, crea un *token de larga duración* en tu perfil y pégalo después de `Bearer `.

Opciones útiles:
- `"herramientas": [...]` limita qué herramientas carga cada servidor (máximo 25).
- `"confirmar"`: `"escritura"` (por defecto, pide permiso para crear, borrar o enviar), `"siempre"` o `"nunca"`.
- `"argumentos_fijos"` fuerza valores en una herramienta.

---

## Seguridad y privacidad
- **Pide autorización** antes de comandos de PowerShell, crear o modificar archivos, controlar el PC y usar herramientas MCP que cambian cosas.
- **Barrera de contaminación.** Si en una respuesta leyó contenido de afuera (una web, un archivo, la pantalla), cualquier acción posterior necesita tu permiso y no puede tocar la memoria. Así, una página con instrucciones escondidas no puede manejar tu PC. Se probó con un archivo con instrucciones maliciosas: el modelo intentó apagar el PC y la barrera lo detuvo.
- **Nunca abre credenciales:** `.ssh`, `.env`, contraseñas guardadas del navegador ni claves.
- **La memoria oculta datos sensibles** (tarjetas, contraseñas, claves de API) antes de guardar.
- **Apagar o reiniciar** espera al menos 1 minuto, así que puedes cancelar.

## Configuración (`config.json`)
Se edita en **AJUSTES** o a mano. No se sube a GitHub, así que cada persona tiene la suya.

| Clave | Para qué |
|---|---|
| `nombre_usuario`, `trato` | Tu nombre y cómo te llama ("señor", tu nombre…). |
| `modelo_llm`, `modelo_vision`, `modelo_embed` | Los elige el instalador según tu tarjeta de video. |
| `contexto`, `contexto_escritura` | Memoria de trabajo del modelo (tokens). |
| `activacion` | `"ambos"`, `"espanol"` (solo "Jarvis") o `"hey_jarvis"`. |
| `microfono`, `umbral_wake`, `barge_in` | Micrófono y sensibilidad. |
| `voz_piper`, `velocidad_voz`, `voz_activa` | La voz. |
| `modelo_whisper`, `whisper_dispositivo` | El oído (`auto` / `cuda` / `cpu`). |
| `control_pc`, `control_pc_max_pasos` | El control del mouse y el teclado. |

## Problemas comunes
- **No me escucha:** abre *Diagnóstico.bat* y habla durante la prueba. Si el pico de sonido sale en 0, revisa el mute del micrófono. Algunos audífonos con supresión de ruido entregan silencio total cuando nadie habla; eso es normal.
- **La ventana no abre:** revisa `jarvis_log.txt`.
- **La primera respuesta o la primera vez que mira la pantalla tarda:** está cargando el modelo en la tarjeta de video. Las siguientes son rápidas.
- **Va muy lento:** sin tarjeta NVIDIA todo corre en el procesador. En `config.json` puedes usar un modelo más pequeño (`"modelo_llm": "qwen3:1.7b"`).

## Arquitectura
```
 micrófono → "Jarvis" (Whisper) / "Hey Jarvis" (openWakeWord) → faster-whisper
                                              │
 interfaz (pywebview) ◄─ eventos ─ Núcleo ────┤
                                              ▼
            Ollama (qwen3) + 32 herramientas + MCP ──► Piper (voz)
              │            │            │           │            │
        qwen3-vl (visión  embeddings   internet   Word/tesis   mouse y teclado
        y control del PC) (documentos)
```

| Archivo | Qué es |
|---|---|
| `jarvis.py` | Núcleo: voz, oído, cerebro, seguridad, bucle y diagnóstico |
| `config.py` | Carga y guarda `config.json` |
| `interfaz.py` + `ui/index.html` | Ventana HUD, asistente de primer arranque y ajustes |
| `herramientas.py` | Herramientas del PC, internet, archivos y memoria |
| `escritura.py` | Modo tesis: Word por secciones, revisión y referencias |
| `control_pc.py` | Control del mouse y el teclado guiado por visión |
| `memoria.py` · `documentos.py` · `vision.py` · `mcp_cliente.py` | Memoria, biblioteca de documentos, visión y MCP |
| `instalar.ps1` / `Instalar.bat` | Instalador |

**Agregar una herramienta nueva:** escribe una función y ponle encima `@herramienta("descripción", parametro=("string", "qué es", True))`. Jarvis la usará solo.

## Créditos e ideas
- [chuchote](https://pypi.org/project/chuchote/) (MIT): interrumpir con la palabra de activación y el diagnóstico.
- [isair/jarvis](https://github.com/isair/jarvis): ocultar datos sensibles antes de guardar.
- [PanPenek/JarvisAi](https://github.com/PanPenek/JarvisAi) (MIT): resumen de conversaciones e interfaz estilo reactor.
- [ethanplusai/jarvis](https://github.com/ethanplusai/jarvis) (licencia propia, uso no comercial): barrera de contaminación y "los resultados son datos, no órdenes". Solo ideas, sin copiar código.
- [adewaskar/jarvis](https://github.com/adewaskar/jarvis) (MIT): rutas de credenciales bloqueadas y cambiar la interfaz por voz.
