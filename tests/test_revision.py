"""Pruebas de regresión de los hallazgos de la revisión independiente."""

import os
import time
from pathlib import Path

import numpy as np
import pytest

from djbetonera import analisis, audio
from djbetonera.editor import motor as motor_mod
from djbetonera.editor.armado import armar
from djbetonera.editor.motor import Motor
from djbetonera.editor.sesion import Clip, Sesion
from sinteticos import cancion

QT = os.environ.get("QT_QPA_PLATFORM") == "offscreen"


@pytest.fixture(autouse=True)
def datos(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "datos"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "datos"))


@pytest.fixture
def dos_canciones(tmp_path):
    r = []
    for n, bpm in (("A", 124), ("B", 100)):
        ruta = tmp_path / f"{n}.flac"
        audio.guardar(cancion(bpm, 24, 0.5, "pop", semilla=bpm), ruta, "FLAC")
        r.append((str(ruta), analisis.analizar(ruta)))
    return r


def test_limpiar_cache_tolera_archivos_en_uso(tmp_path, monkeypatch):
    carpeta = motor_mod.carpeta_cache()
    for i in range(3):
        np.save(carpeta / f"x{i}.npy", np.zeros(1000, np.float32))

    def unlink_bloqueado(self, *a, **k):
        raise PermissionError(32, "El proceso no tiene acceso al archivo porque está siendo utilizado")

    monkeypatch.setattr(Path, "unlink", unlink_bloqueado)
    motor_mod.limpiar_cache(maximo_gb=0)  # quiere borrar todo, pero están «en uso»: no debe fallar


def test_cache_de_efectos_limitada_por_tamano(dos_canciones, monkeypatch):
    monkeypatch.setattr(motor_mod, "MAX_PROCESADOS_BYTES", 3 * 1024 * 1024)
    s = Sesion.nueva(1, 120)
    c = armar(s, dos_canciones[:1])[0]
    m = Motor()
    m.preparar(c, s.bpm)
    for i in range(6):  # cada recorte con reverb es una entrada nueva
        c.efecto = "reverb"
        c.duracion = 4.0 + i
        m.preparar_efecto(c, s.bpm)
    assert sum(a.nbytes for a in m._procesados.values()) <= 3 * 1024 * 1024 or len(m._procesados) == 1


def test_autoguardado_atomico_con_respaldo(tmp_path):
    ruta = tmp_path / "s.djbsesion"
    s = Sesion.nueva(2, 120)
    s.guardar(ruta, respaldo=True)
    s.bpm = 130
    s.guardar(ruta, respaldo=True)
    assert Sesion.abrir(ruta).bpm == 130 and Sesion.abrir(ruta.with_name(ruta.name + ".bak")).bpm == 120
    assert not ruta.with_name(ruta.name + ".tmp").exists()


def test_clave_nota_nueva_separacion(tmp_path):
    sep = tmp_path / "sep" / "C"
    sep.mkdir(parents=True)
    orig = tmp_path / "C.flac"
    audio.guardar(cancion(120, 8), orig, "FLAC")
    for n in ("Voz", "Batería", "Bajo", "Otros instrumentos"):
        audio.guardar(cancion(120, 8) * 0.3, sep / f"{n}.flac", "FLAC")
    m = Motor()
    m.carpeta_separadas = str(tmp_path / "sep")
    c = Clip(1, 1, str(orig), "cancion", 0, 10, bpm_fuente=120, version="sin_voz")
    antes = m.clave_fuente(c, 120)
    t = time.time() + 5
    os.utime(sep / "Voz.flac", (t, t))  # se volvió a separar
    assert m.clave_fuente(c, 120) != antes


@pytest.mark.skipif(not QT, reason="requiere QT_QPA_PLATFORM=offscreen")
def test_cambios_rapidos_no_dejan_clips_mudos(dos_canciones, tmp_path):
    """Hallazgo 1: cambiar el tempo mientras se preparan los clips dejaba clips sin audio."""
    from PySide6.QtWidgets import QApplication

    from djbetonera.config import Preferencias
    from djbetonera.ui.componentes import Reproductor
    from djbetonera.ui.editor.pestana_editor import PestanaEditor

    app = QApplication.instance() or QApplication([])
    p = Preferencias(carpeta_descargas=str(tmp_path), carpeta_separadas=str(tmp_path / "sep"),
                     carpeta_mezclas=str(tmp_path / "mez"))
    p.guardar = lambda: None
    ed = PestanaEditor(p, Reproductor())
    ed._recibir_armado("ok", ed._analizar_varias([a for a, _ in dos_canciones], {"compases_solape": 4}))
    for bpm in (121, 123, 126):  # varios cambios seguidos, sin esperar
        ed.spin_bpm.setValue(bpm)
        app.processEvents()
    c = ed.sesion.clips[0]
    ed.cambiar_propiedad(c.id, "tono", 1)
    ed.cambiar_propiedad(c.id, "tono", 2)
    ed.esperar_preparados(240)
    assert all(ed.clip_listo(x) for x in ed.sesion.clips), "quedaron clips sin preparar"
    assert len(ed.motor.entradas(ed.sesion)) == len(ed.sesion.clips)
    ed.cerrar()


@pytest.mark.skipif(not QT, reason="requiere QT_QPA_PLATFORM=offscreen")
def test_sesion_danada_no_se_pisa(tmp_path):
    from PySide6.QtWidgets import QApplication

    from djbetonera import config
    from djbetonera.config import Preferencias
    from djbetonera.editor.sesion import EXTENSION
    from djbetonera.ui.componentes import Reproductor
    from djbetonera.ui.editor.pestana_editor import PestanaEditor

    QApplication.instance() or QApplication([])
    ruta = config.carpeta_datos_app() / f"sesion_actual{EXTENSION}"
    buena = Sesion.nueva(3, 111)
    buena.guardar(ruta.with_name(ruta.name + ".bak"))
    ruta.write_text('{"bpm": 111, "pistas": [', encoding="utf-8")  # cortado a la mitad
    p = Preferencias(carpeta_descargas=str(tmp_path))
    p.guardar = lambda: None
    ed = PestanaEditor(p, Reproductor())
    assert ed.sesion.bpm == 111 and len(ed.sesion.pistas) == 3  # recuperada del respaldo
    assert list(config.carpeta_datos_app().glob("sesion_dañada_*"))  # la dañada quedó apartada
    ed.cerrar()
