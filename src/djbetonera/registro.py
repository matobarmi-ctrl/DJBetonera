"""Registro de errores: nada se cierra de golpe sin dejar rastro.

- Todo error inesperado queda anotado en `registro.log` (carpeta de datos de la app).
- En la interfaz se muestra un aviso amable en español y la app sigue funcionando.
"""

from __future__ import annotations

import logging
import platform
import sys
import threading
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import __version__, config

_registro = logging.getLogger("djbetonera")
_avisando = threading.Lock()


def ruta_registro() -> Path:
    return config.carpeta_datos_app() / "registro.log"


def configurar() -> logging.Logger:
    if not _registro.handlers:
        try:
            manejador = RotatingFileHandler(ruta_registro(), maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        except OSError:
            manejador = logging.StreamHandler(sys.stderr)
        manejador.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        _registro.addHandler(manejador)
        _registro.setLevel(logging.INFO)
        _registro.info("DJ Betonera %s iniciada en %s, Python %s", __version__, platform.platform(),
                       platform.python_version())
    return _registro


def _mostrar_aviso(texto_tecnico: str) -> None:
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox

        app = QApplication.instance()
        if app is None or not _avisando.acquire(blocking=False):
            return
        try:
            caja = QMessageBox(app.activeWindow())
            caja.setIcon(QMessageBox.Warning)
            caja.setWindowTitle("Ocurrió un problema")
            caja.setText("Algo no salió como se esperaba, pero puedes seguir usando DJ Betonera.\n\n"
                         "Si vuelve a pasar, envíale a Matías el archivo de registro:\n"
                         f"{ruta_registro()}")
            caja.setDetailedText(texto_tecnico[-4000:])
            caja.exec()
        finally:
            _avisando.release()
    except Exception:  # noqa: BLE001 - el aviso nunca debe causar otro error
        pass


def _gancho(tipo, valor, rastro) -> None:
    if issubclass(tipo, KeyboardInterrupt):
        sys.__excepthook__(tipo, valor, rastro)
        return
    texto = "".join(traceback.format_exception(tipo, valor, rastro))
    configurar().error("Error no controlado:\n%s", texto)
    if threading.current_thread() is threading.main_thread():
        _mostrar_aviso(texto)


def _gancho_hilos(args) -> None:
    texto = "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback))
    configurar().error("Error en un hilo (%s):\n%s", getattr(args.thread, "name", "?"), texto)


def instalar() -> None:
    configurar()
    sys.excepthook = _gancho
    threading.excepthook = _gancho_hilos
