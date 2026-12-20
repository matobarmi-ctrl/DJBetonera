"""Diseño neón (íconos de línea, interruptores) y ajustes para que la app ande más liviana."""

import os
import time

import pytest

requiere_qt = pytest.mark.skipif(os.environ.get("QT_QPA_PLATFORM") != "offscreen",
                                 reason="requiere QT_QPA_PLATFORM=offscreen")


@pytest.fixture(autouse=True)
def datos_temporales(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "datos"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "datos"))


def test_separar_simbolo_del_texto():
    from djbetonera.ui.iconos import separar

    assert separar("⬇  &Descargar") == ("descargar", "&Descargar")
    assert separar("▶ Escuchar") == ("play", "Escuchar")
    assert separar("🎛  Agregar a la &mezcla") == ("ecualizador", "Agregar a la &mezcla")
    assert separar("⏮") == ("inicio", "")
    assert separar("A−") == (None, "A−")
    assert separar("🔊") == (None, "🔊")  # el botón de sonido queda tal cual
    assert separar("Ver todo") == (None, "Ver todo")


def test_sin_microfono():
    from djbetonera.ui import iconos

    assert not any("micro" in n for n in iconos.FORMAS)


def test_clave_recordada_solo_para_dibujar(tmp_path):
    from djbetonera.editor.motor import Motor
    from djbetonera.editor.sesion import Clip

    a = tmp_path / "Cancion.flac"
    a.write_bytes(b"x")
    m = Motor(limpiar=False)
    c = Clip(1, 1, str(a), "cancion", 0, 10, bpm_fuente=100)
    k1 = m._clave_recordada(c, 100)
    t = time.time() + 50
    os.utime(a, (t, t))  # el archivo cambió
    assert m._clave_recordada(c, 100) == k1  # recordada un momento: no lee el disco en cada repintado
    assert m.clave_fuente(c, 100) != k1  # la exacta (escuchar / exportar) lo nota al tiro
    assert m._clave_recordada(c, 110) != k1  # otro tempo: otra clave
    m.olvidar_claves()
    assert m._clave_recordada(c, 100) == m.clave_fuente(c, 100)


def test_temas_tienen_degradado_e_interruptor():
    from djbetonera.ui.estilos import TEMAS, hoja_estilo

    for tema in TEMAS:
        hoja = hoja_estilo(tema, 1.25)
        assert "qlineargradient" in hoja and "interruptor_encendido" in hoja


@requiere_qt
def test_iconos_en_la_ventana_y_al_cambiar_tema(tmp_path):
    from PySide6.QtWidgets import QApplication

    from djbetonera.config import Preferencias
    from djbetonera.ui.ventana import VentanaPrincipal

    app = QApplication.instance() or QApplication([])
    p = Preferencias(carpeta_descargas=str(tmp_path), carpeta_separadas=str(tmp_path / "s"),
                     carpeta_mezclas=str(tmp_path / "m"))
    p.guardar = lambda: None
    v = VentanaPrincipal(p)
    v.show()
    d = v.pestana_descargar
    assert d.btn_descargar.property("icono") == "descargar" and "&Descargar" in d.btn_descargar.text()
    assert not d.btn_descargar.icon().isNull()
    ed = v.pestana_mezclar
    assert ed.btn_inicio.text() == "" and ed.btn_inicio.accessibleName()
    assert ed.btn_play.property("icono") == "play"
    v.alternar_tema()
    assert v.btn_tema.property("icono") in ("sol", "luna") and not v.btn_tema.icon().isNull()
    v.alternar_tutorial(False)
    assert "apagado" in v.btn_tutorial.text() and v.btn_tutorial.property("icono") == "foco"
    v.close()
    app.processEvents()
