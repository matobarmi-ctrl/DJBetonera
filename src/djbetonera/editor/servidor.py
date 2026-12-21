"""Proceso de trabajo aparte para lo pesado del editor.

Detectar el ritmo, ajustar una canción al tempo, aplicar efectos y exportar usan
mucho el procesador. Hechos dentro de la ventana, Python los atiende con un
solo «turno» (el GIL): mientras tanto la ventana no responde y el sonido se corta
(medido: pausas de hasta 3,5 s al detectar el ritmo). Aquí corren en otro proceso,
con su propio turno y con prioridad baja, así la ventana y el sonido nunca esperan.

El proceso se abre una vez y queda esperando trabajos. Si se cae (por ejemplo,
falta de memoria), el trabajo en curso falla con un mensaje claro y el siguiente
abre uno nuevo.
"""

from __future__ import annotations

import importlib
import itertools
import logging
import multiprocessing as mp
import os
import queue
import threading
import time
import traceback
from typing import Callable

log = logging.getLogger("djbetonera")

PREPARAR = "djbetonera.editor.preparacion:preparar_a_disco"
ANALIZAR = "djbetonera.editor.trabajos:analizar"
EFECTO = "djbetonera.editor.trabajos:efecto_a_disco"
EXPORTAR = "djbetonera.editor.trabajos:exportar_sesion"
EXPORTAR_PISTAS = "djbetonera.editor.trabajos:exportar_pistas_sesion"


class Cancelado(Exception):
    """Se pidió cancelar el trabajo en curso."""


class ProcesoCaido(OSError):
    pass


def _bajar_prioridad() -> None:
    """Que el trabajo pesado no le quite procesador a la ventana ni al sonido (i3 de 2 núcleos)."""
    try:
        if os.name == "nt":
            import ctypes

            k32 = ctypes.windll.kernel32
            k32.SetPriorityClass(k32.GetCurrentProcess(), 0x00004000)  # BELOW_NORMAL_PRIORITY_CLASS
        else:
            os.nice(5)
    except Exception:  # noqa: BLE001
        pass


def _bucle(entrada, salida, cancelar) -> None:  # corre en el proceso hijo
    _bajar_prioridad()
    try:  # cargar de antemano lo lento de importar, para que el primer trabajo sea rápido
        from . import preparacion, trabajos  # noqa: F401
        from .. import analisis  # noqa: F401
    except Exception:  # noqa: BLE001
        pass
    salida.put(("listo", 0, None))
    while True:
        msg = entrada.get()
        if msg is None:
            return
        id_, destino, args, kwargs, con_avisos = msg
        cancelar.clear()
        ultimo = [0.0]

        def avisar(p: float, m: str = "") -> None:
            if cancelar.is_set():
                raise Cancelado()
            ahora = time.monotonic()
            if ahora - ultimo[0] >= 0.25 or p >= 100:
                ultimo[0] = ahora
                salida.put(("progreso", id_, (float(p), m)))

        try:
            modulo, nombre = destino.split(":")
            funcion = getattr(importlib.import_module(modulo), nombre)
            if con_avisos:
                kwargs = dict(kwargs, avisar=avisar)
            salida.put(("ok", id_, funcion(*args, **kwargs)))
        except Cancelado:
            salida.put(("cancelado", id_, None))
        except Exception as e:  # noqa: BLE001
            salida.put(("error", id_, (type(e).__name__, str(e), traceback.format_exc())))


def _reconstruir_error(tipo: str, mensaje: str) -> Exception:
    from ..mezclador import ErrorParaUsuario

    clases = {"ErrorParaUsuario": ErrorParaUsuario, "ValueError": ValueError, "FileNotFoundError": FileNotFoundError,
              "PermissionError": PermissionError, "MemoryError": MemoryError}
    clase = clases.get(tipo, OSError)
    if clase is MemoryError:
        return OSError("El computador se quedó sin memoria. Prueba cerrando otros programas.")
    return clase(mensaje)


class Servidor:
    def __init__(self):
        self._ctx = mp.get_context("spawn")
        self._proceso = None
        self._entrada = None
        self._salida = None
        self._cancelar = None
        self._candado = threading.Lock()
        self._ids = itertools.count(1)

    # ------------------------------------------------------------------
    def iniciar(self) -> None:
        """Abre el proceso (no espera a que termine de cargar)."""
        if self._proceso is not None and self._proceso.is_alive():
            return
        self._entrada = self._ctx.Queue()
        self._salida = self._ctx.Queue()
        self._cancelar = self._ctx.Event()
        self._proceso = self._ctx.Process(target=_bucle, args=(self._entrada, self._salida, self._cancelar),
                                          daemon=True, name="DJBetonera-trabajo")
        self._proceso.start()

    def cancelar(self) -> None:
        if self._cancelar is not None:
            self._cancelar.set()

    def cerrar(self) -> None:
        p = self._proceso
        self._proceso = None
        if p is None:
            return
        try:
            self._entrada.put(None)
            p.join(timeout=2)
        except Exception:  # noqa: BLE001
            pass
        if p.is_alive():
            p.terminate()
            p.join(timeout=2)

    def llamar(self, destino: str, *args, avisar: Callable[[float, str], None] | None = None,
               revisar: Callable[[], None] | None = None, **kwargs):
        """Hace un trabajo en el proceso aparte y devuelve su resultado (bloquea al hilo que llama,
        nunca a la ventana). `revisar` se llama seguido: si lanza una excepción, se cancela el trabajo."""
        with self._candado:
            self.iniciar()
            id_ = next(self._ids)
            self._entrada.put((id_, destino, args, kwargs, avisar is not None or revisar is not None))
            cancelando = None
            while True:
                try:
                    tipo, rid, dato = self._salida.get(timeout=0.2)
                except queue.Empty:
                    if revisar is not None and cancelando is None:
                        try:
                            revisar()
                        except BaseException as e:  # noqa: BLE001
                            cancelando = e
                            self._cancelar.set()
                    if not self._proceso.is_alive():
                        self._proceso = None
                        raise ProcesoCaido("El proceso de trabajo se detuvo de golpe (posible falta de memoria). "
                                           "Inténtalo de nuevo.") from None
                    continue
                if rid != id_:
                    continue  # «listo» del arranque o restos de un trabajo anterior
                if tipo == "progreso":
                    if avisar is not None:
                        avisar(*dato)
                    continue
                if tipo == "ok":
                    return dato
                if tipo == "cancelado":
                    raise cancelando if cancelando is not None else Cancelado()
                nombre, mensaje, detalle = dato
                log.error("Error en el proceso de trabajo (%s):\n%s", destino, detalle)
                raise _reconstruir_error(nombre, mensaje)


_global: Servidor | None = None


def servidor() -> Servidor:
    global _global
    if _global is None:
        _global = Servidor()
    return _global
