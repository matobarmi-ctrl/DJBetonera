"""Canciones sintéticas de tempo y compás conocidos, para probar el análisis y la mezcla."""

from __future__ import annotations

import numpy as np

SR = 44100


def _kick(sr: int) -> np.ndarray:
    n = int(0.25 * sr)
    t = np.arange(n) / sr
    f = 50 + 90 * np.exp(-t / 0.03)
    return np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-t / 0.12)


def _snare(sr: int, rng) -> np.ndarray:
    n = int(0.18 * sr)
    t = np.arange(n) / sr
    return (rng.standard_normal(n) * 0.6 + np.sin(2 * np.pi * 190 * t)) * np.exp(-t / 0.05)


def _hat(sr: int, rng) -> np.ndarray:
    n = int(0.05 * sr)
    ruido = rng.standard_normal(n)
    ruido = np.diff(ruido, prepend=0)  # agudo
    return ruido * np.exp(-np.arange(n) / sr / 0.012) * 0.3


def cancion(bpm: float, compases: int = 24, intro: float = 0.0, estilo: str = "pop",
            nota_hz: float = 110.0, semilla: int = 0) -> np.ndarray:
    """Devuelve (2, n) float32. El primer compás empieza exactamente en `intro` segundos."""
    rng = np.random.default_rng(semilla)
    beat = 60.0 / bpm
    total = intro + compases * 4 * beat + 1.0
    y = np.zeros(int(total * SR) + SR, dtype=np.float64)
    k, s, h = _kick(SR), _snare(SR, rng), _hat(SR, rng)

    def poner(muestra, t, g=1.0):
        i = int(round(t * SR))
        y[i:i + len(muestra)] += g * muestra[: max(0, len(y) - i)]

    for c in range(compases):
        t0 = intro + c * 4 * beat
        for b in range(4):
            tb = t0 + b * beat
            if estilo == "tecno":
                poner(k, tb, 1.0 if b == 0 else 0.8)
            elif estilo == "salsa":
                if b in (1, 3):
                    poner(s, tb, 0.25)
                if b == 0:
                    poner(k, tb, 0.7)
                poner(k, tb + beat / 2, 0.15)  # tumbao en contratiempo
            else:  # pop
                if b in (0, 2):
                    poner(k, tb, 1.0)
                if b in (1, 3):
                    poner(s, tb, 0.5)
            poner(h, tb + beat / 2)
            poner(h, tb, 0.6)
        # bajo: nota larga en el primer tiempo del compás
        n = int(2 * beat * SR)
        t = np.arange(n) / SR
        poner(0.35 * np.sin(2 * np.pi * nota_hz * t) * np.exp(-t / (beat * 1.2)), t0)
    acorde = sum(np.sin(2 * np.pi * f * np.arange(len(y)) / SR) for f in (nota_hz * 2, nota_hz * 2.52, nota_hz * 3))
    y += 0.03 * acorde * (np.arange(len(y)) / SR > intro)
    y /= np.abs(y).max() * 1.12
    return np.stack([y, y * 0.97]).astype(np.float32)
