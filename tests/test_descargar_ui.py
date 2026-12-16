"""Pestaña Descargar: búsqueda por nombre y descarga del resultado elegido."""

import os
import time

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("QT_QPA_PLATFORM") != "offscreen",
                                reason="requiere QT_QPA_PLATFORM=offscreen")


def test_buscar_y_descargar_resultado(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "datos"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "datos"))
    from PySide6.QtWidgets import QApplication

    from djbetonera import descargador
    from djbetonera.config import Preferencias
    from djbetonera.ui.componentes import Reproductor
    from djbetonera.ui.pestana_descargar import PestanaDescargar

    app = QApplication.instance() or QApplication([])
    buscado, bajado = [], []

    def falso_buscar(texto, cantidad=12):
        buscado.append(texto)
        return [descargador.Resultado("Mi Cucu", "Sonora", 205, "https://www.youtube.com/watch?v=abc")]

    def falso_descargar(enlace, carpeta, formato="original", al_progresar=None, cancelar=None, **_):
        bajado.append((enlace, str(carpeta)))
        ruta = tmp_path / "Mi Cucu.opus"
        ruta.write_bytes(b"x")
        return [ruta]

    monkeypatch.setattr(descargador, "buscar", falso_buscar)
    monkeypatch.setattr(descargador, "descargar", falso_descargar)
    p = Preferencias(carpeta_descargas=str(tmp_path / "Descargas"))
    p.guardar = lambda: None
    t = PestanaDescargar(p, Reproductor())
    t.show()
    t.campo_enlace.setText("sonora dinamita mi cucu")
    t.accion_principal()  # Enter con un nombre: busca (no descarga)
    fin = time.time() + 10
    while t.hilo_busqueda is not None and time.time() < fin:
        app.processEvents()
        time.sleep(0.02)
    app.processEvents()
    assert buscado == ["sonora dinamita mi cucu"] and not bajado
    assert t._caja_resultados.isVisible() and t.resultados.count() == 1
    t._descargar_resultado()
    fin = time.time() + 10
    while t.hilo is not None and time.time() < fin:
        app.processEvents()
        time.sleep(0.02)
    app.processEvents()
    assert bajado and bajado[0][0] == "https://www.youtube.com/watch?v=abc"
    assert bajado[0][1].endswith("Otros")  # se guarda en la carpeta del género elegido
    assert "Listo" in t.lbl_estado.text()
    t.close()
