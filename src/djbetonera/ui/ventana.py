"""Ventana principal."""

from __future__ import annotations

from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import NOMBRE_APP, __version__
from ..config import Preferencias
from .componentes import Reproductor, etiqueta
from .estilos import hoja_estilo
from .pestana_descargar import PestanaDescargar
from .pestana_mezclar import PestanaMezclar
from .pestana_separar import PestanaSeparar

DEDICATORIA = "Hecho con cariño para William 🎧"

AYUDA = """
<h2>Cómo usar DJ Betonera</h2>
<h3>1. Descargar una canción</h3>
<ol>
<li>En el navegador, abre la canción en YouTube y copia el enlace de la barra de direcciones.</li>
<li>En la pestaña <b>Descargar</b>, presiona <b>Pegar enlace</b> y luego <b>Descargar</b>.</li>
<li>La canción aparece en la lista. Puedes escucharla o mandarla a separar.</li>
</ol>
<h3>2. Separar pistas</h3>
<ol>
<li>Elige la canción (o arrástrala desde una carpeta).</li>
<li>Elige qué separar: solo la voz, la banda en 4 pistas o en 6 instrumentos.</li>
<li>Presiona <b>Separar pistas</b> y espera. Una canción de 4 minutos puede tardar
varios minutos según el computador.</li>
<li>Escucha cada pista y ábrelas desde su carpeta en tu programa de mezcla.</li>
</ol>
<h3>3. Mezclar</h3>
<ol>
<li>Agrega las canciones y ordénalas con <b>Subir</b> y <b>Bajar</b>. La app detecta solo el tempo
y dónde empieza cada compás.</li>
<li>Elige el <b>tempo base</b>: todas las canciones se ajustan a ese tempo sin cambiar el tono,
así que ya no se desincronizan.</li>
<li>Para cada canción elige cómo entra (fundido, filtro, eco o corte), un efecto y la versión
(completa, sin voz, solo voz o solo ritmo, si la separaste antes).</li>
<li>Si una canción queda a destiempo, marca su ritmo con la tecla <b>T</b>
o corrige el pulso con los botones de medio pulso.</li>
<li>Presiona <b>Crear mezcla</b>. Con la opción de Audition, cada canción se guarda como pista
aparte ya sincronizada: en Audition basta con ponerlas todas al comienzo.</li>
</ol>
<h3>Atajos de teclado</h3>
<ul>
<li><b>Ctrl + 1 / 2 / 3</b>: cambiar de pestaña</li>
<li><b>T</b> (en Mezclar): marcar el ritmo de la canción elegida</li>
<li><b>Ctrl + flecha arriba / abajo</b> (en Mezclar): mover la canción elegida</li>
<li><b>Ctrl + más / Ctrl + menos</b>: agrandar o achicar la letra (<b>Ctrl + 0</b> la deja normal)</li>
<li><b>Esc</b>: cancelar lo que se está haciendo</li>
<li><b>F1</b>: esta ayuda</li>
</ul>
<h3>Sobre la calidad</h3>
<p>YouTube entrega el audio ya comprimido. DJ Betonera baja la mejor versión disponible y,
en «Calidad original», no la vuelve a comprimir, así que no se pierde nada adicional.</p>
"""


