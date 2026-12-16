"""Detección de tempo (BPM) y de la grilla de compases de una canción.

Estrategia, pensada para música bailable (pop, tecno, disco, salsa, tropical):
1. librosa estima un tempo inicial a partir de los golpes (onsets).
2. Se "dobla" el tempo al rango 78–165 BPM, que es donde se mezcla cómodo.
3. Se ajusta una grilla de pulsos de tempo CONSTANTE buscando el periodo y la
   fase que mejor coinciden con los golpes (búsqueda fina de ±2 %).
4. El primer tiempo de cada compás (4/4) se elige como la posición donde
   pegan más fuerte los graves (bombo y bajo).

El resultado se guarda en caché, y William puede corregirlo a mano (tocando el
ritmo con una tecla) cuando una canción tiene tempo libre, como las rancheras.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from . import audio, config

SR_ANALISIS = 22050
HOP = 256
RANGO_BPM = (78.0, 165.0)
VENTANA_ANALISIS_S = 240.0  # se analizan los primeros 4 minutos
CORRECCION_S = 0.011  # el flujo espectral detecta el golpe ~1 cuadro antes (medido en tests)


@dataclass
class Analisis:
    bpm: float
    primer_compas: float  # segundos donde empieza el primer compás completo
    duracion: float
    confianza: float  # 0–1: qué tan bien calza la grilla con los golpes
    manual: bool = False

    @property
    def segundos_por_compas(self) -> float:
        return 4 * 60.0 / self.bpm

    def compases_completos(self) -> int:
        return max(0, int((self.duracion - self.primer_compas) / self.segundos_por_compas))


def doblar_bpm(bpm: float, rango: tuple[float, float] = RANGO_BPM) -> float:
    if bpm <= 0:
        return 120.0
    while bpm < rango[0]:
        bpm *= 2
    while bpm >= rango[1]:
        bpm /= 2
    return bpm


def _envolventes(mono: np.ndarray):
    import librosa

    S = np.abs(librosa.stft(mono, n_fft=1024, hop_length=HOP)) ** 2
    mel = librosa.feature.melspectrogram(S=S, sr=SR_ANALISIS, n_mels=64, fmax=11000)
    log = librosa.power_to_db(mel, ref=np.max)
    flujo = np.maximum(0.0, np.diff(log, axis=1, prepend=log[:, :1]))
    total = flujo.mean(axis=0)
    graves = flujo[:6].mean(axis=0)  # bandas mel más bajas: ≈ < 150 Hz
    crudo = total + 0.5 * graves  # no negativo: lo que espera librosa para el tempo
    norm = []
    for env in (total, graves):
        env = env - env.mean()
        norm.append(env / (env.std() + 1e-9))
    return norm[0], norm[1], crudo


def _ajustar_grilla(env: np.ndarray, periodo0: float) -> tuple[float, float, float]:
    """Periodo y fase (en cuadros) que maximizan la energía de golpes en la grilla."""
    n = len(env)
    mejor = (-np.inf, periodo0, 0.0)
    for periodo in np.linspace(periodo0 * 0.98, periodo0 * 1.02, 81):
        idx_base = np.arange(0, n - 1, periodo)
        fases = np.linspace(0, periodo, max(8, int(periodo * 2)), endpoint=False)
        posiciones = (idx_base[None, :] + fases[:, None])
        valido = posiciones < n - 1
        # interpolación lineal para fases fraccionarias
        i0 = np.floor(posiciones).astype(int).clip(0, n - 2)
        frac = posiciones - i0
        valores = env[i0] * (1 - frac) + env[i0 + 1] * frac
        puntajes = np.where(valido, valores, 0).sum(axis=1) / np.maximum(valido.sum(axis=1), 1)
        k = int(np.argmax(puntajes))
        if puntajes[k] > mejor[0]:
            mejor = (float(puntajes[k]), float(periodo), float(fases[k]))
    return mejor[1], mejor[2], mejor[0]


def analizar_audio(mono: np.ndarray, sr: int = SR_ANALISIS) -> Analisis:
    import librosa

    if sr != SR_ANALISIS:
        mono = librosa.resample(mono, orig_sr=sr, target_sr=SR_ANALISIS)
    duracion = len(mono) / SR_ANALISIS
    if duracion < 8:
        raise ValueError("La canción es demasiado corta para detectar el ritmo.")
    total, graves, crudo = _envolventes(mono)
    combinada = total + 0.5 * graves

    tempo = librosa.feature.tempo(onset_envelope=crudo, sr=SR_ANALISIS, hop_length=HOP,
                                  start_bpm=120, aggregate=np.median)
    bpm0 = doblar_bpm(float(np.atleast_1d(tempo)[0]))
    periodo0 = 60.0 / bpm0 * SR_ANALISIS / HOP
    periodo, fase, puntaje = _ajustar_grilla(combinada, periodo0)

    # Primer tiempo del compás: de las 4 posiciones posibles, la de graves más fuertes.
    pulsos = np.arange(fase, len(graves) - 1, periodo)
    idx = np.round(pulsos).astype(int).clip(0, len(graves) - 1)
    fuerza = [graves[idx[k::4]].mean() if len(idx[k::4]) else -np.inf for k in range(4)]
    k = int(np.argmax(fuerza))
    primer = (fase + k * periodo) * HOP / SR_ANALISIS + CORRECCION_S
    seg_compas = 4 * periodo * HOP / SR_ANALISIS
    while primer - seg_compas >= -0.02:  # el compás más temprano que cabe
        primer -= seg_compas
    primer = max(0.0, primer)

    confianza = float(np.clip(puntaje / 3.0, 0.0, 1.0))
    bpm = 60.0 * SR_ANALISIS / (HOP * periodo)
    return Analisis(round(bpm, 3), round(primer, 4), round(duracion, 3), round(confianza, 3))


# --------------------------------------------------------------------------
# Caché en disco
# --------------------------------------------------------------------------

def _clave(ruta: Path) -> str:
    st = ruta.stat()
    base = f"{ruta.resolve()}|{st.st_size}|{int(st.st_mtime)}"
    return hashlib.sha1(base.encode("utf-8")).hexdigest()  # noqa: S324 - solo como nombre de caché


def _ruta_cache(ruta: Path) -> Path:
    carpeta = config.carpeta_datos_app() / "analisis"
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta / f"{_clave(ruta)}.json"


def leer_cache(ruta: Path | str) -> Analisis | None:
    try:
        datos = json.loads(_ruta_cache(Path(ruta)).read_text(encoding="utf-8"))
        return Analisis(**datos)
    except (OSError, ValueError, TypeError):
        return None


def guardar_cache(ruta: Path | str, a: Analisis) -> None:
    try:
        _ruta_cache(Path(ruta)).write_text(json.dumps(asdict(a)), encoding="utf-8")
    except OSError:
        pass


def analizar(ruta: Path | str, usar_cache: bool = True) -> Analisis:
    ruta = Path(ruta)
    if usar_cache and (a := leer_cache(ruta)) is not None:
        return a
    # Solo los primeros minutos: bastan para el tempo y el primer compás, y así una canción
    # de una hora no ocupa gigas de memoria (antes: 2,3 GB con una de 20 minutos).
    mono = audio.cargar(ruta, sr=SR_ANALISIS, mono=True, largo=VENTANA_ANALISIS_S)[0]
    a = analizar_audio(mono)
    a.duracion = round(max(a.duracion, audio.duracion(ruta)), 3)
    guardar_cache(ruta, a)
    return a


def bpm_desde_toques(tiempos: list[float]) -> float | None:
    """BPM a partir de toques de tecla (tap tempo). Necesita al menos 4 toques."""
    if len(tiempos) < 4:
        return None
    t = np.asarray(tiempos[-16:], dtype=float)
    pendiente = np.polyfit(np.arange(len(t)), t, 1)[0]  # segundos por pulso, robusto
    if pendiente <= 0:
        return None
    return round(doblar_bpm(60.0 / pendiente), 2)
