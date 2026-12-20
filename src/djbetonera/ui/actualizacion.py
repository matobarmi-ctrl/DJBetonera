"""Botón «Actualizar»: busca versiones nuevas, las descarga y las instala."""

from __future__ import annotations

import html
import threading
import time
import webbrowser

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog, QPushButton, QWidget

from .. import __version__, actualizador
from . import iconos
from .hilos import HiloFondo

UN_DIA = 24 * 3600


class _HiloBuscar(HiloFondo):
    listo = Signal(object, str)  # VersionNueva | None, error

    def run(self) -> None:
        try:
            self.listo.emit(actualizador.buscar(), "")
        except actualizador.ErrorActualizacion as e:
            self.listo.emit(None, str(e))
        except Exception:  # noqa: BLE001
            self.listo.emit(None, "No se pudo buscar actualizaciones.")


class _HiloDescargar(HiloFondo):
    avance = Signal(int, int)
    listo = Signal(str, str)  # ruta, error

    def __init__(self, info: actualizador.VersionNueva):
        super().__init__()
        self.info = info
        self.cancelar = threading.Event()

    def run(self) -> None:
        try:
            ruta = actualizador.descargar(self.info, self.avance.emit, self.cancelar)
            self.listo.emit(str(ruta), "")
        except actualizador.Cancelado:
            self.listo.emit("", "cancelado")
        except actualizador.ErrorActualizacion as e:
            self.listo.emit("", str(e))
        except Exception:  # noqa: BLE001
            self.listo.emit("", "No se pudo descargar la actualización.")


class GestorActualizaciones(QObject):
    def __init__(self, ventana: QWidget, boton: QPushButton, prefs):
        super().__init__(ventana)
        self.ventana = ventana
        self.boton = boton
        self.prefs = prefs
        self.hilo: HiloFondo | None = None
        self.disponible: actualizador.VersionNueva | None = None
        self.boton.clicked.connect(lambda: self.buscar(silencioso=False))
        actualizador.limpiar_descargas_viejas()
        if prefs.buscar_actualizaciones and time.time() - prefs.ultima_busqueda > UN_DIA:
            QTimer.singleShot(6000, lambda: self.buscar(silencioso=True))

    # ------------------------------------------------------------ buscar
    def buscar(self, silencioso: bool) -> None:
        if self.hilo is not None:
            return
        if self.disponible is not None and not silencioso:
            self._ofrecer(self.disponible)
            return
        self._silencioso = silencioso
        if not silencioso:
            self.boton.setEnabled(False)
            iconos.poner(self.boton, "⟳ Buscando…")
        self.hilo = _HiloBuscar()
        self.hilo.listo.connect(self._buscado)
        self.hilo.finished.connect(self._hilo_terminado)
        self.hilo.start()

    def _hilo_terminado(self) -> None:
        self.hilo = None

    def _buscado(self, info, error: str) -> None:
        self.boton.setEnabled(True)
        self.prefs.ultima_busqueda = time.time()
        self.prefs.guardar()
        if info is not None:
            self.disponible = info
            iconos.poner(self.boton, f"⟳ ¡Nueva versión {info.version}!")
            self.boton.setChecked(True)
            if not self._silencioso:
                self._ofrecer(info)
            return
        iconos.poner(self.boton, "⟳ Actualizar")
        if self._silencioso:
            return
        if error:
            QMessageBox.warning(self.ventana, "Buscar actualización", error)
        else:
            QMessageBox.information(self.ventana, "Buscar actualización",
                                    f"Ya tienes la versión más nueva de DJ Betonera ({__version__}). ✔")

    # ----------------------------------------------------------- ofrecer
    def _ofrecer(self, info: actualizador.VersionNueva) -> None:
        notas = html.escape(info.notas[:700]).replace("\n", "<br>") if info.notas else "Mejoras y correcciones."
        mb = info.tamano / 1024 / 1024
        caja = QMessageBox(self.ventana)
        caja.setWindowTitle("Hay una versión nueva")
        caja.setTextFormat(Qt.RichText)
        caja.setText(f"<h3>DJ Betonera {html.escape(info.version)} está disponible</h3>"
                     f"<p>Tienes la versión {__version__}.</p><p><b>Novedades:</b><br>{notas}</p>"
                     f"<p>La descarga pesa {mb:.0f} MB. Tus canciones, mezclas y ajustes no se tocan.</p>")
        si = caja.addButton("Descargar e instalar", QMessageBox.AcceptRole)
        caja.addButton("Ahora no", QMessageBox.RejectRole)
        caja.setDefaultButton(si)
        caja.exec()
        if caja.clickedButton() is not si:
            return
        if not actualizador.puede_instalar():
            QMessageBox.information(self.ventana, "Actualizar",
                                    "Esta copia no está instalada con el instalador, así que se abrirá la página de "
                                    "descargas en el navegador.")
            webbrowser.open(f"https://github.com/{actualizador.REPOSITORIO}/releases/latest")
            return
        self._descargar(info)

    # --------------------------------------------------------- descargar
    def _descargar(self, info: actualizador.VersionNueva) -> None:
        self.progreso = QProgressDialog(f"Descargando DJ Betonera {info.version}…", "Cancelar", 0, 1000, self.ventana)
        self.progreso.setWindowTitle("Actualizando")
        self.progreso.setWindowModality(Qt.WindowModal)
        self.progreso.setMinimumDuration(0)
        self.progreso.setAutoClose(False)
        self.progreso.setAutoReset(False)
        hilo = _HiloDescargar(info)
        self.hilo = hilo
        hilo.avance.connect(self._avance)
        hilo.listo.connect(self._descargado)
        hilo.finished.connect(self._hilo_terminado)
        self.progreso.canceled.connect(hilo.cancelar.set)
        hilo.start()
        self.progreso.show()

    def _avance(self, hecho: int, total: int) -> None:
        if total:
            self.progreso.setValue(int(hecho / total * 1000))
            self.progreso.setLabelText(f"Descargando…  {hecho / 1048576:.0f} de {total / 1048576:.0f} MB")

    def _descargado(self, ruta: str, error: str) -> None:
        self.progreso.close()
        if error == "cancelado":
            return
        if error:
            QMessageBox.warning(self.ventana, "Actualizar", error)
            return
        QMessageBox.information(self.ventana, "Listo para instalar",
                                "La descarga terminó y pasó la verificación de seguridad. ✔\n\n"
                                "Ahora DJ Betonera se cerrará, se instalará la versión nueva y se abrirá sola "
                                "en uno o dos minutos.")
        from pathlib import Path

        if not self.ventana.close():
            QMessageBox.information(self.ventana, "Actualizar",
                                    "La actualización quedó descargada. Se instalará cuando cierres DJ Betonera.")
            self._pendiente = Path(ruta)
            QApplication.instance().aboutToQuit.connect(lambda: actualizador.instalar(self._pendiente))
            return
        actualizador.instalar(Path(ruta))
        QApplication.instance().quit()
