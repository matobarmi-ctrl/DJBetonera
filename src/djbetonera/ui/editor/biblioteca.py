"""Panel de biblioteca (como «Files» en Audition): canciones, pistas separadas y efectos."""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QMimeData, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ... import config, separador
from .. import iconos
from ..componentes import Reproductor
from .linea_tiempo import MIME

ROL_ARCHIVO = Qt.UserRole
ROL_TIPO = Qt.UserRole + 1


def carpeta_efectos() -> Path:
    return config.carpeta_recursos() / "efectos"


class ArbolAudio(QTreeWidget):
    def mimeData(self, items):  # noqa: N802
        datos = [{"archivo": i.data(0, ROL_ARCHIVO), "tipo": i.data(0, ROL_TIPO)}
                 for i in items if i.data(0, ROL_ARCHIVO)]
        mime = QMimeData()
        mime.setData(MIME, json.dumps(datos).encode("utf-8"))
        return mime

    def mimeTypes(self):  # noqa: N802
        return [MIME]


class Biblioteca(QWidget):
    agregar = Signal(list)  # [{archivo, tipo}] para poner en el cabezal
    agregar_en_pista = Signal(list, int)  # [{archivo, tipo}], id de pista (-1 = pista nueva)

    def __init__(self, prefs, reproductor: Reproductor):
        super().__init__()
        self.prefs = prefs
        self.reproductor = reproductor
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 8, 6, 6)
        lay.setSpacing(6)
        self.buscador = QLineEdit()
        self.buscador.setPlaceholderText("Buscar canción o efecto…")
        self.buscador.setAccessibleName("Buscar en la biblioteca")
        self.buscador.setClearButtonEnabled(True)
        self.buscador.textChanged.connect(self._filtrar)
        lay.addWidget(self.buscador)
        self.arbol = ArbolAudio()
        self.arbol.setHeaderHidden(True)
        self.arbol.setAccessibleName("Canciones y efectos. Arrástralos a una pista.")
        self.arbol.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.arbol.setDragEnabled(True)
        self.arbol.setDragDropMode(QAbstractItemView.DragOnly)
        self.arbol.itemDoubleClicked.connect(lambda it, _c: self._escuchar(it))
        self.arbol.itemSelectionChanged.connect(self._actualizar_botones)
        self.arbol.setContextMenuPolicy(Qt.CustomContextMenu)
        self.arbol.customContextMenuRequested.connect(self._menu)
        self.pistas_disponibles = lambda: []  # el editor la reemplaza: [(id, nombre)]
        lay.addWidget(self.arbol, 1)
        fila = QHBoxLayout()
        self.btn_escuchar = QPushButton("▶ Escuchar")
        self.btn_escuchar.setToolTip("Escuchar el elemento elegido (o doble clic)")
        self.btn_escuchar.clicked.connect(lambda: self._escuchar(self.arbol.currentItem()))
        self.btn_agregar = QPushButton("＋ A la pista")
        self.btn_agregar.setToolTip("Poner lo elegido en el cabezal de la pista elegida (Enter)")
        self.btn_agregar.clicked.connect(self._agregar_seleccion)
        fila.addWidget(self.btn_escuchar)
        fila.addWidget(self.btn_agregar)
        lay.addLayout(fila)
        self.btn_actualizar = QPushButton("⟳")
        self.btn_actualizar.setToolTip("Actualizar la lista (si descargaste o separaste algo nuevo)")
        self.btn_actualizar.setAccessibleName("Actualizar la lista")
        self.btn_actualizar.clicked.connect(self.recargar)
        fila.addWidget(self.btn_actualizar)
        for b in (self.btn_escuchar, self.btn_agregar, self.btn_actualizar):
            b.setObjectName("botonCompacto")
        self.arbol.setToolTip("Arrastra a una pista, o elige y presiona «A la pista» (Enter)")
        self.arbol.installEventFilter(self)
        self.reproductor.cambio.connect(lambda _: self._actualizar_botones())
        self.recargar()

    def eventFilter(self, obj, e):  # noqa: N802
        from PySide6.QtCore import QEvent

        if obj is self.arbol and e.type() == QEvent.KeyPress and e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self._agregar_seleccion()
            return True
        return super().eventFilter(obj, e)

    # -------------------------------------------------------------- carga
    def _grupo(self, texto: str) -> QTreeWidgetItem:
        g = QTreeWidgetItem([texto])
        f = g.font(0)
        f.setBold(True)
        g.setFont(0, f)
        g.setFlags(g.flags() & ~Qt.ItemIsDragEnabled)
        self.arbol.addTopLevelItem(g)
        return g

    @staticmethod
    def _hoja(padre: QTreeWidgetItem, ruta: Path, tipo: str, texto: str | None = None) -> None:
        it = QTreeWidgetItem([texto or ruta.stem])
        it.setData(0, ROL_ARCHIVO, str(ruta))
        it.setData(0, ROL_TIPO, tipo)
        it.setToolTip(0, str(ruta))
        padre.addChild(it)

    @staticmethod
    def _audios(carpeta: Path) -> list[Path]:
        if not carpeta.is_dir():
            return []
        return sorted((p for p in carpeta.iterdir() if p.suffix.lower() in separador.EXTENSIONES_AUDIO),
                      key=lambda p: p.name.lower())

    def recargar(self) -> None:
        self.arbol.clear()
        # 1) canciones descargadas, por género
        g = self._grupo("🎵 Mis canciones")
        base = Path(self.prefs.carpeta_descargas)
        for p in self._audios(base):
            self._hoja(g, p, "cancion")
        if base.is_dir():
            for sub in sorted(d for d in base.iterdir() if d.is_dir()):
                archivos = self._audios(sub)
                if archivos:
                    sg = QTreeWidgetItem([sub.name])
                    sg.setFlags(sg.flags() & ~Qt.ItemIsDragEnabled)
                    g.addChild(sg)
                    for p in archivos:
                        self._hoja(sg, p, "cancion")
                    sg.setExpanded(True)  # que se vean las canciones sin abrir carpetas
        g.setExpanded(True)
        # 2) pistas separadas
        g2 = self._grupo("✂ Pistas separadas")
        sep = Path(self.prefs.carpeta_separadas)
        if sep.is_dir():
            for cancion in sorted(d for d in sep.iterdir() if d.is_dir()):
                archivos = self._audios(cancion)
                if archivos:
                    sg = QTreeWidgetItem([cancion.name])
                    sg.setFlags(sg.flags() & ~Qt.ItemIsDragEnabled)
                    g2.addChild(sg)
                    for p in archivos:
                        nombre = p.stem.rsplit(" - ", 1)[-1]
                        self._hoja(sg, p, "cancion", f"{nombre}  ({cancion.name})")
        # 3) efectos incluidos
        g3 = self._grupo("✨ Efectos de sonido")
        efx = carpeta_efectos()
        if efx.is_dir():
            for cat in sorted(d for d in efx.iterdir() if d.is_dir()):
                sg = QTreeWidgetItem([cat.name])
                sg.setFlags(sg.flags() & ~Qt.ItemIsDragEnabled)
                g3.addChild(sg)
                for p in self._audios(cat):
                    self._hoja(sg, p, "efecto")
        g3.setExpanded(True)
        self._filtrar(self.buscador.text())
        self._actualizar_botones()

    def _filtrar(self, texto: str) -> None:
        texto = texto.strip().lower()

        def visitar(item: QTreeWidgetItem) -> bool:
            visible_hijo = False
            for i in range(item.childCount()):
                visible_hijo |= visitar(item.child(i))
            coincide = not texto or texto in item.text(0).lower()
            es_hoja = item.data(0, ROL_ARCHIVO) is not None
            visible = (coincide if es_hoja else (visible_hijo or not texto or coincide))
            item.setHidden(not visible)
            if texto and visible_hijo:
                item.setExpanded(True)
            return visible

        for i in range(self.arbol.topLevelItemCount()):
            visitar(self.arbol.topLevelItem(i))

    # ----------------------------------------------------------- acciones
    def _seleccion(self) -> list[dict]:
        return [{"archivo": i.data(0, ROL_ARCHIVO), "tipo": i.data(0, ROL_TIPO)}
                for i in self.arbol.selectedItems() if i.data(0, ROL_ARCHIVO)]

    def seleccion_canciones(self) -> list[str]:
        return [d["archivo"] for d in self._seleccion() if d["tipo"] == "cancion"]

    def _menu(self, punto) -> None:
        from PySide6.QtWidgets import QMenu

        item = self.arbol.itemAt(punto)
        if item is None or not item.data(0, ROL_ARCHIVO):
            return
        if not item.isSelected():
            self.arbol.setCurrentItem(item)
        datos = self._seleccion()
        menu = QMenu(self)
        menu.addAction("▶ Escuchar", lambda: self._escuchar(item))
        sub = menu.addMenu("＋ Agregar a la pista")
        for pid, nombre in self.pistas_disponibles():
            sub.addAction(nombre, lambda _=False, p=pid: self.agregar_en_pista.emit(datos, p))
        sub.addSeparator()
        sub.addAction("Una pista nueva", lambda: self.agregar_en_pista.emit(datos, -1))
        menu.exec(self.arbol.viewport().mapToGlobal(punto))

    def _agregar_seleccion(self) -> None:
        datos = self._seleccion()
        if datos:
            self.agregar.emit(datos)

    def _escuchar(self, item: QTreeWidgetItem | None) -> None:
        if item is not None and item.data(0, ROL_ARCHIVO):
            self.reproductor.alternar(item.data(0, ROL_ARCHIVO))

    def _actualizar_botones(self) -> None:
        item = self.arbol.currentItem()
        ruta = item.data(0, ROL_ARCHIVO) if item else None
        self.btn_escuchar.setEnabled(bool(ruta))
        self.btn_agregar.setEnabled(bool(self._seleccion()))
        sonando = bool(ruta) and self.reproductor.actual == ruta
        iconos.poner(self.btn_escuchar, "■ Detener" if sonando else "▶ Escuchar")
