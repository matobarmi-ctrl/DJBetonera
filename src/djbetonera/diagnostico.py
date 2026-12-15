"""Autodiagnóstico: `DJBetonera.exe --diagnostico`.

Comprueba que todas las piezas estén presentes y hace una separación corta de
prueba. Escribe un informe en la carpeta de datos de la app y termina con
código 0 si todo funciona. Se usa en la compilación automática (GitHub
Actions) y sirve para soporte remoto.
"""

from __future__ import annotations

import platform
import tempfile
import time
import traceback
from pathlib import Path

from . import __version__, config


def ejecutar() -> int:
    lineas: list[str] = [f"DJ Betonera {__version__} · {platform.platform()} · Python {platform.python_version()}"]
    ok = True

    def revisar(nombre: str, funcion) -> None:
        nonlocal ok
        try:
            detalle = funcion()
            lineas.append(f"[OK]    {nombre}: {detalle}")
        except Exception as e:  # noqa: BLE001
            ok = False
            lineas.append(f"[FALLA] {nombre}: {e!r}")
            lineas.append(traceback.format_exc())

    def _ytdlp():
        import yt_dlp
        import yt_dlp_ejs  # noqa: F401

        return yt_dlp.version.__version__

    def _binario(nombre):
        ruta = config.buscar_binario(nombre)
        if not ruta:
            raise FileNotFoundError(f"no se encontró {nombre}")
        return ruta

    def _modelos():
        carpeta = config.carpeta_modelos()
        nombres = sorted(p.name for p in carpeta.iterdir())
        return f"{carpeta} ({len(nombres)} archivos)"

    def _separacion():
        import numpy as np
        import soundfile as sf

        from .separador import TareaSeparacion

        with tempfile.TemporaryDirectory() as tmp:
            sr = 44100
            t = np.arange(sr * 4) / sr
            señal = 0.3 * np.sin(2 * np.pi * 110 * t) + 0.2 * np.sin(2 * np.pi * 440 * t)
            entrada = Path(tmp) / "prueba.wav"
            sf.write(entrada, np.stack([señal, señal], 1), sr)
            inicio = time.monotonic()
            tarea = TareaSeparacion(entrada, "voz_rapido", Path(tmp) / "salida", "FLAC")
            tarea.iniciar()
            fin = tarea.esperar()
            if fin.tipo != "listo":
                raise RuntimeError(f"{fin.mensaje} {fin.archivos}")
            return f"{len(fin.archivos)} pistas en {time.monotonic() - inicio:.0f}s"

    revisar("yt-dlp", _ytdlp)
    revisar("FFmpeg", lambda: _binario("ffmpeg"))
    revisar("Deno", lambda: _binario("deno"))
    revisar("Modelos", _modelos)
    revisar("Separación de prueba", _separacion)

    informe = "\n".join(lineas) + f"\n\nRESULTADO: {'TODO BIEN' if ok else 'HAY PROBLEMAS'}\n"
    destino = config.carpeta_datos_app() / "diagnostico.txt"
    destino.write_text(informe, encoding="utf-8")
    print(informe)
    return 0 if ok else 1
