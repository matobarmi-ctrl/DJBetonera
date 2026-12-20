"""Ventana «Ideas y recomendaciones»: William escribe qué mejorar y se guarda (y se envía, si hay correo)."""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem,
                               QPlainTextEdit, QPushButton, QVBoxLayout)

from .. import recomendaciones as rec
from ..config import Preferencias
from .componentes import abrir_en_explorador, etiqueta, poner_estado
from . import iconos
from .tutorial import ayuda


class VentanaRecomendaciones(QDialog):
    def __init__(self, prefs: Preferencias, parent=None):
        super().__init__(parent)
        self.prefs = prefs
        self.setWindowTitle("Ideas y recomendaciones")
        self.setMinimumSize(620, 560)
        lay = QVBoxLayout(self)
        lay.addWidget(etiqueta("💬 ¿Qué le mejorarías a DJ Betonera?", "titulo"))
        lay.addWidget(etiqueta(
            "Escribe lo que quieras: algo que falta, algo que falló, algo que te gustó. Cada idea se guarda en "
            "tu PC y se revisa para las próximas versiones.", "detalle"))

        fila = QHBoxLayout()
        fila.addWidget(etiqueta("Tipo:", envolver=False))
        self.combo_tipo = QComboBox()
        for clave, texto in rec.TIPOS.items():
            self.combo_tipo.addItem(texto, clave)
        self.combo_tipo.setAccessibleName("Tipo de recomendación")
        fila.addWidget(self.combo_tipo, 1)
        lay.addLayout(fila)

        self.texto = QPlainTextEdit()
        self.texto.setPlaceholderText("Por ejemplo: «Me gustaría un efecto de sirena» o «Al exportar se demoró mucho».")
        self.texto.setAccessibleName("Escribe tu idea")
        self.texto.setMinimumHeight(130)
        lay.addWidget(self.texto, 1)

        botones = QHBoxLayout()
        self.btn_guardar = QPushButton("✔ Guardar y enviar")
        self.btn_guardar.setDefault(True)
        botones.addWidget(self.btn_guardar)
        self.btn_copiar = QPushButton("📋 Copiar")
        botones.addWidget(self.btn_copiar)
        botones.addStretch(1)
        lay.addLayout(botones)
        self.lbl_estado = etiqueta("", "estado")
        lay.addWidget(self.lbl_estado)

        lay.addWidget(etiqueta("Ideas anteriores", "subtitulo"))
        self.lista = QListWidget()
        self.lista.setAccessibleName("Ideas guardadas")
        self.lista.setWordWrap(True)
        lay.addWidget(self.lista, 1)

        pie = QHBoxLayout()
        pie.addWidget(etiqueta("Enviar a:", envolver=False))
        # quien ya tenía la 0.6.0 guardó el correo vacío: usar el de Matías
        self.correo = QLineEdit(prefs.correo_recomendaciones or rec.CORREO_PREDETERMINADO)
        self.correo.setPlaceholderText("correo@gmail.com (vacío: solo se guardan en el PC)")
        self.correo.setAccessibleName("Correo al que se envían las ideas")
        pie.addWidget(self.correo, 1)
        self.btn_reenviar = QPushButton("✉ Reenviar")
        self.btn_carpeta = QPushButton("📂 Archivo")
        pie.addWidget(self.btn_reenviar)
        pie.addWidget(self.btn_carpeta)
        lay.addLayout(pie)

        ayuda(self.btn_guardar, "Guardar la idea",
              "La guarda en el PC. Si hay un correo abajo, abre Gmail con el mensaje listo: solo presiona Enviar.")
        ayuda(self.btn_copiar, "Copiar", "Copia el texto con los datos de la versión, para pegarlo en WhatsApp o donde quieras.")
        ayuda(self.btn_reenviar, "Reenviar", "Vuelve a abrir el correo de la idea elegida en la lista.")
        ayuda(self.btn_carpeta, "Ver el archivo", "Abre la carpeta donde se guardan todas las ideas.")

        self.btn_guardar.clicked.connect(self.guardar)
        self.btn_copiar.clicked.connect(self.copiar)
        self.btn_reenviar.clicked.connect(self.reenviar)
        self.btn_carpeta.clicked.connect(lambda: abrir_en_explorador(rec.ruta_archivo()))
        self.correo.editingFinished.connect(self._guardar_correo)
        self._recargar()
        iconos.aplicar_a(self)

    # -------------------------------------------------------------------
    def _guardar_correo(self) -> None:
        correo = self.correo.text().strip() or rec.CORREO_PREDETERMINADO
        if correo != self.prefs.correo_recomendaciones:
            self.prefs.correo_recomendaciones = correo
            self.prefs.guardar()

    def _recargar(self) -> None:
        self.lista.clear()
        for r in rec.cargar():
            marca = "✉ enviada" if r.enviada else "guardada"
            item = QListWidgetItem(f"{rec.TIPOS.get(r.tipo, r.tipo).split(' ')[0]}  {r.fecha[:16].replace('T', ' ')}"
                                   f"  ·  {marca}\n{r.texto}")
            item.setData(Qt.UserRole, r.id)
            self.lista.addItem(item)

    def _enviar(self, r: rec.Recomendacion) -> bool:
        self._guardar_correo()
        correo = self.prefs.correo_recomendaciones or rec.CORREO_PREDETERMINADO
        if not correo or "@" not in correo:
            return False
        url = rec.enlace_gmail(r, correo) if correo.lower().endswith(("gmail.com", "googlemail.com")) \
            else rec.enlace_correo(r, correo)
        if QDesktopServices.openUrl(QUrl(url)):
            rec.marcar_enviada(r.id)
            return True
        return False

    def guardar(self) -> None:
        try:
            r = rec.agregar(self.texto.toPlainText(), self.combo_tipo.currentData())
        except ValueError as e:
            poner_estado(self.lbl_estado, f"✖ {e}", "error")
            return
        except OSError as e:
            poner_estado(self.lbl_estado, f"✖ No se pudo guardar: {e}", "error")
            return
        self.texto.clear()
        if self._enviar(r):
            poner_estado(self.lbl_estado, "✔ ¡Gracias! Guardada. Se abrió el correo: revisa y presiona Enviar.", "exito")
        else:
            poner_estado(self.lbl_estado, "✔ ¡Gracias! Tu idea quedó guardada en el PC.", "exito")
        self._recargar()

    def copiar(self) -> None:
        texto = self.texto.toPlainText().strip()
        if not texto and self.lista.currentItem():
            r = self._elegida()
            texto = r.cuerpo() if r else ""
        elif texto:
            texto = rec.Recomendacion(texto=texto, tipo=self.combo_tipo.currentData()).cuerpo()
        if texto:
            QGuiApplication.clipboard().setText(texto)
            poner_estado(self.lbl_estado, "✔ Copiado. Pégalo donde quieras (Ctrl+V).", "exito")

    def _elegida(self) -> rec.Recomendacion | None:
        item = self.lista.currentItem()
        if item is None:
            return None
        id_ = item.data(Qt.UserRole)
        return next((r for r in rec.cargar() if r.id == id_), None)

    def reenviar(self) -> None:
        r = self._elegida()
        if r is None:
            poner_estado(self.lbl_estado, "Elige una idea de la lista.", "error")
        elif self._enviar(r):
            poner_estado(self.lbl_estado, "✔ Se abrió el correo.", "exito")
            self._recargar()
        else:
            poner_estado(self.lbl_estado, "✖ Escribe un correo abajo para poder enviar.", "error")
