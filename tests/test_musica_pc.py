"""Música propia del PC en la biblioteca del editor y ficha del tema elegido (idea 4945effc)."""

import json
import os
import re
import time

import pytest

from djbetonera import audio
from sinteticos import cancion

pytestmark = pytest.mark.skipif(os.environ.get("QT_QPA_PLATFORM") != "offscreen",
                                reason="requiere QT_QPA_PLATFORM=offscreen")


def test_preferencias_guardan_y_limpian_las_carpetas(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from djbetonera.config import Preferencias

    p = Preferencias(carpetas_biblioteca=[str(tmp_path / "A")], canciones_biblioteca=[str(tmp_path / "x.mp3")])
    p.guardar()
    q = Preferencias.cargar()
    assert q.carpetas_biblioteca == [str(tmp_path / "A")] and q.canciones_biblioteca == [str(tmp_path / "x.mp3")]
    # un archivo de preferencias viejo (sin estos campos) o editado a mano no rompe nada
    Preferencias.ruta().write_text(json.dumps({"carpetas_biblioteca": "no es lista",
                                               "canciones_biblioteca": [3, "", "b.flac"]}), encoding="utf-8")
    q = Preferencias.cargar()
    assert q.carpetas_biblioteca == [] and q.canciones_biblioteca == ["b.flac"]
    Preferencias.ruta().write_text("{}", encoding="utf-8")
    assert Preferencias.cargar().carpetas_biblioteca == []


def test_audios_en_busca_en_subcarpetas_con_limite(tmp_path):
    from djbetonera.ui.editor.biblioteca import audios_en

    (tmp_path / "Rock" / "80s").mkdir(parents=True)
    for nombre in ("b.mp3", "a.FLAC", "nota.txt", "Rock/c.wav", "Rock/80s/d.m4a"):
        (tmp_path / nombre).write_bytes(b"x")
    assert [p.name for p in audios_en(tmp_path)] == ["a.FLAC", "b.mp3", "c.wav", "d.m4a"]
    assert len(audios_en(tmp_path, limite=2)) == 2
    assert audios_en(tmp_path / "no-existe") == []


@pytest.fixture
def biblioteca(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "d"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "d"))
    from PySide6.QtWidgets import QApplication

    from djbetonera.config import Preferencias
    from djbetonera.ui.componentes import Reproductor
    from djbetonera.ui.editor.biblioteca import Biblioteca

    app = QApplication.instance() or QApplication([])
    p = Preferencias(carpeta_descargas=str(tmp_path / "desc"), carpeta_separadas=str(tmp_path / "sep"))
    guardadas = []
    p.guardar = lambda: guardadas.append(1)
    b = Biblioteca(p, Reproductor())
    yield b, app, p, guardadas
    b.deleteLater()


def _hojas(item):
    from djbetonera.ui.editor.biblioteca import ROL_ARCHIVO

    out = []
    for i in range(item.childCount()):
        h = item.child(i)
        out += [h] if h.data(0, ROL_ARCHIVO) else _hojas(h)
    return out


def _grupo_pc(b):
    for i in range(b.arbol.topLevelItemCount()):
        if "Música de mi PC" in b.arbol.topLevelItem(i).text(0):
            return b.arbol.topLevelItem(i)
    return None


def test_agregar_carpeta_y_canciones_del_pc(biblioteca, tmp_path):
    b, app, p, guardadas = biblioteca
    assert _grupo_pc(b) is None  # sin música propia no aparece el grupo
    mia = tmp_path / "Mi música"
    (mia / "Cumbia").mkdir(parents=True)
    audio.guardar(cancion(100, 4, 0.3, "salsa"), mia / "Artista Uno - Tema Uno.flac", "FLAC")
    audio.guardar(cancion(120, 4, 0.3, "salsa"), mia / "Cumbia" / "Tema Dos.wav", "WAV")
    assert b.agregar_carpetas([str(mia)]) == 1
    assert b.agregar_carpetas([str(mia)]) == 0  # no se repite
    assert p.carpetas_biblioteca == [str(mia)] and guardadas
    g = _grupo_pc(b)
    assert g is not None and b.arbol.indexOfTopLevelItem(g) == 1  # justo bajo «Mis canciones»
    nombres = sorted(h.text(0) for h in _hojas(g))
    assert nombres == ["Artista Uno - Tema Uno", "Tema Dos  (Cumbia)"]

    suelta = tmp_path / "otra" / "Suelta.flac"
    suelta.parent.mkdir()
    audio.guardar(cancion(90, 4, 0.3, "salsa"), suelta, "FLAC")
    assert b.agregar_canciones([str(suelta), str(tmp_path / "doc.pdf")]) == 1
    assert p.canciones_biblioteca == [str(suelta)]
    assert len(_hojas(_grupo_pc(b))) == 3

    # se pueden poner en una pista igual que las descargadas, y el buscador las encuentra
    b.buscador.setText("tema dos")
    visibles = [h for h in _hojas(_grupo_pc(b)) if not h.isHidden()]
    assert [h.text(0) for h in visibles] == ["Tema Dos  (Cumbia)"]
    b.buscador.clear()

    # quitar no borra archivos
    b.quitar_de_pc(str(mia))
    b.quitar_de_pc("__sueltas__")
    assert p.carpetas_biblioteca == [] and p.canciones_biblioteca == []
    assert _grupo_pc(b) is None and suelta.exists() and (mia / "Cumbia" / "Tema Dos.wav").exists()


def test_carpeta_que_ya_no_existe_no_rompe(biblioteca, tmp_path):
    b, app, p, _ = biblioteca
    p.carpetas_biblioteca = [str(tmp_path / "disco USB")]
    p.canciones_biblioteca = [str(tmp_path / "borrada.mp3")]
    b.recargar()
    textos = []
    g = _grupo_pc(b)
    for i in range(g.childCount()):
        textos.append(g.child(i).text(0))
    assert "disco USB (no se encuentra)" in textos


def test_ficha_del_tema_elegido_sin_trabar(biblioteca, tmp_path):
    b, app, p, _ = biblioteca
    mia = tmp_path / "mia"
    mia.mkdir()
    audio.guardar(cancion(100, 8, 0.3, "salsa"), mia / "Los Betoneros - La Mezcla.flac", "FLAC")
    b.agregar_carpetas([str(mia)])
    hoja = _hojas(_grupo_pc(b))[0]
    b.arbol.setCurrentItem(hoja)
    fin = time.time() + 20
    while "Leyendo" in b.ficha.text() and time.time() < fin:
        app.processEvents()
        time.sleep(0.02)
    texto = b.ficha.text()
    assert "La Mezcla — Los Betoneros" in texto and "FLAC" in texto
    assert re.search(r"\b0:[12]\d\b", texto)  # 8 compases a 100 BPM: unos 20 segundos, como m:ss
    # al elegir un grupo (no una canción) se limpia
    b.arbol.setCurrentItem(_grupo_pc(b))
    assert "Elige una canción" in b.ficha.text()
