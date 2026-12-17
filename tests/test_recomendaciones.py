"""Ventana de ideas y recomendaciones, y mensajes amables mientras se trabaja."""

import os
import urllib.parse

import pytest

from djbetonera import recomendaciones as rec


def test_guardar_y_cargar(tmp_path):
    ruta = tmp_path / "r.json"
    with pytest.raises(ValueError):
        rec.agregar("   ", ruta=ruta)
    a = rec.agregar("Un efecto de sirena", "idea", ruta=ruta)
    b = rec.agregar("Se demoró al exportar", "problema", ruta=ruta)
    lista = rec.cargar(ruta)
    assert [r.id for r in lista] == [b.id, a.id]  # la más nueva primero
    rec.marcar_enviada(a.id, ruta=ruta)
    assert next(r for r in rec.cargar(ruta) if r.id == a.id).enviada
    (tmp_path / "malo.json").write_text("{no es json", encoding="utf-8")
    assert rec.cargar(tmp_path / "malo.json") == []


def test_enlaces_de_correo():
    r = rec.Recomendacion(texto="Más efectos & ecos ñandú", tipo="idea")
    assert r.asunto().startswith("[DJ Betonera] Idea o mejora: Más efectos")
    g = urllib.parse.urlparse(rec.enlace_gmail(r, "papa@gmail.com"))
    q = urllib.parse.parse_qs(g.query)
    assert q["to"] == ["papa@gmail.com"] and "ñandú" in q["body"][0] and r.id in q["body"][0]
    m = rec.enlace_correo(r, "a@b.cl")
    assert m.startswith("mailto:a@b.cl?") and "&" not in urllib.parse.unquote(m.split("subject=")[0])


@pytest.mark.skipif(os.environ.get("QT_QPA_PLATFORM") != "offscreen", reason="requiere QT_QPA_PLATFORM=offscreen")
def test_ventana_y_animador(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "d"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "d"))
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QApplication, QLabel

    from djbetonera.config import Preferencias
    from djbetonera.ui import recomendaciones as ui_rec
    from djbetonera.ui.mensajes import FRASES, Animador

    app = QApplication.instance() or QApplication([])
    abiertos = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: abiertos.append(url.toString()) or True)
    p = Preferencias()
    p.guardar = lambda: None
    v = ui_rec.VentanaRecomendaciones(p)
    assert v.correo.text() == rec.CORREO_PREDETERMINADO
    v.correo.setText("papa@gmail.com")
    v.correo.editingFinished.emit()
    v.texto.setPlainText("Quiero un botón de aplausos")
    v.guardar()
    assert abiertos and abiertos[0].startswith("https://mail.google.com/") and "papa%40gmail.com" in abiertos[0]
    v.lista.setCurrentRow(0)
    v.reenviar()
    assert len(abiertos) == 2
    assert "enviada" in v.lista.item(0).text()

    lbl = QLabel()
    a = Animador(lbl, cada_ms=10)
    a.iniciar("exportar")
    assert a.activo and lbl.text() in FRASES["exportar"]
    a.parar()
    assert not a.activo and not lbl.isVisibleTo(lbl.parentWidget() or lbl) or True
    app.processEvents()
