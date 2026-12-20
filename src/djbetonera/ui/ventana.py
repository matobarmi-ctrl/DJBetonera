"""Ventana principal."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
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
from . import iconos
from .estilos import TEMAS, hoja_estilo
from .pestana_descargar import PestanaDescargar
from .editor.pestana_editor import PestanaEditor
from .pestana_separar import PestanaSeparar

DEDICATORIA = "Hecho con cariño para William 🎧"

AYUDA = """
<h2>Cómo usar DJ Betonera</h2>
<h3>1. Descargar una canción</h3>
<ol>
<li>En la pestaña <b>Descargar</b>, escribe el nombre de la canción o del artista y presiona
<b>Enter</b> (o <b>Buscar</b>). Elige un resultado y presiona <b>Descargar la elegida</b>.</li>
<li>También puedes copiar el enlace desde el navegador, pegarlo con <b>Pegar enlace</b>
y presionar <b>Descargar</b>.</li>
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
<h3>3. Editor de mezcla (como el multipista de Audition)</h3>
<ol>
<li><b>Para empezar rápido:</b> en la Biblioteca elige varias canciones (con Ctrl) y presiona
<b>Armar automáticamente</b>. Quedan encadenadas al mismo ritmo, con fundidos.</li>
<li><b>Arrastra</b> canciones, pistas separadas o efectos desde la Biblioteca a cualquier pista.
Todo se ajusta solo al <b>tempo base</b> y se pega al compás (el «imán»).</li>
<li><b>Mueve</b> un clip arrastrándolo; <b>recórtalo</b> desde sus bordes; haz los
<b>fundidos</b> con los cuadritos de las esquinas de arriba.</li>
<li><b>Clic derecho</b> en un clip: efectos (eco, reverb, radio), versión (sin voz, solo voz…),
dividir, duplicar, eliminar. <b>Doble clic</b>: todas sus propiedades.</li>
<li><b>M</b> silencia una pista, <b>S</b> la deja sonando sola, y la barra ajusta su volumen.</li>
<li>Escucha con la <b>barra espaciadora</b>; haz clic en la regla para mover el cabezal rojo.
Con <b>🥁 Metrónomo</b> suena un clic en cada pulso para comprobar el ritmo.</li>
<li>Si una canción queda <b>a destiempo</b>: elígela y, en la pestaña «Clip», corrige su tempo
original (o márcalo con la tecla <b>T</b>) y usa los botones de <b>½ pulso</b>.</li>
<li><b>Tono</b>: sube o baja una canción en semitonos para que combine con otra.</li>
<li>Cuando te guste, <b>Exportar mezcla</b> la guarda en MP3, FLAC o WAV. Tu trabajo se guarda
solo, y con <b>Guardar</b> puedes tener varias mezclas.</li>
</ol>
<h3>Actualizaciones ⟳</h3>
<p>El botón <b>⟳ Actualizar</b> busca si hay una versión nueva y, si la hay, la descarga, la verifica
y la instala sola, sin tocar tus canciones ni mezclas. Una vez al día también lo revisa sin
molestar: si hay algo nuevo, el botón cambia a «¡Nueva versión!».</p>
<h3>Sonido 🔊</h3>
<p>Arriba está el <b>volumen general</b> de la app. Con el botón 🔊 eliges <b>por dónde suena</b>
(parlantes, audífonos o equipo de audio), puedes silenciar todo y <b>probar el sonido</b>.
El volumen no cambia las mezclas que exportas.</p>
<h3>Modo tutorial 💡</h3>
<p>Con el botón <b>💡 Tutorial</b> (arriba) encendido, deja el mouse quieto un momento sobre
cualquier botón o zona y aparecerá una explicación breve. Haz clic en el mismo botón para apagarlo.</p>
<h3>Atajos de teclado</h3>
<ul>
<li><b>Ctrl + 1 / 2 / 3</b>: cambiar de pestaña</li>
<li><b>Barra espaciadora</b>: escuchar o pausar · <b>Inicio</b>: volver al comienzo</li>
<li><b>Flechas ← →</b>: mover el clip elegido (con Mayúscula, de a 4 compases) · <b>↑ ↓</b>: cambiarlo de pista</li>
<li><b>S</b>: dividir en el cabezal · <b>Ctrl + D</b>: duplicar · <b>Supr</b>: eliminar</li>
<li><b>Ctrl + Z / Ctrl + Y</b>: deshacer / rehacer · <b>Ctrl + rueda del mouse</b>: zoom</li>
<li><b>Ctrl + S</b>: guardar la mezcla · <b>Ctrl + E</b>: exportarla</li>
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
        self._ajustar_a_pantalla()
        self.setMinimumSize(640, 560)
        self.reproductor = Reproductor(self)

        central = QWidget()
        lay = QVBoxLayout(central)
        lay.setContentsMargins(10, 6, 10, 4)
        lay.setSpacing(4)

        cabecera = QHBoxLayout()
        textos = QVBoxLayout()
        textos.addWidget(etiqueta(NOMBRE_APP, "titulo", envolver=False))
        self.subtitulo = etiqueta("Descarga, separa y mezcla tus canciones al mismo ritmo.", "subtitulo")
        textos.addWidget(self.subtitulo)
        cabecera.addLayout(textos, 1)
        self.btn_menos = QPushButton("A−")
        self.btn_menos.setAccessibleName("Achicar la letra")
        self.btn_menos.setToolTip("Achicar la letra (Ctrl + menos)")
        self.btn_mas = QPushButton("A+")
        self.btn_mas.setAccessibleName("Agrandar la letra")
        self.btn_mas.setToolTip("Agrandar la letra (Ctrl + más)")
        self.btn_tema = QPushButton()
        self.btn_tema.setToolTip("Cambiar entre fondo oscuro y claro")
        self.btn_tutorial = QPushButton("💡 Tutorial")
        self.btn_tutorial.setCheckable(True)
        self.btn_tutorial.setChecked(self.prefs.tutorial)
        self.btn_tutorial.setAccessibleName("Modo tutorial: explicaciones al dejar el mouse encima")
        self.btn_tutorial.toggled.connect(self.alternar_tutorial)
        self.btn_actualizar = QPushButton("⟳ Actualizar")
        self.btn_actualizar.setCheckable(True)
        self.btn_actualizar.setAccessibleName("Buscar una versión nueva de DJ Betonera")
        self.btn_ideas = QPushButton("💬 Ideas")
        self.btn_ideas.setAccessibleName("Ideas y recomendaciones para mejorar la aplicación")
        self.btn_ideas.clicked.connect(self.mostrar_recomendaciones)
        self.btn_informe = QPushButton("🐞 Informe")
        self.btn_informe.setAccessibleName("Enviar a Matías un informe de errores")
        self.btn_informe.clicked.connect(self.enviar_informe)
        self.btn_ayuda = QPushButton("? Ayuda")
        self.btn_ayuda.setToolTip("Cómo usar DJ Betonera (F1)")
        for b in (self.btn_actualizar, self.btn_ideas, self.btn_informe, self.btn_tutorial, self.btn_menos, self.btn_mas, self.btn_tema,
                  self.btn_ayuda):
            b.setObjectName("botonCompacto")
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
        self.pestana_mezclar = PestanaEditor(self.prefs, self.reproductor)
        self.pestanas.addTab(self.pestana_mezclar, "③  Editor de mezcla")
        self.pestanas.currentChanged.connect(self._pestana_cambiada)
        # al arrastrar una canción sobre «③ Editor de mezcla», la pestaña se abre sola
        self.pestanas.tabBar().setChangeCurrentOnDrag(True)
        self.pestanas.tabBar().setAcceptDrops(True)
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

        from . import textos_ayuda
        from .tutorial import FiltroTutorial

        self.alternar_tutorial(self.prefs.tutorial)
        self.filtro_tutorial = FiltroTutorial(self.prefs.tutorial)
        QApplication.instance().installEventFilter(self.filtro_tutorial)
        textos_ayuda.aplicar(self)
        from .actualizacion import GestorActualizaciones

        self.actualizaciones = GestorActualizaciones(self, self.btn_actualizar, self.prefs)
        from .sonido import ControlSonido

        self.sonido = ControlSonido(self.prefs, self.reproductor, self.pestana_mezclar.reproduccion)
        cabecera.insertWidget(1, self.sonido)  # justo a la derecha del título
        self.aplicar_estilo()
        self.pestana_descargar.campo_enlace.setFocus()

    def _ajustar_a_pantalla(self) -> None:
        """En pantallas de notebook (como 1366×768) la ventana de 1360×900 no cabía: abrirla maximizada."""
        pantalla = QApplication.primaryScreen()
        disponible = pantalla.availableGeometry() if pantalla else None
        if disponible is None or (disponible.width() >= 1400 and disponible.height() >= 940):
            self.resize(1360, 900)
        else:
            self.resize(min(1360, disponible.width()), min(900, disponible.height()))
            self._maximizar = True

    def showEvent(self, evento):  # noqa: N802
        if getattr(self, "_maximizar", False):
            self._maximizar = False
            self.setWindowState(self.windowState() | Qt.WindowMaximized)
        super().showEvent(evento)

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
        self.pestana_mezclar.biblioteca.recargar()
        self.pestana_mezclar.soltar([{"archivo": ruta, "tipo": "cancion"}],
                                    self.pestana_mezclar.sesion.duracion_pulsos(),
                                    self.pestana_mezclar.sesion.pistas[0].id)

    def _pestana_cambiada(self, indice: int) -> None:
        self.reproductor.detener()
        self.subtitulo.setVisible(indice != 2)  # más espacio para la línea de tiempo
        if indice != 2 and hasattr(self, "pestana_mezclar"):
            self.pestana_mezclar.detener()
        elif indice == 2:
            self.pestana_mezclar.motor.olvidar_claves()  # por si se separó una canción mientras tanto
            self.pestana_mezclar.biblioteca.recargar()

    def aplicar_estilo(self, solo_letra: bool = False) -> None:
        hoja = hoja_estilo(self.prefs.tema, self.prefs.escala_letra)
        if hoja == getattr(self, "_hoja_actual", None):
            return  # nada cambió (por ejemplo, ya estaba en el tamaño mínimo)
        self._hoja_actual = hoja
        QApplication.instance().setStyleSheet(hoja)
        if hasattr(self, "pestana_mezclar"):
            if solo_letra:
                self.pestana_mezclar.aplicar_letra()  # sin reconstruir pistas ni clips
            else:
                self.pestana_mezclar.aplicar_tema()  # los colores de la línea de tiempo dependen del tema
        colores = TEMAS.get(self.prefs.tema, TEMAS["oscuro"])
        iconos.aplicar(self, colores["texto"], colores["texto_acento"], self.prefs.escala_letra)
        iconos.poner(self.btn_tema, "☀ Claro" if self.prefs.tema == "oscuro" else "☾ Oscuro")
        self.btn_tema.setAccessibleName(
            "Cambiar a fondo claro" if self.prefs.tema == "oscuro" else "Cambiar a fondo oscuro")

    def alternar_tutorial(self, activo: bool) -> None:
        self.prefs.tutorial = activo
        self.prefs.guardar()
        if hasattr(self, "filtro_tutorial"):
            self.filtro_tutorial.activo = activo
        iconos.poner(self.btn_tutorial, "💡 Tutorial" if activo else "💡 Tutorial (apagado)")
        from PySide6.QtWidgets import QToolTip

        QToolTip.hideText()

    def cambiar_letra(self, delta: float | None) -> None:
        """Cambiar la letra rehace el estilo de TODA la ventana (≈ ¼ s, más mientras se exporta).
        Varios clics o la tecla mantenida se juntan en un solo cambio: antes cada uno trababa la
        ventana y, con una mezcla en curso, Windows la daba por colgada y se cerraba."""
        if delta is None:
            self.prefs.escala_letra = 1.25
        else:
            self.prefs.escala_letra = round(min(2.2, max(0.9, self.prefs.escala_letra + delta)), 2)
        if not hasattr(self, "_temporizador_letra"):
            self._temporizador_letra = QTimer(self)
            self._temporizador_letra.setSingleShot(True)
            self._temporizador_letra.timeout.connect(self._aplicar_letra)
        self._temporizador_letra.start(300)

    def _aplicar_letra(self) -> None:
        self.prefs.guardar()
        self.aplicar_estilo(solo_letra=True)

    def enviar_informe(self) -> None:
        from .informe import enviar_informe

        enviar_informe(self, self.prefs)

    def alternar_tema(self) -> None:
        self.prefs.tema = "claro" if self.prefs.tema == "oscuro" else "oscuro"
        self.prefs.guardar()
        self.aplicar_estilo()

    def mostrar_recomendaciones(self) -> None:
        from .recomendaciones import VentanaRecomendaciones

        VentanaRecomendaciones(self.prefs, self).exec()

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
            self.pestana_descargar.cancelar()
            if self.pestana_descargar.hilo is not None:
                self.pestana_descargar.hilo.wait(5000)
        self.reproductor.detener()
        self.pestana_mezclar.cerrar()
        evento.accept()
