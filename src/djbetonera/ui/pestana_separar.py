"""Pestaña 2: separar una canción en pistas (voz, batería, bajo…)."""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from .. import separador
from ..config import Preferencias
from . import iconos
from .componentes import Reproductor, abrir_en_explorador, etiqueta, poner_estado
from .mensajes import Animador

FILTRO_AUDIO = "Audio (" + " ".join(f"*{e}" for e in sorted(separador.EXTENSIONES_AUDIO)) + ")"


def _mmss(segundos: float) -> str:
    s = int(segundos)
    return f"{s // 60}:{s % 60:02d}"


class ZonaArrastre(QFrame):
    """Zona donde se puede soltar una canción arrastrándola desde el Explorador."""

    def __init__(self, al_soltar):
        super().__init__()
        self.setObjectName("zonaArrastre")
        self.setAcceptDrops(True)
        self._al_soltar = al_soltar
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 18, 18, 18)
        self.lbl = etiqueta("Arrastra una canción aquí o usa el botón «Elegir canción».")
        self.lbl.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.lbl)

    def _activa(self, si: bool) -> None:
        self.setProperty("activa", "true" if si else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, e):  # noqa: N802
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._activa(True)

    def dragLeaveEvent(self, e):  # noqa: N802
        self._activa(False)

    def dropEvent(self, e):  # noqa: N802
        self._activa(False)
        urls = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if urls:
            self._al_soltar(urls[0])


