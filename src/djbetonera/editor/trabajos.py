"""Trabajos pesados del editor que corren en el proceso aparte (ver servidor.py).

Reciben y devuelven solo datos simples (rutas, textos, números), para poder
pasar entre procesos.
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np

from .. import analisis as _analisis
from .. import separador


def analizar(archivo: str, carpeta_separadas: str = "", carpeta_descargas: str = "", avisar=None):
    """Detecta tempo y primer compás. Las pistas separadas usan el ritmo de su canción
    original (son idénticas en tiempo)."""
    ruta = Path(archivo)
    if carpeta_separadas:
        sep = Path(carpeta_separadas)
        try:
            dentro = sep in ruta.parents
        except (OSError, ValueError):
            dentro = False
        if dentro:
            nombre = ruta.parent.name
            base = Path(carpeta_descargas) if carpeta_descargas else None
            if base is not None and base.is_dir():
                for p in base.rglob("*"):
                    if p.suffix.lower() in separador.EXTENSIONES_AUDIO and separador.nombre_carpeta(p.stem) == nombre:
                        return _analisis.analizar(p)
    return _analisis.analizar(ruta)


def efecto_a_disco(ruta_fuente: str, largo: int, a: int, b: int, efecto: str, bpm: float, ruta_salida: str,
                   avisar=None) -> str:
    from .. import mezclador as mz

    fuente = np.load(ruta_fuente, mmap_mode="r")[:, :largo]
    tramo = np.ascontiguousarray(fuente[:, a:b], dtype=np.float32)
    procesado = mz.aplicar_efecto(tramo, efecto, bpm).astype(np.float32)
    salida = Path(ruta_salida)
    temporal = salida.with_name(salida.stem + ".parcial.npy")
    np.save(temporal, procesado)
    os.replace(temporal, salida)
    return str(salida)


def _motor_listo(json_sesion: str, carpeta_separadas: str, avisar=None):
    from .motor import Motor
    from .sesion import Sesion

    s = Sesion.desde_json(json_sesion)
    m = Motor(limpiar=False)
    m.carpeta_separadas = carpeta_separadas
    n = max(1, len(s.clips))
    for i, c in enumerate(s.clips):
        if avisar:
            avisar(5 * i / n, "Abriendo las canciones…")
        m.preparar(c, s.bpm, carpeta_separadas)
        m.preparar_efecto(c, s.bpm)
    return s, m


def exportar_sesion(json_sesion: str, carpeta_separadas: str, ruta: str, formato: str, avisar=None) -> str:
    from .motor import exportar

    s, m = _motor_listo(json_sesion, carpeta_separadas, avisar)
    try:
        return str(exportar(s, m, ruta, formato, avisar=avisar))
    except BaseException:
        try:
            Path(ruta).unlink()  # no dejar un archivo a medias
        except OSError:
            pass
        raise


def exportar_pistas_sesion(json_sesion: str, carpeta_separadas: str, carpeta: str, avisar=None) -> list[str]:
    from .motor import exportar_pistas

    s, m = _motor_listo(json_sesion, carpeta_separadas, avisar)
    return [str(r) for r in exportar_pistas(s, m, carpeta, avisar=avisar)]
