"""Pestaña 3: armar una mezcla con todas las canciones al mismo tempo."""

from __future__ import annotations

import time
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .. import analisis, separador
from .. import mezclador as mz
from ..config import Preferencias
from ..tareas import TareaEnProceso
from .componentes import Reproductor, abrir_en_explorador, etiqueta, poner_estado

FILTRO_AUDIO = "Audio (" + " ".join(f"*{e}" for e in sorted(separador.EXTENSIONES_AUDIO)) + ")"
FILTRO_PROYECTO = "Mezcla de DJ Betonera (*.djbmezcla)"


def _mmss(segundos: float) -> str:
    s = int(segundos)
    return f"{s // 60}:{s % 60:02d}"


class PestanaMezclar(QWidget):
    def __init__(self, prefs: Preferencias, reproductor: Reproductor):
        super().__init__()
        self.prefs = prefs
        self.reproductor = reproductor
        self.elementos: list[mz.Elemento] = []
        self.tarea: TareaEnProceso | None = None
        self.tipo_tarea = ""
        self.pendientes_analisis: list[str] = []
        self.ultima_mezcla: Path | None = None
        self.toques: list[float] = []
        self.inicio = 0.0
        self._cargando_editor = False
        self.temporizador = QTimer(self)
        self.temporizador.setInterval(200)
        self.temporizador.timeout.connect(self._revisar)
        self._construir()
        self.reproductor.cambio.connect(lambda _: self._actualizar())

    # ------------------------------------------------------------------ UI
    def _construir(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 24, 24, 24)
        lay.setSpacing(14)

        # 1. Canciones
        lay.addWidget(etiqueta("1. Elige las canciones, en el orden en que van a sonar", "seccion"))
        self.lista = QListWidget()
        self.lista.setAccessibleName("Canciones de la mezcla, en orden")
        self.lista.setMinimumHeight(170)
        self.lista.currentRowChanged.connect(self._seleccion_cambiada)
        lay.addWidget(self.lista)
        fila = QHBoxLayout()
        self.btn_agregar = QPushButton("＋ &Agregar canciones…")
        self.btn_quitar = QPushButton("Quitar")
        self.btn_subir = QPushButton("▲ Subir")
        self.btn_subir.setToolTip("Mover antes (Ctrl + flecha arriba)")
        self.btn_bajar = QPushButton("▼ Bajar")
        self.btn_bajar.setToolTip("Mover después (Ctrl + flecha abajo)")
        self.btn_agregar.clicked.connect(self._elegir_canciones)
        self.btn_quitar.clicked.connect(self._quitar)
        self.btn_subir.clicked.connect(lambda: self._mover(-1))
        self.btn_bajar.clicked.connect(lambda: self._mover(+1))
        for b in (self.btn_agregar, self.btn_quitar, self.btn_subir, self.btn_bajar):
            fila.addWidget(b)
        lay.addLayout(fila)

        # 2. Ajustes de la canción elegida
        self.grupo_cancion = QGroupBox("2. Ajustes de la canción elegida")
        form = QFormLayout(self.grupo_cancion)
        form.setSpacing(10)
        self.spin_bpm = QDoubleSpinBox()
        self.spin_bpm.setRange(40, 220)
        self.spin_bpm.setDecimals(2)
        self.spin_bpm.setSingleStep(0.5)
        self.spin_bpm.setSuffix(" BPM")
        self.spin_bpm.setAccessibleName("Tempo detectado de la canción")
        self.spin_bpm.valueChanged.connect(self._editor_cambiado)
        self.btn_tap = QPushButton("👆 Marcar el ritmo (tecla T)")
        self.btn_tap.setToolTip("Si el tempo detectado no calza, presiona T al ritmo de la canción "
                                "(al menos 4 veces)")
        self.btn_tap.clicked.connect(self._tocar)
        fila_bpm = QHBoxLayout()
        fila_bpm.addWidget(self.spin_bpm, 1)
        fila_bpm.addWidget(self.btn_tap)
        form.addRow("Tempo de la canción:", fila_bpm)

        self.btn_atrasar = QPushButton("◀ ½ pulso")
        self.btn_adelantar = QPushButton("½ pulso ▶")
        for b, signo in ((self.btn_atrasar, -1), (self.btn_adelantar, +1)):
            b.setToolTip("Corrige dónde empieza el compás si las canciones quedan «a destiempo»")
            b.clicked.connect(lambda _=False, s=signo: self._mover_compas(s))
        fila_ini = QHBoxLayout()
        fila_ini.addWidget(self.btn_atrasar)
        fila_ini.addWidget(self.btn_adelantar)
        fila_ini.addStretch(1)
        form.addRow("Ajustar el pulso:", fila_ini)

        self.combo_version = QComboBox()
        self.combo_version.setAccessibleName("Versión de la canción")
        self.combo_version.currentIndexChanged.connect(self._editor_cambiado)
        form.addRow("&Versión:", self.combo_version)

        self.combo_transicion = QComboBox()
        for clave, texto in mz.TRANSICIONES.items():
            self.combo_transicion.addItem(texto, clave)
        self.combo_transicion.currentIndexChanged.connect(self._editor_cambiado)
        self.combo_compases_tr = QComboBox()
        for n in (2, 4, 8, 16):
            self.combo_compases_tr.addItem(f"{n} compases", n)
        self.combo_compases_tr.currentIndexChanged.connect(self._editor_cambiado)
        fila_tr = QHBoxLayout()
        fila_tr.addWidget(self.combo_transicion, 2)
        fila_tr.addWidget(self.combo_compases_tr, 1)
        form.addRow("Entrada:", fila_tr)

        self.combo_efecto = QComboBox()
        for clave, texto in mz.EFECTOS.items():
            self.combo_efecto.addItem(texto, clave)
        self.combo_efecto.currentIndexChanged.connect(self._editor_cambiado)
        form.addRow("E&fecto:", self.combo_efecto)

        self.spin_desde = QSpinBox()
        self.spin_desde.setRange(0, 999)
        self.spin_desde.setSuffix(" compases")
        self.spin_desde.setToolTip("Para saltarse la introducción")
        self.spin_desde.valueChanged.connect(self._editor_cambiado)
        self.spin_largo = QSpinBox()
        self.spin_largo.setRange(0, 999)
        self.spin_largo.setSpecialValueText("hasta el final")
        self.spin_largo.setSuffix(" compases")
        self.spin_largo.valueChanged.connect(self._editor_cambiado)
        fila_tramo = QHBoxLayout()
        fila_tramo.addWidget(etiqueta("saltar", envolver=False))
        fila_tramo.addWidget(self.spin_desde, 1)
        fila_tramo.addWidget(etiqueta("y usar", envolver=False))
        fila_tramo.addWidget(self.spin_largo, 1)
        form.addRow("Tramo:", fila_tramo)

        self.spin_ganancia = QDoubleSpinBox()
        self.spin_ganancia.setRange(-12, 12)
        self.spin_ganancia.setSingleStep(1)
        self.spin_ganancia.setSuffix(" dB")
        self.spin_ganancia.setToolTip("Las canciones ya se igualan de volumen solas; esto es un ajuste extra")
        self.spin_ganancia.valueChanged.connect(self._editor_cambiado)
        form.addRow("Volumen extra:", self.spin_ganancia)
        self.lbl_info = etiqueta("", "detalle")
        form.addRow(self.lbl_info)
        lay.addWidget(self.grupo_cancion)

        # 3. Mezcla
        grupo = QGroupBox("3. La mezcla")
        form2 = QFormLayout(grupo)
        self.spin_base = QDoubleSpinBox()
        self.spin_base.setRange(60, 200)
        self.spin_base.setDecimals(1)
        self.spin_base.setSingleStep(1)
        self.spin_base.setValue(120)
        self.spin_base.setSuffix(" BPM")
        self.spin_base.setAccessibleName("Tempo base de toda la mezcla")
        self.spin_base.valueChanged.connect(lambda _: self._refrescar_lista())
        self.btn_promedio = QPushButton("Usar el tempo del medio")
        self.btn_promedio.setToolTip("Propone el tempo que menos cambia a las canciones")
        self.btn_promedio.clicked.connect(self._usar_promedio)
        fila_base = QHBoxLayout()
        fila_base.addWidget(self.spin_base, 1)
        fila_base.addWidget(self.btn_promedio)
        form2.addRow("Tempo base:", fila_base)
        self.chk_final = QCheckBox("Terminar con un final apoteósico 🎆")
        self.chk_final.setChecked(self.prefs.final_apoteosico)
        self.chk_final.toggled.connect(self._prefs_mezcla)
        form2.addRow(self.chk_final)
        self.combo_formato = QComboBox()
        for f, t in (("MP3", "MP3 320 kbps"), ("FLAC", "FLAC (sin pérdida)"), ("WAV", "WAV 24 bits")):
            self.combo_formato.addItem(t, f)
        self.combo_formato.setCurrentIndex(max(0, self.combo_formato.findData(self.prefs.formato_mezcla)))
        self.combo_formato.currentIndexChanged.connect(self._prefs_mezcla)
        form2.addRow("Formato:", self.combo_formato)
        self.chk_audition = QCheckBox("También guardar las pistas sincronizadas para Audition")
        self.chk_audition.setChecked(self.prefs.exportar_audition)
        self.chk_audition.toggled.connect(self._prefs_mezcla)
        form2.addRow(self.chk_audition)
        lay.addWidget(grupo)

        self.btn_mezclar = QPushButton("🎛  &Crear mezcla")
        self.btn_mezclar.setObjectName("principal")
        self.btn_mezclar.clicked.connect(self.crear_mezcla)
        self.btn_cancelar = QPushButton("Cancelar")
        self.btn_cancelar.clicked.connect(self.cancelar)
        fila_b = QHBoxLayout()
        fila_b.addWidget(self.btn_mezclar, 1)
        fila_b.addWidget(self.btn_cancelar)
        lay.addLayout(fila_b)
        self.barra = QProgressBar()
        self.barra.setAccessibleName("Avance")
        self.barra.setRange(0, 100)
        self.barra.setValue(0)
        self.barra.setTextVisible(False)  # el avance se lee en el texto de estado
        lay.addWidget(self.barra)
        self.lbl_estado = etiqueta("Agrega canciones para empezar.", "estado")
        lay.addWidget(self.lbl_estado)

        fila_r = QHBoxLayout()
        self.btn_escuchar = QPushButton("▶  Escuchar la mezcla")
        self.btn_escuchar.clicked.connect(self._escuchar)
        self.btn_abrir = QPushButton("Abrir carpeta de mezclas")
        self.btn_abrir.clicked.connect(self._abrir_carpeta)
        self.btn_guardar = QPushButton("💾 Guardar lista…")
        self.btn_guardar.setToolTip("Guarda las canciones y ajustes para seguir otro día")
        self.btn_guardar.clicked.connect(self._guardar_proyecto)
        self.btn_cargar = QPushButton("📂 Abrir lista…")
        self.btn_cargar.clicked.connect(self._abrir_proyecto)
        for b in (self.btn_escuchar, self.btn_abrir, self.btn_guardar, self.btn_cargar):
            fila_r.addWidget(b)
        lay.addLayout(fila_r)

        QShortcut(QKeySequence("T"), self, context=Qt.WidgetWithChildrenShortcut, activated=self._tocar)
        QShortcut(QKeySequence("Ctrl+Up"), self, context=Qt.WidgetWithChildrenShortcut, activated=lambda: self._mover(-1))
        QShortcut(QKeySequence("Ctrl+Down"), self, context=Qt.WidgetWithChildrenShortcut, activated=lambda: self._mover(+1))
        QShortcut(QKeySequence("Delete"), self.lista, context=Qt.WidgetWithChildrenShortcut, activated=self._quitar)
        QShortcut(QKeySequence("Escape"), self, context=Qt.WidgetWithChildrenShortcut, activated=self.cancelar)
        self._actualizar()

    # ------------------------------------------------------- lista de canciones
    def _elegir_canciones(self) -> None:
        rutas, _ = QFileDialog.getOpenFileNames(self, "Elige las canciones", self.prefs.carpeta_descargas,
                                                FILTRO_AUDIO)
        if rutas:
            self.agregar(rutas)

    def agregar(self, rutas: list[str]) -> None:
        nuevas = []
        for r in rutas:
            p = Path(r)
            if not p.is_file() or p.suffix.lower() not in separador.EXTENSIONES_AUDIO:
                continue
            a = analisis.leer_cache(p)
            if a is not None:
                self.elementos.append(mz.Elemento(str(p), a.bpm, a.primer_compas, a.duracion))
            else:
                nuevas.append(str(p))
        if self.elementos and len(nuevas) < len(rutas):
            self.spin_base.setValue(mz.Proyecto(self.elementos).bpm_sugerido())
        self._refrescar_lista(seleccionar=len(self.elementos) - 1)
        if nuevas:
            self.pendientes_analisis += nuevas
            self._analizar_pendientes()

    def _analizar_pendientes(self) -> None:
        if self.tarea is not None or not self.pendientes_analisis:
            return
        archivos, self.pendientes_analisis = self.pendientes_analisis, []
        self._lanzar("analisis", "djbetonera.mezclador:tarea_analizar_lista", archivos=archivos)
        poner_estado(self.lbl_estado, "Detectando el ritmo de las canciones nuevas…")

    def _quitar(self) -> None:
        fila = self.lista.currentRow()
        if 0 <= fila < len(self.elementos) and self.tarea is None:
            self.elementos.pop(fila)
            self._refrescar_lista(seleccionar=min(fila, len(self.elementos) - 1))

    def _mover(self, delta: int) -> None:
        i = self.lista.currentRow()
        j = i + delta
        if self.tarea is None and 0 <= i < len(self.elementos) and 0 <= j < len(self.elementos):
            self.elementos[i], self.elementos[j] = self.elementos[j], self.elementos[i]
            self._refrescar_lista(seleccionar=j)
            self.lista.setFocus()

    def _texto_elemento(self, i: int, e: mz.Elemento) -> str:
        base = self.spin_base.value()
        cambio = (base / e.bpm - 1) * 100 if e.bpm else 0
        aviso = "  ⚠ cambio grande" if abs(cambio) > 15 else ""
        def minus(t: str) -> str:
            return t[:1].lower() + t[1:]

        entrada = "" if i == 0 else f" · entra con {minus(mz.TRANSICIONES[e.transicion])}"
        version = "" if e.version == "completa" else f" · {minus(mz.VERSIONES[e.version])}"
        efecto = "" if e.efecto == "ninguno" else f" · {minus(mz.EFECTOS[e.efecto])}"
        return f"{i + 1}. {e.nombre}  —  {e.bpm:.1f} BPM ({cambio:+.0f} %){aviso}{entrada}{version}{efecto}"

    def _refrescar_lista(self, seleccionar: int | None = None) -> None:
        actual = self.lista.currentRow() if seleccionar is None else seleccionar
        self.lista.blockSignals(True)
        self.lista.clear()
        for i, e in enumerate(self.elementos):
            item = QListWidgetItem(self._texto_elemento(i, e))
            item.setToolTip(e.archivo)
            self.lista.addItem(item)
        self.lista.blockSignals(False)
        if self.elementos:
            self.lista.setCurrentRow(max(0, min(actual, len(self.elementos) - 1)))
        self._seleccion_cambiada(self.lista.currentRow())

    # ------------------------------------------------------- editor de canción
    def _elemento_actual(self) -> mz.Elemento | None:
        i = self.lista.currentRow()
        return self.elementos[i] if 0 <= i < len(self.elementos) else None

    def _seleccion_cambiada(self, _fila: int) -> None:
        e = self._elemento_actual()
        self.toques.clear()
        self._cargando_editor = True
        try:
            if e is not None:
                self.spin_bpm.setValue(e.bpm)
                self.combo_version.clear()
                for v in mz.versiones_disponibles(e.archivo, self.prefs.carpeta_separadas):
                    self.combo_version.addItem(mz.VERSIONES[v], v)
                self.combo_version.setCurrentIndex(max(0, self.combo_version.findData(e.version)))
                self.combo_transicion.setCurrentIndex(self.combo_transicion.findData(e.transicion))
                self.combo_compases_tr.setCurrentIndex(max(0, self.combo_compases_tr.findData(
                    e.compases_transicion)))
                self.combo_efecto.setCurrentIndex(self.combo_efecto.findData(e.efecto))
                self.spin_desde.setValue(e.inicio_compas)
                self.spin_largo.setValue(e.compases or 0)
                self.spin_ganancia.setValue(e.ganancia_db)
                self.grupo_cancion.setTitle(f"2. Ajustes de «{e.nombre}»")
                primera = self.lista.currentRow() == 0
                self.combo_transicion.setEnabled(not primera)
                self.combo_compases_tr.setEnabled(not primera)
                total = int((e.duracion - e.primer_compas) / (240.0 / e.bpm)) if e.bpm else 0
                extra = "" if self.combo_version.count() > 1 else \
                    "  Para usar «sin voz» u otras versiones, sepárala primero en la pestaña 2."
                self.lbl_info.setText(f"Dura {_mmss(e.duracion)} ({total} compases).{extra}"
                                      + ("  La primera canción no tiene entrada." if primera else ""))
            else:
                self.grupo_cancion.setTitle("2. Ajustes de la canción elegida")
                self.lbl_info.setText("Elige una canción de la lista.")
        finally:
            self._cargando_editor = False
        self._actualizar()

    def _editor_cambiado(self, *_a) -> None:
        if self._cargando_editor:
            return
        e = self._elemento_actual()
        if e is None:
            return
        e.bpm = round(self.spin_bpm.value(), 3)
        e.version = self.combo_version.currentData() or "completa"
        e.transicion = self.combo_transicion.currentData()
        e.compases_transicion = self.combo_compases_tr.currentData()
        e.efecto = self.combo_efecto.currentData()
        e.inicio_compas = self.spin_desde.value()
        e.compases = self.spin_largo.value() or None
        e.ganancia_db = self.spin_ganancia.value()
        self._guardar_correccion(e)
        fila = self.lista.currentRow()
        item = self.lista.item(fila)
        if item is not None:
            item.setText(self._texto_elemento(fila, e))

    def _guardar_correccion(self, e: mz.Elemento) -> None:
        analisis.guardar_cache(e.archivo, analisis.Analisis(e.bpm, e.primer_compas, e.duracion, 1.0, True))

    def _tocar(self) -> None:
        e = self._elemento_actual()
        if e is None or self.tarea is not None:
            return
        ahora = time.monotonic()
        if self.toques and ahora - self.toques[-1] > 2.0:
            self.toques.clear()
        self.toques.append(ahora)
        bpm = analisis.bpm_desde_toques(self.toques)
        if bpm is None:
            poner_estado(self.lbl_estado, f"Sigue marcando… ({len(self.toques)} de 4 toques)")
        else:
            self.spin_bpm.setValue(bpm)
            poner_estado(self.lbl_estado, f"Tempo marcado: {bpm:.1f} BPM ({len(self.toques)} toques).")

    def _mover_compas(self, signo: int) -> None:
        e = self._elemento_actual()
        if e is None:
            return
        e.primer_compas = max(0.0, e.primer_compas + signo * 30.0 / e.bpm)
        self._guardar_correccion(e)
        poner_estado(self.lbl_estado, f"Inicio del compás de «{e.nombre}» movido "
                                      f"{'adelante' if signo > 0 else 'atrás'} medio pulso.")

    def _usar_promedio(self) -> None:
        if self.elementos:
            self.spin_base.setValue(mz.Proyecto(self.elementos).bpm_sugerido())

    def _prefs_mezcla(self, *_a) -> None:
        self.prefs.final_apoteosico = self.chk_final.isChecked()
        self.prefs.formato_mezcla = self.combo_formato.currentData()
        self.prefs.exportar_audition = self.chk_audition.isChecked()
        self.prefs.guardar()

    # ------------------------------------------------------------- mezcla
    def _proyecto(self) -> mz.Proyecto:
        return mz.Proyecto(elementos=self.elementos, bpm_base=self.spin_base.value(),
                           final_apoteosico=self.chk_final.isChecked(),
                           carpeta_separadas=self.prefs.carpeta_separadas)

    def crear_mezcla(self) -> None:
        if self.tarea is not None:
            return
        if not self.elementos:
            poner_estado(self.lbl_estado, "✖ Agrega al menos una canción.", "error")
            return
        self.reproductor.detener()
        nombre = f"Mezcla {datetime.now():%Y-%m-%d %H%M}"
        carpeta = Path(self.prefs.carpeta_mezclas)
        formato = self.combo_formato.currentData()
        salida = carpeta / f"{nombre}.{formato.lower()}"
        audition = str(carpeta / f"{nombre} - pistas para Audition") if self.chk_audition.isChecked() else None
        self._lanzar("mezcla", "djbetonera.mezclador:tarea_mezclar", proyecto=asdict(self._proyecto()),
                     salida=str(salida), formato=formato, carpeta_audition=audition)
        poner_estado(self.lbl_estado, "Preparando la mezcla…")

    def _lanzar(self, tipo: str, destino: str, **kwargs) -> None:
        self.tipo_tarea = tipo
        self.tarea = TareaEnProceso(destino, **kwargs).iniciar()
        self.inicio = time.monotonic()
        self.barra.setRange(0, 0)
        self.temporizador.start()
        self._actualizar()

    def cancelar(self) -> None:
        if self.tarea is not None:
            self.tarea.cancelar()
            self._fin()
            self.barra.setRange(0, 100)
            self.barra.setValue(0)
            poner_estado(self.lbl_estado, "Cancelado.")

    def ocupada(self) -> bool:
        return self.tarea is not None

    def _revisar(self) -> None:
        if self.tarea is None:
            return
        tiempo = _mmss(time.monotonic() - self.inicio)
        for av in self.tarea.leer_avances():
            if av.tipo == "listo":
                tipo = self.tipo_tarea
                self._fin()
                self.barra.setRange(0, 100)
                self.barra.setValue(100)
                if tipo == "analisis":
                    self._recibir_analisis(av.resultado or [])
                else:
                    self.ultima_mezcla = Path(av.archivos[0])
                    extra = " Las pistas para Audition quedaron en la misma carpeta." \
                        if len(av.archivos) > 1 else ""
                    poner_estado(self.lbl_estado, f"✔ ¡Mezcla lista en {tiempo}! "
                                                  f"{self.ultima_mezcla.name}.{extra}", "exito")
                    self.btn_escuchar.setFocus()
                self._actualizar()
                self._analizar_pendientes()
                return
            if av.tipo == "error":
                self._fin()
                self.barra.setRange(0, 100)
                self.barra.setValue(0)
                poner_estado(self.lbl_estado, f"✖ {av.mensaje}", "error")
                self._analizar_pendientes()
                return
            if av.porcentaje is not None:
                self.barra.setRange(0, 100)
                self.barra.setValue(int(av.porcentaje))
            if av.mensaje:
                self._mensaje = av.mensaje
        self.lbl_estado.setText(f"{getattr(self, '_mensaje', 'Trabajando…')}   (tiempo: {tiempo})")

    def _recibir_analisis(self, resultados: list[dict]) -> None:
        errores = []
        for r in resultados:
            if "error" in r:
                errores.append(Path(r["archivo"]).name)
                continue
            self.elementos.append(mz.Elemento(r["archivo"], r["bpm"], r["primer_compas"], r["duracion"]))
        if self.elementos:
            self.spin_base.setValue(mz.Proyecto(self.elementos).bpm_sugerido())
        self._refrescar_lista(seleccionar=len(self.elementos) - 1)
        if errores:
            poner_estado(self.lbl_estado, "✖ No se pudo leer: " + ", ".join(errores), "error")
        else:
            poner_estado(self.lbl_estado, "✔ Ritmo detectado. Revisa el orden y presiona «Crear mezcla».",
                         "exito")

    def _fin(self) -> None:
        self.temporizador.stop()
        self.tarea = None
        self.tipo_tarea = ""
        self._mensaje = ""
        self._actualizar()

    # ------------------------------------------------------------ varios
    def _escuchar(self) -> None:
        if self.ultima_mezcla and self.ultima_mezcla.exists():
            self.reproductor.alternar(str(self.ultima_mezcla))

    def _abrir_carpeta(self) -> None:
        if self.ultima_mezcla and self.ultima_mezcla.exists():
            abrir_en_explorador(self.ultima_mezcla)
            return
        Path(self.prefs.carpeta_mezclas).mkdir(parents=True, exist_ok=True)
        abrir_en_explorador(Path(self.prefs.carpeta_mezclas))

    def _guardar_proyecto(self) -> None:
        Path(self.prefs.carpeta_mezclas).mkdir(parents=True, exist_ok=True)
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar la lista de la mezcla",
                                              str(Path(self.prefs.carpeta_mezclas) / "Mi mezcla.djbmezcla"),
                                              FILTRO_PROYECTO)
        if ruta:
            if not ruta.endswith(".djbmezcla"):
                ruta += ".djbmezcla"
            self._proyecto().guardar(ruta)
            poner_estado(self.lbl_estado, f"✔ Lista guardada: {Path(ruta).name}", "exito")

    def _abrir_proyecto(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(self, "Abrir una lista de mezcla", self.prefs.carpeta_mezclas,
                                              FILTRO_PROYECTO)
        if not ruta:
            return
        try:
            p = mz.Proyecto.cargar(ruta)
        except (OSError, ValueError, TypeError):
            poner_estado(self.lbl_estado, "✖ No se pudo abrir esa lista.", "error")
            return
        faltan = [e.nombre for e in p.elementos if not Path(e.archivo).exists()]
        self.elementos = [e for e in p.elementos if Path(e.archivo).exists()]
        self.spin_base.setValue(p.bpm_base)
        self.chk_final.setChecked(p.final_apoteosico)
        self._refrescar_lista(seleccionar=0)
        if faltan:
            poner_estado(self.lbl_estado, "Algunas canciones ya no están: " + ", ".join(faltan), "error")
        else:
            poner_estado(self.lbl_estado, f"✔ Lista abierta: {Path(ruta).name}", "exito")

    def _actualizar(self) -> None:
        ocupada = self.tarea is not None
        hay = bool(self.elementos)
        e = self._elemento_actual()
        for w in (self.btn_agregar, self.btn_cargar):
            w.setEnabled(not ocupada)
        for w in (self.btn_quitar, self.btn_subir, self.btn_bajar):
            w.setEnabled(not ocupada and e is not None)
        self.grupo_cancion.setEnabled(not ocupada and e is not None)
        self.btn_mezclar.setEnabled(not ocupada and hay)
        self.btn_cancelar.setEnabled(ocupada)
        self.btn_guardar.setEnabled(hay)
        self.btn_promedio.setEnabled(hay and not ocupada)
        existe = bool(self.ultima_mezcla and self.ultima_mezcla.exists())
        self.btn_escuchar.setEnabled(existe)
        sonando = existe and self.reproductor.actual == str(self.ultima_mezcla)
        self.btn_escuchar.setText("■  Detener" if sonando else "▶  Escuchar la mezcla")
