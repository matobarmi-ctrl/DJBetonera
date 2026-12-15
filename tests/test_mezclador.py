"""Pruebas del análisis de ritmo y del motor de mezcla, con canciones sintéticas."""

from pathlib import Path

import numpy as np
import pytest
from scipy.signal import butter, sosfilt

from djbetonera import analisis, audio
from djbetonera import mezclador as m
from sinteticos import SR, cancion


@pytest.fixture(autouse=True)
def datos_temporales(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "datos"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "datos"))


def _mono22(y):
    import librosa

    return librosa.resample(y.mean(0), orig_sr=SR, target_sr=analisis.SR_ANALISIS)


@pytest.mark.parametrize("bpm,estilo,intro", [
    (128, "tecno", 1.37), (100, "pop", 0.5), (95, "salsa", 2.11), (140, "tecno", 3.3),
    (87, "pop", 0.9), (104, "salsa", 0.3),
])
def test_detecta_tempo_y_compas(bpm, estilo, intro):
    a = analisis.analizar_audio(_mono22(cancion(bpm, 32, intro, estilo, semilla=bpm)))
    assert abs(a.bpm - bpm) / bpm < 0.002
    compas = 4 * 60 / bpm
    error = ((a.primer_compas - intro + compas / 2) % compas) - compas / 2
    assert abs(error) < 0.025  # 25 ms


def test_doblar_bpm():
    assert analisis.doblar_bpm(64) == 128
    assert analisis.doblar_bpm(190) == 95
    assert analisis.doblar_bpm(120) == 120


def test_bpm_desde_toques():
    toques = [i * 0.5 + 0.003 * (-1) ** i for i in range(8)]  # 120 BPM con un poco de error humano
    assert abs(analisis.bpm_desde_toques(toques) - 120) < 1
    assert analisis.bpm_desde_toques([0, 0.5]) is None


@pytest.fixture
def tres_canciones(tmp_path):
    elementos = []
    for nombre, bpm, intro, estilo in [("A", 128, 1.2, "pop"), ("B", 100, 0.4, "pop"), ("C", 95, 2.0, "pop")]:
        ruta = tmp_path / f"{nombre}.flac"
        audio.guardar(cancion(bpm, 30, intro, estilo, semilla=bpm), ruta, "FLAC")
        a = analisis.analizar(ruta)
        elementos.append(m.Elemento(str(ruta), a.bpm, a.primer_compas, a.duracion))
    return elementos


def test_bombo_en_el_compas(tres_canciones):
    """Lo más importante: después de mezclar, cada bombo cae en el compás (±12 ms)."""
    bpm = 118
    mezcla, clips = m.mezclar(m.Proyecto(tres_canciones, bpm, final_apoteosico=False))
    graves = np.abs(sosfilt(butter(4, 120, "low", fs=SR, output="sos"), mezcla.mean(0)))
    compas = 4 * 60 / bpm * SR
    for c in clips:
        errores = []
        for k in range(c.inicio_compas + 9, c.inicio_compas + c.compases - 9):
            centro = int(round(k * compas))
            ventana = graves[centro - 3000: centro + 3000]
            errores.append((np.argmax(ventana > 0.5 * ventana.max()) - 3000) / SR * 1000)
        assert abs(np.mean(errores)) < 12, f"{c.elemento.nombre}: {np.mean(errores):.1f} ms"
        assert np.std(errores) < 6


@pytest.mark.parametrize("transicion", list(m.TRANSICIONES))
def test_transiciones_y_final(tres_canciones, transicion):
    for e in tres_canciones[1:]:
        e.transicion = transicion
        e.compases_transicion = 4
    tres_canciones[0].efecto = "eco"
    tres_canciones[1].efecto = "reverb"
    tres_canciones[2].efecto = "radio"
    p = m.Proyecto(tres_canciones, 120, final_apoteosico=True)
    mezcla, clips = m.mezclar(p)
    assert np.isfinite(mezcla).all()
    assert np.abs(mezcla).max() <= 0.9
    # el final apoteósico agrega una cola de varios segundos después del último compás
    compases_totales = clips[-1].inicio_compas + clips[-1].compases
    assert mezcla.shape[1] / SR > (compases_totales - 1) * 2.0 + 5


def test_planificacion_en_compases(tres_canciones):
    for e in tres_canciones[1:]:
        e.compases_transicion = 8
    tres_canciones[2].transicion = "corte"
    _, clips = m.mezclar(m.Proyecto(tres_canciones, 120, final_apoteosico=False))
    assert clips[1].inicio_compas == clips[0].compases - 8
    assert clips[2].inicio_compas == clips[1].inicio_compas + clips[1].compases  # corte: sin solape


def test_exportar_audition_y_proyecto(tres_canciones, tmp_path):
    p = m.Proyecto(tres_canciones, 118, final_apoteosico=False)
    salida = tmp_path / "mezcla.mp3"
    archivos = m.tarea_mezclar(lambda *a: None, proyecto=__import__("dataclasses").asdict(p),
                               salida=str(salida), formato="MP3", carpeta_audition=str(tmp_path / "aud"))
    assert Path(archivos[0]).stat().st_size > 100_000
    wavs = sorted((tmp_path / "aud").glob("*.wav"))
    assert len(wavs) == 3 and (tmp_path / "aud" / "LEEME.txt").exists()
    import soundfile as sf

    info = sf.info(wavs[1])
    assert info.samplerate == SR and info.channels == 2

    ruta = tmp_path / "proyecto.djbmezcla"
    p.guardar(ruta)
    q = m.Proyecto.cargar(ruta)
    assert q.bpm_base == 118 and len(q.elementos) == 3 and q.elementos[1].bpm == p.elementos[1].bpm


def test_versiones_con_pistas_separadas(tmp_path):
    cancion_ruta = tmp_path / "Mi tema.mp3"
    audio.guardar(cancion(120, 8), cancion_ruta, "MP3")
    carpeta = tmp_path / "sep" / "Mi tema"
    carpeta.mkdir(parents=True)
    for nombre in ("Voz", "Batería", "Bajo", "Otros instrumentos"):
        audio.guardar(cancion(120, 8) * 0.5, carpeta / f"Mi tema - {nombre}.flac", "FLAC")
    disp = m.versiones_disponibles(cancion_ruta, tmp_path / "sep")
    assert disp == ["completa", "sin_voz", "solo_voz", "ritmo"]
    e = m.Elemento(str(cancion_ruta), 120, 0, 16, version="ritmo")
    assert m.cargar_version(e, str(tmp_path / "sep")).shape[0] == 2
    with pytest.raises(m.ErrorParaUsuario):
        m.cargar_version(m.Elemento(str(cancion_ruta), 120, 0, 16, version="solo_voz"), str(tmp_path / "nada"))
