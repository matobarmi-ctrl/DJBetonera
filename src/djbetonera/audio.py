"""Lectura y escritura de audio con FFmpeg (abre cualquier formato: opus, m4a, mp3…)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np

from . import config

SR = 44100  # frecuencia de muestreo interna de toda la app

_SIN_VENTANA = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW


def _ffmpeg() -> str:
    config.preparar_entorno()
    return config.buscar_binario("ffmpeg") or "ffmpeg"


def _ffprobe() -> str | None:
    config.preparar_entorno()
    return config.buscar_binario("ffprobe")


def duracion(ruta: Path | str) -> float:
    """Duración en segundos SIN decodificar el archivo (rápido aunque dure una hora)."""
    ruta = Path(ruta)
    sonda = _ffprobe()
    if sonda:
        r = subprocess.run([sonda, "-v", "error", "-show_entries", "format=duration", "-of",  # noqa: S603
                            "default=noprint_wrappers=1:nokey=1", str(ruta)],
                           capture_output=True, creationflags=_SIN_VENTANA)
        try:
            return float(r.stdout.decode().strip())
        except ValueError:
            pass
    try:
        import soundfile as sf

        return float(sf.info(str(ruta)).duration)
    except Exception:  # noqa: BLE001
        return cargar(ruta, sr=8000, mono=True).shape[1] / 8000


def _comando_decodificar(ruta, sr: int, canales: int, inicio: float, largo: float | None) -> list[str]:
    cmd = [_ffmpeg(), "-v", "error", "-nostdin"]
    if inicio > 0:
        cmd += ["-ss", f"{inicio:.6f}"]  # antes de -i: salto rápido y exacto en audio
    cmd += ["-i", str(ruta), "-vn"]
    if largo is not None:
        cmd += ["-t", f"{largo:.6f}"]
    return cmd + ["-f", "f32le", "-acodec", "pcm_f32le", "-ac", str(canales), "-ar", str(sr), "-"]


def leer_por_bloques(ruta: Path | str, inicio: float = 0.0, bloque: int = SR * 20, sr: int = SR,
                     canales: int = 2):
    """Entrega el audio de a trozos de `bloque` muestras: la memoria no depende del largo del archivo."""
    proc = subprocess.Popen(_comando_decodificar(ruta, sr, canales, inicio, None),  # noqa: S603
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=_SIN_VENTANA)
    tam = bloque * canales * 4
    try:
        while True:
            crudo = proc.stdout.read(tam)
            if not crudo:
                break
            n = len(crudo) // (4 * canales)
            datos = np.frombuffer(crudo[: n * 4 * canales], dtype=np.float32)
            yield datos.reshape(-1, canales).T
    finally:
        proc.stdout.close()
        proc.kill()
        proc.wait()


def cargar(ruta: Path | str, sr: int = SR, mono: bool = False, inicio: float = 0.0,
           largo: float | None = None) -> np.ndarray:
    """Devuelve el audio como float32 con forma (canales, muestras). Con `inicio`/`largo`
    se lee solo un tramo (útil para archivos muy largos)."""
    canales = 1 if mono else 2
    cmd = _comando_decodificar(ruta, sr, canales, inicio, largo)
    r = subprocess.run(cmd, capture_output=True, creationflags=_SIN_VENTANA)  # noqa: S603
    if r.returncode != 0 or not r.stdout:
        detalle = r.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] or ["sin detalle"]
        raise OSError(f"No se pudo leer el audio '{Path(ruta).name}': {detalle[0]}")
    datos = np.frombuffer(r.stdout, dtype=np.float32)
    return datos.reshape(-1, canales).T.copy()


_CODECS = {
    "MP3": ["-c:a", "libmp3lame", "-b:a", "320k"],
    "FLAC": ["-c:a", "flac", "-sample_fmt", "s32"],
    "WAV": ["-c:a", "pcm_s24le"],
}


class EscritorPorBloques:
    """Guarda audio de a trozos (sin juntar la mezcla entera en memoria).

        with EscritorPorBloques(ruta, "MP3") as f:
            f.escribir(trozo)  # (2, n) float32
    """

    def __init__(self, ruta: Path | str, formato: str, canales: int = 2, sr: int = SR):
        self.ruta = Path(ruta)
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        cmd = [_ffmpeg(), "-v", "error", "-nostdin", "-y", "-f", "f32le", "-ar", str(sr),
               "-ac", str(canales), "-i", "-", *_CODECS[formato], str(self.ruta)]
        self._p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE,  # noqa: S603
                                   creationflags=_SIN_VENTANA)

    def escribir(self, trozo: np.ndarray) -> None:
        datos = np.ascontiguousarray(np.clip(trozo, -1.0, 1.0).T.astype(np.float32, copy=False))
        try:
            self._p.stdin.write(datos.tobytes())
        except (BrokenPipeError, OSError):
            self.cerrar()  # lanza el error de FFmpeg

    def cerrar(self) -> Path:
        if self._p.stdin and not self._p.stdin.closed:
            try:
                self._p.stdin.close()
            except OSError:
                pass
        error = self._p.stderr.read() if self._p.stderr else b""
        if self._p.wait() != 0:
            raise OSError("No se pudo guardar el archivo: " + error.decode("utf-8", "replace")[-300:])
        return self.ruta

    def __enter__(self):
        return self

    def __exit__(self, tipo, *_):
        if tipo is None:
            self.cerrar()
        else:
            self._p.kill()
            self._p.wait()
            try:
                self.ruta.unlink()
            except OSError:
                pass
        return False


def guardar(audio: np.ndarray, ruta: Path | str, formato: str, sr: int = SR) -> Path:
    """Guarda (canales, muestras) float32 como MP3 320 / FLAC / WAV."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    codecs = _CODECS
    datos = np.ascontiguousarray(np.clip(audio, -1.0, 1.0).T.astype(np.float32))
    cmd = [_ffmpeg(), "-v", "error", "-nostdin", "-y", "-f", "f32le", "-ar", str(sr),
           "-ac", str(audio.shape[0]), "-i", "-", *codecs[formato], str(ruta)]
    r = subprocess.run(cmd, input=datos.tobytes(), capture_output=True,  # noqa: S603
                       creationflags=_SIN_VENTANA)
    if r.returncode != 0:
        raise OSError("No se pudo guardar el archivo: " + r.stderr.decode("utf-8", "replace")[-300:])
    return ruta