class VentanaPrincipal(QMainWindow):
    def __init__(self, prefs: Preferencias | None = None):
        super().__init__()
        self.prefs = prefs or Preferencias.cargar()
        self.setWindowTitle(NOMBRE_APP)
        self.resize(980, 860)
        self.setMinimumSize(640, 560)
        self.reproductor = Reproductor(self)

        central = QWidget()
        lay = QVBoxLayout(central)
        lay.setContentsMargins(20, 16, 20, 12)
        lay.setSpacing(10)

        cabecera = QHBoxLayout()
        textos = QVBoxLayout()
        textos.addWidget(etiqueta(NOMBRE_APP, "titulo", envolver=False))
        textos.addWidget(etiqueta("Descarga, separa y mezcla tus canciones al mismo ritmo.", "subtitulo"))
        cabecera.addLayout(textos, 1)
        self.btn_menos = QPushButton("A−")
        self.btn_menos.setAccessibleName("Achicar la letra")
        self.btn_menos.setToolTip("Achicar la letra (Ctrl + menos)")
        self.btn_mas = QPushButton("A+")
        self.btn_mas.setAccessibleName("Agrandar la letra")
        self.btn_mas.setToolTip("Agrandar la letra (Ctrl + más)")
        self.btn_tema = QPushButton()
        self.btn_tema.setToolTip("Cambiar entre fondo oscuro y claro")
        self.btn_ayuda = QPushButton("? Ayuda")
        self.btn_ayuda.setToolTip("Cómo usar DJ Betonera (F1)")
        for b in (self.btn_menos, self.btn_mas, self.btn_tema, self.btn_ayuda):
            cabecera.addWidget(b)
        self.btn_menos.clicked.connect(lambda: self.cambiar_letra(-0.1))
        self.btn_mas.clicked.connect(lambda: self.cambiar_letra(+0.1))
        self.btn_tema.clicked.connect(self.alternar_tema)
        self.btn_ayuda.clicked.connect(self.mostrar_ayuda)
        lay.addLayout(cabecera)

        self.pestanas = QTabWidget()
        self.pestanas.setDocumentMode(False)
        self.pestana_descargar = PestanaDescargar(self.prefs, self.reproductor)
        self.pestana_separar = PestanaSeparar(self.prefs, self.reproductor)
        self.pestanas.addTab(self._con_scroll(self.pestana_descargar), "①  Descargar")
        self.pestanas.addTab(self._con_scroll(self.pestana_separar), "②  Separar pistas")
        self.pestana_mezclar = PestanaMezclar(self.prefs, self.reproductor)
        self.pestanas.addTab(self._con_scroll(self.pestana_mezclar), "③  Mezclar")
        self.pestanas.currentChanged.connect(lambda _: self.reproductor.detener())
        lay.addWidget(self.pestanas, 1)
        lay.addWidget(etiqueta(f"{DEDICATORIA}   ·   versión {__version__}", "pie"))
        self.setCentralWidget(central)

        self.pestana_descargar.separar_cancion.connect(self._ir_a_separar)
        self.pestana_descargar.mezclar_cancion.connect(self._agregar_a_mezcla)

        QShortcut(QKeySequence("Ctrl+1"), self, activated=lambda: self.pestanas.setCurrentIndex(0))
        QShortcut(QKeySequence("Ctrl+2"), self, activated=lambda: self.pestanas.setCurrentIndex(1))
        QShortcut(QKeySequence("Ctrl+3"), self, activated=lambda: self.pestanas.setCurrentIndex(2))
        for tecla in ("Ctrl++", "Ctrl+="):
            QShortcut(QKeySequence(tecla), self, activated=lambda: self.cambiar_letra(+0.1))
        QShortcut(QKeySequence("Ctrl+-"), self, activated=lambda: self.cambiar_letra(-0.1))
        QShortcut(QKeySequence("Ctrl+0"), self, activated=lambda: self.cambiar_letra(None))
        QShortcut(QKeySequence("F1"), self, activated=self.mostrar_ayuda)

        self.aplicar_estilo()
        self.pestana_descargar.campo_enlace.setFocus()

    @staticmethod
    def _con_scroll(widget: QWidget) -> QScrollArea:
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.NoFrame)
        area.setWidget(widget)
        return area

    def _ir_a_separar(self, ruta: str) -> None:
        self.pestanas.setCurrentIndex(1)
        if not self.pestana_separar.ocupada():
            self.pestana_separar.cargar_archivo(ruta)

    def _agregar_a_mezcla(self, ruta: str) -> None:
        self.pestanas.setCurrentIndex(2)
        self.pestana_mezclar.agregar([ruta])

    def aplicar_estilo(self) -> None:
        QApplication.instance().setStyleSheet(hoja_estilo(self.prefs.tema, self.prefs.escala_letra))
        self.btn_tema.setText("☀ Claro" if self.prefs.tema == "oscuro" else "☾ Oscuro")
        self.btn_tema.setAccessibleName(
            "Cambiar a fondo claro" if self.prefs.tema == "oscuro" else "Cambiar a fondo oscuro")

    def cambiar_letra(self, delta: float | None) -> None:
        if delta is None:
            self.prefs.escala_letra = 1.25
        else:
            self.prefs.escala_letra = round(min(2.2, max(0.9, self.prefs.escala_letra + delta)), 2)
        self.prefs.guardar()
        self.aplicar_estilo()

    def alternar_tema(self) -> None:
        self.prefs.tema = "claro" if self.prefs.tema == "oscuro" else "oscuro"
        self.prefs.guardar()
        self.aplicar_estilo()

    def mostrar_ayuda(self) -> None:
        caja = QMessageBox(self)
        caja.setWindowTitle(f"Ayuda · {NOMBRE_APP}")
        caja.setTextFormat(1)  # Qt.RichText
        caja.setText(AYUDA)
        caja.exec()

    def closeEvent(self, evento):  # noqa: N802
        if self.pestana_descargar.ocupada() or self.pestana_separar.ocupada() or self.pestana_mezclar.ocupada():
            r = QMessageBox.question(self, "¿Salir?",
                                     "Hay una tarea en curso. Si sales ahora se cancelará. ¿Salir igual?")
            if r != QMessageBox.Yes:
                evento.ignore()
                return
            self.pestana_separar.cancelar()
            self.pestana_mezclar.cancelar()
            self.pestana_descargar.cancelar()
            if self.pestana_descargar.hilo is not None:
                self.pestana_descargar.hilo.wait(5000)
        self.reproductor.detener()
        evento.accept()
