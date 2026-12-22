"""Panel de biblioteca (como «Files» en Audition): canciones, pistas separadas y efectos."""

from __future__ import annotations

import json
import os
from pathlib import Path

from PySide6.QtCore import QMimeData, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ... import config, separador
from .. import iconos
from ...editor.lista import Ficha, ficha_de, reloj
from ..componentes import Reproductor
from ..hilos import HiloFondo
from .linea_tiempo import MIME

ROL_ARCHIVO = Qt.UserRole
ROL_TIPO = Qt.UserRole + 1
ROL_CARPETA_PC = Qt.UserRole + 2  # carpeta (o "sueltas") agregada desde el PC, para poder quitarla
SUELTAS = "__sueltas__"
MAX_ARCHIVOS_CARPETA = 3000  # una carpeta enorme (todo el disco) no debe trabar la biblioteca
FILTRO_AUDIO = "Audio (" + " ".join(f"*{e}" for e in sorted(separador.EXTENSIONES_AUDIO)) + ")"


def audios_en(carpeta: Path | str, limite: int = MAX_ARCHIVOS_CARPETA) -> list[Path]:
    """Canciones de una carpeta y sus subcarpetas, ordenadas por ruta. Nunca falla."""
    encontrados: list[Path] = []
    for raiz, dirs, archivos in os.walk(carpeta, onerror=lambda _e: None):
        dirs.sort(key=str.lower)
        for nombre in sorted(archivos, key=str.lower):
            if Path(nombre).suffix.lower() in separador.EXTENSIONES_AUDIO:
                encontrados.append(Path(raiz) / nombre)
                if len(encontrados) >= limite:
                    return encontrados
    return encontrados


def texto_ficha(f: Ficha) -> str:
    linea1 = f.titulo + (f" — {f.artista}" if f.artista else "")
    partes = [f.formato or "?", reloj(f.duracion) if f.duracion else "duración ?"]
    return f"{linea1}\n{'  ·  '.join(partes)}  ·  BPM: al ponerla en una pista"


