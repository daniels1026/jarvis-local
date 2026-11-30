"""
Cliente MCP de JARVIS: conecta servidores MCP (GitHub, Spotify, Home Assistant, fetch...)
y convierte sus herramientas en herramientas de JARVIS.

Los servidores se configuran en  mcp.json  (ver README). Cada uno puede ser:
  - local (stdio):   "comando": "...", "args": [...], "env": {...}
  - remoto (HTTP):   "url": "https://...", "headers": {...}

Seguridad: las herramientas que modifican cosas (crear, borrar, enviar, push...) piden
confirmación antes de ejecutarse, igual que los comandos de PowerShell.
"""

import asyncio
import json
import os
import re
import sys
import threading
from contextlib import AsyncExitStack

BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PLANTILLA = os.path.join(BASE, "mcp.json")       # se sube a GitHub, sin secretos
CONFIG_LOCAL = os.path.join(BASE, "mcp.local.json")     # TU configuración con tokens (no se sube)
MAX_HERRAMIENTAS_POR_SERVIDOR = 25     # un modelo de 8B se confunde con demasiadas herramientas
TIMEOUT_LLAMADA = 60

# verbos que indican que la herramienta CAMBIA algo -> pedir confirmación
_ESCRITURA = re.compile(r"(create|delete|remove|update|write|push|merge|send|post|edit|move|fork|close|"
                        r"commit|upload|rename|transfer|assign|archive|turn_off|shutdown|lock|unlock|"
                        r"crear|borrar|eliminar|enviar|publicar)", re.I)


