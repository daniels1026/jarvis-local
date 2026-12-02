"""Lo usa el Programador de tareas de Windows (tareas programadas de Jarvis): abre Jarvis solo si no está abierto."""
import os
import subprocess
import sys

import psutil

BASE = os.path.dirname(os.path.abspath(__file__))


def abierto():
    for p in psutil.process_iter(["name", "cmdline"]):
        try:
            if (p.info["name"] or "").lower().startswith("python") and \
                    any(a.lower().endswith("interfaz.py") for a in (p.info["cmdline"] or [])):
                return True
        except (psutil.Error, TypeError):
            continue
    return False


if __name__ == "__main__" and not abierto():
    subprocess.Popen([sys.executable, os.path.join(BASE, "interfaz.py")], cwd=BASE)
