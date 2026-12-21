"""Ficha de cada tema de la mezcla y lista en archivo de texto (idea 879cd73b).

El archivo .txt tiene dos partes: arriba, la lista para leer (temas en orden, con sus datos y los
cambios hechos); al final, una línea con la mezcla completa, que permite volver a cargarla tal cual.
"""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from .. import audio
from .. import mezclador as mz
from ..separador import EXTENSIONES_AUDIO
from .sesion import Clip, Sesion

EXTENSION_LISTA = ".txt"
MARCA = "DATOS-DJ-BETONERA:"


@dataclass
class Ficha:
    titulo: str
    artista: str = ""
    formato: str = ""
    duracion: float = 0.0  # segundos del archivo original


def _sondear(ruta: Path) -> dict:
    """Etiquetas y duración con ffprobe, sin decodificar el audio. {} si no se puede leer."""
    sonda = audio._ffprobe()
    if not sonda:
        return {}
    try:
        r = subprocess.run([sonda, "-v", "error", "-show_entries",  # noqa: S603
                            "format=duration:format_tags:stream_tags", "-of", "json", str(ruta)],
                           capture_output=True, timeout=30, creationflags=audio._SIN_VENTANA)
        return json.loads(r.stdout.decode("utf-8", "replace") or "{}")
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def ficha_de(archivo: Path | str, carpeta_separadas: Path | str = "") -> Ficha:
    """Título, artista, formato y duración. Nunca falla: lo que no se sabe queda vacío."""
    ruta = Path(archivo)
    formato = ruta.suffix.lstrip(".").upper()
    datos = _sondear(ruta) if ruta.is_file() else {}
    etiquetas: dict[str, str] = {}
    # en opus/ogg las etiquetas vienen en la pista de audio; en mp3/m4a/flac, en el archivo
    for origen in [*datos.get("streams", []), datos.get("format", {})]:
        etiquetas.update({k.lower(): str(v).strip() for k, v in origen.get("tags", {}).items()})
    try:
        duracion = float(datos.get("format", {}).get("duration", 0.0))
    except (TypeError, ValueError):
        duracion = 0.0
    if carpeta_separadas and Path(carpeta_separadas) in ruta.parents:
        return Ficha(f"{ruta.parent.name} ({ruta.stem})", etiquetas.get("artist", ""), formato, duracion)
    titulo, artista = etiquetas.get("title", ""), etiquetas.get("artist", "")
    if not titulo:
        titulo = ruta.stem
        if not artista and " - " in titulo:  # «Artista - Canción», lo más común en los nombres
            artista, titulo = (x.strip() for x in titulo.split(" - ", 1))
    return Ficha(titulo or ruta.stem, artista, formato, duracion)