class PestanaSeparar(QWidget):
    def __init__(self, prefs: Preferencias, reproductor: Reproductor):
        super().__init__()
        self.prefs = prefs
        self.reproductor = reproductor
        self.archivo: Path | None = None
        self.tarea: separador.TareaSeparacion | None = None
        self.inicio = 0.0
        self.temporizador = QTimer(self)
        self.temporizador.setInterval(200)
        self.temporizador.timeout.connect(self._revisar)
        self._construir()
        self.reproductor.cambio.connect(self._actualizar_boton_escuchar)

    def _construir(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 24, 24, 24)
        lay.setSpacing(14)

        lay.addWidget(etiqueta("1. Elige la canción", "seccion"))
        self.zona = ZonaArrastre(self.cargar_archivo)
        self.btn_elegir = QPushButton("📂  &Elegir canción…")
        self.btn_elegir.clicked.connect(self._elegir)
        fila = QHBoxLayout()
        fila.addWidget(self.zona, 1)
        fila.addWidget(self.btn_elegir)
        lay.addLayout(fila)

        grupo = QGroupBox("2. ¿Qué quieres separar?")
        lay_g = QVBoxLayout(grupo)
        self.grupo_modos = QButtonGroup(self)
        for i, modo in enumerate(separador.MODOS.values()):
            radio = QRadioButton(modo.nombre)
            radio.setProperty("clave", modo.clave)
            radio.setAccessibleDescription(self._texto_modo(modo))
            radio.setToolTip(modo.descripcion)
            self.grupo_modos.addButton(radio, i)
            lay_g.addWidget(radio)
            if modo.clave == self.prefs.modo_separacion:
                radio.setChecked(True)
        if self.grupo_modos.checkedButton() is None:
            self.grupo_modos.button(0).setChecked(True)
        self.lbl_modo = etiqueta("", "detalle")
        self.lbl_modo.setContentsMargins(8, 4, 0, 4)
        lay_g.addWidget(self.lbl_modo)
        self.grupo_modos.buttonClicked.connect(self._modo_cambiado)

        fila_fmt = QHBoxLayout()
        lbl_fmt = etiqueta("&Formato de las pistas:", envolver=False)
        self.combo_fmt = QComboBox()
        self.combo_fmt.setAccessibleName("Formato de las pistas separadas")
        textos = {"FLAC": "FLAC (sin pérdida, recomendado)", "WAV": "WAV (sin pérdida, más pesado)",
                  "MP3": "MP3 320 kbps"}
        for f in separador.FORMATOS_PISTAS:
            self.combo_fmt.addItem(textos[f], f)
        self.combo_fmt.setCurrentIndex(max(self.combo_fmt.findData(self.prefs.formato_pistas), 0))
        self.combo_fmt.currentIndexChanged.connect(self._formato_cambiado)
        lbl_fmt.setBuddy(self.combo_fmt)
        fila_fmt.addWidget(lbl_fmt)
        fila_fmt.addWidget(self.combo_fmt, 1)
        lay_g.addLayout(fila_fmt)
        lay.addWidget(grupo)

        self.btn_separar = QPushButton("✂  &Separar pistas")
        self.btn_separar.setObjectName("principal")
        self.btn_separar.clicked.connect(self.iniciar)
        self.btn_cancelar = QPushButton("Cancelar")
        self.btn_cancelar.setEnabled(False)
        self.btn_cancelar.clicked.connect(self.cancelar)
        fila_b = QHBoxLayout()
        fila_b.addWidget(self.btn_separar, 1)
        fila_b.addWidget(self.btn_cancelar)
        lay.addLayout(fila_b)

        self.barra = QProgressBar()
        self.barra.setAccessibleName("Avance de la separación")
        self.barra.setRange(0, 100)
        self.barra.setValue(0)
        self.barra.setTextVisible(False)  # el avance se lee en el texto de estado
        self.lbl_estado = etiqueta("Elige una canción para empezar.", "estado")
        lay.addWidget(self.barra)
        lay.addWidget(self.lbl_estado)
        self.lbl_animo = etiqueta("", "detalle")
        self.lbl_animo.setStyleSheet("font-style: italic;")
        self.animo = Animador(self.lbl_animo)
        lay.addWidget(self.lbl_animo)

        lay.addWidget(etiqueta("Pistas obtenidas:", "seccion"))
        self.lista = QListWidget()
        self.lista.setAccessibleName("Pistas separadas")
        self.lista.itemSelectionChanged.connect(lambda: self._actualizar_boton_escuchar(self.reproductor.actual))
        self.lista.itemDoubleClicked.connect(lambda _: self._escuchar())
        lay.addWidget(self.lista, 1)
        self.btn_escuchar = QPushButton("▶  Escuchar pista")
        self.btn_escuchar.clicked.connect(self._escuchar)
        self.btn_abrir = QPushButton("Abrir carpeta de las pistas")
        self.btn_abrir.clicked.connect(self._abrir)
        fila_r = QHBoxLayout()
        fila_r.addWidget(self.btn_escuchar)
        fila_r.addWidget(self.btn_abrir)
        lay.addLayout(fila_r)

        QShortcut(QKeySequence("Escape"), self, context=Qt.WidgetWithChildrenShortcut, activated=self.cancelar)
        self._modo_cambiado()
        self._actualizar_botones()

    # ---------- elección ----------
    def _elegir(self) -> None:
        inicio = str(self.archivo.parent) if self.archivo else self.prefs.carpeta_descargas
        ruta, _ = QFileDialog.getOpenFileName(self, "Elige la canción", inicio, FILTRO_AUDIO)
        if ruta:
            self.cargar_archivo(ruta)

    def cargar_archivo(self, ruta: str) -> None:
        p = Path(ruta)
        if not p.is_file() or p.suffix.lower() not in separador.EXTENSIONES_AUDIO:
            poner_estado(self.lbl_estado, "✖ Ese archivo no parece ser una canción.", "error")
            return
        self.archivo = p
        self.zona.lbl.setText(f"🎵  {p.name}")
        self.zona.setAccessibleName(f"Canción elegida: {p.name}")
        poner_estado(self.lbl_estado, "Canción lista. Elige qué separar y presiona «Separar pistas».")
        self.barra.setValue(0)
        self._mostrar_existentes()
        self._actualizar_botones()
        self.btn_separar.setFocus()

    def _modo_actual(self) -> str:
        return self.grupo_modos.checkedButton().property("clave")

    @staticmethod
    def _texto_modo(modo: separador.Modo) -> str:
        pistas = ", ".join(separador.NOMBRES_PISTAS[p] for p in modo.pistas)
        return f"{modo.descripcion}\nPistas: {pistas}."

    def _modo_cambiado(self) -> None:
        self.prefs.modo_separacion = self._modo_actual()
        self.prefs.guardar()
        self.lbl_modo.setText(self._texto_modo(separador.MODOS[self._modo_actual()]))

    def _formato_cambiado(self) -> None:
        self.prefs.formato_pistas = self.combo_fmt.currentData()
        self.prefs.guardar()

    # ---------- separación ----------
    def iniciar(self) -> None:
        if self.tarea is not None or self.archivo is None:
            return
        self.reproductor.detener()
        try:
            self.tarea = separador.TareaSeparacion(self.archivo, self._modo_actual(),
                                                   self.prefs.carpeta_separadas,
                                                   self.combo_fmt.currentData())
            self.tarea.iniciar()
        except separador.ErrorSeparacion as e:
            self.tarea = None
            poner_estado(self.lbl_estado, f"✖ {e}", "error")
            return
        self.inicio = time.monotonic()
        self.barra.setRange(0, 0)
        self.lista.clear()
        poner_estado(self.lbl_estado, "Preparando… (la primera vez de cada modo descarga el modelo)")
        self._actualizar_botones()
        self.animo.iniciar("separar")
        self.temporizador.start()

    def cancelar(self) -> None:
        if self.tarea is not None:
            self.tarea.cancelar()
            self._fin()
            self.barra.setRange(0, 100)
            self.barra.setValue(0)
            poner_estado(self.lbl_estado, "Separación cancelada.")

    def ocupada(self) -> bool:
        return self.tarea is not None

    def _revisar(self) -> None:
        if self.tarea is None:
            return
        transcurrido = _mmss(time.monotonic() - self.inicio)
        for av in self.tarea.leer_avances():
            if av.tipo == "listo":
                self._fin()
                self.barra.setRange(0, 100)
                self.barra.setValue(100)
                self._mostrar_pistas([Path(a) for a in av.archivos])
                poner_estado(self.lbl_estado, f"✔ ¡Listo en {transcurrido}! Ya puedes escuchar cada pista.",
                             "exito")
                self.lista.setCurrentRow(0)
                self.lista.setFocus()
                return
            if av.tipo == "error":
                if av.archivos:
                    import logging

                    logging.getLogger("djbetonera").error("Separación falló: %s", " | ".join(av.archivos))
                self._fin()
                self.barra.setRange(0, 100)
                self.barra.setValue(0)
                poner_estado(self.lbl_estado, f"✖ {av.mensaje}", "error")
                return
            if av.porcentaje is not None:
                self.barra.setRange(0, 100)
                self.barra.setValue(int(av.porcentaje))
            if av.mensaje:
                self._ultimo_mensaje = av.mensaje
        msg = getattr(self, "_ultimo_mensaje", "Trabajando…")
        self.lbl_estado.setText(f"{msg}   (tiempo: {transcurrido})")

    def _fin(self) -> None:
        self.temporizador.stop()
        self.animo.parar()
        self.tarea = None
        self._ultimo_mensaje = ""
        self._actualizar_botones()

    # ---------- resultados ----------
    def _mostrar_existentes(self) -> None:
        self.lista.clear()
        if self.archivo is None:
            return
        carpeta = separador.carpeta_salida_para(self.archivo, Path(self.prefs.carpeta_separadas))
        if carpeta.is_dir():
            pistas = sorted(p for p in carpeta.iterdir() if p.suffix.lower() in separador.EXTENSIONES_AUDIO)
            if pistas:
                self._mostrar_pistas(pistas)
                poner_estado(self.lbl_estado, "Esta canción ya tiene pistas separadas (abajo). "
                                              "Puedes separarla otra vez con otro modo.")

    def _mostrar_pistas(self, rutas: list[Path]) -> None:
        self.lista.clear()
        for r in rutas:
            nombre = r.stem.split(" - ")[-1] if " - " in r.stem else r.stem
            item = QListWidgetItem(f"{nombre}   ·   {r.suffix[1:].upper()}")
            item.setData(256, str(r))
            item.setToolTip(str(r))
            self.lista.addItem(item)
        self._actualizar_botones()

    def _ruta_seleccionada(self) -> str | None:
        item = self.lista.currentItem()
        return item.data(256) if item else None

    def _actualizar_boton_escuchar(self, actual: str) -> None:
        sonando = bool(actual) and actual == self._ruta_seleccionada()
        iconos.poner(self.btn_escuchar, "■  Detener" if sonando else "▶  Escuchar pista")
        self.btn_escuchar.setEnabled(self._ruta_seleccionada() is not None)

    def _escuchar(self) -> None:
        ruta = self._ruta_seleccionada()
        if ruta:
            self.reproductor.alternar(ruta)

    def _abrir(self) -> None:
        if self.archivo is not None:
            carpeta = separador.carpeta_salida_para(self.archivo, Path(self.prefs.carpeta_separadas))
            if carpeta.is_dir():
                abrir_en_explorador(carpeta)
                return
        Path(self.prefs.carpeta_separadas).mkdir(parents=True, exist_ok=True)
        abrir_en_explorador(Path(self.prefs.carpeta_separadas))

    def _actualizar_botones(self) -> None:
        ocupada = self.tarea is not None
        self.btn_separar.setEnabled(not ocupada and self.archivo is not None)
        self.btn_cancelar.setEnabled(ocupada)
        self.btn_elegir.setEnabled(not ocupada)
        self.zona.setAcceptDrops(not ocupada)
        for b in self.grupo_modos.buttons():
            b.setEnabled(not ocupada)
        self.combo_fmt.setEnabled(not ocupada)
        self._actualizar_boton_escuchar(self.reproductor.actual)
