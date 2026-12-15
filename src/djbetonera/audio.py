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


def cargar(ruta: Path | str, sr: int = SR, mono: bool = False) -> np.ndarray:
    """Devuelve el audio como float32 con forma (canales, muestras)."""
    canales = 1 if mono else 2
    cmd = [_ffmpeg(), "-v", "error", "-nostdin", "-i", str(ruta), "-vn",
           "-f", "f32le", "-acodec", "pcm_f32le", "-ac", str(canales), "-ar", str(sr), "-"]
    r = subprocess.run(cmd, capture_output=True, creationflags=_SIN_VENTANA)  # noqa: S603
    if r.returncode != 0 or not r.stdout:
        detalle = r.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] or ["sin detalle"]
        raise OSError(f"No se pudo leer el audio '{Path(ruta).name}': {detalle[0]}")
    datos = np.frombuffer(r.stdout, dtype=np.float32)
    return datos.reshape(-1, canales).T.copy()


def guardar(audio: np.ndarray, ruta: Path | str, formato: str, sr: int = SR) -> Path:
    """Guarda (canales, muestras) float32 como MP3 320 / FLAC / WAV."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    codecs = {
        "MP3": ["-c:a", "libmp3lame", "-b:a", "320k"],
        "FLAC": ["-c:a", "flac", "-sample_fmt", "s32"],
        "WAV": ["-c:a", "pcm_s24le"],
    }
    datos = np.ascontiguousarray(np.clip(audio, -1.0, 1.0).T.astype(np.float32))
    cmd = [_ffmpeg(), "-v", "error", "-nostdin", "-y", "-f", "f32le", "-ar", str(sr),
           "-ac", str(audio.shape[0]), "-i", "-", *codecs[formato], str(ruta)]
    r = subprocess.run(cmd, input=datos.tobytes(), capture_output=True,  # noqa: S603
                       creationflags=_SIN_VENTANA)
    if r.returncode != 0:
        raise OSError("No se pudo guardar el archivo: " + r.stderr.decode("utf-8", "replace")[-300:])
    return ruta
