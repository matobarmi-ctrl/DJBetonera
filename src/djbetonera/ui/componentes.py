"""Piezas reutilizables de la interfaz."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtWidgets import QLabel, QSizePolicy


def abrir_en_explorador(ruta: Path) -> None:
    """Abre una carpeta (o selecciona un archivo) en el explorador del sistema."""
    ruta = Path(ruta)
    try:
        if os.name == "nt":
            if ruta.is_file():
                subprocess.Popen(["explorer", "/select,", str(ruta)])  # noqa: S603,S607
            else:
                os.startfile(str(ruta))  # type: ignore[attr-defined]  # noqa: S606
        elif sys.platform == "darwin":
            args = ["open", "-R", str(ruta)] if ruta.is_file() else ["open", str(ruta)]
            subprocess.Popen(args)  # noqa: S603,S607
        else:
            from PySide6.QtGui import QDesktopServices

            QDesktopServices.openUrl(QUrl.fromLocalFile(str(ruta.parent if ruta.is_file() else ruta)))
    except OSError:
        pass


def etiqueta(texto: str, nombre_objeto: str | None = None, envolver: bool = True) -> QLabel:
    lbl = QLabel(texto)
    if nombre_objeto:
        lbl.setObjectName(nombre_objeto)
    lbl.setWordWrap(envolver)
    lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
    lbl.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
    return lbl


def poner_estado(lbl: QLabel, texto: str, tipo: str = "normal") -> None:
    """Actualiza un texto de estado y avisa a los lectores de pantalla."""
    lbl.setText(texto)
    lbl.setAccessibleDescription(texto)
    lbl.setProperty("tipo", tipo)
    lbl.style().unpolish(lbl)
    lbl.style().polish(lbl)
    try:
        from PySide6.QtGui import QAccessible, QAccessibleEvent

        QAccessible.updateAccessibility(QAccessibleEvent(lbl, QAccessible.Event.NameChanged))
    except (ImportError, AttributeError, TypeError):
        pass


class Reproductor(QObject):
    """Un único reproductor para escuchar canciones y pistas dentro de la app."""

    cambio = Signal(str)  # ruta en reproducción ("" si está detenido)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._jugador = None
        self._salida = None
        self.actual = ""
        self._ganancia = 0.64
        self._nombre_salida = ""

    def set_volumen(self, ganancia: float) -> None:
        """Ganancia lineal 0–1 (ya convertida desde el porcentaje del deslizador)."""
        self._ganancia = max(0.0, min(1.0, ganancia))
        if self._salida is not None:
            self._salida.setVolume(self._ganancia)

    def set_dispositivo(self, nombre: str) -> None:
        self._nombre_salida = nombre or ""
        if self._salida is not None:
            self._aplicar_dispositivo()

    def _aplicar_dispositivo(self) -> None:
        from PySide6.QtMultimedia import QMediaDevices

        elegido = QMediaDevices.defaultAudioOutput()
        if self._nombre_salida:
            for d in QMediaDevices.audioOutputs():
                if d.description() == self._nombre_salida:
                    elegido = d
                    break
        self._salida.setDevice(elegido)

    def _asegurar(self) -> bool:
        if self._jugador is not None:
            return True
        try:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        except ImportError:
            return False
        self._jugador = QMediaPlayer(self)
        self._salida = QAudioOutput(self)
        self._salida.setVolume(self._ganancia)
        self._aplicar_dispositivo()
        self._jugador.setAudioOutput(self._salida)
        self._jugador.mediaStatusChanged.connect(self._al_cambiar_estado)
        return True

    def _al_cambiar_estado(self, estado) -> None:
        from PySide6.QtMultimedia import QMediaPlayer

        if estado == QMediaPlayer.MediaStatus.EndOfMedia:
            self.detener()

    def alternar(self, ruta: str) -> bool:
        """Reproduce `ruta`, o la detiene si ya estaba sonando. Devuelve si quedó sonando."""
        if self.actual == ruta:
            self.detener()
            return False
        if not self._asegurar():
            return False
        self._jugador.stop()
        self._jugador.setSource(QUrl.fromLocalFile(ruta))
        self._jugador.play()
        self.actual = ruta
        self.cambio.emit(ruta)
        return True

    def detener(self) -> None:
        if self._jugador is not None:
            self._jugador.stop()
        if self.actual:
            self.actual = ""
            self.cambio.emit("")
