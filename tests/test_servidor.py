"""El trabajo pesado corre en un proceso aparte sin trabar al que lo pide."""
import threading
import time

import numpy as np
import pytest

from djbetonera import audio
from djbetonera.audio import SR
from djbetonera.editor import servidor as srv


@pytest.fixture(scope="module")
def servidor():
    s = srv.Servidor()
    s.iniciar()
    yield s
    s.cerrar()


def _cancion(ruta, segundos=40, bpm=120):
    n = SR * segundos
    x = np.zeros((2, n), np.float32)
    per = SR * 60 / bpm
    for i in range(int(n / per)):
        a = int(i * per)
        x[:, a:a + 300] = 0.8 * np.sin(np.linspace(0, 80, 300))
    audio.guardar(x, ruta, "FLAC")
    return ruta


def test_analizar_y_preparar_sin_trabar(servidor, tmp_path):
    ruta = _cancion(tmp_path / "c.flac")
    pausas = []
    fin = threading.Event()

    def latido():
        ultimo = time.perf_counter()
        while not fin.is_set():
            time.sleep(0.005)
            ahora = time.perf_counter()
            pausas.append(ahora - ultimo)
            ultimo = ahora

    h = threading.Thread(target=latido)
    h.start()
    a = servidor.llamar(srv.ANALIZAR, str(ruta))
    avisos = []
    largo = servidor.llamar(srv.PREPARAR, [str(ruta)], a.primer_compas, a.bpm, 128.0, 0, str(tmp_path / "o.npy"),
                            avisar=lambda p, m: avisos.append(p))
    fin.set()
    h.join()
    assert abs(a.bpm - 120) < 1.5
    assert largo > 0 and avisos and avisos[-1] == 100.0
    assert max(pausas) < 0.25  # el hilo que espera nunca se traba (antes: hasta 3,5 s)


def test_errores_y_cancelar(servidor, tmp_path):
    with pytest.raises(OSError):
        servidor.llamar(srv.ANALIZAR, str(tmp_path / "no-existe.flac"))

    class Basta(Exception):
        pass

    inicio = time.monotonic()
    llamadas = []

    def revisar():
        llamadas.append(1)
        if time.monotonic() - inicio > 0.5:
            raise Basta()

    ruta = _cancion(tmp_path / "larga.flac", segundos=120)
    with pytest.raises((Basta, srv.Cancelado)):
        servidor.llamar(srv.PREPARAR, [str(ruta)], 0.0, 120.0, 90.0, 0, str(tmp_path / "x.npy"), revisar=revisar)
    # el proceso sigue sirviendo después de cancelar
    assert servidor.llamar(srv.ANALIZAR, str(_cancion(tmp_path / "c2.flac", 20))).bpm > 0
