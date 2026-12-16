"""Arrastrar canciones a las pistas del editor (eventos reales de Qt, como con el mouse)."""

import os
import time

import pytest

from djbetonera import audio
from sinteticos import cancion

pytestmark = pytest.mark.skipif(os.environ.get("QT_QPA_PLATFORM") != "offscreen",
                                reason="requiere QT_QPA_PLATFORM=offscreen")


@pytest.fixture
def ventana(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "d"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "d"))
    (tmp_path / "Salsa").mkdir()
    audio.guardar(cancion(100, 16, 0.3, "salsa"), tmp_path / "Salsa" / "Mi Cucu.flac", "FLAC")
    from PySide6.QtWidgets import QApplication

    from djbetonera.config import Preferencias
    from djbetonera.ui.ventana import VentanaPrincipal

    app = QApplication.instance() or QApplication([])
    p = Preferencias(carpeta_descargas=str(tmp_path), carpeta_separadas=str(tmp_path / "sep"),
                     carpeta_mezclas=str(tmp_path / "mez"))
    p.guardar = lambda: None
    v = VentanaPrincipal(p)
    v.resize(1366, 728)
    v.show()
    app.processEvents()
    yield v, app
    v.pestana_mezclar.cerrar()
    v.close()


def _soltar(app, vista, mime, fila: int, x: int = 200):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent

    from djbetonera.ui.editor.linea_tiempo import ALTO_PISTA

    punto = QPointF(x, vista.mapFromScene(0, ALTO_PISTA * fila + 40).y())
    for clase in (QDragEnterEvent, QDragMoveEvent):
        ev = clase(punto.toPoint(), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier)
        app.sendEvent(vista.viewport(), ev)
        assert ev.isAccepted()
    assert vista.destino_arrastre[0] == fila  # la pista de destino queda marcada
    app.sendEvent(vista.viewport(), QDropEvent(punto, Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier))
    assert vista.destino_arrastre is None


def _esperar_clips(app, ed, n, segundos=40):
    fin = time.time() + segundos
    while len(ed.sesion.clips) < n and time.time() < fin:
        app.processEvents()
        time.sleep(0.03)
    return ed.sesion.clips


def test_arrastrar_desde_la_lista_de_descargas(ventana):
    v, app = ventana
    d, ed = v.pestana_descargar, v.pestana_mezclar
    assert d.lista.count() == 1 and v.pestanas.tabBar().changeCurrentOnDrag()
    mime = d.lista.mimeData([d.lista.item(0)])
    v.pestanas.setCurrentIndex(2)
    _soltar(app, ed.vista, mime, fila=1)
    clips = _esperar_clips(app, ed, 1)
    assert len(clips) == 1 and clips[0].nombre == "Mi Cucu" and clips[0].pista == ed.sesion.pistas[1].id


def test_arrastrar_desde_la_biblioteca_y_menu(ventana):
    from PySide6.QtCore import Qt

    v, app = ventana
    ed = v.pestana_mezclar
    v.pestanas.setCurrentIndex(2)
    arbol = ed.biblioteca.arbol
    hojas = []

    def recorrer(it):
        if it.data(0, Qt.UserRole) and it.text(0) == "Mi Cucu":
            hojas.append(it)
        for k in range(it.childCount()):
            recorrer(it.child(k))

    for k in range(arbol.topLevelItemCount()):
        recorrer(arbol.topLevelItem(k))
    assert hojas and not hojas[0].isHidden() and hojas[0].parent().isExpanded()  # género abierto
    _soltar(app, ed.vista, arbol.mimeData([hojas[0]]), fila=2)
    clips = _esperar_clips(app, ed, 1)
    assert clips[0].pista == ed.sesion.pistas[2].id
    # menú «Agregar a la pista»: se pone al final de lo que ya hay en esa pista
    ed.biblioteca.agregar_en_pista.emit([{"archivo": clips[0].archivo, "tipo": "cancion"}], ed.sesion.pistas[2].id)
    clips = _esperar_clips(app, ed, 2)
    assert clips[1].pista == clips[0].pista and clips[1].inicio >= clips[0].fin_pulsos(ed.sesion.bpm) - 1e-6
    # soltar debajo de la última pista crea una pista nueva
    n_pistas = len(ed.sesion.pistas)
    _soltar(app, ed.vista, arbol.mimeData([hojas[0]]), fila=n_pistas)
    _esperar_clips(app, ed, 3)
    assert len(ed.sesion.pistas) == n_pistas + 1
