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
_archivo_cierres = None  # abierto mientras dure la app (faulthandler escribe ahí si se cae de golpe)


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
                         "Si quieres, envíale un informe a Matías con el botón de abajo.")
            caja.setDetailedText(texto_tecnico[-4000:])
            enviar = caja.addButton("🐞 Enviar informe", QMessageBox.AcceptRole)
            caja.addButton("Seguir", QMessageBox.RejectRole)
            caja.exec()
            if caja.clickedButton() is enviar:
                from .ui.informe import enviar_informe

                enviar_informe(app.activeWindow())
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
    _activar_faulthandler()


def _activar_faulthandler() -> None:
    """Si la app se cae de golpe (error dentro de Qt o de una librería nativa), Python no alcanza a
    avisar: faulthandler deja al menos dónde estaba cada hilo en `cierres.log`."""
    global _archivo_cierres
    import faulthandler

    from .informes import ruta_cierres

    try:
        ruta = ruta_cierres()
        if ruta.exists() and ruta.stat().st_size > 200_000:
            ruta.write_text("", encoding="utf-8")
        _archivo_cierres = open(ruta, "a", encoding="utf-8")  # noqa: SIM115 - abierto toda la sesión
        _archivo_cierres.write(f"\n--- DJ Betonera {__version__} iniciada ---\n")
        _archivo_cierres.flush()
        faulthandler.enable(file=_archivo_cierres, all_threads=True)
    except (OSError, ValueError, RuntimeError):
        pass
