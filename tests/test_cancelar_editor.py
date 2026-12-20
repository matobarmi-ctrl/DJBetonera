"""Idea 128919ee: «no puedo cancelar los trabajos en curso» (exportar y armar en el editor)."""

import os
import threading
import time

import pytest

from djbetonera import analisis, audio
from djbetonera.editor.armado import armar
from djbetonera.editor.motor import Motor, carpeta_cache, exportar
from djbetonera.editor.sesion import Sesion
from sinteticos import cancion

requiere_qt = pytest.mark.skipif(os.environ.get("QT_QPA_PLATFORM") != "offscreen",
                                 reason="requiere QT_QPA_PLATFORM=offscreen")


@pytest.fixture(autouse=True)
def datos_temporales(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "datos"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "datos"))


@pytest.fixture
def canciones(tmp_path):
    resultado = []
    for nombre, bpm, intro in [("A", 128, 1.2), ("B", 100, 0.4)]:
        ruta = tmp_path / f"{nombre}.flac"
        audio.guardar(cancion(bpm, 32, intro, "pop", semilla=bpm), ruta, "FLAC")
        resultado.append((str(ruta), analisis.analizar(ruta)))
    return resultado


class Corte(Exception):
    pass


@pytest.mark.parametrize("en_que_pasada", [10, 90])  # mezclando / guardando
def test_exportar_cancelado_no_deja_archivos(canciones, tmp_path, en_que_pasada):
    s = Sesion.nueva(2, 118)
    armar(s, canciones[:2], minutos_por_cancion=0.5)
    motor = Motor()
    for c in s.clips:
        motor.preparar(c, s.bpm)
    ruta = tmp_path / "megamix.mp3"

    def avisar(p, m):
        if p >= en_que_pasada:
            raise Corte()

    with pytest.raises(Corte):
        exportar(s, motor, ruta, "MP3", avisar=avisar)
    assert not ruta.exists()
    assert not list(carpeta_cache().glob("exportando-*.npy"))


def _esperar(app, condicion, segundos=10):
    fin = time.time() + segundos
    while not condicion() and time.time() < fin:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    return condicion()


@requiere_qt
def test_trabajador_cancela_en_curso_y_en_cola():
    from PySide6.QtWidgets import QApplication

    from djbetonera.ui.editor.pestana_editor import Trabajador

    app = QApplication.instance() or QApplication([])
    t = Trabajador()
    recibidos = []
    t.hecho.connect(lambda tipo, r: recibidos.append((tipo, r[0])))
    t.start()
    empezo = threading.Event()

    def largo():
        empezo.set()
        while True:
            t.revisar()
            time.sleep(0.01)

    t.encargar("exportado", largo)
    t.encargar("armado", lambda: "no debería correr")
    t.encargar("analizado", lambda: "sí corre")
    assert empezo.wait(5)
    assert t.cancelar() is True
    assert _esperar(app, lambda: len(recibidos) == 3)
    assert ("exportado", "cancelado") in recibidos
    assert ("armado", "cancelado") in recibidos
    assert ("analizado", "ok") in recibidos
    assert t.cancelar() is False  # ya no queda nada que cancelar
    # después de cancelar, el siguiente trabajo funciona normal
    t.encargar("exportado", lambda: (t.revisar(), "listo")[1])
    assert _esperar(app, lambda: len(recibidos) == 4)
    assert recibidos[-1] == ("exportado", "ok")
    t.terminar()


@requiere_qt
def test_boton_cancelar_del_editor(tmp_path):
    from PySide6.QtWidgets import QApplication

    from djbetonera.config import Preferencias
    from djbetonera.ui.ventana import VentanaPrincipal

    app = QApplication.instance() or QApplication([])
    p = Preferencias(carpeta_descargas=str(tmp_path), carpeta_separadas=str(tmp_path / "sep"),
                     carpeta_mezclas=str(tmp_path / "mezclas"))
    p.guardar = lambda: None
    v = VentanaPrincipal(p)
    v.show()
    ed = v.pestana_mezclar
    assert ed.btn_cancelar.isHidden()
    empezo = threading.Event()

    def largo():
        empezo.set()
        while True:
            ed.trabajador.revisar()
            time.sleep(0.01)

    ed.barra.setVisible(True)
    ed.trabajador.encargar("exportado", largo)
    assert empezo.wait(5)
    ed._mostrar_cancelar()
    assert not ed.btn_cancelar.isHidden() and ed.ocupada()
    ed.btn_cancelar.click()
    assert _esperar(app, lambda: ed.lbl_estado.text() == "Exportación cancelada.")
    assert ed.btn_cancelar.isHidden() and ed.btn_cancelar.isEnabled()
    assert ed.barra.isHidden() and not ed.ocupada()
    # sin nada en curso, Esc / Cancelar no hace nada
    ed.cancelar_trabajo()
    assert ed.lbl_estado.text() == "Exportación cancelada."
    v.close()
    app.processEvents()
