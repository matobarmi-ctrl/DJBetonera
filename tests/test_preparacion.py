"""La preparación por trozos no debe desfasar los golpes en las uniones entre trozos."""
import numpy as np

from djbetonera import audio
from djbetonera.audio import SR
from djbetonera.editor.preparacion import preparar_a_disco


def test_trozos_no_desfasan(tmp_path):
    n = SR * 50  # cruza dos uniones de 20 s
    x = np.zeros((2, n), np.float32)
    per = SR * 60 / 120
    for i in range(int(n / per)):
        a = int(i * per)
        x[:, a:a + 200] = 0.8 * np.sin(np.linspace(0, 60, 200))
    audio.guardar(x, tmp_path / "c.flac", "FLAC")
    avisos = []
    largo = preparar_a_disco([str(tmp_path / "c.flac")], 0.0, 120, 128, 0, tmp_path / "o.npy",
                             lambda p, m: avisos.append(p))
    assert abs(largo / SR - 50 * 120 / 128) < 0.05
    assert avisos and avisos[-1] == 100.0
    y = np.load(tmp_path / "o.npy", mmap_mode="r")[:, :largo].mean(axis=0)
    per2 = SR * 60 / 128
    errores = []
    for i in range(1, int(largo / per2) - 1):
        a = int(i * per2)
        w = np.abs(y[a - 2000:a + 2000])
        errores.append((np.argmax(w > 0.2 * w.max()) - 2000) / SR * 1000)
    assert np.max(np.abs(errores)) < 12
    tercio = len(errores) // 3
    # sin deriva: el final cae igual de a tiempo que el comienzo (Rubber Band solo tiene su vaivén de ±7 ms)
    assert abs(np.mean(errores[-tercio:]) - np.mean(errores[:tercio])) < 3


def test_exportar_por_trozos_igual_al_master_entero(tmp_path, monkeypatch):
    """Exportar de a trozos debe sonar igual que masterizar la mezcla completa."""
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "cache"))
    from djbetonera import mezclador as mz
    from djbetonera.editor import motor as m

    rng = np.random.default_rng(1)
    t = np.arange(SR * 25) / SR
    x = (0.6 * np.sin(2 * np.pi * 110 * t) * (1 + np.sin(2 * np.pi * 0.5 * t))).astype(np.float32)
    x = np.stack([x, x]) + 0.05 * rng.standard_normal((2, len(t))).astype(np.float32)
    entrada = type("E", (), {})()

    monkeypatch.setattr(m, "mezclar_bloque", lambda entradas, pos, n: np.pad(
        x[:, pos:pos + n], ((0, 0), (0, max(0, n - x[:, pos:pos + n].shape[1])))))
    motor = type("M", (), {"entradas": lambda self, s: [entrada]})()
    entrada.inicio, entrada.largo = 0, x.shape[1]
    ruta = m.exportar(None, motor, tmp_path / "mix.wav", "WAV")
    y = audio.cargar(ruta)
    esperado = mz.masterizar(np.pad(x, ((0, 0), (0, SR // 2))))
    n = min(y.shape[1], esperado.shape[1])
    assert np.max(np.abs(y[:, :n] - esperado[:, :n])) < 2e-3
    assert not list((tmp_path / "cache").rglob("exportando-*"))
