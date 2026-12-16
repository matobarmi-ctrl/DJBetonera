"""Reproducción en tiempo real con sounddevice (PortAudio, incluido en Windows)."""

from __future__ import annotations

import threading

import numpy as np

from ..audio import SR
from .motor import Entrada, mezclar_bloque, sumar_metronomo


class Reproduccion:
    def __init__(self):
        self._stream = None
        self._entradas: list[Entrada] = []
        self._pos = 0
        self._candado = threading.Lock()
        self.error = ""
        self.metronomo_bpm: float | None = None
        self.volumen = 0.64  # ganancia lineal 0–1
        self.dispositivo: int | None = None  # índice de PortAudio; None = el predeterminado

    @property
    def sonando(self) -> bool:
        return self._stream is not None and self._stream.active

    @property
    def posicion(self) -> int:
        return self._pos

    def actualizar(self, entradas: list[Entrada]) -> None:
        with self._candado:
            self._entradas = entradas

    def mover(self, muestra: int) -> None:
        self._pos = max(0, int(muestra))

    def _callback(self, salida, frames, _tiempo, _estado) -> None:
        with self._candado:
            entradas = self._entradas
        bloque = mezclar_bloque(entradas, self._pos, frames)
        if self.metronomo_bpm:
            sumar_metronomo(bloque, self._pos, self.metronomo_bpm)
        bloque *= np.float32(self.volumen)
        pico = float(np.abs(bloque).max()) if bloque.size else 0.0
        if pico > 0.95:  # protección suave contra saturación al escuchar
            bloque = np.tanh(bloque)
        salida[:] = bloque.T
        self._pos += frames

    def iniciar(self) -> bool:
        if self.sonando:
            return True
        try:
            import sounddevice as sd

            try:
                self._stream = sd.OutputStream(samplerate=SR, channels=2, dtype="float32", blocksize=2048,
                                               latency="high", callback=self._callback, device=self.dispositivo)
            except Exception:  # noqa: BLE001 - la salida elegida no está (audífonos desconectados)
                if self.dispositivo is None:
                    raise
                self._stream = sd.OutputStream(samplerate=SR, channels=2, dtype="float32", blocksize=2048,
                                               latency="high", callback=self._callback)
                self.error = "La salida elegida no está disponible; se usó la predeterminada."
            else:
                self.error = ""
            self._stream.start()
            return True
        except Exception as e:  # noqa: BLE001 - sin tarjeta de sonido, driver ocupado, etc.
            self._stream = None
            self.error = f"No se pudo usar la salida de audio: {e}"
            return False

    def cambiar_dispositivo(self, indice: int | None) -> None:
        """Cambia la salida; si estaba sonando, sigue desde el mismo punto por la nueva."""
        if indice == self.dispositivo:
            return
        self.dispositivo = indice
        if self.sonando:
            self.detener()
            self.iniciar()

    def detener(self) -> None:
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            finally:
                self._stream = None
