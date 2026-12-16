"""Pruebas del editor multipista: modelo, motor de audio, armado e interfaz."""

import os
from pathlib import Path

import numpy as np
import pytest
from scipy.signal import butter, sosfilt

from djbetonera import analisis, audio
from djbetonera.audio import SR
from djbetonera.editor.armado import armar
from djbetonera.editor.motor import Entrada, Motor, exportar, mezclar_bloque
from djbetonera.editor.sesion import Clip, Sesion
from sinteticos import cancion

RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def datos_temporales(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "datos"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "datos"))


def test_dividir_duplicar_y_json():
    s = Sesion.nueva(2, 120)
    c = Clip(s.nuevo_id(), s.pistas[0].id, "x.flac", "cancion", inicio=8, duracion=20.0, bpm_fuente=100)
    s.clips.append(c)
    segunda = s.dividir(c.id, 16)  # 8 pulsos después = 4 s a 120 BPM
    assert c.duracion == pytest.approx(4.0) and segunda.desde == pytest.approx(4.0)
    assert segunda.duracion == pytest.approx(16.0) and segunda.inicio == 16
    assert s.dividir(c.id, 100) is None  # fuera del clip
    copia = s.duplicar(segunda.id)
    assert copia.inicio == pytest.approx(segunda.fin_pulsos(120))
    s2 = Sesion.desde_json(s.a_json())
    assert len(s2.clips) == 3 and s2.clip(segunda.id).desde == pytest.approx(4.0)


def test_cambiar_bpm_mantiene_compases():
    s = Sesion.nueva(1, 120)
    canc = Clip(s.nuevo_id(), s.pistas[0].id, "a.flac", "cancion", inicio=16, duracion=8.0, fundido_salida=2.0)
    efx = Clip(s.nuevo_id(), s.pistas[0].id, "b.flac", "efecto", inicio=32, duracion=1.5)
    s.clips += [canc, efx]
    compases_antes = s.pulsos(canc.duracion) / 4
    s.cambiar_bpm(96)
    assert s.pulsos(canc.duracion) / 4 == pytest.approx(compases_antes)  # mismos compases
    assert canc.inicio == 16 and efx.inicio == 32  # posiciones en pulsos no cambian
    assert efx.duracion == 1.5  # los efectos no se estiran
    assert canc.fundido_salida == pytest.approx(2.5)


def test_solo_y_silencio():
    s = Sesion.nueva(3)
    s.pistas[1].silencio = True
    assert s.pistas_audibles() == {s.pistas[0].id, s.pistas[2].id}
    s.pistas[2].solo = True
    assert s.pistas_audibles() == {s.pistas[2].id}


def test_mezclar_bloque_fundidos():
    fuente = np.ones((2, 1000), np.float32)
    e = Entrada(inicio=100, largo=800, fuente=fuente, desde=50, ganancia=0.5, fundido_entrada=200,
                fundido_salida=100)
    salida = mezclar_bloque([e], 0, 1000)
    assert np.all(salida[:, :100] == 0) and np.all(salida[:, 900:] == 0)
    assert salida[0, 100] == pytest.approx(0.0, abs=1e-6)  # empieza el fundido de entrada
    assert salida[0, 500] == pytest.approx(0.5)  # al medio, a pleno volumen
    assert salida[0, 899] < 0.05  # termina el fundido de salida
    # por bloques da lo mismo que de una vez
    partes = np.concatenate([mezclar_bloque([e], p, 256) for p in range(0, 1024, 256)], axis=1)[:, :1000]
    assert np.allclose(partes, salida)


@pytest.fixture
def canciones(tmp_path):
    resultado = []
    for nombre, bpm, intro in [("A", 128, 1.2), ("B", 100, 0.4), ("C", 95, 2.0)]:
        ruta = tmp_path / f"{nombre}.flac"
        audio.guardar(cancion(bpm, 32, intro, "pop", semilla=bpm), ruta, "FLAC")
        resultado.append((str(ruta), analisis.analizar(ruta)))
    return resultado


