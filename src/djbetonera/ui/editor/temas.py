"""Ventana «Información de los temas»: datos de cada canción de la mezcla, para verlos y guardarlos."""

from __future__ import annotations

from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QPushButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout)

from ...editor import lista
from ...editor.sesion import Sesion
from ..componentes import etiqueta
from ..tutorial import ayuda

COLUMNAS = ["N.º", "Título", "Artista", "Formato", "BPM", "Duración", "Entra en", "Cambios"]


class VentanaTemas(QDialog):
    def __init__(self, sesion: Sesion, fichas: dict[str, lista.Ficha], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Información de los temas")
        self.resize(1080, 560)
        lay = QVBoxLayout(self)
        temas = lista.en_orden(sesion)
        lay.addWidget(etiqueta("🎵 Temas de la mezcla", "titulo"))
        lay.addWidget(etiqueta(
            f"{len(temas)} temas en el orden en que suenan · {lista.reloj(sesion.duracion_segundos())} de mezcla a "
            f"{sesion.bpm:g} BPM. La lista en texto se puede leer en el Bloc de notas y también volver a "
            "cargar aquí para seguir mezclando.", "detalle"))
        self.tabla = QTreeWidget()
        self.tabla.setAccessibleName("Temas de la mezcla")
        self.tabla.setRootIsDecorated(False)
        self.tabla.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabla.setHeaderLabels(COLUMNAS)
        for i, c in enumerate(temas, 1):
            f = fichas.get(c.archivo) or lista.Ficha(c.nombre)
            cambios = "; ".join(lista.acciones(c, sesion)) or "ninguno"
            item = QTreeWidgetItem([
                str(i), f.titulo, f.artista or "—", f.formato or "—",
                f"{c.bpm_fuente:.1f}" if c.bpm_fuente else "—", lista.reloj(f.duracion) if f.duracion else "—",
                lista.reloj(sesion.segundos(c.inicio)), cambios])
            for col, texto in ((1, f.titulo), (2, f.artista), (7, cambios)):
                item.setToolTip(col, texto)
            self.tabla.addTopLevelItem(item)
        cab = self.tabla.header()
        cab.setStretchLastSection(True)
        for col in (0, 3, 4, 5, 6):
            cab.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        self.tabla.setColumnWidth(1, 300)
        self.tabla.setColumnWidth(2, 180)
        lay.addWidget(self.tabla, 1)

        botones = QHBoxLayout()
        self.btn_guardar = QPushButton("💾 Guardar lista en texto…")
        self.btn_guardar.setDefault(True)
        self.btn_guardar.setEnabled(bool(temas))
        self.btn_cargar = QPushButton("Cargar una lista…")
        self.btn_cerrar = QPushButton("Cerrar")
        self.btn_cerrar.clicked.connect(self.reject)
        botones.addWidget(self.btn_guardar)
        botones.addWidget(self.btn_cargar)
        botones.addStretch(1)
        botones.addWidget(self.btn_cerrar)
        lay.addLayout(botones)
        self.lbl_estado = etiqueta("", "estado")
        lay.addWidget(self.lbl_estado)

        ayuda(self.tabla, "Temas de la mezcla",
              "Cada canción con su título, artista, formato, BPM original, duración y los cambios que le hiciste.")
        ayuda(self.btn_guardar, "Guardar lista en texto",
              "Crea un archivo de texto con estos datos. Con ese mismo archivo puedes volver a cargar la mezcla.")
        ayuda(self.btn_cargar, "Cargar una lista",
              "Abre una lista de texto guardada antes y pone sus canciones en el editor, en el mismo orden y "
              "con los mismos cambios.")
        ayuda(self.btn_cerrar, "Cerrar", "Vuelve al editor.")
