"""Pestaña ③: editor multipista para armar megamixes."""

from __future__ import annotations

import os
import queue
import shutil
import threading
import time
import traceback
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QScrollArea,
    QTabWidget,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ... import analisis, config
from ... import mezclador as mz
from ...audio import SR
from ...config import Preferencias
from .. import iconos
from ...editor import armado
from ...editor.motor import Motor, exportar
from ...editor.reproduccion import Reproduccion
from ...editor.sesion import EXTENSION, Clip, Sesion
from ..componentes import Reproductor, abrir_en_explorador, etiqueta, poner_estado
from ..mensajes import Animador
from ..hilos import HiloFondo
from ..estilos import TEMAS
from .biblioteca import Biblioteca
from .linea_tiempo import ALTO_REGLA, ANCHO_CABECERA, Cabeceras, Regla, VistaPistas, formato_tiempo

IMANES = [("Imán: compás", 4.0), ("Imán: pulso", 1.0), ("Imán: ½ pulso", 0.5), ("Sin imán", 0.0)]


def analisis_para(archivo: str, prefs: Preferencias, servidor=None) -> analisis.Analisis:
    """Tempo y primer compás. Con `servidor`, en el proceso aparte (no traba la ventana ni el sonido).
    Las pistas separadas usan el ritmo de su canción original (son idénticas en tiempo)."""
    if servidor is not None:
        from ...editor.servidor import ANALIZAR

        return servidor.llamar(ANALIZAR, str(archivo), prefs.carpeta_separadas, prefs.carpeta_descargas)
    from ...editor import trabajos

    return trabajos.analizar(str(archivo), prefs.carpeta_separadas, prefs.carpeta_descargas)


class TrabajoCancelado(Exception):
    """La persona pidió cancelar (botón «Cancelar» o tecla Esc)."""


# Trabajos largos que la persona puede cancelar desde el editor.
CANCELABLES = ("exportado", "armado")


class Trabajador(HiloFondo):
    """Hilo de fondo: prepara audio, analiza ritmo y exporta, sin congelar la interfaz."""
    hecho = Signal(str, object)
    progreso = Signal(str, float)  # nombre del clip, porcentaje

    def __init__(self):
        super().__init__()
        self.cola: queue.Queue = queue.Queue()
        self.actual = ""  # tipo de la tarea que se está haciendo ahora
        self._parar = threading.Event()

    def revisar(self) -> None:
        """Llamar seguido dentro de un trabajo largo: corta si se pidió cancelar."""
        if self._parar.is_set():
            raise TrabajoCancelado()

    def cancelar(self, tipos=CANCELABLES, avisar_pendientes: bool = True) -> bool:
        """Cancela el trabajo en curso y los que esperan en la cola, si son de estos tipos.
        Devuelve True si había algo que cancelar."""
        quitados = []
        with self.cola.mutex:
            quedan = [t for t in self.cola.queue if not (t and t[0] in tipos)]
            quitados = [t for t in self.cola.queue if t and t[0] in tipos]
            self.cola.queue.clear()
            self.cola.queue.extend(quedan)
        hubo = bool(quitados)
        if self.actual in tipos:
            self._parar.set()
            hubo = True
        if avisar_pendientes:
            for t in quitados:
                self.hecho.emit(t[0], ("cancelado", None))
        return hubo

    def encargar(self, tipo: str, funcion, *args) -> None:
        self.cola.put((tipo, funcion, args))

    def ocupado_en(self, tipo: str) -> bool:
        return self.actual == tipo or any(t and t[0] == tipo for t in list(self.cola.queue))

    def run(self) -> None:
        while True:
            tarea = self.cola.get()
            if tarea is None:
                return
            tipo, funcion, args = tarea
            self._parar.clear()
            self.actual = tipo
            try:
                self.hecho.emit(tipo, ("ok", funcion(*args)))
            except TrabajoCancelado:
                self.hecho.emit(tipo, ("cancelado", None))
            except Exception as e:  # noqa: BLE001
                import logging

                logging.getLogger("djbetonera").error("Error en tarea «%s»:\n%s", tipo, traceback.format_exc())
                self.hecho.emit(tipo, ("error", (e, traceback.format_exc())))
            finally:
                self.actual = ""

    def terminar(self) -> None:
        """Descarta lo que falte y termina. Es un hilo daemon: si algo largo sigue en curso,
        se corta al salir sin abortar la aplicación."""
        try:
            while True:
                self.cola.get_nowait()
        except queue.Empty:
            pass
        self.cola.put(None)
        self.wait(3000)