class ClienteMCP:
    def __init__(self, herramientas_mod, avisar=print, confirmar=lambda t: False):
        self.h = herramientas_mod
        self.avisar = avisar
        self.confirmar = confirmar
        self.sesiones = {}          # servidor -> ClientSession
        self.estado = {}            # servidor -> texto de estado
        self._loop = asyncio.new_event_loop()
        self._pila = None
        self._hilo = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._hilo.start()

    # ---------------- configuración ----------------
    @staticmethod
    def leer_config():
        """Usa mcp.local.json (con tus tokens). Si no existe, lo crea copiando la plantilla mcp.json."""
        if not os.path.exists(CONFIG_LOCAL) and os.path.exists(CONFIG_PLANTILLA):
            import shutil
            shutil.copy2(CONFIG_PLANTILLA, CONFIG_LOCAL)
        ruta = CONFIG_LOCAL if os.path.exists(CONFIG_LOCAL) else CONFIG_PLANTILLA
        if not os.path.exists(ruta):
            return {}
        with open(ruta, encoding="utf-8") as f:
            servidores = json.load(f).get("servidores", {})
        # un servidor con datos sin rellenar no se intenta conectar
        for nombre, cfg in servidores.items():
            if cfg.get("activo") and "PEGA_AQUI" in json.dumps(cfg):
                print(f"  [mcp] {nombre}: falta poner tu token/clave en mcp.local.json")
                cfg["activo"] = False
        return servidores

    # ---------------- conexión ----------------
    def conectar_todo(self, timeout=60):
        """Conecta los servidores activos y registra sus herramientas. Devuelve {servidor: estado}."""
        fut = asyncio.run_coroutine_threadsafe(self._conectar_todo(), self._loop)
        try:
            fut.result(timeout=timeout)
        except Exception as e:
            print(f"  [mcp] {e}")
        return dict(self.estado)

    async def _conectar_todo(self):
        self._pila = AsyncExitStack()
        for nombre, cfg in self.leer_config().items():
            if not cfg.get("activo"):
                continue
            try:
                await asyncio.wait_for(self._conectar(nombre, cfg), timeout=40)
            except Exception as e:
                self.estado[nombre] = f"error: {str(e)[:150] or type(e).__name__}"
                print(f"  [mcp] {nombre}: no conectó ({self.estado[nombre]})")

    async def _conectar(self, nombre, cfg):
        from mcp import ClientSession, StdioServerParameters
        if cfg.get("url"):
            from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client
            cliente_http = create_mcp_http_client(headers=cfg.get("headers") or {})
            streams = await self._pila.enter_async_context(
                streamable_http_client(cfg["url"], http_client=cliente_http))
        else:
            from mcp.client.stdio import stdio_client
            comando = cfg["comando"]
            if not os.path.isabs(comando) and os.path.exists(os.path.join(BASE, comando)):
                comando = os.path.join(BASE, comando)
            params = StdioServerParameters(command=comando, args=cfg.get("args", []),
                                           env={**os.environ, **(cfg.get("env") or {})})
            log = open(os.path.join(BASE, "mcp_log.txt"), "a", encoding="utf-8")
            streams = await self._pila.enter_async_context(stdio_client(params, errlog=log))
        lectura, escritura = streams[0], streams[1]
        sesion = await self._pila.enter_async_context(ClientSession(lectura, escritura))
        await sesion.initialize()
        herramientas = (await sesion.list_tools()).tools
        permitidas = cfg.get("herramientas")          # lista blanca opcional
        if permitidas:
            herramientas = [t for t in herramientas if t.name in permitidas]
        herramientas = herramientas[:MAX_HERRAMIENTAS_POR_SERVIDOR]
        self.sesiones[nombre] = sesion
        for t in herramientas:
            self._registrar(nombre, cfg, t)
        self.estado[nombre] = f"conectado, {len(herramientas)} herramientas"
        print(f"  [mcp] {nombre}: {self.estado[nombre]}")

    def _registrar(self, servidor, cfg, t):
        nombre_j = re.sub(r"[^A-Za-z0-9_]", "_", f"{servidor}__{t.name}")[:60]
        ann = t.annotations
        solo_lectura = bool(ann and getattr(ann, "read_only_hint", None))
        destructiva = bool(ann and getattr(ann, "destructive_hint", None))
        politica = cfg.get("confirmar", "escritura")      # "escritura" | "siempre" | "nunca"
        pedir = (politica == "siempre" or
                 (politica == "escritura" and not solo_lectura and (destructiva or _ESCRITURA.search(t.name))))
        esquema = dict(t.input_schema or {"type": "object", "properties": {}})
        esquema.setdefault("type", "object")
        esquema.setdefault("properties", {})
        descripcion = f"[{cfg.get('etiqueta', servidor)}] {(t.description or t.name).strip()[:400]}"

        fijos = cfg.get("argumentos_fijos", {}).get(t.name, {})

        def llamar(**args):
            args = {**args, **fijos}       # valores que el modelo no debe cambiar (ej. leer páginas completas)
            if pedir and not self.confirmar(
                    f"Jarvis quiere usar '{t.name}' de {servidor} con:\n\n"
                    f"{json.dumps(args, ensure_ascii=False, indent=2)[:800]}\n\n¿Lo permite?"):
                return "El usuario NO autorizó esta acción. No insistas."
            return self.llamar(servidor, t.name, args)

        self.h.registrar_externa(nombre_j, descripcion, esquema, llamar)

    # ---------------- llamadas ----------------
    def llamar(self, servidor, herramienta, args):
        sesion = self.sesiones.get(servidor)
        if not sesion:
            return f"El servidor MCP '{servidor}' no está conectado."
        fut = asyncio.run_coroutine_threadsafe(sesion.call_tool(herramienta, args), self._loop)
        try:
            r = fut.result(timeout=TIMEOUT_LLAMADA)
        except TimeoutError:
            return f"'{herramienta}' tardó más de {TIMEOUT_LLAMADA} s."
        partes = []
        for c in getattr(r, "content", None) or []:
            if getattr(c, "type", "") == "text":
                partes.append(c.text)
            else:
                partes.append(f"[{getattr(c, 'type', 'contenido')}]")
        texto = "\n".join(partes).strip() or json.dumps(getattr(r, "structured_content", None) or {},
                                                        ensure_ascii=False)
        if getattr(r, "is_error", False):
            texto = "Error del servidor: " + texto
        texto = _limpiar_markdown(texto)
        return texto[:5000] + ("\n...(truncado)" if len(texto) > 5000 else "")

    def cerrar(self):
        if self._pila:
            try:
                asyncio.run_coroutine_threadsafe(self._pila.aclose(), self._loop).result(timeout=5)
            except Exception:
                pass


def _limpiar_markdown(t):
    """Quita el ruido que confunde a un modelo pequeño: URLs de enlaces, imágenes, tablas vacías."""
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", t)                            # imágenes
    t = re.sub(r"\[\[\d+\]\]\([^)]*\)", "", t)                            # citas tipo [[1]](#cite_note-1)
    t = re.sub(r"\[editar[^\]]*\]", "", t)                                # [editar datos en Wikidata]
    t = re.sub(r"\[([^\]]*)\]\((?:[^()]|\([^()]*\))*\)", r"\1", t)        # [texto](url "título") -> texto
    t = re.sub(r"^\s*\|?[\s|:-]*\|[\s|:-]*$", "", t, flags=re.M)          # separadores de tabla
    t = re.sub(r"\|\s*\|+", "|", t)                                      # celdas vacías
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()
