"""«Armar automáticamente»: encadena canciones en la línea de tiempo para empezar a editar."""

from __future__ import annotations

from ..analisis import Analisis
from .sesion import Clip, Sesion


def compases_a_segundos(compases: float, bpm: float) -> float:
    return compases * 4 * 60.0 / bpm


def armar(s: Sesion, canciones: list[tuple[str, Analisis]], compases_solape: int = 8,
          minutos_por_cancion: float | None = None, saltar_compases: int = 0,
          desde_pulso: float | None = None) -> list[Clip]:
    """Agrega las canciones alternando entre las dos primeras pistas, cada una entrando
    `compases_solape` compases antes de que termine la anterior, con fundidos cruzados."""
    while len(s.pistas) < 2:
        s.agregar_pista()
    pistas = [s.pistas[0].id, s.pistas[1].id]
    pos = s.duracion_pulsos() if desde_pulso is None else desde_pulso
    clips: list[Clip] = []
    solape_s = compases_a_segundos(compases_solape, s.bpm)
    for i, (archivo, a) in enumerate(canciones):
        disponibles = max(0, a.compases_completos() - saltar_compases)
        if minutos_por_cancion:
            deseados = int(round(minutos_por_cancion * 60 * s.bpm / 240 / 4)) * 4
            compases = max(8, min(disponibles, deseados))
        else:
            compases = disponibles
        if compases < 4:
            continue
        if clips:
            pos = clips[-1].fin_pulsos(s.bpm) - compases_solape * 4
        c = Clip(id=s.nuevo_id(), pista=pistas[len(clips) % 2], archivo=archivo, tipo="cancion",
                 inicio=max(0.0, pos), duracion=compases_a_segundos(compases, s.bpm),
                 desde=compases_a_segundos(saltar_compases, s.bpm), bpm_fuente=a.bpm,
                 primer_compas=a.primer_compas)
        if clips:
            c.fundido_entrada = solape_s
            clips[-1].fundido_salida = solape_s
        s.clips.append(c)
        clips.append(c)
    return clips