class PestanaEditor(QWidget):
    def __init__(self, prefs: Preferencias, reproductor: Reproductor):
        super().__init__()
        self.prefs = prefs
        self.reproductor = reproductor
        self.motor = Motor()
        self.motor.carpeta_separadas = prefs.carpeta_separadas
        # Lo pesado (ritmo, tempo, efectos, exportar) va a un proceso aparte: así la ventana
        # y el sonido no se traban (DJB_SIN_PROCESO=1 lo hace todo aquí, para pruebas rápidas).
        self.servidor = None
        if os.environ.get("DJB_SIN_PROCESO") != "1":
            from ...editor.servidor import servidor

            self.servidor = servidor()
            self.servidor.iniciar()
            self.motor.servidor = self.servidor
        self.reproduccion = Reproduccion()
        self.colores = self._colores()
        self.historial: list[str] = []
        self.rehacer_pila: list[str] = []
        self.cabezal_pulsos = 0.0
        # id del clip → «huella» de lo que se está preparando (fuente + efecto). Si el clip cambia
        # mientras tanto, la huella cambia y se vuelve a encargar (antes quedaban clips mudos).
        self.pendientes: dict[int, str] = {}
        self.fallidos: dict[int, str] = {}
        self.ruta_sesion: Path | None = None
        self.sesion = self._cargar_autoguardado()
        self.sesion.carpeta_separadas = prefs.carpeta_separadas
        self.trabajador = Trabajador()
        self.trabajador.hecho.connect(self._trabajo_hecho)
        self.trabajador.progreso.connect(self._progreso_preparado)
        self.trabajador.start()
        self.temporizador = QTimer(self)
        self.temporizador.setInterval(33)
        self.temporizador.timeout.connect(self._tic)
        self._construir()
        self.recargar_todo()
        if self.aviso_inicio:
            poner_estado(self.lbl_estado, self.aviso_inicio, "error")

    # =============================================================== UI
    def _colores(self) -> dict:
        tema = TEMAS.get(self.prefs.tema, TEMAS["oscuro"])
        return {**tema, "oscuro": self.prefs.tema != "claro"}

    def _construir(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 4)
        lay.setSpacing(4)

        # Distribución tipo Audition: arriba una sola barra de herramientas, al centro la línea de
        # tiempo (lo más grande posible) y abajo el transporte con el reloj y el estado.
        # --- abajo: transporte
        t = QHBoxLayout()
        t.setSpacing(6)
        self.btn_inicio = QPushButton("⏮")
        self.btn_inicio.setToolTip("Ir al comienzo (Inicio)")
        self.btn_inicio.setAccessibleName("Ir al comienzo")
        self.btn_play = QPushButton("▶ Escuchar")
        self.btn_play.setObjectName("principal")
        self.btn_play.setToolTip("Reproducir o pausar (barra espaciadora)")
        self.btn_stop = QPushButton("■ Detener")
        self.btn_stop.setToolTip("Detener y volver a donde empezaste")
        self.lbl_tiempo = QLabel("0:00.0")
        self.lbl_tiempo.setObjectName("reloj")
        self.lbl_tiempo.setAccessibleName("Posición del cabezal: minutos, segundos, compás y pulso")
        self.lbl_tiempo.setToolTip("Minutos:segundos · compás.pulso")
        for b in (self.btn_inicio, self.btn_play, self.btn_stop):
            t.addWidget(b)
        t.addWidget(self.lbl_tiempo)
        herramientas_derecha = []  # el campo ya dice «BPM» y explica el tempo en su ayuda
        self.spin_bpm = QDoubleSpinBox()
        self.spin_bpm.setRange(60, 200)
        self.spin_bpm.setDecimals(1)
        self.spin_bpm.setSuffix(" BPM")
        self.spin_bpm.setKeyboardTracking(False)
        self.spin_bpm.setAccessibleName("Tempo base de la mezcla")
        self.spin_bpm.setToolTip("Todas las canciones se ajustan a este tempo, sin cambiar el tono")
        herramientas_derecha.append(self.spin_bpm)
        self.combo_iman = QComboBox()
        for texto, valor in IMANES:
            self.combo_iman.addItem(texto, valor)
        self.combo_iman.setToolTip("Imán: a qué se pegan los clips al moverlos")
        self.combo_iman.setAccessibleName("Imán de la cuadrícula")
        herramientas_derecha.append(self.combo_iman)
        self.btn_zoom_menos = QPushButton("−")
        self.btn_zoom_menos.setToolTip("Alejar (Ctrl + rueda del mouse)")
        self.btn_zoom_menos.setAccessibleName("Alejar")
        self.btn_zoom_mas = QPushButton("+")
        self.btn_zoom_mas.setToolTip("Acercar (Ctrl + rueda del mouse)")
        self.btn_zoom_mas.setAccessibleName("Acercar")
        self.btn_metronomo = QPushButton("🥁")
        self.btn_metronomo.setCheckable(True)
        self.btn_metronomo.setAccessibleName("Metrónomo al escuchar")
        self.btn_ver_todo = QPushButton("Ver todo")
        self.btn_ver_todo.setToolTip("Ajustar el zoom para ver toda la mezcla")
        herramientas_derecha += [self.btn_zoom_menos, self.btn_zoom_mas, self.btn_ver_todo]
        t.insertWidget(3, self.btn_metronomo)
        for b in (self.btn_inicio, self.btn_stop, self.btn_zoom_menos, self.btn_zoom_mas, self.btn_ver_todo,
                  self.btn_metronomo):
            b.setObjectName("botonCompacto")
        self.btn_play.setProperty("compacto", True)

        # --- arriba: barra de herramientas
        a = QHBoxLayout()
        a.setSpacing(6)
        self.btn_armar = QPushButton("🪄 Armar automático…")
        self.btn_armar.setToolTip("Encadena las canciones elegidas en la biblioteca, ya al ritmo")
        self.btn_pista = QPushButton("＋ Pista")
        self.btn_deshacer = QPushButton("↶")
        self.btn_deshacer.setAccessibleName("Deshacer")
        self.btn_rehacer = QPushButton("↷")
        self.btn_rehacer.setAccessibleName("Rehacer")
        self.btn_archivo = QPushButton("📁 Mezcla ▾")
        self.btn_archivo.setAccessibleName("Menú de la mezcla: nueva, abrir, guardar, pistas para Audition")
        from PySide6.QtWidgets import QMenu

        menu = QMenu(self.btn_archivo)
        self.acc_nueva = menu.addAction("Nueva mezcla", self.nueva_sesion)
        self.acc_abrir = menu.addAction("Abrir mezcla guardada…", self.abrir_sesion)
        self.acc_guardar = menu.addAction("Guardar mezcla…\tCtrl+S", self.guardar_sesion)
        menu.addSeparator()
        self.acc_pistas = menu.addAction("Exportar pistas para Audition…", self.exportar_pistas)
        menu.addSeparator()
        self.acc_lista = menu.addAction("Lista de la mezcla (datos de cada tema)…\tCtrl+L", self.mostrar_lista)
        self.acc_abrir_lista = menu.addAction("Abrir una lista exportada…", self._abrir_lista_dialogo)
        self.acc_pistas.setToolTip("Un WAV por pista, todos del mismo largo y ya sincronizados")
        menu.setToolTipsVisible(True)
        self.btn_archivo.setMenu(menu)
        self.btn_lista = QPushButton("☰ Lista")
        self.btn_lista.setToolTip("Ver los datos de cada tema (título, artista, formato, BPM, duración) y "
                                  "exportarlos como texto (Ctrl+L)")
        self.btn_lista.setAccessibleName("Lista de la mezcla con los datos de cada tema")
        self.btn_lista.clicked.connect(self.mostrar_lista)
        self.btn_exportar = QPushButton("💾 Exportar mezcla…")
        self.btn_exportar.setObjectName("principal")
        self.btn_exportar.setProperty("compacto", True)
        from PySide6.QtWidgets import QSizePolicy as _Pol

        self.btn_exportar.setSizePolicy(_Pol.Fixed, _Pol.Fixed)
        for b in (self.btn_armar, self.btn_pista, self.btn_deshacer, self.btn_rehacer, self.btn_archivo, self.btn_lista):
            b.setObjectName("botonCompacto")
            a.addWidget(b)
        a.addStretch(1)
        from PySide6.QtWidgets import QSizePolicy

        for w in herramientas_derecha:
            a.addWidget(w)
        for i in range(a.count()):  # que ningún botón se recorte: se achica el espacio libre, no el texto
            w = a.itemAt(i).widget()
            if isinstance(w, QPushButton):
                w.setSizePolicy(QSizePolicy.Fixed, w.sizePolicy().verticalPolicy())
        a.addSpacing(8)
        a.addWidget(self.btn_exportar)
        lay.addLayout(a)

        # --- centro: biblioteca | línea de tiempo + propiedades
        self.biblioteca = Biblioteca(self.prefs, self.reproductor)
        self.vista = VistaPistas(self)
        self.regla = Regla(self, self.vista)
        self.cabeceras = Cabeceras(self, self.vista)
        tl = QWidget()
        g = QGridLayout(tl)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(0)
        esquina = QWidget()
        esquina.setFixedSize(ANCHO_CABECERA, ALTO_REGLA)
        g.addWidget(esquina, 0, 0)
        g.addWidget(self.regla, 0, 1)
        g.addWidget(self.cabeceras, 1, 0)
        g.addWidget(self.vista, 1, 1)
        self.propiedades = self._panel_propiedades()
        izquierda = QTabWidget()
        izquierda.setObjectName("pestanasLaterales")
        izquierda.addTab(self.biblioteca, "Biblioteca")
        izquierda.addTab(self._con_scroll(self.propiedades), "Clip")
        izquierda.setTabToolTip(1, "Propiedades del clip elegido (doble clic en un clip)")
        self.lateral = izquierda
        centro = QSplitter(Qt.Horizontal)
        centro.addWidget(izquierda)
        centro.addWidget(tl)
        centro.setStretchFactor(0, 0)
        centro.setStretchFactor(1, 1)
        centro.setSizes([250, 1100])
        lay.addWidget(centro, 1)

        # --- estado (en la misma barra del transporte, abajo)
        e = t
        self.lbl_estado = etiqueta("", "detalle")
        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        self.barra.setMaximumWidth(260)
        self.barra.setVisible(False)
        self.lbl_animo = etiqueta("", "detalle")
        self.lbl_animo.setStyleSheet("font-style: italic;")
        self.animo = Animador(self.lbl_animo)
        self.btn_cancelar = QPushButton("Cancelar")
        self.btn_cancelar.setVisible(False)
        self.btn_cancelar.clicked.connect(self.cancelar_trabajo)
        e.addSpacing(10)
        e.addWidget(self.lbl_estado, 1)
        e.addWidget(self.lbl_animo)
        e.addWidget(self.barra)
        e.addWidget(self.btn_cancelar)
        lay.addLayout(e)

        # --- conexiones
        self.btn_inicio.clicked.connect(lambda: self.buscar(0.0))
        self.btn_play.clicked.connect(self.alternar_reproduccion)
        self.btn_stop.clicked.connect(self.detener)
        self.spin_bpm.valueChanged.connect(self._bpm_cambiado)
        self.combo_iman.currentIndexChanged.connect(self._iman_cambiado)
        self.btn_zoom_menos.clicked.connect(lambda: self.vista.zoom(0.75))
        self.btn_zoom_mas.clicked.connect(lambda: self.vista.zoom(1.33))
        self.btn_ver_todo.clicked.connect(self.ver_todo)
        self.btn_armar.clicked.connect(self.armar_automaticamente)
        self.btn_pista.clicked.connect(lambda: (self.guardar_historial(), self.agregar_pista()))
        self.btn_deshacer.clicked.connect(self.deshacer)
        self.btn_rehacer.clicked.connect(self.rehacer)
        self.btn_exportar.clicked.connect(self.exportar_mezcla)
        self.btn_metronomo.toggled.connect(self._metronomo)
        self.vista.seleccion.connect(self._seleccion)
        self.vista.soltado.connect(self.soltar)
        self.vista.buscar.connect(self.buscar)
        self.biblioteca.agregar.connect(self._agregar_desde_biblioteca)
        self.biblioteca.pistas_disponibles = lambda: [(p.id, p.nombre) for p in self.sesion.pistas]
        self.biblioteca.agregar_en_pista.connect(self._agregar_en_pista)

        ctx = Qt.WidgetWithChildrenShortcut
        QShortcut(QKeySequence("Space"), self, context=ctx, activated=self.alternar_reproduccion)
        QShortcut(QKeySequence("Home"), self, context=ctx, activated=lambda: self.buscar(0.0))
        QShortcut(QKeySequence("Ctrl+Z"), self, context=ctx, activated=self.deshacer)
        QShortcut(QKeySequence("Ctrl+Y"), self, context=ctx, activated=self.rehacer)
        QShortcut(QKeySequence("Ctrl+Shift+Z"), self, context=ctx, activated=self.rehacer)
        QShortcut(QKeySequence("Ctrl+D"), self, context=ctx, activated=self.duplicar_clip)
        QShortcut(QKeySequence("S"), self.vista, context=ctx, activated=self.dividir_clip)
        QShortcut(QKeySequence("Ctrl+S"), self, context=ctx, activated=self.guardar_sesion)
        QShortcut(QKeySequence("Ctrl+E"), self, context=ctx, activated=self.exportar_mezcla)
        QShortcut(QKeySequence("Ctrl+L"), self, context=ctx, activated=self.mostrar_lista)
        QShortcut(QKeySequence("Escape"), self, context=ctx, activated=self.cancelar_trabajo)
        QShortcut(QKeySequence("T"), self.vista, context=ctx, activated=self.marcar_ritmo)
        QShortcut(QKeySequence("M"), self.vista, context=ctx, activated=self.btn_metronomo.toggle)

    @staticmethod
    def _con_scroll(w: QWidget) -> QScrollArea:
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setFrameShape(QScrollArea.NoFrame)
        area.setWidget(w)
        return area

    def _panel_propiedades(self) -> QWidget:
        g = QWidget()
        g.setAccessibleName("Propiedades del clip elegido")
        form = QFormLayout(g)
        form.setContentsMargins(8, 4, 8, 6)
        form.setVerticalSpacing(5)
        form.setHorizontalSpacing(8)
        self.lbl_clip = etiqueta("Elige un clip en la línea de tiempo.", "detalle")
        form.addRow(self.lbl_clip)

        def spin(minimo, maximo, paso, sufijo, decimales=2, nombre=""):
            w = QDoubleSpinBox()
            w.setRange(minimo, maximo)
            w.setSingleStep(paso)
            w.setDecimals(decimales)
            w.setSuffix(sufijo)
            w.setKeyboardTracking(False)
            w.setAccessibleName(nombre)
            return w

        self.p_compas = spin(1, 9999, 0.25, "", 2, "Compás donde empieza el clip")
        self.p_compas.setToolTip("Compás donde empieza (1.50 = a mitad del compás 1)")
        self.p_duracion = spin(0.25, 9999, 1, " compases", 2, "Duración en compases")
        self.p_fi = spin(0, 64, 1, " pulsos", 1, "Fundido de entrada en pulsos")
        self.p_fo = spin(0, 64, 1, " pulsos", 1, "Fundido de salida en pulsos")
        self.p_vol = spin(-30, 12, 1, " dB", 1, "Volumen del clip")
        self.p_efecto = QComboBox()
        self.p_efecto.setAccessibleName("Efecto del clip")
        for clave, texto in mz.EFECTOS.items():
            self.p_efecto.addItem(texto, clave)
        self.p_version = QComboBox()
        self.p_version.setAccessibleName("Versión de la canción")
        self.p_tono = QSpinBox()
        self.p_tono.setRange(-7, 7)
        self.p_tono.setSuffix(" semitonos")
        self.p_tono.setKeyboardTracking(False)
        self.p_tono.setAccessibleName("Tono del clip en semitonos")
        for texto, w in [("Compás", self.p_compas), ("Dura", self.p_duracion), ("Entrada", self.p_fi),
                         ("Salida", self.p_fo), ("Volumen", self.p_vol), ("Efecto", self.p_efecto),
                         ("Versión", self.p_version), ("Tono", self.p_tono)]:
            form.addRow(texto + ":", w)
        self.p_bpm = spin(40, 220, 0.5, " BPM", 2, "Tempo original de la canción")
        self.p_tap = QPushButton("👆 Marcar (T)")
        self.p_tap.setObjectName("botonCompacto")
        fila_bpm = QHBoxLayout()
        fila_bpm.addWidget(self.p_bpm, 1)
        fila_bpm.addWidget(self.p_tap)
        form.addRow("Tempo orig.:", fila_bpm)
        self.p_atras = QPushButton("◀ ½ pulso")
        self.p_adelante = QPushButton("½ pulso ▶")
        fila_pulso = QHBoxLayout()
        for b in (self.p_atras, self.p_adelante):
            b.setObjectName("botonCompacto")
            fila_pulso.addWidget(b)
        form.addRow("Pulso:", fila_pulso)
        self.p_fi.setToolTip("Fundido de entrada, en pulsos")
        self.p_fo.setToolTip("Fundido de salida, en pulsos")
        self.p_dividir = QPushButton("✂ Dividir")
        self.p_dividir.setToolTip("Corta el clip en el cabezal, la línea roja (tecla S)")
        self.p_duplicar = QPushButton("⧉ Duplicar")
        self.p_duplicar.setToolTip("Ctrl + D")
        self.p_eliminar = QPushButton("🗑")
        self.p_eliminar.setToolTip("Eliminar el clip (tecla Supr)")
        self.p_eliminar.setAccessibleName("Eliminar el clip")
        botones = QHBoxLayout()
        for b in (self.p_dividir, self.p_duplicar, self.p_eliminar):
            b.setObjectName("botonCompacto")
            botones.addWidget(b)
        form.addRow(botones)
        self.p_compas.valueChanged.connect(lambda v: self._prop("inicio", (v - 1) * 4))
        self.p_duracion.valueChanged.connect(lambda v: self._prop("duracion_compases", v))
        self.p_fi.valueChanged.connect(lambda v: self._prop("fundido_entrada", self.sesion.segundos(v)))
        self.p_fo.valueChanged.connect(lambda v: self._prop("fundido_salida", self.sesion.segundos(v)))
        self.p_vol.valueChanged.connect(lambda v: self._prop("ganancia_db", v))
        self.p_efecto.currentIndexChanged.connect(lambda _: self._prop("efecto", self.p_efecto.currentData()))
        self.p_version.currentIndexChanged.connect(
            lambda _: self.p_version.currentData() and self._prop("version", self.p_version.currentData()))
        self.p_tono.valueChanged.connect(lambda v: self._prop("tono", int(v)))
        self.p_bpm.valueChanged.connect(lambda v: self._prop("bpm_fuente", round(v, 3)))
        self.p_tap.clicked.connect(self.marcar_ritmo)
        self.p_atras.clicked.connect(lambda: self.mover_pulso(-1))
        self.p_adelante.clicked.connect(lambda: self.mover_pulso(+1))
        self._toques: list[float] = []
        self.p_dividir.clicked.connect(self.dividir_clip)
        self.p_duplicar.clicked.connect(self.duplicar_clip)
        self.p_eliminar.clicked.connect(self.eliminar_clip)
        self._cargando = False
        return g

    # ========================================================== sesión
    def _ruta_auto(self) -> Path:
        return config.carpeta_datos_app() / f"sesion_actual{EXTENSION}"

    def _cargar_autoguardado(self) -> Sesion:
        """Abre la mezcla de la última vez. Si el archivo está dañado no se pisa: se aparta con
        otro nombre y se usa la copia de respaldo (.bak)."""
        self.aviso_inicio = ""
        ruta = self._ruta_auto()
        if not ruta.exists():
            return Sesion.nueva(4, 120.0)
        try:
            s = Sesion.abrir(ruta)
            if s.pistas:
                return s
        except (OSError, ValueError, TypeError, KeyError):
            apartado = ruta.with_name(f"sesion_dañada_{datetime.now():%Y%m%d-%H%M%S}{EXTENSION}")
            try:
                ruta.replace(apartado)
            except OSError:
                pass
            respaldo = ruta.with_name(ruta.name + ".bak")
            try:
                s = Sesion.abrir(respaldo)
                self.aviso_inicio = "Se recuperó tu última mezcla desde la copia de respaldo."
                return s
            except (OSError, ValueError, TypeError, KeyError):
                self.aviso_inicio = (f"La mezcla anterior no se pudo abrir; quedó guardada como «{apartado.name}» "
                                     "por si se puede recuperar.")
        return Sesion.nueva(4, 120.0)

    def autoguardar(self) -> None:
        """Agenda el guardado (se agrupan los cambios seguidos, como al mover el volumen)."""
        if not hasattr(self, "_temporizador_guardado"):
            self._temporizador_guardado = QTimer(self)
            self._temporizador_guardado.setSingleShot(True)
            self._temporizador_guardado.setInterval(700)
            self._temporizador_guardado.timeout.connect(self.guardar_ahora)
        self._temporizador_guardado.start()

    def guardar_ahora(self) -> None:
        ahora = time.monotonic()
        respaldo = ahora - getattr(self, "_ultimo_respaldo", 0.0) > 60  # .bak como mucho cada minuto
        try:
            self.sesion.guardar(self._ruta_auto(), respaldo=respaldo)
            if respaldo:
                self._ultimo_respaldo = ahora
        except OSError:
            pass

    def guardar_historial(self) -> None:
        self.historial.append(self.sesion.a_json())
        self.historial = self.historial[-80:]
        self.rehacer_pila.clear()
        self._actualizar_botones()

    def _restaurar(self, texto: str) -> None:
        self.sesion = Sesion.desde_json(texto)
        self.sesion.carpeta_separadas = self.prefs.carpeta_separadas
        self.recargar_todo()

    def deshacer(self) -> None:
        if self.historial:
            self.rehacer_pila.append(self.sesion.a_json())
            self._restaurar(self.historial.pop())
            poner_estado(self.lbl_estado, "Deshecho.")

    def rehacer(self) -> None:
        if self.rehacer_pila:
            self.historial.append(self.sesion.a_json())
            self._restaurar(self.rehacer_pila.pop())
            poner_estado(self.lbl_estado, "Rehecho.")

    def recargar_todo(self) -> None:
        self._refrescar_lista()
        self.spin_bpm.blockSignals(True)
        self.spin_bpm.setValue(self.sesion.bpm)
        self.spin_bpm.blockSignals(False)
        self.cabeceras.reconstruir()
        self.vista.reconstruir()
        self.preparar_todo()
        self._actualizar_reproduccion()
        self._seleccion(self.vista.seleccionado())
        self._actualizar_botones()
        self._actualizar_reloj()
        self.autoguardar()

    def sesion_editada(self, rehacer_audio: bool = True) -> None:
        """Llamar después de cualquier cambio (el historial se guarda ANTES del cambio)."""
        self._refrescar_lista()
        self.vista.reconstruir()
        if rehacer_audio:
            self.preparar_todo()
        self._actualizar_reproduccion()
        self._seleccion(self.vista.seleccionado())
        self._actualizar_botones()
        self.autoguardar()

    def al_mover_clip(self, clip_id: int) -> None:
        self.vista.ajustar_escena()
        # Al arrastrar llegan decenas de movimientos por segundo: el sonido se actualiza
        # como mucho cada 80 ms (antes, en cada movimiento, revisando el disco).
        if not hasattr(self, "_temporizador_mover"):
            self._temporizador_mover = QTimer(self)
            self._temporizador_mover.setSingleShot(True)
            self._temporizador_mover.setInterval(80)
            self._temporizador_mover.timeout.connect(self._actualizar_reproduccion)
        if not self._temporizador_mover.isActive():
            self._temporizador_mover.start()
        if self.vista.seleccionado() == clip_id:
            self._seleccion(clip_id)

    # ====================================================== preparación
    def _huella(self, c: Clip) -> str:
        bpm = self.sesion.bpm
        fx = self.motor.clave_procesado(c, bpm) if c.efecto != "ninguno" else ""
        return self.motor.clave_fuente(c, bpm) + "|" + fx

    def clip_listo(self, c: Clip) -> bool:
        bpm = self.sesion.bpm
        return self.motor.lista(c, bpm) and (c.efecto == "ninguno" or self.motor.procesado(c, bpm) is not None)

    def preparar_todo(self) -> None:
        vivos = {c.id for c in self.sesion.clips}
        self.fallidos = {k: v for k, v in self.fallidos.items() if k in vivos}
        for c in self.sesion.clips:
            if self.clip_listo(c):
                self.fallidos.pop(c.id, None)
                continue
            huella = self._huella(c)
            if self.pendientes.get(c.id) == huella or self.fallidos.get(c.id) == huella:
                continue
            self.pendientes[c.id] = huella
            self.trabajador.encargar("preparado", self._preparar_uno, replace(c), self.sesion.bpm, huella)
        self._mostrar_pendientes()

    def _preparar_uno(self, c: Clip, bpm: float, huella: str):
        try:
            def avisar(p: float, _m: str = "") -> None:
                try:
                    self.trabajador.progreso.emit(c.nombre, float(p))
                except RuntimeError:
                    pass  # la ventana se cerró

            self.motor.preparar(c, bpm, self.prefs.carpeta_separadas, avisar)
            self.motor.preparar_efecto(c, bpm)
            return c.id, huella, ""
        except Exception as e:  # noqa: BLE001 - se informa por clip
            import logging

            logging.getLogger("djbetonera").error("No se pudo preparar «%s»: %s\n%s", c.nombre, e,
                                                  traceback.format_exc())
            mensaje = str(e) if isinstance(e, (OSError, ValueError, mz.ErrorParaUsuario)) else type(e).__name__
            return c.id, huella, mensaje

    def _mostrar_pendientes(self) -> None:
        if self.fallidos and not self.pendientes:
            return  # dejar a la vista el aviso del clip que falló
        if self.pendientes:
            poner_estado(self.lbl_estado, f"Preparando {len(self.pendientes)} clip(s) al tempo base… "
                                          "Puedes seguir trabajando.")
            if not self.trabajador.ocupado_en("exportado"):
                self.animo.iniciar("preparar")
        else:
            if not self.barra.isVisible() or self.barra.maximum() == 100:
                self.barra.setVisible(False)
            if self.animo.activo and not self.trabajador.ocupado_en("exportado"):
                self.animo.parar()
            if self.lbl_estado.text().startswith("Preparando"):
                poner_estado(self.lbl_estado, "✔ Todo listo para escuchar.", "exito")

    def _progreso_preparado(self, nombre: str, porcentaje: float) -> None:
        if not self.pendientes or self.trabajador.ocupado_en("exportado"):
            return
        self.barra.setRange(0, 100)
        self.barra.setValue(int(porcentaje))
        self.barra.setVisible(porcentaje < 100)
        resto = len(self.pendientes) - 1
        extra = f" (y {resto} más en espera)" if resto > 0 else ""
        poner_estado(self.lbl_estado, f"Preparando «{nombre[:40]}»: {int(porcentaje)} %{extra}")

    def _trabajo_hecho(self, tipo: str, resultado) -> None:
        estado, dato = resultado
        if estado == "cancelado":
            self._al_cancelar(tipo)
            return
        if tipo == "preparado":
            if estado != "ok":  # no debería pasar: _preparar_uno atrapa sus errores
                self.pendientes.clear()
                self.preparar_todo()
                return
            clip_id, huella, error = dato
            if self.pendientes.get(clip_id) == huella:
                del self.pendientes[clip_id]
            c = self.sesion.clip(clip_id)
            if error:
                self.fallidos[clip_id] = huella
                nombre = c.nombre if c else "un clip"
                poner_estado(self.lbl_estado, f"✖ No se pudo preparar «{nombre}»: {error}", "error")
            elif c is not None:
                largo = self.motor.duracion_fuente(c, self.sesion.bpm)
                if largo is not None and c.desde + c.duracion > largo + 0.01:
                    c.duracion = max(0.1, largo - c.desde)
            self.vista.refrescar_clip(clip_id)
            self._actualizar_reproduccion()
            self.preparar_todo()  # por si el clip cambió mientras se preparaba
        elif tipo == "analizado":
            self._recibir_analisis(estado, dato)
        elif tipo == "armado":
            self._mostrar_cancelar()
            self._recibir_armado(estado, dato)
        elif tipo == "exportado":
            self.barra.setVisible(False)
            self.animo.parar()
            self._mostrar_cancelar()
            if estado == "ok":
                poner_estado(self.lbl_estado, f"✔ Mezcla exportada: {Path(dato).name}", "exito")
                r = QMessageBox.question(self, "Mezcla lista", f"Se guardó «{Path(dato).name}».\n\n"
                                         "¿Abrir la carpeta?")
                if r == QMessageBox.Yes:
                    abrir_en_explorador(Path(dato))
            else:
                poner_estado(self.lbl_estado, f"✖ No se pudo exportar: {dato[0]}", "error")
        elif tipo == "progreso":
            pass

    # ===================================================== agregar audio
    def agregar_pista(self) -> None:
        self.sesion.agregar_pista()
        self.cabeceras.reconstruir()
        self.sesion_editada(rehacer_audio=False)

    def _agregar_desde_biblioteca(self, datos: list[dict]) -> None:
        cid = self.vista.seleccionado()
        c = self.sesion.clip(cid) if cid else None
        pista = c.pista if c else self.sesion.pistas[0].id if self.sesion.pistas else None
        if pista is None:
            self.agregar_pista()
            pista = self.sesion.pistas[0].id
        self.soltar(datos, self.cabezal_pulsos, pista)

    def _agregar_en_pista(self, datos: list[dict], pista_id: int) -> None:
        """Desde el menú de la biblioteca: al final de lo que ya hay en esa pista."""
        if pista_id == -1:
            self.guardar_historial()
            self.agregar_pista()
            pista_id = self.sesion.pistas[-1].id
        fin = max((c.fin_pulsos(self.sesion.bpm) for c in self.sesion.clips if c.pista == pista_id), default=0.0)
        self.soltar(datos, self.vista.imantar(fin) if self.vista.unidad_iman else fin, pista_id)

    def soltar(self, datos: list[dict], pulso: float, pista_id: int) -> None:
        poner_estado(self.lbl_estado, "Detectando el ritmo…")
        self.trabajador.encargar("analizado", self._analizar_para_soltar, datos, pulso, pista_id)

    def _analizar_para_soltar(self, datos, pulso, pista_id):
        resultados = []
        for d in datos:
            if d["tipo"] == "cancion":
                try:
                    a = analisis_para(d["archivo"], self.prefs, self.servidor)
                    resultados.append((d, a, None))
                except (OSError, ValueError) as e:
                    resultados.append((d, None, str(e)))
            else:
                resultados.append((d, None, None))
        return resultados, pulso, pista_id

    def _recibir_analisis(self, estado, dato) -> None:
        if estado != "ok":
            poner_estado(self.lbl_estado, f"✖ {dato[0]}", "error")
            return
        resultados, pulso, pista_id = dato
        self.guardar_historial()
        nuevos = []
        for d, a, error in resultados:
            if error:
                poner_estado(self.lbl_estado, f"✖ {Path(d['archivo']).name}: {error}", "error")
                continue
            if d["tipo"] == "cancion" and a is not None:
                dur = (a.duracion - a.primer_compas) * a.bpm / self.sesion.bpm
                c = Clip(self.sesion.nuevo_id(), pista_id, d["archivo"], "cancion", pulso, max(1.0, dur),
                         bpm_fuente=a.bpm, primer_compas=a.primer_compas)
            else:
                try:
                    import soundfile as sf

                    dur = sf.info(d["archivo"]).duration
                except Exception:  # noqa: BLE001
                    dur = 4.0
                c = Clip(self.sesion.nuevo_id(), pista_id, d["archivo"], "efecto", pulso, dur)
            self.sesion.clips.append(c)
            nuevos.append(c)
            pulso = c.fin_pulsos(self.sesion.bpm)  # varios a la vez: uno detrás de otro
        if nuevos:
            self.sesion_editada()
            self.vista.seleccionar(nuevos[-1].id)
            poner_estado(self.lbl_estado, f"✔ Agregado: {', '.join(c.nombre for c in nuevos)}", "exito")

    # ========================================================== armado
    def armar_automaticamente(self) -> None:
        canciones = self.biblioteca.seleccion_canciones()
        if not canciones:
            QMessageBox.information(self, "Armar automáticamente",
                                    "Primero elige las canciones en la Biblioteca (a la izquierda).\n\n"
                                    "Mantén apretada la tecla Ctrl para elegir varias.")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Armar automáticamente")
        form = QFormLayout(dlg)
        form.addRow(etiqueta(f"Se encadenarán {len(canciones)} canciones, en el orden de la biblioteca, "
                             "a partir del final de lo que ya hay.", "detalle"))
        minutos = QDoubleSpinBox()
        minutos.setRange(0, 10)
        minutos.setSingleStep(0.25)
        minutos.setValue(1.5)
        minutos.setSpecialValueText("canción completa")
        minutos.setSuffix(" min")
        form.addRow("Minutos de cada canción:", minutos)
        solape = QComboBox()
        for n in (4, 8, 16):
            solape.addItem(f"{n} compases", n)
        solape.setCurrentIndex(1)
        form.addRow("Fundido cruzado:", solape)
        saltar = QSpinBox()
        saltar.setRange(0, 64)
        saltar.setValue(8)
        saltar.setSuffix(" compases")
        form.addRow("Saltar la introducción:", saltar)
        botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botones.button(QDialogButtonBox.Ok).setText("Armar")
        botones.button(QDialogButtonBox.Cancel).setText("Cancelar")
        botones.accepted.connect(dlg.accept)
        botones.rejected.connect(dlg.reject)
        form.addRow(botones)
        if dlg.exec() != QDialog.Accepted:
            return
        opciones = {"minutos_por_cancion": minutos.value() or None, "compases_solape": solape.currentData(),
                    "saltar_compases": saltar.value()}
        poner_estado(self.lbl_estado, f"Detectando el ritmo de {len(canciones)} canciones…")
        self.trabajador.encargar("armado", self._analizar_varias, canciones, opciones)
        self._mostrar_cancelar()

    def _analizar_varias(self, archivos, opciones):
        resultado = []
        for a in archivos:
            self.trabajador.revisar()
            try:
                resultado.append((a, analisis_para(a, self.prefs, self.servidor)))
            except (OSError, ValueError):
                pass
        return resultado, opciones

    def _recibir_armado(self, estado, dato) -> None:
        if estado != "ok":
            poner_estado(self.lbl_estado, f"✖ {dato[0]}", "error")
            return
        canciones, opciones = dato
        if not canciones:
            poner_estado(self.lbl_estado, "✖ No se pudo leer ninguna canción.", "error")
            return
        self.guardar_historial()
        if not self.sesion.clips:  # mezcla nueva: tempo sugerido = el del medio
            bpms = sorted(a.bpm for _, a in canciones)
            self.sesion.bpm = round(bpms[len(bpms) // 2], 1)
        clips = armado.armar(self.sesion, canciones, **opciones)
        self.recargar_todo()
        self.ver_todo()
        minutos = self.sesion.duracion_segundos() / 60
        poner_estado(self.lbl_estado, f"✔ {len(clips)} canciones encadenadas a {self.sesion.bpm:g} BPM "
                                      f"(≈ {minutos:.1f} min). Ahora ajústalas a tu gusto.", "exito")

    # ================================================== edición de clips
    def _seleccion(self, clip_id) -> None:
        c = self.sesion.clip(clip_id) if clip_id else None
        self._cargando = True
        try:
            activo = c is not None
            for w in (self.p_compas, self.p_duracion, self.p_fi, self.p_fo, self.p_vol, self.p_efecto,
                      self.p_version, self.p_dividir, self.p_duplicar, self.p_eliminar, self.p_tono,
                      self.p_bpm, self.p_tap, self.p_atras, self.p_adelante):
                w.setEnabled(activo)
            if not activo:
                self.lbl_clip.setText("Elige un clip en la línea de tiempo (o arrastra algo desde la Biblioteca).")
                return
            s = self.sesion
            tipo = "Canción" if c.tipo == "cancion" else "Efecto"
            pista = s.pista(c.pista)
            import html

            self.lbl_clip.setText(f"<b>{html.escape(c.nombre)}</b><br>{tipo} en «{html.escape(pista.nombre) if pista else '?'}»")
            self.p_compas.setValue(c.inicio / 4 + 1)
            self.p_duracion.setValue(s.pulsos(c.duracion) / 4)
            self.p_fi.setValue(s.pulsos(c.fundido_entrada))
            self.p_fo.setValue(s.pulsos(c.fundido_salida))
            self.p_vol.setValue(c.ganancia_db)
            self.p_efecto.setCurrentIndex(max(0, self.p_efecto.findData(c.efecto)))
            self.p_version.clear()
            if c.tipo == "cancion":
                for v in self.versiones_de(c):
                    self.p_version.addItem(mz.VERSIONES[v], v)
                self.p_version.setCurrentIndex(max(0, self.p_version.findData(c.version)))
            self.p_version.setEnabled(c.tipo == "cancion" and self.p_version.count() > 1)
            self.p_tono.setValue(c.tono)
            es_cancion = c.tipo == "cancion"
            for w in (self.p_bpm, self.p_tap, self.p_atras, self.p_adelante):
                w.setEnabled(es_cancion)
            self.p_bpm.setValue(c.bpm_fuente or s.bpm)
        finally:
            self._cargando = False

    def versiones_de(self, c: Clip) -> list[str]:
        if c.tipo != "cancion" or Path(self.prefs.carpeta_separadas) in Path(c.archivo).parents:
            return ["completa"]
        return mz.versiones_disponibles(c.archivo, self.prefs.carpeta_separadas)

    def _prop(self, campo: str, valor) -> None:
        if self._cargando:
            return
        cid = self.vista.seleccionado()
        if cid is not None:
            self.cambiar_propiedad(cid, campo, valor)

    def cambiar_propiedad(self, clip_id: int, campo: str, valor) -> None:
        c = self.sesion.clip(clip_id)
        if c is None:
            return
        self.guardar_historial()
        s = self.sesion
        if campo == "duracion_compases":
            dur = s.segundos(valor * 4)
            largo = self.motor.duracion_fuente(c, s.bpm)
            c.duracion = min(dur, largo - c.desde) if largo else dur
        elif campo == "inicio":
            c.inicio = max(0.0, valor)
        elif campo in ("bpm_fuente", "primer_compas"):
            for otro in s.clips:  # la misma canción en varios clips: corregirlos todos juntos
                if otro.archivo == c.archivo and otro.tipo == "cancion":
                    setattr(otro, campo, valor)
            self._guardar_correccion(c)
        elif campo in ("fundido_entrada", "fundido_salida"):
            otro = c.fundido_salida if campo == "fundido_entrada" else c.fundido_entrada
            setattr(c, campo, max(0.0, min(valor, c.duracion - otro)))
        else:
            setattr(c, campo, valor)
        self.sesion_editada(rehacer_audio=campo in ("efecto", "version", "duracion_compases", "tono",
                                                    "bpm_fuente", "primer_compas"))
        self.vista.seleccionar(clip_id)

    def _guardar_correccion(self, c: Clip) -> None:
        """Recuerda la corrección para la próxima vez que se use esta canción."""
        try:
            dur = analisis.leer_cache(c.archivo)
            duracion = dur.duracion if dur else 0.0
            analisis.guardar_cache(c.archivo, analisis.Analisis(c.bpm_fuente or self.sesion.bpm, c.primer_compas,
                                                                duracion, 1.0, True))
        except OSError:
            pass

    def marcar_ritmo(self) -> None:
        cid = self.vista.seleccionado()
        c = self.sesion.clip(cid) if cid else None
        if c is None or c.tipo != "cancion":
            poner_estado(self.lbl_estado, "Elige una canción y presiona T al ritmo de la canción original.")
            return
        ahora = time.monotonic()
        if self._toques and ahora - self._toques[-1] > 2.0:
            self._toques.clear()
        self._toques.append(ahora)
        bpm = analisis.bpm_desde_toques(self._toques)
        if bpm is None:
            poner_estado(self.lbl_estado, f"Sigue marcando al ritmo… ({len(self._toques)} de 4 toques)")
            return
        poner_estado(self.lbl_estado, f"Tempo marcado: {bpm:.1f} BPM ({len(self._toques)} toques). "
                                      "Escúchala con el metrónomo para comprobar.")
        self.cambiar_propiedad(c.id, "bpm_fuente", bpm)

    def mover_pulso(self, signo: int) -> None:
        cid = self.vista.seleccionado()
        c = self.sesion.clip(cid) if cid else None
        if c is None or c.tipo != "cancion" or not c.bpm_fuente:
            return
        nuevo = max(0.0, c.primer_compas + signo * 30.0 / c.bpm_fuente)
        self.cambiar_propiedad(c.id, "primer_compas", nuevo)
        poner_estado(self.lbl_estado, f"Pulso de «{c.nombre}» movido medio pulso "
                                      f"{'adelante' if signo > 0 else 'atrás'}.")

    def quitar_fundidos(self, clip_id: int) -> None:
        self.cambiar_propiedad(clip_id, "fundido_entrada", 0.0)
        self.cambiar_propiedad(clip_id, "fundido_salida", 0.0)

    def mover_clip(self, clip_id: int, pulsos: float) -> None:
        c = self.sesion.clip(clip_id)
        if c:
            self.guardar_historial()
            c.inicio = max(0.0, c.inicio + pulsos)
            self.sesion_editada(rehacer_audio=False)
            self.vista.seleccionar(clip_id)

    def cambiar_pista_clip(self, clip_id: int, delta: int) -> None:
        c = self.sesion.clip(clip_id)
        if c is None:
            return
        i = self.sesion.indice_pista(c.pista) + delta
        if 0 <= i < len(self.sesion.pistas):
            self.guardar_historial()
            c.pista = self.sesion.pistas[i].id
            self.sesion_editada(rehacer_audio=False)
            self.vista.seleccionar(clip_id)

    def dividir_clip(self) -> None:
        cid = self.vista.seleccionado()
        if cid is None:
            return
        self.guardar_historial()
        nuevo = self.sesion.dividir(cid, self.cabezal_pulsos)
        if nuevo is None:
            self.historial.pop()
            poner_estado(self.lbl_estado, "Pon el cabezal (línea roja) dentro del clip para dividirlo.")
            return
        self.sesion_editada()
        self.vista.seleccionar(nuevo.id)

    def duplicar_clip(self) -> None:
        cid = self.vista.seleccionado()
        if cid is None:
            return
        self.guardar_historial()
        nuevo = self.sesion.duplicar(cid)
        self.sesion_editada()
        if nuevo:
            self.vista.seleccionar(nuevo.id)

    def eliminar_clip(self) -> None:
        cid = self.vista.seleccionado()
        if cid is None:
            return
        self.guardar_historial()
        self.sesion.quitar_clip(cid)
        self.sesion_editada(rehacer_audio=False)

    def ver_todo(self) -> None:
        total = max(self.sesion.duracion_pulsos(), 32.0)
        ancho = max(200, self.vista.viewport().width() - 20)
        self.vista.zoom((ancho / total) / self.vista.px_pulso, 0)
        self.vista.horizontalScrollBar().setValue(0)

    def enfocar_propiedades(self) -> None:
        self.lateral.setCurrentIndex(1)
        self.p_compas.setFocus()

    # ===================================================== pistas
    def cambiar_pista(self, pista_id: int, campo: str, valor) -> None:
        p = self.sesion.pista(pista_id)
        if p is None or getattr(p, campo) == valor:
            return
        if campo != "volumen_db":
            self.guardar_historial()
        setattr(p, campo, valor)
        self._actualizar_reproduccion()
        self.autoguardar()
        if campo == "nombre":
            self._seleccion(self.vista.seleccionado())

    def eliminar_pista(self, pista_id: int) -> None:
        p = self.sesion.pista(pista_id)
        if p is None or len(self.sesion.pistas) <= 1:
            return
        n = sum(1 for c in self.sesion.clips if c.pista == pista_id)
        if n:
            r = QMessageBox.question(self, "Eliminar pista", f"«{p.nombre}» tiene {n} clip(s). ¿Eliminarla igual?\n"
                                     "(Puedes deshacerlo con Ctrl+Z.)")
            if r != QMessageBox.Yes:
                return
        self.guardar_historial()
        self.sesion.quitar_pista(pista_id)
        self.cabeceras.reconstruir()
        self.sesion_editada(rehacer_audio=False)

    # ================================================= tempo e imán
    def _bpm_cambiado(self, valor: float) -> None:
        if abs(valor - self.sesion.bpm) < 0.01:
            return
        self.guardar_historial()
        self.sesion.cambiar_bpm(valor)
        self.cabezal_pulsos = self.cabezal_pulsos  # en pulsos: no se mueve del compás
        self.recargar_todo()
        poner_estado(self.lbl_estado, f"Ajustando todo a {valor:g} BPM…")

    def _iman_cambiado(self) -> None:
        self.vista.unidad_iman = self.combo_iman.currentData()

    # ================================================= reproducción
    def _actualizar_reproduccion(self) -> None:
        self.reproduccion.actualizar(self.motor.entradas(self.sesion))
        self.reproduccion.metronomo_bpm = self.sesion.bpm if self.btn_metronomo.isChecked() else None

    def _metronomo(self, activo: bool) -> None:
        self.reproduccion.metronomo_bpm = self.sesion.bpm if activo else None
        poner_estado(self.lbl_estado, "Metrónomo encendido: suena un clic en cada pulso mientras escuchas."
                     if activo else "Metrónomo apagado.")

    def alternar_reproduccion(self) -> None:
        if self.reproduccion.sonando:
            self.reproduccion.detener()
            self.temporizador.stop()
            iconos.poner(self.btn_play, "▶ Escuchar")
            return
        self.reproductor.detener()
        self._actualizar_reproduccion()
        self._inicio_reproduccion = self.cabezal_pulsos
        self.reproduccion.mover(int(self.sesion.segundos(self.cabezal_pulsos) * SR))
        if not self.reproduccion.iniciar():
            poner_estado(self.lbl_estado, f"✖ {self.reproduccion.error}", "error")
            return
        iconos.poner(self.btn_play, "⏸ Pausa")
        self.temporizador.start()
        if self.pendientes:
            poner_estado(self.lbl_estado, "Algunos clips aún se están preparando y no suenan todavía.")

    def detener(self) -> None:
        estaba = self.reproduccion.sonando
        self.reproduccion.detener()
        self.temporizador.stop()
        iconos.poner(self.btn_play, "▶ Escuchar")
        if estaba:
            self.buscar(getattr(self, "_inicio_reproduccion", 0.0))

    def buscar(self, pulsos: float) -> None:
        self.cabezal_pulsos = max(0.0, pulsos)
        self.reproduccion.mover(int(self.sesion.segundos(self.cabezal_pulsos) * SR))
        self.vista.mover_cabezal(self.cabezal_pulsos)
        self.regla.update()
        self._actualizar_reloj()

    def _tic(self) -> None:
        if not self.reproduccion.sonando:
            return
        segundos = self.reproduccion.posicion / SR
        self.cabezal_pulsos = self.sesion.pulsos(segundos)
        self.vista.mover_cabezal(self.cabezal_pulsos, seguir=True)
        self.regla.update()
        self._actualizar_reloj()
        if segundos > self.sesion.duracion_segundos() + 2:
            self.detener()

    def _actualizar_reloj(self) -> None:
        self.lbl_tiempo.setText(formato_tiempo(self.sesion.segundos(self.cabezal_pulsos), self.sesion.bpm))
        if getattr(self, "_escala_reloj", None) == self.prefs.escala_letra:
            return  # se llama 30 veces por segundo al escuchar: la fuente solo cambia con el tamaño de letra
        self._escala_reloj = self.prefs.escala_letra
        from PySide6.QtGui import QFont, QFontMetrics

        fuente = QFont("Consolas")
        fuente.setStyleHint(QFont.Monospace)
        fuente.setBold(True)
        fuente.setPointSizeF(11 * self.prefs.escala_letra * 1.2)
        if self.lbl_tiempo.font() != fuente:
            self.lbl_tiempo.setFont(fuente)
            ancho = QFontMetrics(fuente).horizontalAdvance("00:00.0  ·  000.4") + 40
            self.lbl_tiempo.setMinimumWidth(ancho)

    # =============================================== archivos de sesión
    def nueva_sesion(self) -> None:
        if self.sesion.clips:
            r = QMessageBox.question(self, "Nueva mezcla", "¿Empezar una mezcla nueva? La actual se puede "
                                     "recuperar con Ctrl+Z.")
            if r != QMessageBox.Yes:
                return
        self.guardar_historial()
        self.sesion = Sesion.nueva(4, self.sesion.bpm)
        self.sesion.carpeta_separadas = self.prefs.carpeta_separadas
        self.ruta_sesion = None
        self.buscar(0)
        self.recargar_todo()

    def guardar_sesion(self) -> None:
        carpeta = Path(self.prefs.carpeta_mezclas)
        carpeta.mkdir(parents=True, exist_ok=True)
        sugerida = self.ruta_sesion or carpeta / f"Megamix {datetime.now():%Y-%m-%d}{EXTENSION}"
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar la mezcla para seguir otro día", str(sugerida),
                                              f"Mezcla de DJ Betonera (*{EXTENSION})")
        if not ruta:
            return
        if not ruta.endswith(EXTENSION):
            ruta += EXTENSION
        self.sesion.guardar(ruta)
        self.ruta_sesion = Path(ruta)
        poner_estado(self.lbl_estado, f"✔ Guardada: {Path(ruta).name}", "exito")

    def abrir_sesion(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(self, "Abrir una mezcla", self.prefs.carpeta_mezclas,
                                              f"Mezcla de DJ Betonera (*{EXTENSION})")
        if not ruta:
            return
        try:
            s = Sesion.abrir(ruta)
        except (OSError, ValueError, TypeError, KeyError):
            poner_estado(self.lbl_estado, "✖ No se pudo abrir ese archivo.", "error")
            return
        self._usar_sesion(s, Path(ruta))

    def _usar_sesion(self, s: Sesion, ruta: Path | None) -> str:
        """Reemplaza la mezcla abierta (se puede volver atrás con Ctrl+Z). Devuelve el aviso de archivos faltantes."""
        faltan = sorted({c.nombre for c in s.clips if not Path(c.archivo).exists()})
        self.guardar_historial()
        self.sesion = s
        self.sesion.carpeta_separadas = self.prefs.carpeta_separadas
        self.ruta_sesion = ruta if ruta is not None and ruta.suffix == EXTENSION else None
        self.buscar(0)
        self.recargar_todo()
        aviso = ("✖ No se encuentran: " + ", ".join(faltan)) if faltan else ""
        if aviso:
            poner_estado(self.lbl_estado, aviso, "error")
        return aviso

    # ============================================================ lista
    def mostrar_lista(self) -> None:
        if getattr(self, "ventana_lista", None) is None:
            from .ventana_lista import VentanaLista

            self.ventana_lista = VentanaLista(self)
        self.ventana_lista.show()
        self.ventana_lista.raise_()
        self.ventana_lista.activateWindow()

    def _refrescar_lista(self) -> None:
        v = getattr(self, "ventana_lista", None)
        if v is not None and v.isVisible():
            v._programar()

    def _abrir_lista_dialogo(self) -> None:
        self.mostrar_lista()
        self.ventana_lista.abrir()

    def abrir_lista(self, ruta: str) -> tuple[str, str]:
        """Abre una lista exportada (o una mezcla guardada). Devuelve (mensaje, tipo) para mostrar."""
        from ... import listas

        try:
            leido = listas.leer(ruta)
        except (OSError, ValueError, TypeError, KeyError):
            return "✖ No se pudo leer ese archivo.", "error"
        if isinstance(leido, Sesion):
            aviso = self._usar_sesion(leido, Path(ruta))
            mensaje = f"✔ Lista abierta: {len(leido.clips)} temas, en el mismo orden y con sus cambios."
            if aviso:
                return f"{mensaje}  {aviso}", "error"
            poner_estado(self.lbl_estado, mensaje, "exito")
            return mensaje, "exito"
        existentes = [a for a in leido if Path(a).exists()]
        faltan = len(leido) - len(existentes)
        if not existentes:
            return "✖ Esa lista no nombra ninguna canción que esté en este PC.", "error"
        datos = [{"archivo": a, "tipo": "cancion"} for a in existentes]
        pista = self.sesion.pistas[0].id if self.sesion.pistas else None
        if pista is None:
            return "✖ Agrega una pista primero.", "error"
        fin = max((c.fin_pulsos(self.sesion.bpm) for c in self.sesion.clips), default=0.0)
        self.soltar(datos, self.vista.imantar(fin) if self.vista.unidad_iman else fin, pista)
        mensaje = f"Agregando {len(existentes)} canciones de la lista, una tras otra…"
        if faltan:
            mensaje += f" ({faltan} no están en este PC)"
        return mensaje, "normal"

    def _puede_exportar(self) -> bool:
        """Solo se exporta con todos los clips preparados (antes podía salir una mezcla incompleta)."""
        self.preparar_todo()
        no_listos = [c for c in self.sesion.clips if not self.clip_listo(c)]
        fallidos = [c for c in no_listos if c.id in self.fallidos]
        if len(fallidos) < len(no_listos):
            poner_estado(self.lbl_estado, f"Espera: aún se están preparando {len(no_listos) - len(fallidos)} "
                                          "clip(s). Vuelve a intentar en un momento.", "error")
            return False
        if fallidos:
            nombres = "\n".join(f"• {c.nombre}" for c in fallidos[:8])
            r = QMessageBox.question(self, "Hay clips con problemas",
                                     f"Estos clips no se pudieron preparar y no sonarán:\n\n{nombres}\n\n"
                                     "¿Exportar igual, sin ellos?")
            return r == QMessageBox.Yes
        return True

    def exportar_mezcla(self) -> None:
        if not self.sesion.clips:
            poner_estado(self.lbl_estado, "✖ No hay nada que exportar todavía.", "error")
            return
        if not self._puede_exportar():
            return
        carpeta = Path(self.prefs.carpeta_mezclas)
        carpeta.mkdir(parents=True, exist_ok=True)
        ruta, filtro = QFileDialog.getSaveFileName(
            self, "Exportar la mezcla", str(carpeta / f"Megamix {datetime.now():%Y-%m-%d %H%M}.mp3"),
            "MP3 320 kbps (*.mp3);;FLAC sin pérdida (*.flac);;WAV 24 bits (*.wav)")
        if not ruta:
            return
        formato = Path(ruta).suffix.upper().lstrip(".")
        if formato not in ("MP3", "FLAC", "WAV"):
            formato = "MP3"
            ruta += ".mp3"
        copia = Sesion.desde_json(self.sesion.a_json())
        self.barra.setVisible(True)
        self.barra.setRange(0, 0)
        self.animo.iniciar("exportar")
        poner_estado(self.lbl_estado, "Exportando la mezcla…  (Esc o «Cancelar» para detener)")
        revisar = self.trabajador.revisar
        if self.servidor is not None:
            from ...editor.servidor import EXPORTAR

            json_sesion, sep, srv = copia.a_json(), self.motor.carpeta_separadas, self.servidor
            self.trabajador.encargar("exportado", lambda: srv.llamar(EXPORTAR, json_sesion, sep, ruta, formato,
                                                                     revisar=revisar))
        else:
            self.trabajador.encargar("exportado", lambda: str(exportar(copia, self.motor, ruta, formato,
                                                                       avisar=lambda p, m: revisar())))
        self._mostrar_cancelar()

    def exportar_pistas(self) -> None:
        if not self.sesion.clips:
            poner_estado(self.lbl_estado, "✖ No hay nada que exportar todavía.", "error")
            return
        if not self._puede_exportar():
            return
        base = Path(self.prefs.carpeta_mezclas)
        base.mkdir(parents=True, exist_ok=True)
        carpeta = base / f"Pistas para Audition {datetime.now():%Y-%m-%d %H%M}"
        copia = Sesion.desde_json(self.sesion.a_json())
        self.barra.setVisible(True)
        self.barra.setRange(0, 0)
        self.animo.iniciar("exportar")
        poner_estado(self.lbl_estado, "Exportando una pista WAV por cada pista…  (Esc o «Cancelar» para detener)")
        from ...editor.motor import exportar_pistas

        revisar = self.trabajador.revisar
        ya_existia = carpeta.exists()

        def trabajo() -> str:
            try:
                if self.servidor is not None:
                    from ...editor.servidor import EXPORTAR_PISTAS

                    return self.servidor.llamar(EXPORTAR_PISTAS, copia.a_json(), self.motor.carpeta_separadas,
                                                str(carpeta), revisar=revisar)[0]
                return str(exportar_pistas(copia, self.motor, carpeta, avisar=lambda p, m: revisar())[0])
            except TrabajoCancelado:
                if not ya_existia:  # no dejar una carpeta a medias
                    shutil.rmtree(carpeta, ignore_errors=True)
                raise

        self.trabajador.encargar("exportado", trabajo)
        self._mostrar_cancelar()

    # ================================================== varios
    def _actualizar_botones(self) -> None:
        self.btn_deshacer.setEnabled(bool(self.historial))
        self.btn_rehacer.setEnabled(bool(self.rehacer_pila))

    def aplicar_letra(self) -> None:
        self._actualizar_reloj()
        self.vista.viewport().update()
        self.regla.update()

    def aplicar_tema(self) -> None:
        self.colores = self._colores()
        self._actualizar_reloj()
        self.cabeceras.reconstruir()
        self.vista.reconstruir()
        self.vista.viewport().update()
        self.regla.update()

    def ocupada(self) -> bool:
        """¿Hay una exportación en curso (que se perdería al cerrar)?"""
        return self.trabajador.ocupado_en("exportado")

    # ================================================== cancelar
    def _mostrar_cancelar(self) -> None:
        self.btn_cancelar.setVisible(any(self.trabajador.ocupado_en(t) for t in CANCELABLES))

    def cancelar_trabajo(self) -> None:
        """Botón «Cancelar» / tecla Esc: detiene la exportación o el armado en curso."""
        if self.trabajador.cancelar():
            self.btn_cancelar.setEnabled(False)
            poner_estado(self.lbl_estado, "Cancelando…")

    def _al_cancelar(self, tipo: str) -> None:
        self.btn_cancelar.setEnabled(True)
        self._mostrar_cancelar()
        if tipo == "exportado":
            self.barra.setVisible(False)
            self.animo.parar()
            poner_estado(self.lbl_estado, "Exportación cancelada.")
        elif tipo == "armado":
            poner_estado(self.lbl_estado, "Armado cancelado.")

    def cerrar(self) -> None:
        self.reproduccion.detener()
        self.guardar_ahora()
        self.trabajador.cancelar(avisar_pendientes=False)  # que una exportación larga no siga
        if self.servidor is not None:
            self.servidor.cancelar()
        self.trabajador.terminar()
        if self.servidor is not None:
            self.servidor.cerrar()

    def esperar_preparados(self, segundos: float = 120) -> None:
        """Solo para pruebas automáticas."""
        from PySide6.QtWidgets import QApplication

        fin = time.time() + segundos
        while (self.pendientes or not self.trabajador.cola.empty()) and time.time() < fin:
            QApplication.processEvents()
            time.sleep(0.03)
        QApplication.processEvents()