def test_armar_exportar_y_sincronia(canciones, tmp_path):
    s = Sesion.nueva(3, 118)
    clips = armar(s, canciones, compases_solape=4, minutos_por_cancion=0.5)
    assert [c.pista for c in clips] == [s.pistas[0].id, s.pistas[1].id, s.pistas[0].id]
    assert clips[1].inicio == pytest.approx(clips[0].fin_pulsos(118) - 16)
    bocina = RAIZ / "efectos" / "Bocinas y sirenas" / "Bocina de DJ (3 toques).flac"
    if bocina.exists():
        s.clips.append(Clip(s.nuevo_id(), s.pistas[2].id, str(bocina), "efecto", inicio=clips[1].inicio,
                            duracion=1.5))
    motor = Motor()
    for c in s.clips:
        motor.preparar(c, s.bpm)
    salida = exportar(s, motor, tmp_path / "megamix.mp3", "MP3")
    mezcla = audio.cargar(salida)
    assert mezcla.shape[1] / SR == pytest.approx(s.duracion_segundos(), abs=1.0)
    graves = np.abs(sosfilt(butter(4, 120, "low", fs=SR, output="sos"), mezcla.mean(0)))
    compas = 4 * 60 / 118 * SR
    for c in clips:
        primero = int(c.inicio / 4)
        errores = []
        for k in range(primero + 5, primero + int(s.pulsos(c.duracion) / 4) - 5):
            centro = int(round(k * compas))
            v = graves[centro - 3000:centro + 3000]
            errores.append((np.argmax(v > 0.5 * v.max()) - 3000) / SR * 1000)
        assert abs(np.mean(errores)) < 15, f"{c.nombre}: {np.mean(errores):.1f} ms"


def test_cache_en_disco(canciones):
    s = Sesion.nueva(1, 110)
    c = armar(s, canciones[:1])[0]
    Motor().preparar(c, s.bpm)
    otro = Motor()  # un motor nuevo (como al reabrir la app) lee la caché sin recalcular
    datos = otro.preparar(c, s.bpm)
    assert isinstance(datos, np.memmap) or hasattr(datos, "filename")


def test_biblioteca_de_efectos_con_licencias():
    carpeta = RAIZ / "efectos"
    if not carpeta.exists():
        pytest.skip("biblioteca de efectos no generada")
    archivos = list(carpeta.rglob("*.flac"))
    assert len(archivos) > 100
    licencias = (carpeta / "LICENCIAS.md").read_text(encoding="utf-8")
    assert "CC0" in licencias
    for a in archivos:
        assert a.stem in licencias, f"{a.name} no figura en LICENCIAS.md"


@pytest.mark.skipif(os.environ.get("QT_QPA_PLATFORM") != "offscreen", reason="requiere QT_QPA_PLATFORM=offscreen")
def test_interfaz_editor(canciones, tmp_path):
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
    ed._recibir_armado("ok", ed._analizar_varias([a for a, _ in canciones], {"compases_solape": 8}))
    ed.esperar_preparados(240)
    assert len(ed.sesion.clips) == 3 and not ed.pendientes
    assert all(item.clip is not None for item in ed.vista.items.values())
    primero = ed.sesion.clips[0]
    ed.vista.seleccionar(primero.id)
    ed.mover_clip(primero.id, 4)
    assert ed.sesion.clip(primero.id).inicio == 4
    ed.deshacer()
    assert ed.sesion.clip(primero.id).inicio == 0
    ed.buscar(8)
    ed.vista.seleccionar(primero.id)
    ed.dividir_clip()
    assert len(ed.sesion.clips) == 4
    ed.spin_bpm.setValue(124)
    ed.esperar_preparados(240)
    assert ed.sesion.bpm == 124
    v.close()
    app.processEvents()
