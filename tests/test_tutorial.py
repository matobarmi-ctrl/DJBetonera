"""El modo tutorial: todo control tiene explicación, y se puede apagar."""

import os

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("QT_QPA_PLATFORM") != "offscreen",
                                reason="requiere QT_QPA_PLATFORM=offscreen")


@pytest.fixture
def ventana(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "datos"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "datos"))
    from PySide6.QtWidgets import QApplication

    from djbetonera.config import Preferencias
    from djbetonera.ui.ventana import VentanaPrincipal

    app = QApplication.instance() or QApplication([])
    p = Preferencias(carpeta_descargas=str(tmp_path), carpeta_separadas=str(tmp_path / "sep"),
                     carpeta_mezclas=str(tmp_path / "mez"))
    p.guardar = lambda: None
    v = VentanaPrincipal(p)
    v.show()
    app.processEvents()
    yield v
    v.close()


def test_todos_los_controles_tienen_explicacion(ventana):
    from PySide6.QtWidgets import (QAbstractButton, QAbstractSpinBox, QComboBox, QLineEdit, QListWidget,
                                   QSlider, QTreeWidget)

    sin_ayuda = []
    for tipo in (QAbstractButton, QLineEdit, QComboBox, QAbstractSpinBox, QSlider, QListWidget, QTreeWidget):
        for w in ventana.findChildren(tipo):
            if w.parent() is not None and w.objectName().startswith("qt_"):
                continue  # piezas internas de Qt (flechas de scroll, etc.)
            if type(w).__name__ in ("QToolButton",) and not w.text():
                continue
            from PySide6.QtWidgets import QComboBox as _Combo

            if isinstance(w.parent(), _Combo) and w.parent().toolTip():
                continue  # el texto de un selector editable usa la ayuda del selector
            if w.isWindow() or not w.toolTip().strip():
                if not w.toolTip().strip():
                    sin_ayuda.append(f"{type(w).__name__} «{getattr(w, 'text', lambda: '')()}» "
                                     f"{w.accessibleName()}")
    assert not sin_ayuda, "Controles sin explicación:\n" + "\n".join(sin_ayuda)


def test_tutorial_se_apaga_y_enciende(ventana):
    from PySide6.QtCore import QEvent, QPoint
    from PySide6.QtGui import QHelpEvent

    boton = ventana.pestana_descargar.btn_descargar
    evento = QHelpEvent(QEvent.ToolTip, QPoint(5, 5), boton.mapToGlobal(QPoint(5, 5)))
    ventana.btn_tutorial.setChecked(False)
    assert ventana.filtro_tutorial.eventFilter(boton, evento) is True  # bloqueado
    assert "apagado" in ventana.btn_tutorial.text()
    ventana.btn_tutorial.setChecked(True)
    assert ventana.filtro_tutorial.eventFilter(boton, evento) is False  # se muestra
    assert ventana.prefs.tutorial is True


def test_bienvenida_solo_la_primera_vez(ventana, monkeypatch):
    from djbetonera.ui import bienvenida

    vistas = []
    monkeypatch.setattr(bienvenida.Bienvenida, "exec", lambda self: vistas.append(1))
    ventana.prefs.bienvenida_vista = False
    bienvenida.mostrar_si_corresponde(ventana, ventana.prefs)
    bienvenida.mostrar_si_corresponde(ventana, ventana.prefs)
    assert vistas == [1] and ventana.prefs.bienvenida_vista
