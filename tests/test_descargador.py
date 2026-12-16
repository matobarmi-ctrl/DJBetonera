from pathlib import Path

import pytest

from djbetonera import descargador as d


@pytest.mark.parametrize("entrada,esperado", [
    ("https://www.youtube.com/watch?v=abc", "https://www.youtube.com/watch?v=abc"),
    ("  youtu.be/abc  ", "https://youtu.be/abc"),
    ('"https://youtu.be/abc"', "https://youtu.be/abc"),
])
def test_validar_enlace_ok(entrada, esperado):
    assert d.validar_enlace(entrada) == esperado


@pytest.mark.parametrize("entrada", ["", "   ", "hola", "ftp://algo.com/x", "javascript:alert(1)"])
def test_validar_enlace_malo(entrada):
    with pytest.raises(d.ErrorDescarga):
        d.validar_enlace(entrada)


def test_original_no_recomprime(tmp_path: Path):
    op = d.construir_opciones(tmp_path, "original", [], [])
    extraer = [p for p in op["postprocessors"] if p["key"] == "FFmpegExtractAudio"]
    assert extraer == [{"key": "FFmpegExtractAudio", "preferredcodec": "best"}]
    assert op["format"].startswith("bestaudio")
    assert op["noplaylist"] is True
    assert op["remote_components"] == []  # nunca bajar código remoto


def test_mp3_320(tmp_path: Path):
    op = d.construir_opciones(tmp_path, "mp3", [], [])
    extraer = next(p for p in op["postprocessors"] if p["key"] == "FFmpegExtractAudio")
    assert extraer["preferredcodec"] == "mp3" and extraer["preferredquality"] == "320"


def test_formato_desconocido(tmp_path: Path):
    with pytest.raises(ValueError):
        d.construir_opciones(tmp_path, "wma", [], [])


@pytest.mark.parametrize("msg,clave", [
    ("ERROR: [youtube] x: Private video. Sign in", "privado"),
    ("ERROR: Video unavailable", "ya no está disponible"),
    ("Unable to download webpage: <urlopen error [Errno 11001] getaddrinfo failed>", "internet"),
    ("algo rarísimo", "No se pudo descargar"),
])
def test_errores_en_espanol(msg, clave):
    assert clave in d._traducir_error(msg)


@pytest.mark.parametrize("texto,es", [
    ("https://youtu.be/x", True), ("youtu.be/abc", True), ("www.youtube.com/watch?v=1", True),
    ("Sonora Dinamita Mi cucu", False), ("queen", False), ("los.del.rio macarena", False),
])
def test_es_enlace(texto, es):
    assert d.es_enlace(texto) is es


def test_interpretar_busqueda():
    info = {"entries": [
        {"id": "abc", "title": "Mi Cucu", "channel": "Sonora", "duration": 205, "url": "abc"},
        {"id": "vivo", "title": "Radio 24/7", "live_status": "is_live", "url": "https://www.youtube.com/watch?v=vivo"},
        {"title": "sin id ni url"},
        None,
        {"id": "def", "title": "Otra", "uploader": "Alguien", "webpage_url": "https://www.youtube.com/watch?v=def"},
    ]}
    r = d.interpretar_busqueda(info)
    assert [x.titulo for x in r] == ["Mi Cucu", "Otra"]
    assert r[0].url == "https://www.youtube.com/watch?v=abc" and r[0].texto() == "Mi Cucu  —  Sonora  (3:25)"
    assert r[1].canal == "Alguien"


def test_buscar_vacio():
    with pytest.raises(d.ErrorDescarga):
        d.buscar("   ")
