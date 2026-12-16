"""Buscar, descargar e instalar versiones nuevas desde GitHub Releases.

Seguridad:
- Solo consulta la API pública de GitHub del repositorio configurado (HTTPS).
- Solo descarga instaladores publicados en ESE repositorio.
- Verifica la huella SHA-256 publicada junto al instalador antes de ejecutarlo;
  si no coincide, lo borra y no instala nada.
- No usa contraseñas ni tokens.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import __version__, config

REPOSITORIO = "matobarmi-ctrl/DJBetonera"
API = "https://api.github.com/repos/{repo}/releases/latest"
TIEMPO_ESPERA = 20


class ErrorActualizacion(Exception):
    """Error con un mensaje en español para el usuario."""


class Cancelado(Exception):
    pass


@dataclass
class VersionNueva:
    version: str
    notas: str
    url: str
    nombre_archivo: str
    tamano: int
    sha256: str | None
    url_sha256: str | None


def numero_version(texto: str) -> tuple[int, ...]:
    """'v0.3.10' → (0, 3, 10). Ignora sufijos como '-dev'."""
    partes = re.findall(r"\d+", texto.split("-")[0])
    return tuple(int(p) for p in partes[:4]) or (0,)


def es_mas_nueva(remota: str, actual: str = __version__) -> bool:
    return numero_version(remota) > numero_version(actual)


def _pedir(url: str, aceptar: str = "application/vnd.github+json"):
    req = urllib.request.Request(url, headers={"Accept": aceptar, "User-Agent": f"DJBetonera/{__version__}"})
    return urllib.request.urlopen(req, timeout=TIEMPO_ESPERA)  # noqa: S310 - solo https (validado)


def interpretar_release(datos: dict, repo: str = REPOSITORIO) -> VersionNueva | None:
    # GitHub no distingue mayúsculas en el nombre del repositorio (djbetonera = DJBetonera).
    prefijo = f"https://github.com/{repo}/releases/download/".lower()
    activos = datos.get("assets") or []
    exe = next((a for a in activos if a.get("name", "").lower().endswith(".exe")
                and a.get("browser_download_url", "").lower().startswith(prefijo)), None)
    if exe is None:
        return None
    huella = None
    digest = exe.get("digest") or ""
    if digest.startswith("sha256:"):
        huella = digest.split(":", 1)[1].lower()
    archivo_huella = next((a for a in activos if a.get("name") == exe["name"] + ".sha256"), None)
    return VersionNueva(
        version=(datos.get("tag_name") or "").lstrip("v"),
        notas=(datos.get("body") or "").strip(),
        url=exe["browser_download_url"],
        nombre_archivo=exe["name"],
        tamano=int(exe.get("size") or 0),
        sha256=huella,
        url_sha256=archivo_huella["browser_download_url"] if archivo_huella else None,
    )


def buscar(repo: str = REPOSITORIO) -> VersionNueva | None:
    """Devuelve la versión nueva si hay una; None si ya está al día."""
    try:
        with _pedir(API.format(repo=repo)) as r:
            datos = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise ErrorActualizacion("Todavía no hay versiones publicadas para descargar.") from e
        if e.code == 403:
            raise ErrorActualizacion("GitHub pidió esperar un rato. Inténtalo de nuevo más tarde.") from e
        raise ErrorActualizacion(f"GitHub respondió con un error ({e.code}).") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ErrorActualizacion("No se pudo conectar a internet para buscar actualizaciones.") from e
    info = interpretar_release(datos, repo)
    if info is None:
        raise ErrorActualizacion("La versión publicada no trae un instalador válido.")
    if not es_mas_nueva(info.version):
        return None
    return info


def _huella_publicada(info: VersionNueva) -> str:
    if info.sha256:
        return info.sha256
    if info.url_sha256:
        with _pedir(info.url_sha256, "application/octet-stream") as r:
            texto = r.read(4096).decode("utf-8", "replace")
        m = re.search(r"\b[0-9a-fA-F]{64}\b", texto)
        if m:
            return m.group(0).lower()
    raise ErrorActualizacion("La versión publicada no trae su huella de seguridad (SHA-256); no se instalará.")


def descargar(info: VersionNueva, al_avanzar: Callable[[int, int], None] | None = None,
              cancelar: threading.Event | None = None, carpeta: Path | None = None) -> Path:
    """Descarga el instalador y verifica su SHA-256. Devuelve la ruta del instalador."""
    esperada = _huella_publicada(info)
    carpeta = carpeta or (config.carpeta_datos_app() / "actualizaciones")
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / Path(info.nombre_archivo).name
    parcial = destino.with_suffix(destino.suffix + ".parcial")
    sha = hashlib.sha256()
    hecho = 0
    try:
        with _pedir(info.url, "application/octet-stream") as r, open(parcial, "wb") as f:
            total = int(r.headers.get("Content-Length") or info.tamano or 0)
            while True:
                if cancelar is not None and cancelar.is_set():
                    raise Cancelado()
                bloque = r.read(1024 * 256)
                if not bloque:
                    break
                f.write(bloque)
                sha.update(bloque)
                hecho += len(bloque)
                if al_avanzar:
                    al_avanzar(hecho, total)
    except Cancelado:
        parcial.unlink(missing_ok=True)
        raise
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        parcial.unlink(missing_ok=True)
        raise ErrorActualizacion("Se cortó la descarga. Revisa internet e inténtalo de nuevo.") from e
    if sha.hexdigest().lower() != esperada:
        parcial.unlink(missing_ok=True)
        raise ErrorActualizacion("El archivo descargado no pasó la verificación de seguridad y se borró. "
                                 "Inténtalo de nuevo más tarde.")
    destino.unlink(missing_ok=True)
    parcial.rename(destino)
    return destino


def puede_instalar() -> bool:
    """Solo la versión instalada (el .exe) se puede actualizar sola."""
    return bool(getattr(sys, "frozen", False)) and os.name == "nt"


def instalar(instalador: Path) -> None:
    """Lanza el instalador en modo silencioso; la app debe cerrarse justo después.
    El instalador cierra DJ Betonera si sigue abierta y la vuelve a abrir al terminar."""
    banderas = 0x00000008 | 0x00000200 if os.name == "nt" else 0  # DETACHED_PROCESS | NEW_PROCESS_GROUP
    subprocess.Popen([str(instalador), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"],  # noqa: S603
                     creationflags=banderas, close_fds=True)


def limpiar_descargas_viejas() -> None:
    carpeta = config.carpeta_datos_app() / "actualizaciones"
    if carpeta.is_dir():
        for p in carpeta.iterdir():
            try:
                p.unlink()
            except OSError:
                pass
