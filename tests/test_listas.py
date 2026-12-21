"""Lista de la mezcla (idea 879cd73b): datos de cada tema, exportar y volver a abrir."""
import os

import numpy as np
import pytest

from djbetonera import audio, listas
from djbetonera.audio import SR
from djbetonera.editor.sesion import Clip, Sesion


def _audio(ruta, segundos=3):
    audio.guardar((0.1 * np.ones((2, SR * segundos))).astype(np.float32), ruta, ruta.suffix.lstrip(".").upper())
    return ruta


@pytest.fixture
def mezcla(tmp_path):
    a = _audio(tmp_path / "Sonora Dinamita - Mi Cucu (Video Oficial).flac", 4)
    b = _audio(tmp_path / "Bocina.mp3", 2)
    s = Sesion.nueva(2, 128)
    s.clips.append(Clip(s.nuevo_id(), s.pistas[0].id, str(a), "cancion", 8.0, 3.5, bpm_fuente=120.0,
                        tono=2, efecto="eco", fundido_entrada=1.0))
    s.clips.append(Clip(s.nuevo_id(), s.pistas[1].id, str(b), "efecto", 0.0, 2.0))
    return s


def test_filas_en_orden_con_datos(mezcla):
    fs = listas.filas(mezcla)
    assert [f.numero for f in fs] == [1, 2]
    assert fs[0].tipo == "efecto" and fs[0].formato == "MP3" and "kbps" in fs[0].calidad
    c = fs[1]
    assert (c.titulo, c.artista, c.formato) == ("Mi Cucu", "Sonora Dinamita", "FLAC")
    assert abs(c.duracion_original - 4) < 0.1 and c.bpm_original == 120.0 and c.compas == 3
    assert "120.0→128 BPM" in c.cambios and "tono +2" in c.cambios and "eco" in c.cambios


def test_texto_se_vuelve_a_abrir_igual(mezcla, tmp_path):
    ruta = listas.guardar(mezcla, tmp_path / "lista.txt", "Fiesta")
    contenido = ruta.read_text(encoding="utf-8")
    assert "Mi Cucu — Sonora Dinamita" in contenido and "Tempo base: 128 BPM" in contenido
    leida = listas.leer(ruta)
    assert isinstance(leida, Sesion) and leida.a_json() == mezcla.a_json()


def test_csv_para_excel_y_lista_sin_datos(mezcla, tmp_path):
    ruta = listas.guardar(mezcla, tmp_path / "lista.csv")
    crudo = ruta.read_bytes()
    assert crudo.startswith(b"\xef\xbb\xbf") and b";" in crudo.splitlines()[0]
    assert listas.leer(ruta) == [c.archivo for c in sorted(mezcla.clips, key=lambda c: c.inicio)]
    a_mano = tmp_path / "a mano.txt"
    a_mano.write_text(f"mis temas\nArchivo: {mezcla.clips[0].archivo}\notra línea\n", encoding="utf-8")
    assert listas.leer(a_mano) == [mezcla.clips[0].archivo]


@pytest.mark.skipif(os.environ.get("QT_QPA_PLATFORM") != "offscreen", reason="requiere QT_QPA_PLATFORM=offscreen")
def test_ventana_lista(mezcla, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "d"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "d"))
    from PySide6.QtWidgets import QApplication, QFileDialog

    from djbetonera.config import Preferencias
    from djbetonera.ui.editor.pestana_editor import PestanaEditor
    from djbetonera.ui.componentes import Reproductor

    app = QApplication.instance() or QApplication([])
    p = Preferencias(carpeta_descargas=str(tmp_path), carpeta_mezclas=str(tmp_path / "mezclas"))
    p.guardar = lambda: None
    ed = PestanaEditor(p, Reproductor())
    ed._usar_sesion(mezcla, None)
    ed.mostrar_lista()
    v = ed.ventana_lista
    for _ in range(50):
        app.processEvents()
    v.refrescar()
    assert v.tabla.rowCount() == 2 and v.tabla.item(1, 2).text() == "Mi Cucu"
    assert "1 canciones y 1 efectos" in v.resumen.text()
    destino = tmp_path / "exportada.txt"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(destino), ""))
    v.exportar()
    assert destino.exists() and "✔" in v.lbl_estado.text()
    ed._usar_sesion(Sesion.nueva(2, 100), None)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(destino), ""))
    v.abrir()
    assert len(ed.sesion.clips) == 2 and ed.sesion.bpm == 128 and "✔" in v.lbl_estado.text()
    v._ir_a_fila(1, 0)
    assert ed.vista.seleccionado() == v._ids[1]
    ed.cerrar()
