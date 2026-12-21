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

    def _mezcla():
        import numpy as np

        from . import analisis, audio
        from . import mezclador as mz

        with tempfile.TemporaryDirectory() as tmp:
            elementos = []
            for bpm in (100, 125):
                beat = 60 / bpm
                n = int(40 * beat * audio.SR)
                y = np.zeros(n, np.float32)
                t = np.arange(int(0.2 * audio.SR)) / audio.SR
                golpe = (np.sin(2 * np.pi * 60 * t) * np.exp(-t / 0.05)).astype(np.float32)
                for k in range(40):
                    i = int(k * beat * audio.SR)
                    y[i:i + len(golpe)] += golpe[: n - i] * (1.0 if k % 4 == 0 else 0.6)
                ruta = Path(tmp) / f"{bpm}.flac"
                audio.guardar(np.stack([y, y]) * 0.5, ruta, "FLAC")
                a = analisis.analizar(ruta, usar_cache=False)
                elementos.append(mz.Elemento(str(ruta), a.bpm, a.primer_compas, a.duracion))
            detectados = [round(e.bpm, 1) for e in elementos]
            if abs(detectados[0] - 100) > 1 or abs(detectados[1] - 125) > 1:
                raise RuntimeError(f"tempo mal detectado: {detectados}")
            for e in elementos[1:]:
                e.compases_transicion = 2
            mezcla, _ = mz.mezclar(mz.Proyecto(elementos, 112, final_apoteosico=True))
            salida = audio.guardar(mezcla, Path(tmp) / "mezcla.mp3", "MP3")
            return f"tempos {detectados} → 112 BPM, {mezcla.shape[1] / audio.SR:.0f} s, {salida.stat().st_size // 1024} KB"

    def _sonido():
        import sounddevice as sd

        return f"PortAudio {sd.get_portaudio_version()[1]}"

    def _efectos():
        carpeta = config.carpeta_recursos() / "efectos"
        n = len(list(carpeta.rglob("*.flac")))
        if n < 100:
            raise FileNotFoundError(f"solo {n} efectos en {carpeta}")
        return f"{n} efectos"

    def _editor():
        from .editor import armado
        from .editor.motor import Motor, exportar
        from .editor.sesion import Clip, Sesion

        with tempfile.TemporaryDirectory() as tmp:
            s = Sesion.nueva(2, 120)
            bocina = next((config.carpeta_recursos() / "efectos").rglob("Bocina*.flac"))
            s.clips.append(Clip(s.nuevo_id(), s.pistas[1].id, str(bocina), "efecto", 0, 1.0))
            motor = Motor()
            for c in s.clips:
                motor.preparar(c, s.bpm)
            ruta = exportar(s, motor, Path(tmp) / "editor.wav", "WAV")
            assert armado is not None
            return f"exportación del editor OK ({ruta.stat().st_size // 1024} KB)"

    def _proceso_aparte():
        import numpy as np

        from . import audio
        from .editor import servidor as srv

        with tempfile.TemporaryDirectory() as tmp:
            n = audio.SR * 20
            x = np.zeros((2, n), np.float32)
            for i in range(0, n, audio.SR // 2):  # 120 BPM
                x[:, i:i + 300] = 0.8
            ruta = audio.guardar(x, Path(tmp) / "ritmo.flac", "FLAC")
            s = srv.Servidor()
            try:
                a = s.llamar(srv.ANALIZAR, str(ruta))
                largo = s.llamar(srv.PREPARAR, [str(ruta)], a.primer_compas, a.bpm, 128.0, 0,
                                 str(Path(tmp) / "listo.npy"))
            finally:
                s.cerrar()
            return f"proceso de trabajo OK ({a.bpm:.0f} BPM, {largo / audio.SR:.1f} s al tempo)"

    revisar("yt-dlp", _ytdlp)
    revisar("FFmpeg", lambda: _binario("ffmpeg"))
    revisar("Deno", lambda: _binario("deno"))
    revisar("Modelos", _modelos)
    revisar("Separación de prueba", _separacion)
    revisar("Mezcla de prueba", _mezcla)
    revisar("Salida de sonido", _sonido)
    revisar("Biblioteca de efectos", _efectos)
    revisar("Editor multipista", _editor)
    revisar("Proceso de trabajo aparte", _proceso_aparte)

    informe = "\n".join(lineas) + f"\n\nRESULTADO: {'TODO BIEN' if ok else 'HAY PROBLEMAS'}\n"
    destino = config.carpeta_datos_app() / "diagnostico.txt"
    destino.write_text(informe, encoding="utf-8")
    print(informe)
    return 0 if ok else 1
