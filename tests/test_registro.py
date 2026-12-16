import logging
import sys

from djbetonera import registro


def test_errores_quedan_en_el_registro(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    avisos = []
    monkeypatch.setattr(registro, "_mostrar_aviso", avisos.append)  # sin ventanas en las pruebas
    for h in list(registro._registro.handlers):
        registro._registro.removeHandler(h)
    registro.configurar()
    try:
        raise ValueError("prueba de error")
    except ValueError:
        registro._gancho(*sys.exc_info())
    for h in registro._registro.handlers:
        h.flush()
    texto = registro.ruta_registro().read_text(encoding="utf-8")
    assert "prueba de error" in texto and "DJ Betonera" in texto
    assert avisos and "prueba de error" in avisos[0]  # se habría mostrado el aviso al usuario
    for h in list(registro._registro.handlers):
        registro._registro.removeHandler(h)
        h.close()
    logging.getLogger("djbetonera").handlers.clear()
