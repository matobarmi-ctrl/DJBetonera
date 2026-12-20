"""Informe de errores con un clic, correo nuevo y cambio de letra sin trabar la ventana."""

import json
import os
import urllib.parse

import pytest

requiere_qt = pytest.mark.skipif(os.environ.get("QT_QPA_PLATFORM") != "offscreen",
                                 reason="requiere QT_QPA_PLATFORM=offscreen")


@pytest.fixture(autouse=True)
def datos_temporales(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "datos"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "datos"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "datos"))


def test_correo_nuevo_y_migracion(monkeypatch, tmp_path):
    from djbetonera import recomendaciones as rec
    from djbetonera.config import Preferencias

    assert rec.CORREO_PREDETERMINADO == "ma.tobar.mi@gmail.com"
    assert Preferencias().correo_recomendaciones == "ma.tobar.mi@gmail.com"
    ruta = tmp_path / "prefs.json"
    monkeypatch.setattr(Preferencias, "ruta", classmethod(lambda cls: ruta))
    for viejo in ("matias.shen99@gmail.com", "", "  Matias.Shen99@gmail.com "):
        ruta.write_text(json.dumps({"correo_recomendaciones": viejo, "tema": "claro"}), encoding="utf-8")
        p = Preferencias.cargar()
        assert p.correo_recomendaciones == "ma.tobar.mi@gmail.com" and p.tema == "claro"
    ruta.write_text(json.dumps({"correo_recomendaciones": "otro@correo.cl"}), encoding="utf-8")
    assert Preferencias.cargar().correo_recomendaciones == "otro@correo.cl"  # uno elegido a mano se respeta


def test_informe_resume_y_cabe_en_un_enlace():
    from djbetonera import informes, registro

    registro.configurar()
    import logging

    log = logging.getLogger("djbetonera")
    for i in range(300):
        log.info("línea normal %d ñandú", i)
    log.error("Error no controlado:\nTraceback (most recent call last):\n  File x.py\nValueError: ¡explotó! %s", "z" * 3000)
    for h in log.handlers:
        h.flush()
    informes.ruta_cierres().write_text("Fatal Python error: Segmentation fault\nThread 0x1 (most recent call first):\n"
                                       "  File \"ventana.py\", line 219 in aplicar_estilo\n", encoding="utf-8")
    inf = informes.Informe("Se cerró al achicar la letra", cierre_inesperado=True)
    assert inf.asunto().startswith("[DJ Betonera] Algo falló o se ve mal: cierre inesperado")
    completo = inf.completo()
    assert "Segmentation fault" in completo and "explotó" in completo and inf.id in completo
    for correo in ("ma.tobar.mi@gmail.com", "alguien@empresa.cl"):
        url = inf.enlace(correo)
        assert len(url) <= informes.MAX_ENLACE
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        cuerpo = (q.get("body") or [""])[0]
        assert "Se cerró al achicar la letra" in cuerpo and inf.id in cuerpo and "aplicar_estilo" in cuerpo
    ruta = inf.guardar()
    assert ruta.read_text(encoding="utf-8") == completo
    # sin errores en el registro, igual funciona
    informes.ruta_cierres().write_text("", encoding="utf-8")
    assert len(informes.Informe().enlace("ma.tobar.mi@gmail.com")) <= informes.MAX_ENLACE


def test_marca_de_cierre_inesperado():
    from djbetonera import informes

    informes.marcar_cierre_normal()
    assert informes.marcar_inicio() is False
    assert informes.marcar_inicio() is True  # no se cerró bien la vez anterior
    informes.marcar_cierre_normal()
    assert informes.marcar_inicio() is False
    informes.marcar_cierre_normal()


@requiere_qt
def test_boton_informe_y_letra_agrupada(tmp_path, monkeypatch):
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QApplication, QMessageBox

    from djbetonera import informes
    from djbetonera.config import Preferencias
    from djbetonera.ui import ventana as mod_ventana

    app = QApplication.instance() or QApplication([])
    abiertos = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: abiertos.append(url.toString()) or True)
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)
    p = Preferencias(carpeta_descargas=str(tmp_path), carpeta_separadas=str(tmp_path / "s"),
                     carpeta_mezclas=str(tmp_path / "m"))
    p.guardar = lambda: None
    v = mod_ventana.VentanaPrincipal(p)
    v.show()
    informes.ruta_cierres().write_text("Fatal Python error: algo\n", encoding="utf-8")
    v.btn_informe.click()
    assert abiertos and abiertos[0].startswith("https://mail.google.com/") and "ma.tobar.mi%40gmail.com" in abiertos[0]
    assert "Fatal" in QApplication.clipboard().text()
    assert informes.ruta_cierres().read_text(encoding="utf-8") == ""  # ya enviado: no se repite
    assert list(informes.carpeta_informes().glob("informe-*.txt"))

    # muchos cambios de letra seguidos = un solo cambio de estilo
    llamadas = []
    original = app.setStyleSheet
    monkeypatch.setattr(mod_ventana.QApplication, "instance", staticmethod(lambda: app))
    monkeypatch.setattr(app, "setStyleSheet", lambda h: (llamadas.append(h), original(h)))
    antes = p.escala_letra
    for _ in range(15):
        v.cambiar_letra(-0.1)
    assert llamadas == []  # todavía no: espera a que se deje de presionar
    import time

    fin = time.time() + 3
    while not llamadas and time.time() < fin:
        app.processEvents()
        time.sleep(0.02)
    assert len(llamadas) == 1 and p.escala_letra == 0.9 < antes
    v.close()
    app.processEvents()
