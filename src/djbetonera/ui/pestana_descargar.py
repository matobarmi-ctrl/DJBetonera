"""Pestaña 1: descargar canciones a partir de un enlace."""

from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import descargador
from ..config import GENEROS_INICIALES, Preferencias
from . import iconos
from .componentes import Reproductor, abrir_en_explorador, etiqueta, poner_estado
from .mensajes import Animador
from .hilos import HiloFondo


class HiloDescarga(HiloFondo):
    progreso = Signal(object)  # descargador.Progreso
    terminado = Signal(list)  # list[Path]
    fallo = Signal(str)
    cancelado = Signal()

    def __init__(self, enlace: str, carpeta: Path, formato: str):
        super().__init__()
        self.enlace, self.carpeta, self.formato = enlace, carpeta, formato
        self.evento_cancelar = threading.Event()

    def run(self) -> None:
        try:
            rutas = descargador.descargar(self.enlace, self.carpeta, self.formato,
                                          al_progresar=self.progreso.emit,
                                          cancelar=self.evento_cancelar)
            self.terminado.emit(rutas)
        except descargador.DescargaCancelada:
            self.cancelado.emit()
        except descargador.ErrorDescarga as e:
            self.fallo.emit(str(e))
        except Exception:  # noqa: BLE001
            self.fallo.emit("Ocurrió un error inesperado al descargar. Inténtalo de nuevo.")


class ListaArrastrable(QListWidget):
    """Lista de canciones que se pueden arrastrar al Editor de mezcla."""

    def mimeData(self, items):  # noqa: N802
        import json

        from PySide6.QtCore import QMimeData

        from .editor.linea_tiempo import MIME

        datos = [{"archivo": i.data(256), "tipo": "cancion"} for i in items if i.data(256)]
        mime = QMimeData()
        mime.setData(MIME, json.dumps(datos).encode("utf-8"))
        return mime

    def mimeTypes(self):  # noqa: N802
        from .editor.linea_tiempo import MIME

        return [MIME]


class HiloBusqueda(HiloFondo):
    listo = Signal(list, str)

    def __init__(self, texto: str):
        super().__init__()
        self.texto = texto

    def run(self) -> None:
        try:
            self.listo.emit(descargador.buscar(self.texto), "")
        except descargador.ErrorDescarga as e:
            self.listo.emit([], str(e))
        except Exception:  # noqa: BLE001
            self.listo.emit([], "No se pudo buscar. Revisa la conexión a internet.")


