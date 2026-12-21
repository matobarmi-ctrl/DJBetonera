"""Lista de canciones de una mezcla: datos de cada tema, exportar a texto/CSV y volver a abrirla.

Idea 879cd73b de William: ver en una ventana del mezclador título, artista, formato, BPM y
duración de cada tema; guardar la lista con el orden y lo que se le hizo a cada tema; bajarla
como archivo de texto, y desde esa lista volver a cargar la música para mezclar.

El archivo de texto se lee bien a simple vista y, al final, lleva un bloque de datos que
DJ Betonera usa para reabrir la mezcla exactamente igual (orden, tempo, cortes, efectos).
"""

from __future__ import annotations

import csv
import io
import json
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .audio import _SIN_VENTANA, _ffprobe
from .editor.sesion import Clip, Sesion

MARCA_DATOS = "=== DATOS PARA VOLVER A ABRIR ESTA LISTA EN DJ BETONERA (no modificar) ==="
EXTENSIONES_LISTA = (".txt", ".csv", ".djbsesion")


@dataclass
class InfoArchivo:
    titulo: str
    artista: str
    formato: str  # MP3, FLAC, WAV…
    calidad: str  # «320 kbps», «44,1 kHz · 16 bits»
    duracion: float  # segundos, del archivo original


_cache: dict[tuple[str, float], InfoArchivo] = {}


def _desde_nombre(stem: str) -> tuple[str, str]:
    """«Artista - Título (Video Oficial)» → (título, artista)."""
    limpio = re.sub(r"\s*[\(\[][^)\]]*(oficial|official|video|audio|lyric|letra|hd|4k)[^)\]]*[\)\]]", "",
                    stem, flags=re.IGNORECASE).strip()
    for sep in (" - ", " – ", " — ", " | "):
        if sep in limpio:
            artista, titulo = limpio.split(sep, 1)
            return titulo.strip() or stem, artista.strip()
    return limpio or stem, ""


def info_archivo(ruta: str | Path) -> InfoArchivo:
    """Lee título, artista, formato y duración (sin decodificar el audio). Se recuerda por archivo."""
    ruta = Path(ruta)
    try:
        clave = (str(ruta), ruta.stat().st_mtime)
    except OSError:
        titulo, artista = _desde_nombre(ruta.stem)
        return InfoArchivo(titulo, artista, ruta.suffix.lstrip(".").upper() or "?", "archivo no encontrado", 0.0)
    if clave in _cache:
        return _cache[clave]
    datos: dict = {}
    sonda = _ffprobe()
    if sonda:
        try:
            r = subprocess.run([sonda, "-v", "error", "-print_format", "json", "-show_format", "-show_streams",  # noqa: S603
                                "-select_streams", "a:0", str(ruta)], capture_output=True, timeout=20,
                               creationflags=_SIN_VENTANA)
            datos = json.loads(r.stdout.decode("utf-8", "replace") or "{}")
        except (OSError, ValueError, subprocess.SubprocessError):
            datos = {}
    fmt = datos.get("format", {}) or {}
    pista = (datos.get("streams") or [{}])[0]
    etiquetas = {k.lower(): v for k, v in {**(pista.get("tags") or {}), **(fmt.get("tags") or {})}.items()}
    titulo_n, artista_n = _desde_nombre(ruta.stem)
    titulo = (etiquetas.get("title") or "").strip() or titulo_n
    artista = (etiquetas.get("artist") or etiquetas.get("album_artist") or "").strip() or artista_n
    codec = (pista.get("codec_name") or "").lower()
    nombres = {"mp3": "MP3", "flac": "FLAC", "opus": "Opus", "vorbis": "OGG", "aac": "AAC", "alac": "ALAC"}
    formato = nombres.get(codec) or ("WAV" if codec.startswith("pcm") else ruta.suffix.lstrip(".").upper())
    try:
        duracion = float(fmt.get("duration") or pista.get("duration") or 0.0)
    except ValueError:
        duracion = 0.0
    partes = []
    try:
        if formato in ("MP3", "AAC", "Opus", "OGG") and (pista.get("bit_rate") or fmt.get("bit_rate")):
            partes.append(f"{round(int(pista.get('bit_rate') or fmt.get('bit_rate')) / 1000)} kbps")
        if pista.get("sample_rate"):
            partes.append(f"{int(pista['sample_rate']) / 1000:g} kHz".replace(".", ","))
        bits = pista.get("bits_per_raw_sample") or pista.get("bits_per_sample")
        if bits and int(bits) > 0 and formato not in ("MP3", "AAC", "Opus", "OGG"):
            partes.append(f"{bits} bits")
    except (TypeError, ValueError):
        pass
    info = InfoArchivo(titulo, artista, formato or "?", " · ".join(partes), duracion)
    _cache[clave] = info
    return info