def reloj(segundos: float) -> str:
    m, s = divmod(int(round(segundos)), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def en_orden(s: Sesion, tipo: str = "cancion") -> list[Clip]:
    """Los clips en el orden en que suenan."""
    return sorted((c for c in s.clips if c.tipo == tipo), key=lambda c: (c.inicio, s.indice_pista(c.pista)))


def acciones(c: Clip, s: Sesion) -> list[str]:
    """Lo que se le hizo a un clip, en palabras simples."""
    lista = []
    if c.tipo == "cancion" and c.bpm_fuente and abs(c.bpm_fuente - s.bpm) >= 0.05:
        lista.append(f"tempo ajustado de {c.bpm_fuente:.1f} a {s.bpm:g} BPM")
    if c.version != "completa":
        lista.append(f"versión: {mz.VERSIONES.get(c.version, c.version)}")
    if c.desde > 0.05:
        lista.append(f"comienza en {reloj(c.desde)} de la canción")
    if c.tono:
        lista.append(f"tono {c.tono:+d} semitonos")
    if abs(c.ganancia_db) >= 0.05:
        lista.append(f"volumen {c.ganancia_db:+.1f} dB")
    if c.efecto != "ninguno":
        lista.append(f"efecto: {mz.EFECTOS.get(c.efecto, c.efecto)}")
    if c.fundido_entrada > 0.05:
        lista.append(f"fundido de entrada de {c.fundido_entrada:.1f} s")
    if c.fundido_salida > 0.05:
        lista.append(f"fundido de salida de {c.fundido_salida:.1f} s")
    return lista


def _tramo(c: Clip, s: Sesion) -> str:
    pista = s.pista(c.pista)
    return (f"Entra en {reloj(s.segundos(c.inicio))} y suena {reloj(c.duracion)}"
            + (f", en «{pista.nombre}»" if pista else ""))


def a_texto(s: Sesion, fichas: dict[str, Ficha]) -> str:
    temas, efectos = en_orden(s), en_orden(s, "efecto")
    lineas = ["LISTA DE TEMAS - DJ BETONERA", f"Fecha: {datetime.now():%d-%m-%Y %H:%M}",
              f"Tempo de la mezcla: {s.bpm:g} BPM", f"Duración de la mezcla: {reloj(s.duracion_segundos())}",
              f"Temas: {len(temas)}", ""]
    for i, c in enumerate(temas, 1):
        f = fichas.get(c.archivo) or Ficha(c.nombre)
        lineas += [f"{i}. {f.titulo}",
                   f"   Artista: {f.artista or 'sin información'}",
                   f"   Formato: {f.formato or '?'}   BPM: {f'{c.bpm_fuente:.1f}' if c.bpm_fuente else '?'}"
                   f"   Duración: {reloj(f.duracion) if f.duracion else '?'}",
                   f"   {_tramo(c, s)}",
                   f"   Cambios: {'; '.join(acciones(c, s)) or 'ninguno'}",
                   f"   Archivo: {c.archivo}", ""]
    if efectos:
        lineas.append("EFECTOS DE SONIDO")
        lineas += [f"- {c.nombre}: {_tramo(c, s)}" for c in efectos]
        lineas.append("")
    lineas += ["-" * 60,
               "Para volver a mezclar: en DJ Betonera, «Mezcla» > «Abrir mezcla o lista…» y elige este archivo.",
               "No cambies la línea que sigue: guarda el orden y los cambios de la mezcla.",
               f"{MARCA} {json.dumps(asdict(s), ensure_ascii=False)}", ""]
    return "\n".join(lineas)


def guardar(s: Sesion, fichas: dict[str, Ficha], ruta: Path | str) -> Path:
    ruta = Path(ruta)
    temporal = ruta.with_name(ruta.name + ".tmp")
    # con BOM: así el Bloc de notas y programas antiguos muestran bien las tildes
    temporal.write_text(a_texto(s, fichas), encoding="utf-8-sig")
    os.replace(temporal, ruta)
    return ruta


def abrir(ruta: Path | str) -> Sesion:
    """Lee la mezcla guardada en una lista de texto. ValueError si el archivo no es una lista válida."""
    for linea in reversed(Path(ruta).read_text(encoding="utf-8-sig").splitlines()):
        if linea.strip().startswith(MARCA):
            try:
                s = Sesion.desde_json(linea.strip()[len(MARCA):])
                valida = 20 <= float(s.bpm) <= 400 and all(s.pista(c.pista) for c in s.clips)
            except (AttributeError, KeyError, TypeError, ValueError) as e:
                raise ValueError("La lista está incompleta o fue modificada.") from e
            if not valida or not s.pistas:
                raise ValueError("La lista está incompleta o fue modificada.")
            return s
    raise ValueError("Ese archivo de texto no es una lista de DJ Betonera.")


def reubicar(s: Sesion, carpetas: list[Path | str]) -> int:
    """Si una canción se movió (otro género, otro disco), la busca por su nombre en `carpetas`.
    Prefiere la que está en una carpeta del mismo nombre. Devuelve cuántos archivos encontró."""
    perdidos = {c.archivo for c in s.clips if not Path(c.archivo).is_file()}
    if not perdidos:
        return 0
    por_nombre: dict[str, list[Path]] = {}
    for carpeta in carpetas:
        if carpeta and Path(carpeta).is_dir():
            for p in Path(carpeta).rglob("*"):
                if p.suffix.lower() in EXTENSIONES_AUDIO:
                    por_nombre.setdefault(p.name.lower(), []).append(p)
    nuevos: dict[str, str] = {}
    for archivo in perdidos:
        ruta = Path(archivo)
        opciones = por_nombre.get(ruta.name.lower(), [])
        iguales = [p for p in opciones if p.parent.name.lower() == ruta.parent.name.lower()]
        if iguales or len(opciones) == 1:  # con varias candidatas distintas no se adivina
            nuevos[archivo] = str((iguales or opciones)[0])
    for c in s.clips:
        c.archivo = nuevos.get(c.archivo, c.archivo)
    return len(nuevos)
