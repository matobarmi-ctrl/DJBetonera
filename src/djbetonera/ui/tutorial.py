"""Modo tutorial: explicaciones al dejar el mouse encima, que se pueden apagar.

- `ayuda(widget, titulo, texto)` pone la explicación (y la usa también como
  descripción para lectores de pantalla, aunque el tutorial esté apagado).
- `FiltroTutorial` bloquea todos los globos de ayuda cuando el tutorial está apagado.
- `EstiloTutorial` hace que el globo aparezca tras una pausa corta y dure lo
  suficiente para leerlo con calma.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QProxyStyle, QStyle, QWidget

RETARDO_MS = 900


def ayuda(widget: QWidget, titulo: str, texto: str) -> None:
    widget.setToolTip(f"<table width='380'><tr><td><b>💡 {titulo}</b><br>{texto}</td></tr></table>")
    widget.setToolTipDuration(max(6000, 90 * len(texto)))
    if not widget.accessibleDescription():
        widget.setAccessibleDescription(f"{titulo}. {texto}")


class FiltroTutorial(QObject):
    def __init__(self, activo: bool = True):
        super().__init__()
        self.activo = activo

    def eventFilter(self, obj, evento) -> bool:  # noqa: N802
        if evento.type() == QEvent.ToolTip and not self.activo:
            return True  # tutorial apagado: no mostrar globos
        return False


class EstiloTutorial(QProxyStyle):
    def styleHint(self, hint, opcion=None, widget=None, retorno=None):  # noqa: N802
        if hint == QStyle.SH_ToolTip_WakeUpDelay:
            return RETARDO_MS
        if hint == QStyle.SH_ToolTip_FallAsleepDelay:
            return 3000
        return super().styleHint(hint, opcion, widget, retorno)
