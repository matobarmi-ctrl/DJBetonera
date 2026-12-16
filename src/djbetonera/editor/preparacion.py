"""Preparar una canción para el editor POR TROZOS, con memoria fija.

Antes se cargaba la canción entera, se estiraba entera y se guardaba entera:
una canción FLAC de una hora ocupaba varios GB y el PC se pegaba.

Ahora:
1. FFmpeg decodifica de a 20 segundos (desde el primer compás).
2. Cada trozo se ajusta al tempo con Rubber Band, con 2 s de contexto a cada lado
   para que las uniones no se noten, y un fundido de 6 ms en cada unión.
3. El resultado va directo a un archivo .npy en disco (mmap), sin juntarlo en RAM.
4. Al final se iguala el volumen y se calculan los picos de la onda, también por trozos.

La memoria usada es la misma para 3 minutos que para 3 horas (unos 60 MB).
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Callable

import numpy as np

from .. import audio
from .. import mezclador as mz
from ..audio import SR

TROZO_S = 20.0
CONTEXTO_S = 2.0
CRUCE = 256  # muestras de fundido en cada unión (~6 ms)
PICOS_POR = 512

Avisar = Callable[[float, str], None]


def rutas(ruta_npy: Path) -> tuple[Path, Path]:
    return ruta_npy.with_suffix(".picos.npy"), ruta_npy.with_suffix(".meta.json")


def _fuentes_sumadas(archivos: list[Path], inicio: float, bloque: int):
    """Decodifica varias pistas a la vez (p. ej. batería + bajo) y entrega su suma por trozos."""
    lectores = [audio.leer_por_bloques(a, inicio=inicio, bloque=bloque) for a in archivos]
    try:
        while True:
            partes = []
            for lector in lectores:
                trozo = next(lector, None)
                if trozo is None:
                    return
                partes.append(trozo)
            n = min(p.shape[1] for p in partes)
            if n == 0:
                return
            yield sum(p[:, :n] for p in partes).astype(np.float32, copy=False)
    finally:
        for lector in lectores:
            lector.close()


def preparar_a_disco(archivos: list[str], primer_compas: float, bpm_fuente: float, bpm: float, tono: int,
                     ruta_npy: Path | str, avisar: Avisar | None = None) -> int:
    """Escribe la canción ajustada al tempo en `ruta_npy` (forma 2×N, float32). Devuelve N."""
    avisar = avisar or (lambda p, m: None)
    ruta_npy = Path(ruta_npy)
    ruta_picos, ruta_meta = rutas(ruta_npy)
    archivos_p = [Path(a) for a in archivos]
    factor = bpm / (bpm_fuente or bpm)  # >1 acelera
    estirar = abs(factor - 1.0) >= 0.0005 or bool(tono)
    duracion_in = max(0.0, min(audio.duracion(a) for a in archivos_p) - primer_compas)
    n_estimado = int(math.ceil(duracion_in * SR / factor)) + int(SR * (5 + 0.02 * duracion_in))
    temporal = ruta_npy.with_name(ruta_npy.stem + ".parcial.npy")
    salida = np.lib.format.open_memmap(temporal, mode="w+", dtype=np.float32, shape=(2, max(n_estimado, 1)))

    L = int(TROZO_S * SR)
    P = int(CONTEXTO_S * SR)
    buffer = np.zeros((2, 0), np.float32)
    base = 0  # índice (en la entrada) de buffer[:, 0]
    escrito = 0
    cola_previa = None
    fin_entrada = False
    lector = _fuentes_sumadas(archivos_p, primer_compas, L)
    k = 0
    rms_bloques: list[float] = []

    def escribir(trozo: np.ndarray) -> None:
        nonlocal escrito
        n = min(trozo.shape[1], salida.shape[1] - escrito)
        if n > 0:
            salida[:, escrito:escrito + n] = trozo[:, :n]
            mono = trozo[:, :n].mean(axis=0)
            v = int(0.4 * SR)
            for i in range(0, n - v + 1, v):
                rms_bloques.append(float(np.sqrt(np.mean(mono[i:i + v] ** 2) + 1e-12)))
            escrito += n

    try:
        while True:
            inicio_k = k * L
            fin_k = (k + 1) * L
            while not fin_entrada and base + buffer.shape[1] < fin_k + P:
                trozo = next(lector, None)
                if trozo is None:
                    fin_entrada = True
                else:
                    buffer = np.concatenate([buffer, trozo], axis=1)
            total_conocido = base + buffer.shape[1]
            if inicio_k >= total_conocido:
                break
            ultimo = fin_entrada and fin_k >= total_conocido
            fin_real = min(fin_k, total_conocido)
            if not estirar:
                escribir(buffer[:, inicio_k - base:fin_real - base])
            else:
                a_in = max(0, inicio_k - P)
                b_in = min(total_conocido, fin_k + P)
                x = np.ascontiguousarray(buffer[:, a_in - base:b_in - base])
                y = mz.ajustar_tempo(x, bpm_fuente or bpm, bpm, tono)
                # parte de la salida que corresponde exactamente a [inicio_k, fin_real)
                s0 = int(round((inicio_k - a_in) / factor))
                largo = int(round(fin_real / factor)) - int(round(inicio_k / factor))
                cuerpo = y[:, s0:s0 + largo].copy()
                if cuerpo.shape[1] < largo:
                    cuerpo = np.pad(cuerpo, ((0, 0), (0, largo - cuerpo.shape[1])))
                if cola_previa is not None and cola_previa.shape[1] and cuerpo.shape[1]:
                    m = min(CRUCE, cola_previa.shape[1], cuerpo.shape[1])
                    rampa = np.linspace(0.0, 1.0, m, dtype=np.float32)
                    cuerpo[:, :m] = cola_previa[:, :m] * (1 - rampa) + cuerpo[:, :m] * rampa
                cola_previa = y[:, s0 + largo:s0 + largo + CRUCE].copy()
                escribir(cuerpo)
            k += 1
            # soltar lo que ya no hace falta (se guarda el contexto para el próximo trozo)
            corte = max(0, k * L - P - base)
            if corte:
                buffer = buffer[:, corte:]
                base += corte
            if duracion_in > 0:
                avisar(min(90.0, 90.0 * (k * L) / (duracion_in * SR)), "Ajustando al tempo…")
            if ultimo:
                break
    finally:
        lector.close()

    # Igualar el volumen (mismo criterio que mezclador.nivelar) y calcular los picos, por trozos.
    avisar(92.0, "Igualando el volumen…")
    if rms_bloques:
        db = 20 * np.log10(np.asarray(rms_bloques))
        activos = db[db > db.max() - 30]
        nivel = float(10 * np.log10(np.mean(10 ** (activos / 10))))
    else:
        nivel = mz.NIVEL_OBJETIVO_DB
    ganancia = np.float32(10 ** (float(np.clip(mz.NIVEL_OBJETIVO_DB - nivel, -12, 12)) / 20))
    picos = []
    paso = SR * 30 // PICOS_POR * PICOS_POR
    for i in range(0, escrito, paso):
        j = min(escrito, i + paso)
        salida[:, i:j] *= ganancia
        bloque = np.abs(salida[:, i:j]).max(axis=0)
        n = len(bloque) // PICOS_POR
        if n:
            picos.append(bloque[: n * PICOS_POR].reshape(n, PICOS_POR).max(axis=1))
    salida.flush()
    salida._mmap.close()  # cerrar antes de renombrar: Windows no deja renombrar un archivo abierto
    np.save(ruta_picos, np.concatenate(picos).astype(np.float32) if picos else np.zeros(1, np.float32))
    ruta_meta.write_text(json.dumps({"largo": escrito}), encoding="utf-8")
    os.replace(temporal, ruta_npy)
    avisar(100.0, "Listo")
    return escrito


def leer_largo(ruta_npy: Path) -> int | None:
    try:
        return int(json.loads(rutas(ruta_npy)[1].read_text(encoding="utf-8"))["largo"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
