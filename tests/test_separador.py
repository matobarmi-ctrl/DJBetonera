import os
from pathlib import Path

import pytest

from djbetonera import separador as s


def test_todos_los_modos_tienen_nombres():
    for modo in s.MODOS.values():
        assert modo.pistas
        for p in modo.pistas:
            assert p in s.NOMBRES_PISTAS


def test_nombres_salida_en_espanol():
    nombres = s.nombres_salida(Path("Queen - Bohemian Rhapsody.opus"), s.MODOS["banda_4"])
    assert nombres["drums"] == "Batería" and nombres["vocals"] == "Voz"
    assert s.clave_de_pista("Voz") == "vocals" and s.clave_de_pista("Mi tema - Batería") == "drums"
    largo = "x" * 150
    assert len(s.carpeta_salida_para(Path(largo + ".opus"), Path("C:/a")).name) <= 60


def test_nombre_seguro_windows():
    assert s.nombre_seguro('AC/DC: "Back" <in> Black?') == "ACDC Back in Black"
    assert s.nombre_seguro("...") == "cancion"


def test_rechaza_archivo_inexistente(tmp_path):
    with pytest.raises(s.ErrorSeparacion):
        s.TareaSeparacion(tmp_path / "no.mp3", "voz_rapido", tmp_path)


def test_rechaza_no_audio(tmp_path):
    f = tmp_path / "doc.txt"
    f.write_text("hola")
    with pytest.raises(s.ErrorSeparacion):
        s.TareaSeparacion(f, "voz_rapido", tmp_path)


@pytest.mark.skipif(not os.environ.get("DJB_PRUEBA_LENTA"), reason="descarga modelos; usar DJB_PRUEBA_LENTA=1")
def test_separacion_real(tmp_path):
    import numpy as np
    import soundfile as sf

    sr = 44100
    t = np.arange(sr * 6) / sr
    mezcla = 0.3 * np.sin(2 * np.pi * 110 * t) + 0.2 * np.sin(2 * np.pi * 440 * t)
    entrada = tmp_path / "prueba.wav"
    sf.write(entrada, np.stack([mezcla, mezcla], 1), sr)
    tarea = s.TareaSeparacion(entrada, "voz_rapido", tmp_path / "out", "FLAC",
                              os.environ.get("DJB_MODELOS"))
    tarea.iniciar()
    fin = tarea.esperar()
    assert fin.tipo == "listo", fin.mensaje
    nombres = sorted(Path(a).name for a in fin.archivos)
    assert nombres == ["Música sin voz.flac", "Voz.flac"]
    assert all(Path(a).stat().st_size > 1000 for a in fin.archivos)
