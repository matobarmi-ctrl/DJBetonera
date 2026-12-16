"""Descarga de audio con yt-dlp, en la mejor calidad disponible.

Principios:
- Se baja el mejor flujo de audio que ofrece el sitio y, en modo "original",
  NO se vuelve a comprimir: así no se pierde calidad (cosa que sí ocurre al
  convertir a MP3 como hacen muchos descargadores).
- Sin anuncios ni páginas de terceros: yt-dlp habla directo con el sitio.
- Desde fines de 2025 YouTube exige un runtime de JavaScript (Deno) para
  resolver sus desafíos; la app lo incluye en la carpeta bin/.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

from . import config

FORMATOS = {
    "original": {
        "nombre": "Calidad original (recomendado)",
        "detalle": "Guarda el audio tal como viene, sin volver a comprimirlo. Máxima calidad posible.",
    },
    "flac": {
        "nombre": "FLAC (sin pérdida, archivo más grande)",
        "detalle": "Útil si tu programa de mezcla no abre el formato original. No pierde calidad.",
    },
    "mp3": {
        "nombre": "MP3 320 kbps (máxima compatibilidad)",
        "detalle": "Funciona en cualquier reproductor, pero se recomprime y pierde un poco de calidad.",
    },
}


class DescargaCancelada(Exception):
    pass


class ErrorDescarga(Exception):
    """Error con un mensaje en español pensado para el usuario."""


@dataclass
class Progreso:
    fase: str  # "descargando" | "procesando" | "listo"
    porcentaje: float | None  # 0-100, None si no se sabe
    mensaje: str


def validar_enlace(texto: str) -> str:
    """Limpia y valida un enlace. Lanza ErrorDescarga si no sirve."""
    enlace = (texto or "").strip().strip('"').strip("'")
    if not enlace:
        raise ErrorDescarga("Primero pega el enlace de la canción.")
    if not re.match(r"^https?://", enlace, re.IGNORECASE):
        enlace = "https://" + enlace
    partes = urlparse(enlace)
    if partes.scheme not in ("http", "https") or not partes.netloc or "." not in partes.netloc:
        raise ErrorDescarga("Eso no parece un enlace válido. Cópialo de nuevo desde el navegador.")
    return enlace


@dataclass
class Resultado:
    titulo: str
    canal: str
    duracion: float | None  # segundos
    url: str
    vistas: int | None = None

    def texto(self) -> str:
        dur = ""
        if self.duracion:
            h, resto = divmod(int(self.duracion), 3600)
            m, seg = divmod(resto, 60)
            dur = f"  ({h}:{m:02d}:{seg:02d})" if h else f"  ({m}:{seg:02d})"
        canal = f"  —  {self.canal}" if self.canal else ""
        return f"{self.titulo}{canal}{dur}"


def es_enlace(texto: str) -> bool:
    """¿Lo escrito es un enlace (y no el nombre de una canción para buscar)?"""
    t = (texto or "").strip().strip('"').strip("'")
    if re.match(r"^https?://", t, re.IGNORECASE):
        return True
    return " " not in t and bool(re.match(r"^[\w-]+(\.[\w-]+)+(/\S*)?$", t))


def interpretar_busqueda(info: dict) -> list[Resultado]:
    resultados = []
    for e in (info or {}).get("entries") or []:
        if not e:
            continue
        vid = e.get("id")
        url = e.get("webpage_url") or e.get("url") or ""
        if not url.startswith("http") and vid:
            url = f"https://www.youtube.com/watch?v={vid}"
        if not url.startswith("http"):
            continue
        if e.get("live_status") in ("is_live", "is_upcoming"):
            continue  # transmisiones en vivo: no se pueden descargar como canción
        resultados.append(Resultado(
            titulo=(e.get("title") or "Sin título").strip(),
            canal=(e.get("channel") or e.get("uploader") or "").strip(),
            duracion=e.get("duration"),
            url=url,
            vistas=e.get("view_count")))
    return resultados


def buscar(texto: str, cantidad: int = 12) -> list[Resultado]:
    """Busca en YouTube por nombre (sin descargar nada)."""
    import yt_dlp

    consulta = (texto or "").strip()
    if not consulta:
        raise ErrorDescarga("Escribe el nombre de la canción o del artista.")
    opciones = {"quiet": True, "no_warnings": True, "extract_flat": "in_playlist", "skip_download": True,
                "socket_timeout": 20, "remote_components": []}
    deno = config.buscar_binario("deno")
    if deno:
        opciones["js_runtimes"] = {"deno": {"path": deno}}
    try:
        with yt_dlp.YoutubeDL(opciones) as ydl:
            info = ydl.extract_info(f"ytsearch{cantidad}:{consulta}", download=False)
    except yt_dlp.utils.DownloadError as e:
        raise ErrorDescarga(_traducir_error(str(e))) from e
    except OSError as e:
        raise ErrorDescarga(_traducir_error(str(e))) from e
    return interpretar_busqueda(info)


def _traducir_error(mensaje: str) -> str:
    m = mensaje.lower()
    reglas = [
        (("private video", "video privado"), "Ese video es privado y no se puede descargar."),
        (("sign in to confirm your age", "age-restricted", "age restricted"),
         "Ese video tiene restricción de edad y YouTube no deja descargarlo sin iniciar sesión."),
        (("video unavailable", "no longer available", "has been removed"),
         "Ese video ya no está disponible."),
        (("not available in your country", "geo"), "Ese video no está disponible en Chile."),
        (("unsupported url",), "Ese sitio o enlace no es compatible."),
        (("javascript runtime", "js runtime", "n challenge", "signature"),
         "YouTube cambió algo y hay que actualizar el descargador. Usa 'Actualizar descargador' en Ayuda."),
        (("unable to download", "connection", "timed out", "network", "getaddrinfo", "proxy"),
         "No se pudo conectar. Revisa que haya internet e inténtalo de nuevo."),
        (("ffmpeg", "ffprobe"), "Falta el componente de audio (FFmpeg). Reinstala DJ Betonera."),
        (("no space left",), "El disco está lleno. Libera espacio e inténtalo de nuevo."),
    ]
    for claves, texto in reglas:
        if any(c in m for c in claves):
            return texto
    return "No se pudo descargar la canción. Revisa el enlace e inténtalo otra vez."


def construir_opciones(carpeta: Path, formato: str, hooks: list, pp_hooks: list,
                       permitir_lista: bool = False) -> dict:
    """Opciones de yt-dlp. Separado de `descargar` para poder probarlo."""
    if formato not in FORMATOS:
        raise ValueError(f"Formato desconocido: {formato}")

    postprocesadores: list[dict] = []
    if formato == "original":
        # Solo extrae el audio del contenedor; "best" = no recodificar.
        postprocesadores.append({"key": "FFmpegExtractAudio", "preferredcodec": "best"})
    elif formato == "flac":
        postprocesadores.append({"key": "FFmpegExtractAudio", "preferredcodec": "flac"})
    elif formato == "mp3":
        postprocesadores.append(
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "320"}
        )
    postprocesadores.append({"key": "FFmpegMetadata", "add_metadata": True})

    opciones: dict = {
        # Mejor audio disponible; si el sitio no separa audio, el mejor archivo completo.
        "format": "bestaudio/best",
        "outtmpl": str(carpeta / "%(title).90B.%(ext)s"),  # nombres cortos: Windows limita las rutas
        "windowsfilenames": True,
        "noplaylist": not permitir_lista,
        "overwrites": False,
        "continuedl": True,
        "retries": 5,
        "fragment_retries": 5,
        "socket_timeout": 30,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "progress_hooks": hooks,
        "postprocessor_hooks": pp_hooks,
        "postprocessors": postprocesadores,
        # Nunca ejecutar código descargado de internet: usamos el EJS incluido.
        "remote_components": [],
    }

    ffmpeg = config.buscar_binario("ffmpeg")
    if ffmpeg:
        opciones["ffmpeg_location"] = str(Path(ffmpeg).parent)
    deno = config.buscar_binario("deno")
    if deno:
        opciones["js_runtimes"] = {"deno": {"path": deno}}
    return opciones


def descargar(
    enlace: str,
    carpeta: Path | str,
    formato: str = "original",
    al_progresar: Callable[[Progreso], None] | None = None,
    cancelar: threading.Event | None = None,
    permitir_lista: bool = False,
) -> list[Path]:
    """Descarga el audio del enlace y devuelve las rutas de los archivos finales."""
    import yt_dlp  # import diferido: acelera el arranque de la interfaz

    enlace = validar_enlace(enlace)
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    avisar = al_progresar or (lambda p: None)
    finales: list[Path] = []

    def hook_descarga(d: dict) -> None:
        if cancelar is not None and cancelar.is_set():
            raise DescargaCancelada()
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            hecho = d.get("downloaded_bytes") or 0
            pct = (hecho / total * 100) if total else None
            titulo = (d.get("info_dict") or {}).get("title", "")
            avisar(Progreso("descargando", pct, f"Descargando: {titulo}" if titulo else "Descargando…"))
        elif d.get("status") == "finished":
            avisar(Progreso("procesando", None, "Preparando el archivo de audio…"))

    def hook_post(d: dict) -> None:
        if cancelar is not None and cancelar.is_set():
            raise DescargaCancelada()
        if d.get("status") == "finished":
            ruta = (d.get("info_dict") or {}).get("filepath")
            if ruta and d.get("postprocessor") in ("MoveFiles", "FFmpegMetadata"):
                p = Path(ruta)
                if p not in finales:
                    finales.append(p)

    opciones = construir_opciones(carpeta, formato, [hook_descarga], [hook_post], permitir_lista)
    try:
        with yt_dlp.YoutubeDL(opciones) as ydl:
            info = ydl.extract_info(enlace, download=True)
    except DescargaCancelada:
        raise
    except yt_dlp.utils.DownloadError as e:
        if isinstance(getattr(e, "exc_info", (None, None))[1], DescargaCancelada):
            raise DescargaCancelada() from e
        raise ErrorDescarga(_traducir_error(str(e))) from e
    except OSError as e:
        raise ErrorDescarga(_traducir_error(str(e))) from e

    # Respaldo: si los hooks no entregaron la ruta, usar la que informa yt-dlp.
    if not finales and info:
        entradas = info.get("entries") or [info]
        for ent in entradas:
            for req in (ent or {}).get("requested_downloads") or []:
                ruta = req.get("filepath")
                if ruta:
                    finales.append(Path(ruta))
    existentes = [p for p in dict.fromkeys(finales) if p.exists()]
    if not existentes:
        raise ErrorDescarga("La descarga terminó pero no se encontró el archivo. Inténtalo otra vez.")
    avisar(Progreso("listo", 100, "¡Listo!"))
    return existentes
