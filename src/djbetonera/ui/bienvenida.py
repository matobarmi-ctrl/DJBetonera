"""Bienvenida de cumpleaños: aparece solo la primera vez que se abre la app.

Matías: el texto de la dedicatoria está en DEDICATORIA, cámbialo como quieras.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .. import config

TITULO = "¡Feliz cumpleaños, William! 🎉"
DEDICATORIA = ("Esta aplicación la hicimos pensando en ti y en tus mezclas. "
               "Que la disfrutes mucho y que suene fuerte. Con cariño, Matías.")
PASOS = """
<p><b>① Descargar:</b> escribe el nombre de una canción, búscala y descárgala en la mejor calidad.</p>
<p><b>② Separar pistas:</b> sácale la voz o separa la batería, el bajo y los demás instrumentos.</p>
<p><b>③ Editor de mezcla:</b> arma tu megamix con pistas, efectos y fundidos, todo al mismo ritmo.</p>
<p>💡 Si dejas el mouse quieto sobre cualquier botón, aparece una explicación. En <b>? Ayuda</b>
(o la tecla F1) están todos los pasos y atajos.</p>
"""


class Bienvenida(QDialog):
    def __init__(self, padre=None):
        super().__init__(padre)
        self.setWindowTitle("Bienvenido a DJ Betonera")
        self.setModal(True)
        self.setMinimumWidth(680)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 20)
        lay.setSpacing(14)
        fila = QHBoxLayout()
        icono = QLabel()
        ruta = config.carpeta_recursos() / "recursos" / "icono.png"
        if ruta.is_file():
            icono.setPixmap(QPixmap(str(ruta)).scaled(96, 96, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        fila.addWidget(icono)
        titulo = QLabel(TITULO)
        titulo.setObjectName("titulo")
        titulo.setWordWrap(True)
        fila.addWidget(titulo, 1)
        lay.addLayout(fila)
        dedicatoria = QLabel(DEDICATORIA)
        dedicatoria.setWordWrap(True)
        dedicatoria.setObjectName("estado")
        lay.addWidget(dedicatoria)
        pasos = QLabel(PASOS)
        pasos.setWordWrap(True)
        pasos.setTextFormat(Qt.RichText)
        from PySide6.QtWidgets import QSizePolicy

        pasos.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.MinimumExpanding)
        dedicatoria.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.MinimumExpanding)
        lay.addWidget(pasos)
        boton = QPushButton("¡A mezclar! 🎧")
        boton.setObjectName("principal")
        boton.clicked.connect(self.accept)
        boton.setDefault(True)
        lay.addWidget(boton)
        self.boton = boton


def mostrar_si_corresponde(ventana, prefs) -> None:
    if prefs.bienvenida_vista:
        return
    prefs.bienvenida_vista = True
    prefs.guardar()
    Bienvenida(ventana).exec()
