"""Mensajes amables que van rotando mientras la app trabaja, para que se note que no se colgó."""

from __future__ import annotations

import random

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QLabel

FRASES = {
    "preparar": [
        "Estamos trabajando, mezclando para ti… 🎧",
        "Afinando los tambores al tempo de tu mezcla…",
        "Poniendo cada golpe en su lugar…",
        "Calentando las bandejas… 🔥",
        "Ordenando los compases, uno por uno…",
        "Las canciones largas toman un poquito más. ¡Vale la pena!",
        "Puedes seguir armando la mezcla mientras tanto.",
    ],
    "exportar": [
        "Mezclando para ti… 🎚️",
        "Puliendo el sonido final…",
        "Subiendo el volumen sin que se sature…",
        "Grabando tu megamix… ¡ya casi!",
        "Preparando el final apoteósico… ✨",
    ],
    "separar": [
        "Escuchando con atención cada instrumento… 🎸",
        "Separando la voz de la música…",
        "La inteligencia artificial está haciendo su magia…",
        "Esto toma unos minutos: es un trabajo fino.",
        "Buen momento para un cafecito ☕",
    ],
    "descargar": [
        "Trayendo tu música… 🎶",
        "Descargando en la mejor calidad disponible…",
        "Guardándola en la carpeta de su género…",
        "¡Ya casi está!",
    ],
    "buscar": [
        "Buscando en YouTube… 🔎",
        "Revisando los resultados…",
    ],
}


class Animador(QObject):
    """Cambia el texto de una etiqueta cada pocos segundos mientras dura un trabajo."""

    def __init__(self, etiqueta: QLabel, cada_ms: int = 3500):
        super().__init__(etiqueta)
        self.etiqueta = etiqueta
        self.frases: list[str] = []
        self.indice = 0
        self.timer = QTimer(self)
        self.timer.setInterval(cada_ms)
        self.timer.timeout.connect(self._siguiente)
        etiqueta.setVisible(False)

    def iniciar(self, tipo: str) -> None:
        nuevas = list(FRASES.get(tipo, FRASES["preparar"]))
        if self.timer.isActive() and nuevas == self.frases:
            return
        self.frases = nuevas
        self.indice = random.randrange(len(self.frases))
        self._mostrar()
        self.etiqueta.setVisible(True)
        self.timer.start()

    def parar(self) -> None:
        self.timer.stop()
        self.etiqueta.setVisible(False)

    @property
    def activo(self) -> bool:
        return self.timer.isActive()

    def _siguiente(self) -> None:
        self.indice = (self.indice + 1) % len(self.frases)
        self._mostrar()

    def _mostrar(self) -> None:
        self.etiqueta.setText(self.frases[self.indice])
