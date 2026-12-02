"""
Modo juego automático: cuando detecta un juego abierto, JARVIS
  - saca su cerebro (Ollama) de la tarjeta de video y de la RAM, para no bajar los FPS,
  - deja de escuchar el micrófono (se le puede hablar con el atajo Ctrl+Alt+J o escribiendo),
  - y al cerrar el juego vuelve a la normalidad.
"""

import os
import threading
import time

import psutil
import requests

import config
import herramientas as H
from config import CFG

# ejecutables de juegos conocidos (en minúsculas)
CONOCIDOS = {
    "valorant-win64-shipping.exe": "Valorant", "leagueoflegends.exe": "League of Legends", "cs2.exe": "Counter-Strike 2",
    "fortniteclient-win64-shipping.exe": "Fortnite", "r5apex.exe": "Apex Legends", "gta5.exe": "GTA V",
    "gta5_enhanced.exe": "GTA V", "rdr2.exe": "Red Dead Redemption 2", "cyberpunk2077.exe": "Cyberpunk 2077",
    "eldenring.exe": "Elden Ring", "overwatch.exe": "Overwatch", "dota2.exe": "Dota 2", "rocketleague.exe": "Rocket League",
    "minecraft.windows.exe": "Minecraft", "robloxplayerbeta.exe": "Roblox", "daysgone.exe": "Days Gone",
    "stateofdecay2-win64-shipping.exe": "State of Decay 2", "cod.exe": "Call of Duty", "fifa23.exe": "FIFA",
    "fc25.exe": "EA FC", "fc26.exe": "EA FC", "pubg-win64-shipping.exe": "PUBG", "rainbowsix.exe": "Rainbow Six",
    "destiny2.exe": "Destiny 2", "witcher3.exe": "The Witcher 3", "hogwartslegacy.exe": "Hogwarts Legacy",
    "marvel-win64-shipping.exe": "Marvel Rivals", "deadlock.exe": "Deadlock",
}
# carpetas donde viven los juegos (y lo que NO es juego dentro de ellas)
CARPETAS = ("\\steamapps\\common\\", "\\epic games\\", "\\riot games\\valorant\\", "\\riot games\\league of legends\\game",
            "\\xboxgames\\", "\\ea games\\", "\\ubisoft game launcher\\games\\", "\\battle.net\\")
NO_JUEGO = ("launcher", "crashhandler", "crashreport", "unitycrashhandler", "easyanticheat", "beservice", "vgc",
            "riotclient", "steamwebhelper", "steamservice", "redist", "vcredist", "dxsetup", "uninstall", "setup",
            "epicwebhelper", "updater", "overlay")

ESTADO = {"juego": None}


def _detectar():
    extra = {e.lower() for e in CFG.get("juegos_extra", [])}
    for p in psutil.process_iter(["name", "exe"]):
        try:
            nombre = (p.info["name"] or "").lower()
            if nombre in CONOCIDOS:
                return CONOCIDOS[nombre]
            if nombre in extra:
                return nombre.replace(".exe", "")
            ruta = (p.info["exe"] or "").lower()
            if ruta and any(c in ruta for c in CARPETAS) and not any(n in nombre for n in NO_JUEGO):
                # nombre del juego = carpeta dentro de "common", "Epic Games", etc.
                for c in CARPETAS:
                    if c in ruta:
                        resto = ruta.split(c, 1)[1]
                        carpeta = resto.split("\\", 1)[0] if "\\" in resto else nombre.replace(".exe", "")
                        return carpeta.strip().title() or nombre.replace(".exe", "")
        except (psutil.Error, OSError):
            continue
    return None


def liberar_gpu():
    """Descarga los modelos de Ollama de la tarjeta de video y la RAM (solo si corren en este PC)."""
    if CFG.get("modo_cliente"):
        return 0
    try:
        cargados = requests.get(config.ollama("/api/ps"), timeout=5).json().get("models", [])
        for m in cargados:
            requests.post(config.ollama("/api/generate"), json={"model": m["name"], "keep_alive": 0}, timeout=30)
        return len(cargados)
    except Exception:
        return 0


