"""Pruebas del actualizador (sin internet: servidor local)."""

import hashlib
import http.server
import threading
from functools import partial

import pytest

from djbetonera import actualizador as a


def test_comparar_versiones():
    assert a.numero_version("v0.3.10") == (0, 3, 10)
    assert a.es_mas_nueva("v0.4.0", "0.3.9")
    assert a.es_mas_nueva("0.3.10", "0.3.9")
    assert not a.es_mas_nueva("v0.4.0", "0.4.0")
    assert not a.es_mas_nueva("v0.3.0", "0.4.0-dev")


def _release(url_exe, digest=None, nombre="DJBetonera-Instalador-0.9.0.exe"):
    activo = {"name": nombre, "browser_download_url": url_exe, "size": 123}
    if digest:
        activo["digest"] = digest
    return {"tag_name": "v0.9.0", "body": "Cosas nuevas", "assets": [activo]}


def test_interpretar_release_solo_acepta_este_repositorio():
    buena = f"https://github.com/{a.REPOSITORIO}/releases/download/v0.9.0/DJBetonera-Instalador-0.9.0.exe"
    info = a.interpretar_release(_release(buena, "sha256:" + "ab" * 32))
    assert info.version == "0.9.0" and info.sha256 == "ab" * 32 and info.notas == "Cosas nuevas"
    mala = "https://github.com/otra-persona/malware/releases/download/v1/x.exe"
    assert a.interpretar_release(_release(mala)) is None
    assert a.interpretar_release({"tag_name": "v1", "assets": []}) is None


@pytest.fixture
def servidor(tmp_path):
    contenido = b"instalador-de-prueba" * 50000
    (tmp_path / "inst.exe").write_bytes(contenido)
    manejador = partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), manejador)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}/inst.exe", contenido
    httpd.shutdown()


def _info(url, sha):
    return a.VersionNueva("0.9.0", "", url, "inst.exe", 0, sha, None)


def test_descarga_verificada(servidor, tmp_path, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    url, contenido = servidor
    avances = []
    ruta = a.descargar(_info(url, hashlib.sha256(contenido).hexdigest()), lambda h, t: avances.append(h),
                       carpeta=tmp_path / "desc")
    assert ruta.read_bytes() == contenido and avances[-1] == len(contenido)


def test_descarga_alterada_se_rechaza(servidor, tmp_path, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    url, _ = servidor
    with pytest.raises(a.ErrorActualizacion):
        a.descargar(_info(url, "0" * 64), carpeta=tmp_path / "desc")
    assert not any((tmp_path / "desc").iterdir())  # no deja nada a medias


def test_sin_huella_no_instala(tmp_path):
    with pytest.raises(a.ErrorActualizacion):
        a.descargar(_info("https://example.invalid/x.exe", None), carpeta=tmp_path)


def test_cancelar(servidor, tmp_path, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    url, contenido = servidor
    ev = threading.Event()
    ev.set()
    with pytest.raises(a.Cancelado):
        a.descargar(_info(url, hashlib.sha256(contenido).hexdigest()), cancelar=ev, carpeta=tmp_path / "d")


def test_release_real_de_github():
    """Datos reales de la Release v0.4.0 (GitHub escribe el repo con mayúsculas)."""
    import json
    from pathlib import Path

    datos = json.loads((Path(__file__).parent / "datos" / "release_v0.4.0.json").read_text(encoding="utf-8"))
    info = a.interpretar_release(datos)
    assert info is not None, "el actualizador no reconoce el instalador de la Release real"
    assert info.version == "0.4.0" and info.nombre_archivo.endswith(".exe")
    assert info.sha256 and len(info.sha256) == 64
    assert info.url_sha256 and info.url_sha256.endswith(".sha256")
    assert info.tamano > 100 * 1024 * 1024
    otro = json.loads(json.dumps(datos).replace("matobarmi-ctrl/DJBetonera", "intruso/DJBetonera"))
    assert a.interpretar_release(otro) is None
