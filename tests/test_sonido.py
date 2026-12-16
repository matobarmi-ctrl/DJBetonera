"""Selector de salida de sonido y volumen."""

import os

import numpy as np
import pytest

from djbetonera import salida_audio as sa

APIS = [{"name": "MME"}, {"name": "Windows DirectSound"}, {"name": "Windows WASAPI"}]
DISPOSITIVOS = [
    {"name": "Asignador de sonido Microsoft - Output", "hostapi": 0, "max_output_channels": 2},
    {"name": "Altavoces (Realtek(R) Audio)", "hostapi": 0, "max_output_channels": 2},
    {"name": "Micrófono (Realtek(R) Audio)", "hostapi": 0, "max_output_channels": 0},
    {"name": "Auriculares (JBL Tune 510BT Ster", "hostapi": 0, "max_output_channels": 2},  # MME corta a 31
    {"name": "Altavoces (Realtek(R) Audio)", "hostapi": 1, "max_output_channels": 2},
    {"name": "Auriculares (JBL Tune 510BT Stereo)", "hostapi": 1, "max_output_channels": 2},
    {"name": "Altavoces (Realtek(R) Audio)", "hostapi": 2, "max_output_channels": 2},
]


def test_elige_directsound_si_existe():
    assert sa.elegir_indice("Altavoces (Realtek(R) Audio)", DISPOSITIVOS, APIS) == 4
    assert sa.elegir_indice("Auriculares (JBL Tune 510BT Stereo)", DISPOSITIVOS, APIS) == 5


def test_nombre_recortado_de_mme():
    solo_mme = [d for d in DISPOSITIVOS if d["hostapi"] == 0]
    assert sa.elegir_indice("Auriculares (JBL Tune 510BT Stereo)", solo_mme, APIS) == 3


def test_predeterminada_y_desconocida():
    assert sa.elegir_indice("", DISPOSITIVOS, APIS) is None
    assert sa.elegir_indice("Parlante que no existe", DISPOSITIVOS, APIS) is None
    assert sa.elegir_indice("Micrófono (Realtek(R) Audio)", DISPOSITIVOS, APIS) is None  # no es salida


def test_curva_de_volumen():
    assert sa.volumen_lineal(0) == 0 and sa.volumen_lineal(100) == 1
    assert sa.volumen_lineal(50) == pytest.approx(0.25)
    assert sa.volumen_lineal(150) == 1 and sa.volumen_lineal(-5) == 0


def test_volumen_del_editor_se_aplica():
    from djbetonera.editor.motor import Entrada
    from djbetonera.editor.reproduccion import Reproduccion

    r = Reproduccion()
    r.actualizar([Entrada(0, 4096, np.full((2, 4096), 0.5, np.float32), 0, 1.0, 0, 0)])
    salida = np.zeros((1024, 2), np.float32)
    r.volumen = 0.25
    r._callback(salida, 1024, None, None)
    assert np.allclose(salida, 0.125)
    r.volumen = 0.0
    r._callback(salida, 1024, None, None)
    assert np.allclose(salida, 0)


@pytest.mark.skipif(os.environ.get("QT_QPA_PLATFORM") != "offscreen", reason="requiere QT_QPA_PLATFORM=offscreen")
def test_control_en_la_ventana(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "d"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "d"))
    from PySide6.QtWidgets import QApplication

    from djbetonera.config import Preferencias
    from djbetonera.ui.ventana import VentanaPrincipal

    app = QApplication.instance() or QApplication([])
    p = Preferencias(carpeta_descargas=str(tmp_path), volumen=80)
    p.guardar = lambda: None
    v = VentanaPrincipal(p)
    v.show()
    app.processEvents()
    son = v.sonido
    assert son.combo.itemText(0) == "Predeterminada de Windows"
    son.slider.setValue(50)
    assert v.pestana_mezclar.reproduccion.volumen == pytest.approx(0.25)
    assert v.reproductor._ganancia == pytest.approx(0.25)
    son.chk_silencio.setChecked(True)
    assert v.pestana_mezclar.reproduccion.volumen == 0 and "🔇" in son.btn.text()
    son.slider.setValue(60)  # mover el volumen quita el silencio
    assert not p.silencio and v.pestana_mezclar.reproduccion.volumen == pytest.approx(0.36)
    v.close()
