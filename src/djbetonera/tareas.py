"""Ejecutar trabajos pesados (análisis, mezcla) en un proceso aparte.

Igual que la separación: la interfaz no se congela, se puede cancelar de
verdad y un error no cierra la aplicación.
"""

from __future__ import annotations

import importlib
import multiprocessing as mp
import queue
import time
import traceback
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class Avance:
    tipo: str  # "estado" | "progreso" | "listo" | "error"
    porcentaje: float | None = None
    mensaje: str = ""
    archivos: list[str] = field(default_factory=list)
    resultado: Any = None


class ErrorParaUsuario(Exception):
    """Error cuyo mensaje (en español) se puede mostrar tal cual."""


def _ejecutar(cola: "mp.Queue", destino: str, kwargs: dict) -> None:
    from . import config

    config.preparar_entorno()
    ultimo = [0.0]

    def avisar(porcentaje: float | None, mensaje: str) -> None:
        ahora = time.monotonic()
        if ahora - ultimo[0] >= 0.2 or porcentaje in (0, 100):
            ultimo[0] = ahora
            cola.put(Avance("progreso", porcentaje, mensaje))

    try:
        modulo, nombre = destino.split(":")
        funcion = getattr(importlib.import_module(modulo), nombre)
        resultado = funcion(avisar=avisar, **kwargs)
        archivos = [str(a) for a in resultado] if isinstance(resultado, (list, tuple)) else []
        cola.put(Avance("listo", 100, "¡Listo!", archivos, resultado))
    except ErrorParaUsuario as e:
        cola.put(Avance("error", mensaje=str(e)))
    except MemoryError:
        cola.put(Avance("error", mensaje="El computador se quedó sin memoria. Prueba con menos canciones."))
    except Exception as e:  # noqa: BLE001
        detalle = "".join(traceback.format_exception(type(e), e, e.__traceback__))
        cola.put(Avance("error", mensaje="Ocurrió un error inesperado. Inténtalo de nuevo.",
                        archivos=[detalle]))


class TareaEnProceso:
    def __init__(self, destino: str, **kwargs):
        ctx = mp.get_context("spawn")
        self._cola: mp.Queue = ctx.Queue()
        self._proceso = ctx.Process(target=_ejecutar, args=(self._cola, destino, kwargs), daemon=True)
        self.terminada = False

    def iniciar(self) -> "TareaEnProceso":
        self._proceso.start()
        return self

    def leer_avances(self) -> list[Avance]:
        avances: list[Avance] = []
        while True:
            try:
                av = self._cola.get_nowait()
            except queue.Empty:
                break
            avances.append(av)
            if av.tipo in ("listo", "error"):
                self.terminada = True
        if not self.terminada and not self._proceso.is_alive() and self._proceso.exitcode is not None:
            while True:  # recoger lo que haya quedado en la cola
                try:
                    av = self._cola.get(timeout=0.3)
                except queue.Empty:
                    break
                avances.append(av)
                if av.tipo in ("listo", "error"):
                    self.terminada = True
            if not self.terminada:
                self.terminada = True
                avances.append(Avance("error", mensaje="El proceso se detuvo inesperadamente "
                                                       "(posible falta de memoria)."))
        return avances

    def cancelar(self) -> None:
        if self._proceso.is_alive():
            self._proceso.terminate()
            self._proceso.join(timeout=5)
        self.terminada = True

    def esperar(self, al_avanzar: Callable[[Avance], None] | None = None) -> Avance:
        ultimo = Avance("estado")
        while True:
            for av in self.leer_avances():
                ultimo = av
                if al_avanzar:
                    al_avanzar(av)
            if self.terminada:
                self._proceso.join(timeout=5)
                return ultimo
            time.sleep(0.1)
