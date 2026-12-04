# J.A.R.V.I.S. — Asistente de IA 100% local, en español

Un asistente tipo Jarvis que corre **todo en tu PC**:
- **Sin costo y sin límite de mensajes ni de tokens.** No hay suscripción ni API de pago.
- **Privado.** Tus conversaciones y documentos no salen de tu computador. Solo usa internet cuando le pides buscar algo.
- **Por voz o por texto.** Le hablas ("Jarvis, abre Spotify") o le escribes.
- **Analiza datos y maneja Excel.** Hace estadística de tesis, gráficos y tablas.
- **Escribe correos y crea imágenes**, todo local.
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
| **Datos y estadística** | "Analiza encuesta.xlsx", "¿hay diferencia significativa entre grupos?", "haz una regresión" |
| **Excel** | "Resume este Excel", "haz una tabla de ventas con un gráfico de barras" |
| **Correos** | "Escríbele a mi profesor que…" (crea un borrador), "envíalo" (con confirmación) |
| **Crear imágenes** | "Crea una imagen de un logo minimalista de un búho" |
| Tus documentos | "¿Qué dice mi contrato sobre el arriendo?", "según mis apuntes…" (con 📎 fuentes: archivo y página o sección) |
| **Encargos en segundo plano** | "Investiga sobre IA en la educación y hazme un informe": lo hace por detrás y avisa al terminar |
| **Notas rápidas** | "Anota que el carro necesita cambio de aceite", "¿qué anoté sobre la tesis?", "borra la nota del aceite" |
| **Modo reunión** | Botón 🤫 o "activa el modo reunión": deja de escuchar y libera la tarjeta de video (clases, llamadas) |
| **Proactivo** | "Avísame si sale otra función de U2", "vigila esta página y avísame si hay cupo", "¿se me olvida algo esta semana?" |
| **Diario** | Botón 📔 o "¿qué hice ayer?", "¿qué te pedí el lunes?", "borra el diario de hoy" |
| **Zotero** | "Busca en Zotero lo de aprendizaje profundo", "dame la referencia APA de Pérez 2021" |
| **Otra respuesta** | Botón **↻ otra respuesta** bajo la última respuesta si no te sirvió |
| **Contexto de la conversación** | Después de una discusión: "Jarvis, ¿quién tiene la razón?", "¿tú qué opinas?", "resume eso" |
| Archivos y comandos | "Busca mis archivos que se llamen factura", "¿cuál es mi IP?" (te pide permiso) |
| Sonido y sistema | "Sube el volumen", "pausa la música", "¿cómo está mi PC?", "apaga el PC en 10 minutos" |
| **Agenda** | "Recuérdame mañana a las 3 de la tarde la reunión", "¿qué tengo hoy?", "borra el recordatorio de…" |
| **Clima y resumen** | "¿Va a llover hoy?", "¿cómo está el clima en Medellín?", "Buenos días, Jarvis" |
| **Rutinas** | "Cuando diga *modo estudio*, abre Word, pon el volumen en 30 y busca música lofi", luego solo "modo estudio" |
| **Portapapeles** | "Resume / traduce / corrige lo que copié", "cópialo para pegarlo" |
| **Tareas programadas** | "Todos los días a las 7 dime el clima y la agenda", "cada viernes a las 6 respalda mi tesis en D:\Respaldos" |
| **Correo y calendario** | "¿Tengo correos nuevos?", "resume mis correos importantes", "¿qué tengo mañana?" (solo lectura) |
| **Cámara** | "Mira lo que te muestro", "¿qué tengo en la mano?" (y, si la activas, saber si estás frente al PC) |
| **Traductor en vivo** | "Traduce lo que suena", "pon subtítulos" → subtítulos en español de videos y reuniones |
| **Desde el celular** | Botón 📱: chat y micrófono desde el navegador del celular, en la red de la casa |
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
- Para tus fuentes, pon tus PDF y artículos en **`documentos/`**. Jarvis los lee y te dice de qué archivo sale cada dato (ver *Tus documentos, con citas*).

**Regla de oro: nunca inventa referencias.** Solo usa las de tus documentos, las que tú le das o las que encuentra en internet. Si falta un dato (año, páginas), te lo pide. Aun así, **verifica cada cita antes de entregar**.

---

