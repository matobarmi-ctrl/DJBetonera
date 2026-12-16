"""Trabajo en segundo plano con hilos «daemon» de Python y señales de Qt.

¿Por qué no QThread? Si la app se cierra mientras un QThread todavía corre
(una búsqueda lenta, una exportación), Qt aborta el proceso entero
(«QThread: Destroyed while thread is still running»). Un hilo daemon simplemente
se termina con la app. Las señales llegan a la interfaz de forma segura porque
el objeto vive en el hilo principal y Qt las encola.
"""

from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Signal


class HiloFondo(QObject):
    finished = Signal()

    def __init__(self):
        super().__init__()
        self._hilo: threading.Thread | None = None

    def run(self) -> None:  # para sobrescribir
        raise NotImplementedError

    def _correr(self) -> None:
        try:
            self.run()
        except RuntimeError as e:
            if "deleted" not in str(e):  # la ventana se cerró mientras trabajaba: no es un error
                raise
            return
        finally:
            try:
                self.finished.emit()
            except RuntimeError:
                pass  # la ventana ya se cerró

    def start(self) -> None:
        self._hilo = threading.Thread(target=self._correr, name=type(self).__name__, daemon=True)
        self._hilo.start()

    def isRunning(self) -> bool:  # noqa: N802 - mismo nombre que QThread
        return self._hilo is not None and self._hilo.is_alive()

    def wait(self, ms: int | None = None) -> bool:
        if self._hilo is None:
            return True
        self._hilo.join(None if ms is None else ms / 1000)
        return not self._hilo.is_alive()
