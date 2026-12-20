"""Botón «🐞 Informe»: envía a Matías un informe de errores con un solo clic."""

from __future__ import annotations

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QMessageBox, QWidget

from .. import informes
from .. import recomendaciones as rec
from ..config import Preferencias


def enviar_informe(parent: QWidget | None, prefs: Preferencias | None = None, nota: str = "",
                   cierre_inesperado: bool = False, confirmar: bool = True) -> bool:
    """Guarda el informe completo, lo copia al portapapeles y abre el correo listo para enviar."""
    prefs = prefs or Preferencias.cargar()
    correo = (prefs.correo_recomendaciones or rec.CORREO_PREDETERMINADO).strip()
    informe = informes.Informe(nota, cierre_inesperado)
    try:
        ruta = informe.guardar()
    except OSError:
        ruta = None
    try:
        QGuiApplication.clipboard().setText(informe.completo())
    except Exception:  # noqa: BLE001 - el portapapeles es solo una ayuda
        pass
    abierto = QDesktopServices.openUrl(QUrl(informe.enlace(correo)))
    if abierto:
        try:  # lo ya enviado queda en el informe guardado; así el próximo no lo repite
            informes.ruta_cierres().write_text("", encoding="utf-8")
        except OSError:
            pass
    if confirmar:
        if abierto:
            texto = ("Se abrió el correo con el informe para Matías: revisa y presiona <b>Enviar</b>.<br><br>"
                     "El informe completo también quedó copiado; si quieres, pégalo en el correo con Ctrl+V.")
        else:
            texto = ("No se pudo abrir el correo. El informe quedó copiado: pégalo (Ctrl+V) en un correo o "
                     f"WhatsApp para Matías ({correo}).")
        if ruta is not None:
            texto += f"<br><br><small>Guardado en: {ruta}</small>"
        caja = QMessageBox(parent)
        caja.setWindowTitle("Informe de errores")
        caja.setIcon(QMessageBox.Information)
        caja.setTextFormat(1)  # Qt.RichText
        caja.setText(texto)
        caja.exec()
    return abierto


def ofrecer_tras_cierre(parent: QWidget, prefs: Preferencias) -> None:
    """Si la vez anterior la app se cerró de golpe, ofrecer enviar el informe."""
    caja = QMessageBox(parent)
    caja.setWindowTitle("La última vez se cerró sola")
    caja.setIcon(QMessageBox.Question)
    caja.setText("La última vez DJ Betonera se cerró de forma inesperada.\n\n"
                 "¿Le envías un informe a Matías para que lo arregle? Es solo un clic.")
    enviar = caja.addButton("🐞 Enviar informe", QMessageBox.AcceptRole)
    caja.addButton("Ahora no", QMessageBox.RejectRole)
    caja.exec()
    if caja.clickedButton() is enviar:
        enviar_informe(parent, prefs, cierre_inesperado=True)