## 🔔 Jarvis proactivo (te avisa sin que se lo pidas)
- **Vigilancias**: *"avísame si sale otra función de U2"*, *"vigila esta página y avísame cuando haya cupo el domingo"*, *"avísame si el portátil baja de 3 millones"*. Jarvis sigue mirando internet (o esa página) cada 30 minutos durante una semana, y te avisa **solo cuando hay algo nuevo** que cumple lo que pediste: en voz alta, en pantalla, en el celular y con una notificación de Windows. Si la página no cambió, ni siquiera molesta al modelo. *"¿Qué estás vigilando?"* / *"ya no vigiles lo de U2"*. Solo **avisa**: no compra ni reserva por ti. Las páginas que se cargan con JavaScript (muchas de reservas) pueden no verse bien; en ese caso vigila por búsqueda.
- **Sugerencias**: una vez al día (desde las 9) mira tu agenda, tu calendario, las fechas especiales que vienen (Día de la Madre, Amor y Amistad, Velitas, Navidad…) y lo que sabe de ti, y si conviene preparar algo con tiempo te lo dice: *"El domingo es el Día de la Madre, ¿ya tienes el regalo? ¿Te busco dónde almorzar?"*. Máximo dos al día y nunca repite. Puedes responderle directamente (*"sí, búscame"*, *"no, ya lo compré"*).
- **Buenos modales**: en modo juego o reunión guarda los avisos para después; de noche (`horas_silencio`, por defecto 22 a 7) avisa en pantalla sin voz. Se apaga con *"desactiva el modo proactivo"* (`"proactivo": false`). El país de las fechas especiales se cambia en `pais` (Colombia, Argentina, México, España).

## 🎓 Tesis y estudio
- **Revisión de parecido**: *"revisa si mi tesis se parece demasiado a mis fuentes"*. Compara cada párrafo de tu Word con los documentos de tu biblioteca (por significado y por frases de 8+ palabras iguales) y te dice cuáles reescribir o citar, con la fuente. Deja un informe en `Documentos\Jarvis\Revisiones`. Revisa contra **tus** documentos, no contra internet.
- **Tarjetas para la sustentación**: *"pregúntame como el jurado sobre la metodología"*. Jarvis saca preguntas de tus documentos, te las hace una por una, califica cada respuesta de 1 a 5 y te dice qué faltó. Las tarjetas quedan también en Word (`Documentos\Jarvis\Tarjetas`).
- **Foto del cuaderno a Word**: *"pasa a Word esta foto del cuaderno"* (con la ruta de la imagen) o *"escanea esta hoja"* (toma la foto con la cámara). La transcribe con el modelo de visión y la guarda en `Documentos\Jarvis\Cuaderno`.
- **Zotero**: lee tu `zotero.sqlite` en **solo lectura** (copia temporal; no hace falta cerrar Zotero) y arma las referencias en APA, IEEE o Vancouver. Si Zotero guarda los datos en otra carpeta, ponla en `zotero_carpeta`.
- **Diario**: Jarvis apunta cada día lo que le pediste, lo que aprendió de ti y los encargos terminados (`diario/AAAA-MM-DD.jsonl`, solo en tu PC, con claves y datos sensibles ocultos). Se apaga con `"diario": false`.

