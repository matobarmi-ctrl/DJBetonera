"""Ventana «Lista de la mezcla»: los datos de cada tema, exportar a texto/CSV y abrir una lista."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QFileDialog, QHBoxLayout, QHeaderView, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from ... import listas
from ..componentes import abrir_en_explorador, etiqueta, poner_estado
from ..tutorial import ayuda

if TYPE_CHECKING:
    from .pestana_editor import PestanaEditor

COLUMNAS_VISIBLES = ["N.º", "Entra en", "Título", "Artista", "Formato", "BPM original", "Duración",
                     "Suena", "Pista", "Cambios aplicados"]


class _Lector(QObject):
    """Lee los datos de los archivos (ffprobe) en segundo plano; avisa cuando hay novedades."""
    listo = Signal()

    def __init__(self):
        super().__init__()
        self._pendientes: list[str] = []
        self._candado = threading.Lock()
        self._hilo: threading.Thread | None = None

    def pedir(self, archivos: list[str]) -> None:
        nuevos = [a for a in archivos if listas.info_recordada(a) is None]
        if not nuevos:
            return
        with self._candado:
            self._pendientes.extend(a for a in nuevos if a not in self._pendientes)
            if self._hilo is None or not self._hilo.is_alive():
                self._hilo = threading.Thread(target=self._trabajar, daemon=True)
                self._hilo.start()

    def _trabajar(self) -> None:
        while True:
            with self._candado:
                if not self._pendientes:
                    break
                a = self._pendientes.pop(0)
            listas.info_archivo(a)
            try:
                self.listo.emit()
            except RuntimeError:
                return  # la ventana se cerró


class VentanaLista(QDialog):
    def __init__(self, editor: "PestanaEditor"):
        super().__init__(editor)
        self.editor = editor
        self.setWindowTitle("Lista de la mezcla")
        self.setModal(False)
        self.resize(1180, 560)
        lay = QVBoxLayout(self)
        self.resumen = etiqueta("", "seccion")
        lay.addWidget(self.resumen)
        lay.addWidget(etiqueta("Cada tema de la mezcla en el orden en que suena. Doble clic en una fila para ir a ese "
                               "tema. «Exportar lista» guarda un archivo de texto con todos los datos; con «Abrir lista» "
                               "vuelves a cargar esa mezcla para seguir trabajando.", "detalle"))
        self.tabla = QTableWidget(0, len(COLUMNAS_VISIBLES))
        self.tabla.setHorizontalHeaderLabels(COLUMNAS_VISIBLES)
        self.tabla.setAccessibleName("Tabla con los temas de la mezcla")
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabla.setAlternatingRowColors(True)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setWordWrap(False)
        cab = self.tabla.horizontalHeader()
        cab.setSectionResizeMode(QHeaderView.ResizeToContents)
        cab.setSectionResizeMode(2, QHeaderView.Stretch)
        cab.setSectionResizeMode(len(COLUMNAS_VISIBLES) - 1, QHeaderView.Stretch)
        lay.addWidget(self.tabla, 1)

        botones = QHBoxLayout()
        self.btn_exportar = QPushButton("Exportar lista…")
        self.btn_exportar.setObjectName("principal")
        self.btn_abrir = QPushButton("Abrir lista…")
        self.btn_carpeta = QPushButton("Abrir carpeta")
        self.btn_carpeta.setEnabled(False)
        self.btn_cerrar = QPushButton("Cerrar")
        botones.addWidget(self.btn_exportar)
        botones.addWidget(self.btn_abrir)
        botones.addWidget(self.btn_carpeta)
        botones.addStretch(1)
        botones.addWidget(self.btn_cerrar)
        lay.addLayout(botones)
        self.lbl_estado = etiqueta("", "estado")
        lay.addWidget(self.lbl_estado)

        ayuda(self.btn_exportar, "Exportar lista",
              "Guarda un archivo con todos los temas: título, artista, formato, BPM, duración, dónde entra cada uno "
              "y qué se le hizo. Elige «Texto» para leerlo o «Excel (CSV)» para abrirlo como planilla. "
              "El de texto también sirve para volver a abrir la mezcla.")
        ayuda(self.btn_abrir, "Abrir lista",
              "Carga una lista exportada antes (o una mezcla guardada) y deja los temas listos en las pistas para "
              "seguir mezclando.")

        self.btn_exportar.clicked.connect(self.exportar)
        self.btn_abrir.clicked.connect(self.abrir)
        self.btn_cerrar.clicked.connect(self.close)
        self.btn_carpeta.clicked.connect(lambda: abrir_en_explorador(self._ultima))
        self.tabla.cellDoubleClicked.connect(self._ir_a_fila)
        self._ultima: Path | None = None
        self._lector = _Lector()
        self._lector.listo.connect(self._programar)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(150)
        self._timer.timeout.connect(self.refrescar)
        self._ids: list[int] = []

    # ------------------------------------------------------------------
    def _programar(self) -> None:
        """Junta muchos cambios seguidos (arrastrar, varios archivos leídos) en un solo refresco."""
        if self.isVisible():
            self._timer.start()

    def refrescar(self) -> None:
        s = self.editor.sesion
        self._lector.pedir([c.archivo for c in s.clips])
        fs = listas.filas(s, leer_info=False)  # nunca toca el disco aquí: la ventana no se traba
        canciones = sum(1 for f in fs if f.tipo == "cancion")
        self.resumen.setText(f"{canciones} canciones y {len(fs) - canciones} efectos  ·  tempo {s.bpm:g} BPM  ·  "
                             f"duración total {listas.mmss(s.duracion_segundos())}")
        self.tabla.setRowCount(len(fs))
        self._ids = []
        for i, f in enumerate(fs):
            valores = [str(f.numero), listas.mmss(f.entra), f.titulo, f.artista or "—",
                       f.formato + (f" · {f.calidad}" if f.calidad else ""),
                       f"{f.bpm_original:.1f}" if f.bpm_original else "efecto",
                       listas.mmss(f.duracion_original) if f.duracion_original else "…",
                       listas.mmss(f.duracion_en_mezcla), f.pista, f.cambios]
            for j, v in enumerate(valores):
                item = QTableWidgetItem(v)
                if j in (0, 1, 5, 6, 7):
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if j == 2:
                    item.setToolTip(f.archivo)
                self.tabla.setItem(i, j, item)
            self._ids.append(f.clip_id)
        sel = self.editor.vista.seleccionado()
        if sel in self._ids:
            self.tabla.selectRow(self._ids.index(sel))

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        self.refrescar()

    def _ir_a_fila(self, fila: int, _col: int) -> None:
        if 0 <= fila < len(self._ids):
            c = self.editor.sesion.clip(self._ids[fila])
            if c is not None:
                self.editor.vista.seleccionar(c.id)
                self.editor.buscar(c.inicio)
                self.editor.vista.mover_cabezal(c.inicio, seguir=True)

    # ------------------------------------------------------------------
    def exportar(self) -> None:
        s = self.editor.sesion
        if not s.clips:
            poner_estado(self.lbl_estado, "✖ La mezcla está vacía: agrega canciones primero.", "error")
            return
        base = Path(self.editor.prefs.carpeta_mezclas)
        base.mkdir(parents=True, exist_ok=True)
        nombre = self.editor.ruta_sesion.stem if self.editor.ruta_sesion else "Lista de la mezcla"
        from datetime import datetime

        ruta, filtro = QFileDialog.getSaveFileName(
            self, "Exportar la lista", str(base / f"{nombre} {datetime.now():%Y-%m-%d %H%M}.txt"),
            "Texto (se puede volver a abrir) (*.txt);;Excel / planilla (*.csv)")
        if not ruta:
            return
        if not ruta.lower().endswith((".txt", ".csv")):
            ruta += ".csv" if "csv" in filtro else ".txt"
        try:
            listas.guardar(s, ruta, nombre)
        except OSError as e:
            poner_estado(self.lbl_estado, f"✖ No se pudo guardar: {e}", "error")
            return
        self._ultima = Path(ruta)
        self.btn_carpeta.setEnabled(True)
        poner_estado(self.lbl_estado, f"✔ Lista guardada: {Path(ruta).name}", "exito")
        self.refrescar()

    def abrir(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Abrir una lista", self.editor.prefs.carpeta_mezclas,
            "Listas y mezclas (*.txt *.csv *.djbsesion);;Todos los archivos (*)")
        if not ruta:
            return
        mensaje, tipo = self.editor.abrir_lista(ruta)
        poner_estado(self.lbl_estado, mensaje, tipo)
        self.refrescar()
