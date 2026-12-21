"""Idea 879cd73b: información de cada tema, lista en texto y volver a cargarla para mezclar."""

import os
import subprocess
import time
from pathlib import Path

import numpy as np
import pytest

from djbetonera import audio
from djbetonera.editor import lista
from djbetonera.editor.sesion import Clip, Sesion

requiere_qt = pytest.mark.skipif(os.environ.get("QT_QPA_PLATFORM") != "offscreen",
                                 reason="requiere QT_QPA_PLATFORM=offscreen")


@pytest.fixture(autouse=True)
def datos_temporales(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "datos"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "datos"))


def _tema(ruta: Path, segundos: int = 3, **etiquetas) -> Path:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    base = ruta.with_name("base.wav")
    audio.guardar(np.zeros((2, audio.SR * segundos), dtype=np.float32), base, "WAV")
    extra = [x for k, v in etiquetas.items() for x in ("-metadata", f"{k}={v}")]
    subprocess.run([audio._ffmpeg(), "-v", "error", "-y", "-i", str(base), *extra, str(ruta)], check=True)
    base.unlink()
    return ruta


@pytest.fixture
def mezcla(tmp_path):
    a = _tema(tmp_path / "musica" / "Salsa" / "uno.mp3", title="Canción de Ñuñoa", artist="Los Áéí")
    b = _tema(tmp_path / "musica" / "Pop" / "Dúo Beta - Verano.flac", 5)
    s = Sesion.nueva(2, 120)
    p1, p2 = (p.id for p in s.pistas)
    # se agregan al revés: la lista debe salir en el orden en que suenan
    s.clips.append(Clip(s.nuevo_id(), p2, str(b), "cancion", 8.0, 2.0, desde=1.0, bpm_fuente=100.0, tono=-2,
                        efecto="eco", ganancia_db=1.5, fundido_entrada=0.5))
    s.clips.append(Clip(s.nuevo_id(), p1, str(a), "cancion", 0.0, 3.0, bpm_fuente=120.0))
    return s


@pytest.mark.parametrize("extension", ["mp3", "flac", "m4a", "opus"])
def test_ficha_lee_etiquetas_en_cada_formato(tmp_path, extension):
    f = lista.ficha_de(_tema(tmp_path / f"x.{extension}", title="Título", artist="Artista"))
    assert (f.titulo, f.artista, f.formato) == ("Título", "Artista", extension.upper())
    assert f.duracion == pytest.approx(3, abs=0.2)


def test_ficha_sin_etiquetas_o_sin_archivo(tmp_path):
    f = lista.ficha_de(_tema(tmp_path / "Dúo - Tema.wav"))
    assert (f.titulo, f.artista) == ("Tema", "Dúo")
    f = lista.ficha_de(tmp_path / "no existe.mp3")
    assert (f.titulo, f.artista, f.duracion) == ("no existe", "", 0.0)
    f = lista.ficha_de(_tema(tmp_path / "sep" / "Mi canción" / "Voz.flac"), tmp_path / "sep")
    assert f.titulo == "Mi canción (Voz)"


def test_lista_de_texto_ida_y_vuelta(mezcla, tmp_path):
    fichas = {c.archivo: lista.ficha_de(c.archivo) for c in mezcla.clips}
    ruta = lista.guardar(mezcla, fichas, tmp_path / "lista.txt")
    texto = ruta.read_text(encoding="utf-8-sig")
    assert texto.index("1. Canción de Ñuñoa") < texto.index("2. Verano")
    for esperado in ("Artista: Los Áéí", "Formato: FLAC   BPM: 100.0   Duración: 0:05", "tono -2 semitonos",
                     "efecto: Eco a tempo", "Cambios: ninguno", "tempo ajustado de 100.0 a 120 BPM"):
        assert esperado in texto
    assert lista.abrir(ruta) == mezcla  # exactamente el mismo orden y los mismos cambios


@pytest.mark.parametrize("contenido", ["hola", f"{lista.MARCA} {{roto", f"{lista.MARCA} [1]", f"{lista.MARCA} {{}}",
                                       f'{lista.MARCA} {{"bpm": 0, "pistas": [], "clips": []}}'])
def test_texto_que_no_es_lista(tmp_path, contenido):
    ruta = tmp_path / "otro.txt"
    ruta.write_text(contenido, encoding="utf-8")
    with pytest.raises(ValueError):
        lista.abrir(ruta)


def test_reubicar_canciones_movidas(mezcla, tmp_path):
    musica = tmp_path / "musica"
    (musica / "Tropical").mkdir()
    (musica / "Salsa" / "uno.mp3").rename(musica / "Tropical" / "uno.mp3")
    assert lista.reubicar(mezcla, [musica, tmp_path / "no-existe", ""]) == 1
    assert all(Path(c.archivo).is_file() for c in mezcla.clips)
    # si hay dos con el mismo nombre no se adivina
    (musica / "Tropical" / "uno.mp3").rename(musica / "Pop" / "uno.mp3")
    _tema(musica / "Disco" / "uno.mp3")
    assert lista.reubicar(mezcla, [musica]) == 0


@requiere_qt
def test_ventana_y_cargar_en_el_editor(mezcla, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QFileDialog

    from djbetonera.config import Preferencias
    from djbetonera.ui.editor.temas import VentanaTemas
    from djbetonera.ui.ventana import VentanaPrincipal

    app = QApplication.instance() or QApplication([])
    p = Preferencias(carpeta_descargas=str(tmp_path / "musica"), carpeta_separadas=str(tmp_path / "sep"),
                     carpeta_mezclas=str(tmp_path / "mezclas"))
    p.guardar = lambda: None
    v = VentanaPrincipal(p)
    ed = v.pestana_mezclar
    monkeypatch.setattr(ed, "preparar_todo", lambda: None)
    ed.sesion = mezcla
    antes = mezcla.a_json()
    ruta = tmp_path / "mezclas" / "mi lista.txt"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(ruta.with_suffix("")), ""))
    vistas = []

    def exec_falso(dlg):
        vistas.append([dlg.tabla.topLevelItem(i).text(1) for i in range(dlg.tabla.topLevelItemCount())])
        assert all(w.toolTip() for w in (dlg.tabla, dlg.btn_guardar, dlg.btn_cargar, dlg.btn_cerrar))
        dlg.btn_guardar.click()
        assert dlg.lbl_estado.text().startswith("✔")

    monkeypatch.setattr(VentanaTemas, "exec", exec_falso)
    ed.acc_temas.trigger()
    fin = time.time() + 15
    while not vistas and time.time() < fin:
        app.processEvents()
        time.sleep(0.01)
    assert vistas == [["Canción de Ñuñoa", "Verano"]]

    ed.sesion = Sesion.nueva(1, 90)
    ed.cargar_mezcla(str(ruta))
    assert ed.sesion.bpm == 120 and len(ed.sesion.clips) == 2
    assert [c.tono for c in ed.sesion.clips] == [-2, 0]
    assert ed.ruta_sesion.suffix == ".djbsesion"  # guardar no pisa el .txt
    ed.deshacer()
    assert ed.sesion.bpm == 90

    otro = tmp_path / "notas.txt"
    otro.write_text("lista del supermercado", encoding="utf-8")
    ed.cargar_mezcla(str(otro))
    assert "no es una lista" in ed.lbl_estado.text() and ed.sesion.bpm == 90
    assert antes == mezcla.a_json()  # mirar la información no cambia la mezcla
    v.close()
    app.processEvents()