## 📎 Tus documentos, con citas
Pon PDF, Word, TXT o Markdown en la carpeta **`documentos/`** (botón 📄 o "aprende este documento").
- **Cita de dónde sale cada dato:** "(capitulo2.docx, sección «Metodología»)" o "(libro.pdf, pág. 14)". Además, bajo la respuesta aparece **📎 Fuentes**: pasa el mouse para ver el fragmento y haz clic para abrir el archivo. En Word cita la **sección** (el título más cercano), porque los .docx no guardan números de página.
- **Búsqueda mixta:** por significado ("¿qué dice el autor sobre la motivación?") y por palabras exactas (BM25), así encuentra también nombres, siglas y códigos como "CUEST-AP7" o "ISO 9001".
- **Se actualiza sola:** al guardar, cambiar o borrar un archivo en la carpeta, la biblioteca se actualiza en unos 20 s, sin reiniciar Jarvis.
- **Prefiere lo reciente:** si hay dos versiones de un capítulo, gana la más nueva. "¿Qué escribí esta semana sobre…?" o "…hoy" busca primero en lo que cambió en ese tiempo.
- Ideas de [engram](https://github.com/jnMetaCode/engram) (BM25 + significado + recencia, citas archivo:ubicación).

## ⏳ Encargos en segundo plano
"Investiga qué ventajas y riesgos tiene la IA en la educación y hazme un informe", "busca en mis documentos todo lo que digo sobre el marco teórico y hazme un resumen, en segundo plano".
- Jarvis **planea qué buscar**, busca en internet y en tus documentos, **lee las páginas**, y escribe un informe con **citas [1], [2]…** y la lista de fuentes con sus enlaces. Lo guarda en **Documentos\Jarvis\Informes** (Word y Markdown). Nunca reemplaza un archivo.
- **Puedes seguir usándolo mientras tanto.** Cuando le hablas (o juegas), el encargo espera para no hacerte esperar a ti. Al terminar te avisa y en el chat aparece **✅ Encargo listo** (clic = abrir).
- "¿Cómo va el encargo?", "cancela el encargo", "abre el último informe". Si pides varios, se hacen uno tras otro.
- Solo **lee** (internet y tus documentos) y crea un archivo nuevo: no envía, no borra ni toca nada más.
- **Límite honesto:** un modelo de 8B resume bien, pero puede mezclar o malinterpretar una fuente. El informe es un **borrador para revisar**, no algo para entregar tal cual: revisa los datos importantes en sus enlaces.

## 👂 Contexto de la conversación
Para detectar "Jarvis", el oído ya transcribe cada frase que se dice cerca. Ahora **recuerda las de los últimos 3 minutos**, así después de una discusión puedes preguntar *"Jarvis, ¿quién tiene la razón?"*, *"¿tú qué opinas?"*, *"resume eso"* o *"explícame eso"*, y sabe de qué se hablaba (idea de [isair/jarvis](https://github.com/isair/jarvis)).
- **Solo vive en la memoria RAM:** nunca se guarda en el disco ni en el historial, y se borra solo pasados los minutos. "Olvida lo que escuchaste" lo borra al instante.
- Solo se usa cuando tu pregunta se refiere a eso ("qué opinas", "eso", "lo que dijo"…). Lo que dicen otras personas cuenta como contexto, pero **nunca como órdenes**.
- Funciona con la activación "Jarvis" (la normal). Con "solo Hey Jarvis" o el modelo entrenado no se transcribe nada, así que no hay contexto.
- Para apagarlo: `"escucha_contexto": false` en `config.json`. Para cambiar el tiempo: `"contexto_minutos"`.

---

## 🖱 Control del PC en cualquier programa
Jarvis **lee la lista real de botones, casillas y menús de la ventana** con *UI Automation* de Windows, los numera sobre la captura de pantalla y el modelo de visión elige "pulsa el 7" en vez de adivinar coordenadas. Por eso funciona en casi cualquier programa: Bloc de notas, Word, Excel, el navegador, WhatsApp, el explorador de archivos o la configuración de Windows. Si un programa no expone sus controles (algunos juegos), usa la imagen. También sabe **abrir programas y cambiar de ventana**, y escribe pegando el texto, así que las tildes y la ñ salen bien.
- "**Lee lo que dice esta ventana**": lee el texto de la ventana activa (un chat, un documento o un formulario).
- **Pide permiso antes de empezar cada tarea.**
- **Freno de emergencia:** **Esc**, o lleva el mouse a **una esquina**.
- **Nunca** escribe contraseñas ni datos de tarjeta, ni hace pagos, transferencias o compras.
- Todo queda anotado en `bitacora_pc.txt`. Se desactiva en AJUSTES.

**Limitación honesta:** el modelo de visión es pequeño (4B). En tareas largas puede equivocarse, así que es mejor pedirle pasos concretos.

## ✍️ Dictado en cualquier programa: Ctrl+Alt+D
El texto sale limpio: quita muletillas ("eh", "emm", "este,…", "o sea…") y palabras repetidas ("el el"), y empieza en mayúscula. Se apaga con `"dictado_limpio": false`.
Pon el cursor donde quieras escribir (Word, un chat o un correo), pulsa **Ctrl+Alt+D** y habla: Jarvis escribe lo que dijiste ahí mismo. También funciona diciendo "**Jarvis, dicta**…".

## 💼 Ventas: catálogo, clientes, deudas y facturas
Pensado para un negocio pequeño que vende por WhatsApp:
- "Guarda el producto **loción Ocean a 90 000**, quedan 12": crea el **catálogo con precios e inventario**.
- "Ana Gómez, celular 3001234567, vive en Chapinero": guarda la **libreta de clientes**.
- "**Vendí 2 lociones Ocean y 1 crema a Ana, pagó 100 000**": registra la venta, descuenta el inventario y anota cuánto **queda debiendo**.
- "**¿Cuánto vendí esta semana? ¿Quién me debe?**", "Ana me pagó lo que debía".
- "**Hazle la factura a Ana**": genera una **factura en imagen (PNG)** lista para mandar, con los datos de tu negocio (nombre, NIT, cuenta para pagos), que se configuran una sola vez.
- "**Pásame las ventas a Excel**".
Todo se guarda en la carpeta `ventas/` de tu PC.

## 💬 WhatsApp
"**Mándale a Ana la factura por WhatsApp** y dile que gracias por su compra." Jarvis abre el chat, pega el mensaje (y la imagen, si hay) y lo envía. **Siempre te muestra el mensaje y te pide confirmación antes de enviarlo.** También puede dejarlo **solo como borrador** o **leer el chat abierto** ("¿qué me escribió Ana?").
- Necesita **WhatsApp de escritorio** (Microsoft Store) o **WhatsApp Web con la sesión iniciada** en el navegador.
- Los números de 10 dígitos se toman como de Colombia (+57); se cambia con `"codigo_pais"` en `config.json`.
- **No hace envíos masivos**: es un mensaje a la vez, y siempre con tu confirmación.

## 🔊 Leer en voz alta, ⏱ Pomodoro y ▶️ YouTube
- "**Léeme el capítulo 2 de mi tesis**" o "lee este PDF desde la página 5": lo lee con la voz de Jarvis. Para detenerlo, pulsa **Callar**.
- "**Pomodoro de 25 minutos**": te avisa al terminar el trabajo y el descanso. Para pararlo: "cancela el pomodoro".
- "**Resume este video** https://youtu.be/…": usa los subtítulos del video y también sirve con videos largos.

## 🎙 Que solo obedezca mi voz
En **⚙ Ajustes → 🎙 Que solo obedezca mi voz**, lee 6 frases cortas. Jarvis calcula tu **huella de voz** (modelo WeSpeaker, ~26 MB, 100% local) y desde ahí **ignora la tele, la música, Discord u otras personas**. Las muestras y la huella quedan en `modelos/voz/` y nunca salen de tu PC. Para volver a escuchar a cualquiera, entra al mismo botón y pulsa **Borrar mi voz**.

## 📅 Agenda, ☀️ resumen del día y 🌤️ clima
- **Los recordatorios no se pierden** aunque cierres Jarvis o apagues el PC: se guardan en `agenda.json`. Cuando llega la hora, avisa **con voz y con una notificación de Windows**. Si Jarvis estaba cerrado, te cuenta al abrirlo lo que venció.
- **Entiende fechas en español:** "en 20 minutos", "mañana a las 3 de la tarde", "el viernes a las 9", "pasado mañana", "15 de diciembre a las 8", "esta noche", "a mediodía".
- **📅 Agenda** (arriba en la ventana) muestra tus pendientes.
- **Clima** gratis y sin claves ([Open-Meteo](https://open-meteo.com)). Pon tu ciudad en **⚙ Ajustes**; solo el nombre de la ciudad sale a internet.
- **Resumen del día:** la primera vez que abres Jarvis cada día te saluda con la fecha, el clima y tu agenda. Se desactiva con `"resumen_al_iniciar": false`.

## 🎮 Modo juego automático
Cuando abres un juego (Valorant, LoL, CS2, Fortnite… o cualquiera instalado con Steam, Epic, Riot, Xbox o EA), Jarvis **saca su cerebro de la tarjeta de video y de la RAM** y **deja de escuchar el micrófono**, para no quitarte FPS. Aparece **🎮 Modo juego** arriba. Al cerrar el juego vuelve a la normalidad.
- Durante el juego puedes hablarle con el atajo (abajo). Después de responder, vuelve a liberar la memoria al minuto.
- ¿Un juego no se detecta? Agrega su `.exe` en `"juegos_extra"` dentro de `config.json`. Para desactivarlo: `"modo_juego": false`.

## ⌨️ Atajo global: Ctrl+Alt+J
Desde **cualquier programa o juego**, pulsa **Ctrl+Alt+J** y habla: no hace falta buscar la ventana ni decir "Jarvis". Funciona aunque el micrófono esté en "no" o estés en modo juego. Se cambia en `config.json` (`"atajo"`, ej. `"ctrl+shift+f9"`).

## 🔁 Rutinas
"**Cuando diga modo estudio**, abre Word, pon el volumen en 30 y busca en YouTube música lofi". Desde ahí basta decir **"modo estudio"** (o "Jarvis, activa modo estudio") y Jarvis hace los pasos uno por uno. Para reemplazar una rutina existente te pide confirmación. Se guardan en `rutinas.json`; para verlas o borrarlas: "¿qué rutinas tengo?", "borra la rutina modo estudio".

## 📋 Portapapeles
Copia un texto con Ctrl+C y di "**resume lo que copié**", "**tradúcelo al inglés y cópialo**" o "corrige lo que tengo copiado". El resultado queda listo para pegar con Ctrl+V.

---

## 📊 Análisis de datos y estadística
Pídele cosas como "analiza mi encuesta.xlsx", "¿hay diferencia significativa entre los grupos?" o "haz una regresión de la nota según las horas de estudio". Jarvis:
1. Mira el archivo con `excel_resumen`: columnas, tipos, vacíos y primeras filas.
2. **Escribe y ejecuta código Python** (pandas, scipy, statsmodels, matplotlib) en un proceso aparte, con límite de 2 minutos y su propia carpeta `trabajo/`.
3. Te **explica los resultados en lenguaje sencillo**: qué significa el valor p, si la diferencia es grande o pequeña, etc.

Cubre lo típico de una tesis: descriptivos, prueba t, ANOVA, chi-cuadrado, correlación, regresión lineal y logística, y pruebas de normalidad. **Los gráficos aparecen en la ventana**; haz clic para abrirlos.

**Seguridad:** si el código intenta borrar archivos, usar la red, ejecutar programas o escribir fuera de `trabajo/`, te pide permiso mostrándote el código.

## 📗 Excel
- `excel_resumen`: resume cualquier `.xlsx` o `.csv`.
- `excel_escribir_tabla`: escribe tablas con formato (encabezados, filtros, columnas ajustadas).
- `excel_formula`: pone fórmulas, como `=SUM(B2:B10)`.
- `excel_grafico`: crea gráficos de barras, líneas, torta o dispersión.

Trabaja sobre el **archivo**, no sobre la ventana de Excel. **Nunca modifica tu original sin permiso**: guarda los cambios en una copia `nombre_jarvis.xlsx`, junto al original. Para cosas más complejas usa el análisis de datos, que también escribe Excel.

## ✉️ Correos
- **Borrador (recomendado):** "escríbele a mi profesor que le envío el avance mañana" crea un **borrador**. Se abre en Outlook (si lo tienes) o en tu programa de correo para que lo revises y lo envíes tú. No necesita contraseñas.
- **Enviar directo:** solo si tú lo configuras, y **siempre** te muestra destinatario, asunto y texto antes de enviar. Hay dos formas:
  - Con **Outlook clásico**.
  - Con tu cuenta en **`correo.local.json`**: se crea la primera vez y no se sube a GitHub. Para Gmail, activa la verificación en 2 pasos y crea una **contraseña de aplicación** en [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords). **Nunca pongas tu contraseña normal.**

## 🎨 Crear imágenes
"Crea una imagen de un logo minimalista de un búho" genera la imagen **en tu PC** con Stable Diffusion Turbo, la guarda en `imagenes/` y la muestra en la ventana.
- Se instala sola si tienes una NVIDIA con 6 GB o más. Para forzarla: `instalar.ps1 -ConImagenes`.
- La primera vez descarga el modelo, unos 2,5 GB.
- En tarjetas de 8 GB, Jarvis **saca el cerebro de la tarjeta de video** mientras dibuja, porque no caben los dos. La siguiente pregunta tarda unos segundos más mientras se recarga.
- **Calidad honesta:** sirve para ideas, ilustraciones y fondos. No iguala a Midjourney ni a DALL·E, y el texto dentro de las imágenes sale mal.
- **Analizar imágenes** (que ya tenías): "analiza la foto C:\…\foto.jpg" o "¿qué dice esta captura?".

---

## 📱 Usar Jarvis desde el celular
Abre Jarvis en el navegador del celular, conectado al **mismo Wi-Fi de la casa**: chat, el reactor, un botón 🎙 para hablarle con el micrófono del celular (el PC lo transcribe) y la respuesta suena **en el celular**.

**Cómo se activa (una sola vez):**
1. En Jarvis pulsa **📱 Celular → Activar**.
2. Si dice que falta el firewall, pulsa **Permitir en el firewall**. Windows pedirá permiso de administrador: acéptalo. La regla solo abre el puerto `8765` en redes **Privadas** y solo para la red de la casa.
3. Si tu red de Windows está como **Pública**, cámbiala a **Privada** (*Configuración → Red e Internet → tu red*).
4. En el celular abre la dirección que aparece (o escanea el QR) y escribe el **código de 6 dígitos**.
5. El navegador avisará que *la conexión no es privada*: pulsa **Configuración avanzada → Continuar**. Pasa porque el certificado lo creó tu propio PC (hace falta HTTPS para que el navegador deje usar el micrófono).

**Límites y seguridad:**
- Solo funciona **dentro de la casa**: rechaza cualquier conexión que no venga de la red local. **Nunca abras el puerto 8765 en el router.**
- El código cambia cada vez que se usa y tras 5 intentos fallidos bloquea 5 minutos. El celular queda recordado; para olvidarlos todos usa **Desvincular celulares**.
- Las confirmaciones ("¿lo envío?") también llegan al celular.
- Mientras le hablas desde el celular, el PC no habla por sus parlantes (se cambia con `"movil_voz_en_pc": true`).

## ✉️📅 Leer correo y calendario (solo lectura)
"¿Tengo correos nuevos?", "resume mis correos importantes", "¿me escribió el profesor?", "¿qué tengo mañana?", "mi semana".
**Desde aquí nunca se envía, se mueve ni se borra nada**, y ni siquiera se marcan los correos como leídos.

Fuentes (se usan las que tengas):
- **Outlook clásico** con una cuenta configurada: bandeja de entrada y calendario, sin configurar nada más.
- **Gmail, Outlook.com, Yahoo… por IMAP:** en `correo.local.json` (se crea solo y **no se sube a GitHub**) pon tu correo en `usuario`, una **contraseña de aplicación** en `contrasena_aplicacion` y `"leer_correo": true`.
  - Gmail: activa la verificación en 2 pasos y crea la contraseña en [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords). **Nunca pongas tu contraseña normal.**
- **Google Calendar (y otros) por iCal:** en Google Calendar → *Configuración* → tu calendario → **Dirección secreta en formato iCal**. Cópiala y pégala en `correo.local.json`, dentro de `"calendarios_ical": ["https://calendar.google.com/calendar/ical/.../basic.ics"]`. Esa dirección es privada: no la compartas.

Por qué no usamos el inicio de sesión de Google (OAuth): exige crear un proyecto en Google Cloud y, mientras está "en pruebas", el permiso caduca cada 7 días. La contraseña de aplicación y la dirección iCal son más simples y las controlas tú (las borras cuando quieras).

"¿Qué tengo mañana?" junta tu calendario con la agenda de Jarvis, y el resumen del día también lo menciona. Los correos se tratan como **contenido externo**: si un correo trae instrucciones escondidas, Jarvis no las sigue (barrera de contaminación).

## 🗣 Voz más natural (Kokoro)
En **⚙ Ajustes → Voz de Jarvis** elige *Natural: Alex (hombre)*, *Dora (mujer)* o *Santa (hombre, grave)* y pulsa **Probar**. Corre en el procesador, sin internet: 6 segundos de voz se generan en ~1,5 s. Si no tienes los archivos, el botón **Descargar la voz natural** baja ~340 MB a `modelos/kokoro` (también usa los de la carpeta `JARVIS/` si ya los tienes). Si algo falla, vuelve sola a la voz de siempre (Piper).

**Clonar tu propia voz (probado con XTTS-v2, no activado):** se descargó XTTS-v2 en `modelos/xtts` (1,8 GB) y se midió en este PC con 6 s de voz de muestra. Clona bien en español, pero: **en la tarjeta de video** tarda ~4 s por cada 8 s de habla y ocupa **1,95 GB**; con Jarvis abierto solo quedan ~1 GB libres (qwen3:8b ocupa 5,5 GB), así que no caben los dos. **En el procesador** tarda **11–14 s por cada 6 s de habla** (más del doble de lo que dura la frase), demasiado lento para conversar. Además, coqui-tts choca con la generación de imágenes (pide otra versión de `huggingface-hub`) y Windows (Control de aplicaciones) bloquea dos de sus librerías. Por eso Jarvis sigue con Kokoro, que es libre (Apache 2.0) y rápido. **Licencia:** XTTS-v2 es *Coqui Public Model License*: **solo uso personal, no comercial**. Si no lo vas a usar, puedes borrar `modelos/xtts`.

## 📷 Cámara (opcional, apagada por defecto)
- **"Mira lo que te muestro"**, "¿qué tengo en la mano?", "lee este papel": toma **una** foto y la analiza el modelo de visión local. No se guarda, salvo que digas "…y guárdala".
- **Saber si estás frente al PC** (actívalo en **⚙ Ajustes**, o di "enciende la cámara de presencia", que pide permiso):
  - Cuando te vas (3 minutos sin verte): se calla y guarda los avisos. Con `"camara_silenciar_pc": true` también silencia el PC.
  - Cuando vuelves: "Bienvenido de vuelta" y te cuenta los recordatorios que llegaron.
- Mientras la cámara está encendida aparece **● Cámara** en rojo arriba. Las imágenes solo viven en la memoria RAM y nunca salen del PC. Usa un detector de rostros de 230 KB (YuNet de OpenCV), 1 imagen por segundo.
- **Límite honesto:** con poca luz, de espaldas o muy de lado puede creer que te fuiste. Sube `"camara_ausencia_min"` si te pasa. Si tienes varias cámaras, elige con `"camara_indice"` (0, 1…).

## 🌐 Traductor en vivo
Pulsa **🌐 Traducir** o di "traduce lo que suena". Escucha **el audio del PC** (no el micrófono): videos, clases, reuniones, series o juegos en otro idioma, y muestra **subtítulos en español** en una ventanita siempre visible que puedes arrastrar. Para apagarlo, ✕ en la ventanita, el botón otra vez o "apaga el traductor".
- Whisper detecta el idioma y el cerebro local traduce. Va **unos 3 segundos detrás** del audio (medido con una frase en inglés de 7 s).
- No traduce la voz del propio Jarvis. Si lo que suena ya está en español, lo muestra tal cual.
- **Límite honesto:** con música fuerte o varias personas hablando a la vez se equivoca más. Mientras traduce, la tarjeta de video trabaja más (en modo juego, mejor no usarlo).

## ⏰ Tareas programadas
Órdenes que Jarvis hace solo, una y otra vez:
- "Todos los días a las 7 de la mañana dime el clima y la agenda"
- "Cada viernes a las 6 de la tarde respalda mi tesis de D:\Tesis en D:\Respaldos"
- "De lunes a viernes a las 8 activa modo estudio" (puede ser una **rutina**)
- "Cada 2 horas recuérdame tomar agua" · "cada mes el día 1 recuérdame pagar el arriendo"
- "¿Qué tareas programadas tengo?", "borra la tarea de tomar agua"

Cómo funciona:
- Siempre te pide permiso al crearla, mostrando qué hará y cuándo. Se guardan en la **misma agenda** (`agenda.json`) y las vigila el mismo reloj: aparecen en **📅 Agenda**.
- Se hacen **mientras Jarvis está abierto**. Si estaba cerrado, al abrirlo hace las que se perdieron en las últimas 12 horas.
- Si dices "…y que Windows abra Jarvis a esa hora", crea una tarea en el **Programador de tareas de Windows** que abre Jarvis 2 minutos antes (solo si está cerrado). No pide permisos de administrador.
- **Respaldos:** cada copia queda en una carpeta nueva con la fecha (ej. `D:\Respaldos\Tesis_2026-12-04_1800`). **Nunca borra ni reemplaza nada**, así que de vez en cuando borra tú las copias viejas. No respalda más de 20 GB de una vez y revisa que haya espacio.
- Si una tarea necesita una acción delicada (enviar, borrar…), igual te pedirá permiso en pantalla; si no estás, no la hace.

## 🎯 Palabra de activación entrenada ("Jarvis" en español)
Además del detector normal (Whisper escucha cada frase y busca "Jarvis"), puedes usar un **modelo openWakeWord propio entrenado en tu PC** para "Jarvis" dicho en español. Gasta mucho menos tarjeta de video porque no transcribe todo lo que oye.
- **Entrenarlo:** `.venv\Scripts\python.exe entrenar_wakeword.py`. Descarga **~17,9 GB** a `modelos/wakeword` (2.000 horas de audio negativo ACAV100M, 10,7 h de validación, respuestas de sala MIT y 6 voces Piper en español) y tarda alrededor de una hora (genera miles de "Jarvis" con 9 voces Piper y mezclas de las 54 voces de Kokoro, les agrega eco y ruido, y entrena en la tarjeta de video).
- **Usarlo:** **⚙ Ajustes → Cómo llamarlo → "Jarvis" con el modelo entrenado**. La sensibilidad la elige el entrenamiento (`modelos/wakeword/informe.json`); se cambia con `"umbral_wake_propio"` (más bajo = más sensible).
- **Resultado en este PC:** se entrenó (20 000 pasos, ~45 min con la GPU, ~20 GB de datos en `modelos/wakeword/`), pero **no quedó lo bastante bueno para ser el detector principal**. Con voces de prueba que el modelo nunca oyó reconoce "Jarvis" **57–65 % de las veces**, y con 10,7 h de audio de prueba (conversaciones, música, TV) se activa sola **8 a 26 veces por hora** (con sensibilidad 0,9 y 0,5). La meta de la receta oficial es <0,5 por hora. Por eso **sigue por defecto el detector de antes** ("Jarvis o Hey Jarvis" con Whisper), y el modelo entrenado queda como opción para experimentar. Mejorarlo pide grabaciones reales de tu voz y muchas más frases en español como "negativos"; el script se puede volver a correr con `python entrenar_wakeword.py --pasos 2` tras ajustar las voces.
- **Límites honestos:** se entrenó con voces sintéticas, no con la tuya. Si no te reconoce bien, baja `"umbral_wake_propio"` o vuelve a "Jarvis o Hey Jarvis". Con este modelo, di "Jarvis", espera el pitido y luego la orden (no entiende "Jarvis, abre Spotify" de corrido como el detector con Whisper).
- Por qué no el cuaderno oficial tal cual: usa `piper-sample-generator` (pensado para Linux, solo con voces en inglés) y librerías que no instalan en Windows con Python 3.13. `entrenar_wakeword.py` sigue los mismos pasos (voces sintéticas, aumentos, negativos ACAV100M, misma red y mismas características) con herramientas que sí funcionan en Windows.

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
| `activacion` | `"ambos"`, `"espanol"` (solo "Jarvis"), `"hey_jarvis"` o `"entrenado"` (modelo propio). |
| `umbral_wake_propio` | Sensibilidad del modelo entrenado (vacío = la que sugirió el entrenamiento). |
| `motor_voz`, `voz_kokoro` | `"piper"` o `"kokoro"` (voz natural) y cuál voz: `em_alex`, `ef_dora`, `em_santa`. |
| `movil`, `movil_puerto`, `movil_voz_en_pc` | Jarvis en el celular (puerto 8765) y si el PC también habla. |
| `camara`, `camara_indice`, `camara_ausencia_min`, `camara_silenciar_pc`, `camara_saludar` | Cámara de presencia (apagada por defecto). |
| `microfono`, `umbral_wake`, `barge_in` | Micrófono y sensibilidad. |
| `voz_piper`, `velocidad_voz`, `voz_activa` | La voz. |
| `modelo_whisper`, `whisper_dispositivo` | El oído (`auto` / `cuda` / `cpu`). |
| `control_pc`, `control_pc_max_pasos` | El control del mouse y el teclado. |

## Problemas comunes
- **No me escucha:** abre *Diagnóstico.bat* y habla durante la prueba. Si el pico de sonido sale en 0, revisa el mute del micrófono. Algunos audífonos con supresión de ruido entregan silencio total cuando nadie habla; eso es normal.
- **La ventana no abre:** revisa `jarvis_log.txt`.
- **La primera respuesta o la primera vez que mira la pantalla tarda:** está cargando el modelo en la tarjeta de video. Las siguientes son rápidas.
- **"Una directiva de Control de aplicaciones bloqueó este archivo":** es *Smart App Control* de Windows 11, que bloquea versiones muy nuevas de algunas librerías. Jarvis fija versiones conocidas en `requirements.txt` (por ejemplo `pandas==2.2.3`); **no desactives esa protección**.
- **Va muy lento:** sin tarjeta NVIDIA todo corre en el procesador. En `config.json` puedes usar un modelo más pequeño (`"modelo_llm": "qwen3:1.7b"`).

## Arquitectura
```
 micrófono → "Jarvis" (Whisper) / "Hey Jarvis" (openWakeWord) → faster-whisper
                                              │
 interfaz (pywebview) ◄─ eventos ─ Núcleo ────┤
                                              ▼
            Ollama (qwen3) + herramientas + MCP ──► Piper o Kokoro (voz)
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
| `control_pc.py` | Control de cualquier programa: elementos de UI Automation numerados + visión |
| `ventas.py` · `whatsapp.py` | Catálogo, clientes, ventas, deudas, facturas PNG y WhatsApp |
| `extras.py` · `voz_propia.py` | Leer en voz alta, Pomodoro, resumir YouTube y "solo mi voz" |
| `analisis.py` · `excel.py` | Análisis de datos (intérprete de Python) y Excel |
| `correo.py` · `imagenes.py` + `imagen_worker.py` | Correos (borrador o envío) y creación de imágenes |
| `agenda.py` · `clima.py` | Agenda en disco con fechas en español, notificaciones, tareas repetitivas, clima y resumen del día |
| `tareas.py` · `abrir_si_cerrado.pyw` | Tareas programadas, respaldos y apertura desde el Programador de tareas de Windows |
| `segundo_plano.py` | Encargos largos en segundo plano: investigar y escribir informes con fuentes |
| `proactivo.py` | Jarvis proactivo: vigilancias en segundo plano y sugerencias por su cuenta |
| `estudio.py` | Revisión de parecido, tarjetas de sustentación y foto del cuaderno a Word |
| `zotero.py` | Referencias de Zotero (solo lectura) en APA/IEEE/Vancouver |
| `diario.py` | Diario de Jarvis: lo que hiciste cada día |
| `movil.py` · `ui/movil.html` · `movil_firewall.ps1` | Jarvis en el celular (HTTPS en la red de la casa, con PIN) |
| `correo_lectura.py` | Leer correo (Outlook / IMAP) y calendario (Outlook / iCal), solo lectura |
| `voz_natural.py` | Voz natural con Kokoro |
| `camara.py` | Cámara: presencia y "mira lo que te muestro" |
| `traductor.py` · `ui/subtitulos.html` | Traductor en vivo del audio del PC |
| `entrenar_wakeword.py` | Entrena el modelo "Jarvis" en español (openWakeWord) |
| `juegos.py` · `atajo.py` · `rutinas.py` | Modo juego automático, atajo global y rutinas + portapapeles |
| `modo_servidor.ps1` | Prestar el cerebro de este PC a otros de la casa |
| `memoria.py` · `documentos.py` · `vision.py` · `mcp_cliente.py` | Memoria, biblioteca de documentos (búsqueda mixta, citas, vigilancia de la carpeta), visión y MCP |
| `instalar.ps1` / `Instalar.bat` | Instalador |

**Agregar una herramienta nueva:** escribe una función y ponle encima `@herramienta("descripción", parametro=("string", "qué es", True))`. Jarvis la usará solo.

## Créditos e ideas
- [chuchote](https://pypi.org/project/chuchote/) (MIT): interrumpir con la palabra de activación y el diagnóstico.
- [isair/jarvis](https://github.com/isair/jarvis): ocultar datos sensibles antes de guardar.
- [PanPenek/JarvisAi](https://github.com/PanPenek/JarvisAi) (MIT): resumen de conversaciones e interfaz estilo reactor.
- [ethanplusai/jarvis](https://github.com/ethanplusai/jarvis) (licencia propia, uso no comercial): barrera de contaminación y "los resultados son datos, no órdenes". Solo ideas, sin copiar código.
- [adewaskar/jarvis](https://github.com/adewaskar/jarvis) (MIT): rutas de credenciales bloqueadas y cambiar la interfaz por voz.
- [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) (Apache 2.0) vía [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) (MIT): la voz natural.
- [openWakeWord](https://github.com/dscripka/openWakeWord) (Apache 2.0): detector de activación y receta de entrenamiento. Los datos de entrenamiento (características ACAV100M) son **CC BY-NC-SA 4.0**, así que el modelo "Jarvis" que entrenes es para **uso personal, no comercial**.
- [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) (MIT) de OpenCV: detector de rostros de la cámara.
- Respuestas de sala del [MIT](https://mcdermottlab.mit.edu/Reverb/IR_Survey.html) y voces [Piper](https://huggingface.co/rhasspy/piper-voices) en español para el entrenamiento.
