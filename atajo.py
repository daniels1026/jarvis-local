"""
Atajo de teclado global (por defecto Ctrl+Alt+J): hablarle a JARVIS desde cualquier programa o juego,
sin buscar su ventana. Funciona aunque el micrófono esté silenciado o en modo juego.
"""

import ctypes
import threading
from ctypes import wintypes

MODS = {"ctrl": 0x0002, "control": 0x0002, "alt": 0x0001, "shift": 0x0004, "win": 0x0008}
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
TECLAS = {"espacio": 0x20, "space": 0x20, "enter": 0x0D, **{f"f{i}": 0x6F + i for i in range(1, 13)}}


def _parsear(combo):
    mods, vk = 0, None
    for parte in combo.lower().replace(" ", "").split("+"):
        if parte in MODS:
            mods |= MODS[parte]
        elif parte in TECLAS:
            vk = TECLAS[parte]
        elif len(parte) == 1 and parte.isalnum():
            vk = ord(parte.upper())
    return mods, vk


def iniciar(combo, al_pulsar, avisar=print, ident=1, para="hablarme desde cualquier programa"):
    """Registra el atajo en un hilo propio (RegisterHotKey necesita su propio bucle de mensajes)."""
    mods, vk = _parsear(combo or "ctrl+alt+j")
    if not vk:
        avisar(f"Atajo no válido: {combo}")
        return

    def bucle():
        u32 = ctypes.windll.user32
        if not u32.RegisterHotKey(None, ident, mods | MOD_NOREPEAT, vk):
            print(f"  [!] No pude registrar el atajo {combo}: otro programa ya lo usa. Cámbialo en config.json (atajo).")
            return
        print(f"  Atajo global: {combo.upper()} para {para}")
        msg = wintypes.MSG()
        while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            if msg.message == WM_HOTKEY:
                try:
                    al_pulsar()
                except Exception as e:
                    print(f"  [atajo] {e}")

    threading.Thread(target=bucle, daemon=True, name=f"atajo-{ident}").start()