class PestanaDescargar(QWidget):
    separar_cancion = Signal(str)  # ruta del archivo a separar
    mezclar_cancion = Signal(str)  # ruta del archivo a agregar a la mezcla

    def __init__(self, prefs: Preferencias, reproductor: Reproductor):
        super().__init__()
        self.prefs = prefs
        self.reproductor = reproductor
        self.hilo: HiloDescarga | None = None
        self._construir()
        self.reproductor.cambio.connect(self._actualizar_boton_escuchar)

    # ---------- construcción ----------
    def _construir(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 24, 24, 24)
        lay.setSpacing(14)

        lbl_enlace = etiqueta("&Nombre o enlace de la canción:", "seccion")
        self.campo_enlace = QLineEdit()
        self.campo_enlace.setPlaceholderText("Escribe, por ejemplo: Sonora Dinamita Mi Cucu   (o pega un enlace)")
        self.campo_enlace.setAccessibleName("Nombre o enlace de la canción")
        self.campo_enlace.setClearButtonEnabled(True)
        self.campo_enlace.returnPressed.connect(self.accion_principal)
        self.hilo_busqueda: HiloBusqueda | None = None
        lbl_enlace.setBuddy(self.campo_enlace)

        self.btn_pegar = QPushButton("&Pegar enlace")
        self.btn_pegar.setToolTip("Pega lo que copiaste en el navegador (Ctrl+V)")
        self.btn_pegar.clicked.connect(self._pegar)
        self.btn_buscar = QPushButton("🔍 &Buscar")
        self.btn_buscar.clicked.connect(self.buscar)
        fila = QHBoxLayout()
        fila.addWidget(self.campo_enlace, 1)
        fila.addWidget(self.btn_buscar)
        fila.addWidget(self.btn_pegar)
        self.lbl_resultados = etiqueta("Resultados en YouTube (doble clic para descargar):", "seccion")
        self.resultados = QListWidget()
        self.resultados.setAccessibleName("Resultados de la búsqueda en YouTube")
        self.resultados.setMaximumHeight(230)
        self.resultados.itemDoubleClicked.connect(lambda _: self._descargar_resultado())
        self.resultados.itemSelectionChanged.connect(self._resultado_elegido)
        self.btn_bajar_resultado = QPushButton("⬇  Descargar la elegida")
        self.btn_bajar_resultado.clicked.connect(self._descargar_resultado)
        self.btn_cerrar_resultados = QPushButton("Cerrar resultados")
        self.btn_cerrar_resultados.clicked.connect(lambda: self._mostrar_resultados(False))
        fila_res = QHBoxLayout()
        fila_res.addWidget(self.btn_bajar_resultado, 1)
        fila_res.addWidget(self.btn_cerrar_resultados)
        self._caja_resultados = QWidget()
        lay_res = QVBoxLayout(self._caja_resultados)
        lay_res.setContentsMargins(0, 0, 0, 0)
        lay_res.addWidget(self.lbl_resultados)
        lay_res.addWidget(self.resultados)
        lay_res.addLayout(fila_res)

        lbl_formato = etiqueta("&Formato:", "seccion")
        self.combo_formato = QComboBox()
        self.combo_formato.setAccessibleName("Formato del archivo descargado")
        for clave, f in descargador.FORMATOS.items():
            self.combo_formato.addItem(f["nombre"], clave)
        idx = self.combo_formato.findData(self.prefs.formato_descarga)
        self.combo_formato.setCurrentIndex(max(idx, 0))
        self.combo_formato.currentIndexChanged.connect(self._formato_cambiado)
        lbl_formato.setBuddy(self.combo_formato)
        self.lbl_detalle = etiqueta("", "detalle")

        lbl_genero = etiqueta("&Género (se guarda en su propia carpeta):", "seccion")
        self.combo_genero = QComboBox()
        self.combo_genero.setEditable(True)
        self.combo_genero.setInsertPolicy(QComboBox.NoInsert)
        self.combo_genero.setAccessibleName("Género de la canción")
        self.combo_genero.setToolTip("Elige un género o escribe uno nuevo")
        self._llenar_generos()
        self.combo_genero.currentTextChanged.connect(self._genero_cambiado)
        lbl_genero.setBuddy(self.combo_genero)

        self.lbl_carpeta = etiqueta("", "detalle")
        self.btn_carpeta = QPushButton("Cambiar &carpeta…")
        self.btn_carpeta.clicked.connect(self._elegir_carpeta)
        fila_carpeta = QHBoxLayout()
        fila_carpeta.addWidget(self.lbl_carpeta, 1)
        fila_carpeta.addWidget(self.btn_carpeta)

        self.btn_descargar = QPushButton("⬇  &Descargar")
        self.btn_descargar.setObjectName("principal")
        self.btn_descargar.setAccessibleName("Descargar canción")
        self.btn_descargar.clicked.connect(self.accion_principal)
        self.btn_cancelar = QPushButton("Cancelar")
        self.btn_cancelar.setEnabled(False)
        self.btn_cancelar.clicked.connect(self.cancelar)
        fila_botones = QHBoxLayout()
        fila_botones.addWidget(self.btn_descargar, 1)
        fila_botones.addWidget(self.btn_cancelar)

        self.barra = QProgressBar()
        self.barra.setAccessibleName("Avance de la descarga")
        self.barra.setRange(0, 100)
        self.barra.setValue(0)
        self.barra.setTextVisible(False)  # el avance se lee en el texto de estado
        self.lbl_estado = etiqueta("Pega un enlace y presiona Descargar.", "estado")

        lbl_lista = etiqueta("Canciones descargadas:", "seccion")
        self.lista = ListaArrastrable()
        self.lista.setDragEnabled(True)
        from PySide6.QtWidgets import QAbstractItemView

        self.lista.setDragDropMode(QAbstractItemView.DragOnly)
        self.lista.setAccessibleName("Canciones descargadas")
        self.lista.itemSelectionChanged.connect(self._seleccion_cambiada)
        self.lista.itemDoubleClicked.connect(lambda _: self._escuchar())
        self.btn_escuchar = QPushButton("▶  E&scuchar")
        self.btn_separar = QPushButton("✂  Separar &pistas")
        self.btn_mezclar = QPushButton("🎛  Agregar a la &mezcla")
        self.btn_mezclar.clicked.connect(lambda: self._ruta_seleccionada() and self.mezclar_cancion.emit(
            self._ruta_seleccionada()))
        self.btn_abrir = QPushButton("Abrir carpe&ta")
        self.btn_escuchar.clicked.connect(self._escuchar)
        self.btn_separar.clicked.connect(self._separar_seleccion)
        self.btn_abrir.clicked.connect(self._abrir_seleccion)
        fila_lista = QHBoxLayout()
        for b in (self.btn_escuchar, self.btn_separar, self.btn_mezclar, self.btn_abrir):
            fila_lista.addWidget(b)

        for w in (lbl_enlace,):
            lay.addWidget(w)
        lay.addLayout(fila)
        lay.addWidget(self._caja_resultados)
        lay.addWidget(lbl_formato)
        lay.addWidget(self.combo_formato)
        lay.addWidget(self.lbl_detalle)
        lay.addWidget(lbl_genero)
        lay.addWidget(self.combo_genero)
        lay.addLayout(fila_carpeta)
        lay.addLayout(fila_botones)
        lay.addWidget(self.barra)
        lay.addWidget(self.lbl_estado)
        self.lbl_animo = etiqueta("", "detalle")
        self.lbl_animo.setStyleSheet("font-style: italic;")
        self.animo = Animador(self.lbl_animo)
        lay.addWidget(self.lbl_animo)
        lay.addWidget(lbl_lista)
        lay.addWidget(self.lista, 1)
        lay.addLayout(fila_lista)

        QShortcut(QKeySequence("Escape"), self, context=Qt.WidgetWithChildrenShortcut, activated=self.cancelar)
        self._formato_cambiado()
        self._mostrar_carpeta()
        self._cargar_existentes()
        self._seleccion_cambiada()
        self._mostrar_resultados(False)

    # ---------- acciones ----------
    def _pegar(self) -> None:
        texto = QGuiApplication.clipboard().text().strip()
        if texto:
            self.campo_enlace.setText(texto)
            self.campo_enlace.setFocus()
        else:
            poner_estado(self.lbl_estado, "No hay nada copiado. Copia el enlace desde el navegador.", "error")

    def _formato_cambiado(self) -> None:
        clave = self.combo_formato.currentData()
        self.lbl_detalle.setText(descargador.FORMATOS[clave]["detalle"])
        self.prefs.formato_descarga = clave
        self.prefs.guardar()

    def _llenar_generos(self) -> None:
        existentes = []
        base = Path(self.prefs.carpeta_descargas)
        if base.is_dir():
            existentes = [p.name for p in base.iterdir() if p.is_dir()]
        generos = list(dict.fromkeys([*GENEROS_INICIALES, *sorted(existentes)]))
        self.combo_genero.blockSignals(True)
        self.combo_genero.clear()
        self.combo_genero.addItems(generos)
        self.combo_genero.setCurrentText(self.prefs.genero or "Otros")
        self.combo_genero.blockSignals(False)

    def _genero_actual(self) -> str:
        from ..separador import nombre_seguro

        texto = self.combo_genero.currentText().strip()
        return nombre_seguro(texto) if texto else "Otros"

    def _genero_cambiado(self, _texto: str = "") -> None:
        self.prefs.genero = self._genero_actual()
        self.prefs.guardar()
        self._mostrar_carpeta()

    def _mostrar_carpeta(self) -> None:
        destino = Path(self.prefs.carpeta_descargas) / self._genero_actual()
        self.lbl_carpeta.setText(f"Se guardan en: {destino}")

    def _elegir_carpeta(self) -> None:
        ruta = QFileDialog.getExistingDirectory(self, "¿Dónde guardar las canciones?",
                                                self.prefs.carpeta_descargas)
        if ruta:
            self.prefs.carpeta_descargas = ruta
            self.prefs.guardar()
            self._llenar_generos()
            self._mostrar_carpeta()
            self._cargar_existentes()

    def _cargar_existentes(self) -> None:
        self.lista.clear()
        carpeta = Path(self.prefs.carpeta_descargas)
        if not carpeta.is_dir():
            return
        from ..separador import EXTENSIONES_AUDIO

        candidatos = [p for p in carpeta.iterdir() if p.suffix.lower() in EXTENSIONES_AUDIO]
        for sub in (d for d in carpeta.iterdir() if d.is_dir()):
            candidatos += [p for p in sub.iterdir() if p.suffix.lower() in EXTENSIONES_AUDIO]
        archivos = sorted(candidatos, key=lambda p: p.stat().st_mtime, reverse=True)
        for p in archivos:
            self._agregar(p, al_inicio=False)

    def _agregar(self, ruta: Path, al_inicio: bool = True) -> None:
        genero = ruta.parent.name if ruta.parent != Path(self.prefs.carpeta_descargas) else ""
        prefijo = f"[{genero}]  " if genero else ""
        item = QListWidgetItem(f"{prefijo}{ruta.stem}   ·   {ruta.suffix[1:].upper()}")
        item.setData(256, str(ruta))
        item.setToolTip(str(ruta))
        if al_inicio:
            self.lista.insertItem(0, item)
        else:
            self.lista.addItem(item)

    def _ruta_seleccionada(self) -> str | None:
        item = self.lista.currentItem()
        return item.data(256) if item else None

    def _seleccion_cambiada(self) -> None:
        hay = self._ruta_seleccionada() is not None
        for b in (self.btn_escuchar, self.btn_separar, self.btn_mezclar):
            b.setEnabled(hay)
        self._actualizar_boton_escuchar(self.reproductor.actual)

    def _actualizar_boton_escuchar(self, actual: str) -> None:
        sonando = bool(actual) and actual == self._ruta_seleccionada()
        iconos.poner(self.btn_escuchar, "■  Detener" if sonando else "▶  E&scuchar")

    def _escuchar(self) -> None:
        ruta = self._ruta_seleccionada()
        if ruta:
            self.reproductor.alternar(ruta)

    def _separar_seleccion(self) -> None:
        ruta = self._ruta_seleccionada()
        if ruta:
            self.reproductor.detener()
            self.separar_cancion.emit(ruta)

    def _abrir_seleccion(self) -> None:
        ruta = self._ruta_seleccionada()
        destino = Path(ruta) if ruta else Path(self.prefs.carpeta_descargas)
        if not destino.exists():
            Path(self.prefs.carpeta_descargas).mkdir(parents=True, exist_ok=True)
            destino = Path(self.prefs.carpeta_descargas)
        abrir_en_explorador(destino)

    # ---------- búsqueda por nombre ----------
    def accion_principal(self) -> None:
        """Enter o «Descargar»: si es un enlace lo descarga; si es un nombre, lo busca."""
        texto = self.campo_enlace.text().strip()
        if texto and not descargador.es_enlace(texto):
            self.buscar()
        else:
            self.iniciar()

    def buscar(self) -> None:
        texto = self.campo_enlace.text().strip()
        if self.hilo_busqueda is not None or self.hilo is not None:
            return
        if not texto:
            poner_estado(self.lbl_estado, "Escribe el nombre de la canción o del artista.", "error")
            self.campo_enlace.setFocus()
            return
        if descargador.es_enlace(texto):
            self.iniciar()
            return
        self.hilo_busqueda = HiloBusqueda(texto)
        self.hilo_busqueda.listo.connect(self._resultados_listos)
        self.hilo_busqueda.finished.connect(self._busqueda_terminada)
        self.btn_buscar.setEnabled(False)
        self.barra.setRange(0, 0)
        poner_estado(self.lbl_estado, f"Buscando «{texto}» en YouTube…")
        self.animo.iniciar("buscar")
        self.hilo_busqueda.start()

    def _busqueda_terminada(self) -> None:
        self.hilo_busqueda = None
        self.btn_buscar.setEnabled(self.hilo is None)
        if self.hilo is None:
            self.animo.parar()

    def _resultados_listos(self, resultados: list, error: str) -> None:
        self.barra.setRange(0, 100)
        self.barra.setValue(0)
        if error:
            poner_estado(self.lbl_estado, f"✖ {error}", "error")
            return
        self.resultados.clear()
        for r in resultados:
            item = QListWidgetItem(r.texto())
            item.setData(256, r.url)
            item.setToolTip(r.url)
            self.resultados.addItem(item)
        if not resultados:
            poner_estado(self.lbl_estado, "No se encontraron canciones con ese nombre. Prueba con otras palabras.",
                         "error")
            self._mostrar_resultados(False)
            return
        self._mostrar_resultados(True)
        self.resultados.setCurrentRow(0)
        self.resultados.setFocus()
        poner_estado(self.lbl_estado, f"Se encontraron {len(resultados)} resultados. Elige uno y presiona "
                                      "«Descargar la elegida» (o doble clic).")

    def _mostrar_resultados(self, visible: bool) -> None:
        self._caja_resultados.setVisible(visible)
        self._resultado_elegido()

    def _resultado_elegido(self) -> None:
        self.btn_bajar_resultado.setEnabled(self.resultados.currentItem() is not None and self.hilo is None)

    def _descargar_resultado(self) -> None:
        item = self.resultados.currentItem()
        if item is not None and self.hilo is None:
            self.iniciar(item.data(256))

    def iniciar(self, url: str | None = None) -> None:
        if self.hilo is not None:
            return
        try:
            enlace = descargador.validar_enlace(url or self.campo_enlace.text())
        except descargador.ErrorDescarga as e:
            poner_estado(self.lbl_estado, str(e), "error")
            self.campo_enlace.setFocus()
            return
        self.hilo = HiloDescarga(enlace, Path(self.prefs.carpeta_descargas) / self._genero_actual(),
                                 self.combo_formato.currentData())
        self.hilo.progreso.connect(self._al_progresar)
        self.hilo.terminado.connect(self._al_terminar)
        self.hilo.fallo.connect(self._al_fallar)
        self.hilo.cancelado.connect(self._al_cancelar)
        self.hilo.finished.connect(self._limpiar_hilo)
        self._ocupado(True)
        self.barra.setRange(0, 0)
        poner_estado(self.lbl_estado, "Conectando…")
        self.animo.iniciar("descargar")
        self.hilo.start()

    def cancelar(self) -> None:
        if self.hilo is not None:
            self.hilo.evento_cancelar.set()
            poner_estado(self.lbl_estado, "Cancelando…")

    def ocupada(self) -> bool:
        return self.hilo is not None

    # ---------- respuestas del hilo ----------
    def _al_progresar(self, p: descargador.Progreso) -> None:
        if p.porcentaje is None:
            self.barra.setRange(0, 0)
        else:
            self.barra.setRange(0, 100)
            self.barra.setValue(int(p.porcentaje))
        self.lbl_estado.setText(p.mensaje)

    def _al_terminar(self, rutas: list) -> None:
        self.barra.setRange(0, 100)
        self.barra.setValue(100)
        for r in rutas:
            self._agregar(Path(r))
        self.lista.setCurrentRow(0)
        nombre = Path(rutas[0]).stem if len(rutas) == 1 else f"{len(rutas)} canciones"
        poner_estado(self.lbl_estado, f"✔ Listo: {nombre}", "exito")
        if not self._caja_resultados.isVisible():
            self.campo_enlace.clear()
        self.lista.setFocus()

    def _al_fallar(self, mensaje: str) -> None:
        self.barra.setRange(0, 100)
        self.barra.setValue(0)
        poner_estado(self.lbl_estado, f"✖ {mensaje}", "error")

    def _al_cancelar(self) -> None:
        self.barra.setRange(0, 100)
        self.barra.setValue(0)
        poner_estado(self.lbl_estado, "Descarga cancelada.")

    def _limpiar_hilo(self) -> None:
        self.hilo = None
        self._ocupado(False)
        self.animo.parar()

    def _ocupado(self, si: bool) -> None:
        self.btn_descargar.setEnabled(not si)
        self.btn_cancelar.setEnabled(si)
        self.campo_enlace.setReadOnly(si)
        self.combo_formato.setEnabled(not si)
        self.combo_genero.setEnabled(not si)
        self.btn_buscar.setEnabled(not si)
        self._resultado_elegido()
        self.btn_carpeta.setEnabled(not si)