class HiloFicha(HiloFondo):
    """Lee título, artista, formato y duración sin trabar la ventana (ffprobe puede tardar)."""

    listo = Signal(str, object)

    def __init__(self, ruta: str, carpeta_separadas: str):
        super().__init__()
        self.ruta, self.carpeta_separadas = ruta, carpeta_separadas

    def run(self) -> None:
        self.listo.emit(self.ruta, ficha_de(self.ruta, self.carpeta_separadas))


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
        # ficha del tema elegido (idea 4945effc): se ve bajo la lista, sin abrir nada
        self.ficha = QLabel("Elige una canción para ver su información.")
        self.ficha.setObjectName("fichaBiblioteca")
        self.ficha.setWordWrap(True)
        self.ficha.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.ficha.setAccessibleName("Información de la canción elegida")
        lay.addWidget(self.ficha)
        self._hilos_ficha: list[HiloFicha] = []
        self._ficha_pedida = ""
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
        self.btn_musica_pc = QPushButton("📂")
        self.btn_musica_pc.setToolTip("Agregar música de tu PC a la biblioteca: una carpeta completa o varias canciones")
        self.btn_musica_pc.setAccessibleName("Agregar música de mi PC")
        menu_pc = QMenu(self.btn_musica_pc)
        menu_pc.addAction("Agregar una carpeta completa…", self.agregar_carpeta_pc)
        menu_pc.addAction("Elegir canciones (varias a la vez)…", self.agregar_canciones_pc)
        self.btn_musica_pc.setMenu(menu_pc)
        fila.addWidget(self.btn_musica_pc)
        for b in (self.btn_escuchar, self.btn_agregar, self.btn_actualizar, self.btn_musica_pc):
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
        # 4) música propia del PC (idea 4945effc)
        carpetas = list(getattr(self.prefs, "carpetas_biblioteca", []) or [])
        sueltas = list(getattr(self.prefs, "canciones_biblioteca", []) or [])
        if carpetas or sueltas:
            g4 = self._grupo("💻 Música de mi PC")
            g4.setToolTip(0, "Clic derecho en una carpeta para quitarla de la biblioteca (no se borra nada)")
            for c in carpetas:
                carpeta = Path(c)
                existe = carpeta.is_dir()
                sg = QTreeWidgetItem([carpeta.name or str(carpeta) if existe else f"{carpeta.name or c} (no se encuentra)"])
                sg.setFlags(sg.flags() & ~Qt.ItemIsDragEnabled)
                sg.setData(0, ROL_CARPETA_PC, c)
                sg.setToolTip(0, c)
                g4.addChild(sg)
                for p in audios_en(carpeta) if existe else []:
                    rel = p.relative_to(carpeta)
                    texto = p.stem if len(rel.parts) == 1 else f"{p.stem}  ({rel.parent.as_posix()})"
                    self._hoja(sg, p, "cancion", texto)
                sg.setExpanded(True)
            if sueltas:
                sg = QTreeWidgetItem(["Canciones elegidas"])
                sg.setFlags(sg.flags() & ~Qt.ItemIsDragEnabled)
                sg.setData(0, ROL_CARPETA_PC, SUELTAS)
                g4.addChild(sg)
                for s in sueltas:
                    p = Path(s)
                    self._hoja(sg, p, "cancion", p.stem if p.is_file() else f"{p.stem} (no se encuentra)")
                sg.setExpanded(True)
            # justo bajo «Mis canciones», para no tener que bajar hasta después de los efectos
            self.arbol.insertTopLevelItem(1, self.arbol.takeTopLevelItem(self.arbol.indexOfTopLevelItem(g4)))
            g4.setExpanded(True)
            for i in range(g4.childCount()):
                g4.child(i).setExpanded(True)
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

    # ---------------------------------------------------- música del PC
    def agregar_carpetas(self, carpetas: list[str]) -> int:
        """Agrega carpetas a la biblioteca (sin copiar nada). Devuelve cuántas eran nuevas."""
        actuales = list(getattr(self.prefs, "carpetas_biblioteca", []) or [])
        nuevas = [str(Path(c)) for c in carpetas if c and str(Path(c)) not in actuales]
        if nuevas:
            self.prefs.carpetas_biblioteca = actuales + nuevas
            self.prefs.guardar()
            self.recargar()
        return len(nuevas)

    def agregar_canciones(self, archivos: list[str]) -> int:
        actuales = list(getattr(self.prefs, "canciones_biblioteca", []) or [])
        nuevas = []
        for a in archivos:
            ruta = str(Path(a))
            if a and Path(a).suffix.lower() in separador.EXTENSIONES_AUDIO and ruta not in actuales + nuevas:
                nuevas.append(ruta)
        if nuevas:
            self.prefs.canciones_biblioteca = actuales + nuevas
            self.prefs.guardar()
            self.recargar()
        return len(nuevas)

    def quitar_de_pc(self, clave: str) -> None:
        """Quita una carpeta (o todas las canciones elegidas) de la biblioteca. No borra archivos."""
        if clave == SUELTAS:
            self.prefs.canciones_biblioteca = []
        else:
            self.prefs.carpetas_biblioteca = [c for c in self.prefs.carpetas_biblioteca if c != clave]
        self.prefs.guardar()
        self.recargar()

    def agregar_carpeta_pc(self) -> None:
        inicio = (self.prefs.carpetas_biblioteca or [str(Path.home() / "Music")])[-1]
        ruta = QFileDialog.getExistingDirectory(self, "Elige la carpeta con tu música", inicio)
        if ruta:
            self.agregar_carpetas([ruta])

    def agregar_canciones_pc(self) -> None:
        sueltas = self.prefs.canciones_biblioteca
        inicio = str(Path(sueltas[-1]).parent) if sueltas else str(Path.home() / "Music")
        rutas, _ = QFileDialog.getOpenFileNames(self, "Elige las canciones (Ctrl o Mayús para elegir varias)",
                                                inicio, FILTRO_AUDIO)
        if rutas:
            self.agregar_canciones(rutas)

    def _menu(self, punto) -> None:
        item = self.arbol.itemAt(punto)
        if item is not None and item.data(0, ROL_CARPETA_PC):
            clave = item.data(0, ROL_CARPETA_PC)
            menu = QMenu(self)
            menu.addAction("Quitar de la biblioteca (no se borra nada del PC)", lambda: self.quitar_de_pc(clave))
            menu.exec(self.arbol.viewport().mapToGlobal(punto))
            return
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
        self._pedir_ficha(ruta if item is not None and item.data(0, ROL_TIPO) == "cancion" else None)

    # ------------------------------------------------------------- ficha
    def _pedir_ficha(self, ruta: str | None) -> None:
        if ruta == self._ficha_pedida:
            return
        self._ficha_pedida = ruta or ""
        if not ruta:
            self.ficha.setText("Elige una canción para ver su información.")
            return
        self.ficha.setText(f"{Path(ruta).stem}\nLeyendo información…")
        hilo = HiloFicha(ruta, str(getattr(self.prefs, "carpeta_separadas", "") or ""))
        hilo.listo.connect(self._mostrar_ficha)
        hilo.finished.connect(lambda h=hilo: self._hilos_ficha.remove(h) if h in self._hilos_ficha else None)
        self._hilos_ficha.append(hilo)  # que no lo borre el recolector mientras trabaja
        hilo.start()

    def _mostrar_ficha(self, ruta: str, ficha: Ficha) -> None:
        if ruta == self._ficha_pedida:  # si ya eligió otra, no mostrar la anterior
            self.ficha.setText(texto_ficha(ficha))