def info_recordada(ruta: str | Path) -> InfoArchivo | None:
    """La info si ya se leyó (sin tocar el disco más que para la fecha del archivo)."""
    try:
        return _cache.get((str(ruta), Path(ruta).stat().st_mtime))
    except OSError:
        return None


# ---------------------------------------------------------------------------
def mmss(segundos: float) -> str:
    segundos = max(0.0, segundos)
    m, s = divmod(int(round(segundos)), 60)
    return f"{m // 60}:{m % 60:02d}:{s:02d}" if m >= 60 else f"{m}:{s:02d}"


def cambios(c: Clip, s: Sesion) -> list[str]:
    from . import mezclador as mz

    lista = []
    if c.tipo == "cancion" and c.bpm_fuente and abs(c.bpm_fuente - s.bpm) >= 0.05:
        lista.append(f"tempo {c.bpm_fuente:.1f}→{s.bpm:g} BPM")
    if c.tono:
        lista.append(f"tono {c.tono:+d} semitonos")
    if c.version != "completa":
        lista.append(mz.VERSIONES.get(c.version, c.version).split(" (")[0].lower())
    if c.efecto != "ninguno":
        lista.append("efecto " + mz.EFECTOS.get(c.efecto, c.efecto).split(" (")[0].lower())
    if abs(c.ganancia_db) >= 0.05:
        lista.append(f"volumen {c.ganancia_db:+.1f} dB")
    if c.fundido_entrada > 0.05:
        lista.append(f"entrada suave {c.fundido_entrada:.1f} s")
    if c.fundido_salida > 0.05:
        lista.append(f"salida suave {c.fundido_salida:.1f} s")
    if c.desde > 0.05:
        lista.append(f"empieza en {mmss(c.desde)}")
    return lista


@dataclass
class Fila:
    numero: int
    clip_id: int
    tipo: str
    titulo: str
    artista: str
    formato: str
    calidad: str
    bpm_original: float | None
    bpm_mezcla: float
    duracion_original: float
    duracion_en_mezcla: float
    entra: float  # segundos dentro de la mezcla
    compas: int
    pista: str
    cambios: str
    archivo: str