_reunion = {"activa": False, "mic_antes": True, "nucleo": None, "oido": None}


def reunion(activar):
    """Modo reunión / bajo consumo (idea de isair/jarvis): para clases, llamadas o juegos que no detecta.
    Deja de escuchar, se calla y libera la tarjeta de video. Se le sigue pudiendo escribir o usar Ctrl+Alt+J."""
    n, o = _reunion["nucleo"], _reunion["oido"]
    if n is None:
        return "El modo reunión no está disponible todavía."
    if activar and not _reunion["activa"]:
        _reunion.update(activa=True, mic_antes=o.activo)
        H.MODO["juego"] = True                  # mismo efecto que el modo juego: modelos fuera de la GPU, encargos en pausa
        o.activo = False
        n.voz.detener()
        threading.Thread(target=liberar_gpu, daemon=True).start()
        H._emitir("modo_juego", activo=True, juego="reunión")
        n.entradas.put(("refrescar", None))
        return "Modo reunión activado: dejé de escuchar y liberé la tarjeta de video. Escríbeme o usa Ctrl+Alt+J."
    if not activar and _reunion["activa"]:
        _reunion["activa"] = False
        H.MODO["juego"] = bool(ESTADO["juego"])
        o.activo = _reunion["mic_antes"]
        H._emitir("modo_juego", activo=bool(ESTADO["juego"]), juego=ESTADO["juego"] or "")
        n.entradas.put(("refrescar", None))
        threading.Thread(target=n.cerebro.precargar, daemon=True).start()
        return "Modo reunión desactivado: vuelvo a escucharte."
    return "El modo reunión ya estaba " + ("activado." if activar else "desactivado.")


@H.herramienta("Activa o desactiva el modo reunión / bajo consumo: Jarvis deja de escuchar el micrófono y libera la "
               "tarjeta de video (para clases, llamadas, reuniones o juegos pesados).",
               activar=("boolean", "true para activar, false para desactivar", True))
def modo_reunion(activar=True):
    return reunion(not (activar is False or str(activar).lower() in ("false", "no", "0")))


def iniciar(nucleo, oido_cls):
    _reunion.update(nucleo=nucleo, oido=oido_cls)
    """Hilo que vigila si hay un juego abierto (cada 10 s)."""
    if not CFG.get("modo_juego", True):
        return

    def bucle():
        mic_antes = True
        while True:
            time.sleep(10)
            try:
                juego = _detectar()
            except Exception:
                juego = None
            if juego and not ESTADO["juego"]:
                ESTADO["juego"] = juego
                H.MODO["juego"] = True
                mic_antes = oido_cls.activo
                oido_cls.activo = False                 # no escuchar mientras juegas
                nucleo.voz.detener()
                n = liberar_gpu()
                print(f"\n  [modo juego: {juego}; modelos liberados: {n}]")
                H._emitir("modo_juego", activo=True, juego=juego)
                H._emitir("sistema", texto=f"🎮 Modo juego ({juego}): liberé la tarjeta de video y dejé de escuchar. "
                                           "Para hablarme usa Ctrl+Alt+J o escríbeme.")
                nucleo.entradas.put(("refrescar", None))
            elif not juego and ESTADO["juego"]:
                print(f"\n  [modo juego terminado: {ESTADO['juego']}]")
                ESTADO["juego"] = None
                H.MODO["juego"] = _reunion["activa"]
                oido_cls.activo = mic_antes
                H._emitir("modo_juego", activo=False)
                H._emitir("sistema", texto="Modo juego terminado: vuelvo a escucharte.")
                nucleo.entradas.put(("refrescar", None))
                threading.Thread(target=nucleo.cerebro.precargar, daemon=True).start()

    threading.Thread(target=bucle, daemon=True, name="modo_juego").start()
