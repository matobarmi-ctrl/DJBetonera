"""Control de sonido en la cabecera: volumen general, silencio y salida (parlantes/audífonos)."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from .. import salida_audio
from ..audio import SR
from .tutorial import ayuda

PREDETERMINADA = "Predeterminada de Windows"


class ControlSonido(QWidget):
    def __init__(self, prefs, reproductor, reproduccion_editor):
        super().__init__()
        self.prefs = prefs
        self.reproductor = reproductor
        self.reproduccion = reproduccion_editor
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        self.btn = QPushButton()
        self.btn.setObjectName("botonCompacto")
        self.btn.setAccessibleName("Sonido: salida y silencio")
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setSingleStep(5)
        self.slider.setPageStep(10)
        self.slider.setFixedWidth(120)
        self.slider.setValue(int(prefs.volumen))
        self.slider.setAccessibleName("Volumen general")
        lay.addWidget(self.btn)
        lay.addWidget(self.slider)

        # ------- panel desplegable
        self.menu = QMenu(self.btn)
        panel = QWidget()
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(14, 12, 14, 12)
        pl.setSpacing(8)
        titulo = QLabel("<b>Salida de sonido</b>")
        pl.addWidget(titulo)
        self.combo = QComboBox()
        self.combo.setAccessibleName("Salida de sonido: parlantes o audífonos")
        self.combo.setMinimumWidth(320)
        pl.addWidget(self.combo)
        self.lbl_vol = QLabel()
        pl.addWidget(self.lbl_vol)
        self.chk_silencio = QCheckBox("Silenciar todo")
        self.chk_silencio.setChecked(prefs.silencio)
        pl.addWidget(self.chk_silencio)
        self.btn_probar = QPushButton("🔔 Probar sonido")
        self.btn_probar.setObjectName("botonCompacto")
        pl.addWidget(self.btn_probar)
        self.lbl_aviso = QLabel("")
        self.lbl_aviso.setWordWrap(True)
        self.lbl_aviso.setObjectName("detalle")
        pl.addWidget(self.lbl_aviso)
        accion = QWidgetAction(self.menu)
        accion.setDefaultWidget(panel)
        self.menu.addAction(accion)
        self.btn.setMenu(self.menu)

        ayuda(self.btn, "Sonido",
              "Elige por dónde suena la música (parlantes, audífonos, equipo de audio), silencia todo o prueba "
              "que se escuche.")
        ayuda(self.slider, "Volumen general",
              "Sube o baja el volumen de todo lo que suena en DJ Betonera: canciones, pistas y el editor. "
              "No cambia el volumen de las mezclas que exportas.")
        ayuda(self.combo, "Salida de sonido",
              "Por dónde se escucha la app. «Predeterminada de Windows» usa la misma salida que el resto del "
              "computador. Si conectas audífonos, aparecen aquí.")
        ayuda(self.chk_silencio, "Silenciar", "Apaga todo el sonido de la app sin perder el volumen elegido.")
        ayuda(self.btn_probar, "Probar sonido", "Hace sonar tres notas cortas por la salida elegida.")

        self.slider.valueChanged.connect(self._volumen_cambiado)
        self.chk_silencio.toggled.connect(self._silencio_cambiado)
        self.combo.currentIndexChanged.connect(self._salida_cambiada)
        self.btn_probar.clicked.connect(self.probar)
        self._dispositivos = None
        try:
            from PySide6.QtMultimedia import QMediaDevices

            self._dispositivos = QMediaDevices(self)  # avisa cuando se conectan o quitan audífonos
            self._dispositivos.audioOutputsChanged.connect(self.recargar_salidas)
        except Exception:  # noqa: BLE001
            pass
        self.recargar_salidas()
        self._aplicar_volumen()

    # ---------------------------------------------------------------- salidas
    def recargar_salidas(self) -> None:
        self.combo.blockSignals(True)
        self.combo.clear()
        self.combo.addItem(PREDETERMINADA, "")
        for nombre in salida_audio.nombres_salidas():
            self.combo.addItem(nombre, nombre)
        indice = self.combo.findData(self.prefs.salida_audio)
        if indice < 0 and self.prefs.salida_audio:
            # la salida elegida no está conectada ahora: se usa la predeterminada sin olvidar la elección
            self.lbl_aviso.setText(f"«{self.prefs.salida_audio}» no está conectada; se usa la predeterminada.")
            indice = 0
        else:
            self.lbl_aviso.setText("")
        self.combo.setCurrentIndex(max(0, indice))
        self.combo.blockSignals(False)
        self._aplicar_salida(self.combo.currentData() or "")

    def _salida_cambiada(self) -> None:
        nombre = self.combo.currentData() or ""
        self.prefs.salida_audio = nombre
        self.prefs.guardar()
        self.lbl_aviso.setText("")
        self._aplicar_salida(nombre)

    def _aplicar_salida(self, nombre: str) -> None:
        self.reproductor.set_dispositivo(nombre)
        self.reproduccion.cambiar_dispositivo(salida_audio.indice_portaudio(nombre))

    # ---------------------------------------------------------------- volumen
    def _volumen_cambiado(self, valor: int) -> None:
        self.prefs.volumen = int(valor)
        if valor > 0 and self.chk_silencio.isChecked():
            self.chk_silencio.setChecked(False)  # mover el volumen quita el silencio
        self._aplicar_volumen()
        self._guardar_luego()

    def _silencio_cambiado(self, activo: bool) -> None:
        self.prefs.silencio = activo
        self.prefs.guardar()
        self._aplicar_volumen()

    def ganancia(self) -> float:
        return 0.0 if self.prefs.silencio else salida_audio.volumen_lineal(self.prefs.volumen)

    def _aplicar_volumen(self) -> None:
        g = self.ganancia()
        self.reproductor.set_volumen(g)
        self.reproduccion.volumen = g
        v = self.prefs.volumen
        icono = "🔇" if self.prefs.silencio or v == 0 else ("🔈" if v < 35 else ("🔉" if v < 70 else "🔊"))
        self.btn.setText(icono)
        estado = "silenciado" if self.prefs.silencio else f"{v} %"
        self.lbl_vol.setText(f"Volumen: {estado}")
        self.slider.setAccessibleDescription(f"Volumen general: {estado}")

    def _guardar_luego(self) -> None:
        from PySide6.QtCore import QTimer

        if not hasattr(self, "_temporizador"):
            self._temporizador = QTimer(self)
            self._temporizador.setSingleShot(True)
            self._temporizador.setInterval(500)
            self._temporizador.timeout.connect(self.prefs.guardar)
        self._temporizador.start()

    # ------------------------------------------------------------------ prueba
    def probar(self) -> None:
        """Tres notas cortas (do-mi-sol) por la salida elegida y al volumen elegido."""
        try:
            import sounddevice as sd

            notas = []
            for f in (523.25, 659.25, 783.99):
                t = np.arange(int(0.22 * SR)) / SR
                env = np.minimum(1, t / 0.01) * np.exp(-t / 0.12)
                notas.append(0.5 * np.sin(2 * np.pi * f * t) * env)
            tono = (np.concatenate(notas) * self.ganancia()).astype(np.float32)
            indice = salida_audio.indice_portaudio(self.combo.currentData() or "")
            sd.play(np.stack([tono, tono], 1), SR, device=indice)
            self.lbl_aviso.setText("Deberías escuchar tres notas. Si no, revisa la salida y el volumen de Windows."
                                   if self.ganancia() > 0 else "Está silenciado: sube el volumen para escuchar.")
        except Exception as e:  # noqa: BLE001
            self.lbl_aviso.setText(f"No se pudo reproducir la prueba: {e}")