def filas(s: Sesion, leer_info: bool = True) -> list[Fila]:
    """Una fila por clip, en el orden en que suenan (y por pista si empiezan juntos)."""
    orden_pista = {p.id: i for i, p in enumerate(s.pistas)}
    clips = sorted(s.clips, key=lambda c: (round(c.inicio, 3), orden_pista.get(c.pista, 99), c.id))
    resultado = []
    for n, c in enumerate(clips, 1):
        info = info_archivo(c.archivo) if leer_info else info_recordada(c.archivo)
        if info is None:
            titulo, artista = _desde_nombre(Path(c.archivo).stem)
            info = InfoArchivo(titulo, artista, Path(c.archivo).suffix.lstrip(".").upper(), "", 0.0)
        pista = s.pista(c.pista)
        resultado.append(Fila(
            numero=n, clip_id=c.id, tipo=c.tipo, titulo=info.titulo if c.nombre == Path(c.archivo).stem else c.nombre,
            artista=info.artista, formato=info.formato, calidad=info.calidad,
            bpm_original=c.bpm_fuente if c.tipo == "cancion" else None, bpm_mezcla=s.bpm,
            duracion_original=info.duracion, duracion_en_mezcla=c.duracion, entra=s.segundos(c.inicio),
            compas=int(c.inicio // 4) + 1, pista=pista.nombre if pista else "?",
            cambios=", ".join(cambios(c, s)) or "sin cambios", archivo=c.archivo))
    return resultado


# ---------------------------------------------------------------------------
COLUMNAS = ["N.º", "Entra en", "Compás", "Pista", "Título", "Artista", "Formato", "Calidad", "BPM original",
            "BPM en la mezcla", "Duración original", "Suena en la mezcla", "Cambios aplicados", "Archivo"]


def _valores(f: Fila) -> list[str]:
    return [str(f.numero), mmss(f.entra), str(f.compas), f.pista, f.titulo, f.artista or "—", f.formato,
            f.calidad or "—", f"{f.bpm_original:.1f}" if f.bpm_original else "—", f"{f.bpm_mezcla:g}",
            mmss(f.duracion_original) if f.duracion_original else "—", mmss(f.duracion_en_mezcla), f.cambios,
            f.archivo]


def texto(s: Sesion, nombre: str = "") -> str:
    fs = filas(s)
    total = s.duracion_segundos()
    lineas = [f"DJ BETONERA — LISTA DE LA MEZCLA{(': ' + nombre) if nombre else ''}",
              f"Creada: {datetime.now():%d-%m-%Y %H:%M}   ·   Tempo base: {s.bpm:g} BPM   ·   "
              f"Duración total: {mmss(total)}   ·   {len(fs)} temas", ""]
    for f in fs:
        lineas.append(f"{f.numero:>2}. [{mmss(f.entra)} · compás {f.compas} · {f.pista}]  {f.titulo}"
                      + (f" — {f.artista}" if f.artista else ""))
        bpm = f"BPM {f.bpm_original:.1f} → {f.bpm_mezcla:g}" if f.bpm_original else "efecto de sonido"
        detalle = f"{f.formato}" + (f" ({f.calidad})" if f.calidad else "")
        dur = mmss(f.duracion_original) if f.duracion_original else "?"
        lineas.append(f"    {detalle} · {bpm} · dura {dur}, suena {mmss(f.duracion_en_mezcla)}")
        lineas.append(f"    Cambios: {f.cambios}")
        lineas.append(f"    Archivo: {f.archivo}")
        lineas.append("")
    lineas += ["", MARCA_DATOS, s.a_json(), ""]
    return "\n".join(lineas)


def csv_texto(s: Sesion) -> str:
    salida = io.StringIO()
    w = csv.writer(salida, delimiter=";")  # «;» es lo que Excel en español abre en columnas
    w.writerow(COLUMNAS)
    for f in filas(s):
        w.writerow(_valores(f))
    return salida.getvalue()


def guardar(s: Sesion, ruta: str | Path, nombre: str = "") -> Path:
    ruta = Path(ruta)
    if ruta.suffix.lower() == ".csv":
        ruta.write_text(csv_texto(s), encoding="utf-8-sig")  # con BOM: Excel lee bien los acentos
    else:
        ruta.write_text(texto(s, nombre), encoding="utf-8")
    return ruta


def leer(ruta: str | Path) -> Sesion | list[str]:
    """Abre una lista. Devuelve la mezcla exacta (si el archivo trae los datos de DJ Betonera)
    o, si no, la lista de archivos de audio que menciona, en orden, para agregarlos uno tras otro."""
    from .editor.sesion import Sesion as _S

    ruta = Path(ruta)
    if ruta.suffix.lower() == ".djbsesion":
        return _S.abrir(ruta)
    contenido = ruta.read_text(encoding="utf-8-sig", errors="replace")
    if MARCA_DATOS in contenido:
        bloque = contenido.split(MARCA_DATOS, 1)[1].strip().splitlines()
        if bloque:
            try:
                return _S.desde_json(bloque[0])
            except (ValueError, TypeError, KeyError):
                pass  # dañado: leer los archivos que nombra
    archivos: list[str] = []
    if ruta.suffix.lower() == ".csv":
        filas_csv = list(csv.reader(io.StringIO(contenido), delimiter=";"))
        if filas_csv:
            cab = [c.strip().lower() for c in filas_csv[0]]
            col = cab.index("archivo") if "archivo" in cab else len(cab) - 1
            archivos = [f[col].strip() for f in filas_csv[1:] if len(f) > col and f[col].strip()]
    else:
        for linea in contenido.splitlines():
            linea = linea.strip()
            if linea.lower().startswith("archivo:"):
                linea = linea.split(":", 1)[1].strip()
            if linea and Path(linea).suffix.lower() in (".mp3", ".flac", ".wav", ".m4a", ".ogg", ".opus", ".aac"):
                archivos.append(linea)
    return archivos
