"""Rutas y preferencias de la aplicación.

Todo lo que el usuario genera queda en una carpeta "DJ Betonera" fácil de
encontrar desde el Explorador o desde Audition/Mixxx.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

CARPETA_BASE_NOMBRE = "DJ Betonera"
GENEROS_INICIALES = ("Tropical", "Pop", "Tecno", "Disco", "Salsa", "Rancheras", "Otros")


def carpeta_recursos() -> Path:
    """Carpeta con los binarios y modelos incluidos en el instalador.

    En el ejecutable (PyInstaller) es la carpeta _internal; en desarrollo,
    la raíz del repositorio.
    """
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parents[2]


def carpeta_datos_app() -> Path:
    """Carpeta privada de la app (preferencias, modelos, diagnóstico)."""
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    ruta = base / "DJBetonera"
    ruta.mkdir(parents=True, exist_ok=True)
    return ruta


def _unidad_con_mas_espacio() -> Path | None:
    """En Windows, el disco local fijo (no USB ni red) con más espacio libre que C:."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        import string

        mejor, libre_mejor = None, shutil.disk_usage("C:\\").free
        for letra in string.ascii_uppercase[3:]:  # D: en adelante
            raiz = f"{letra}:\\"
            if ctypes.windll.kernel32.GetDriveTypeW(raiz) != 3:  # 3 = DRIVE_FIXED
                continue
            libre = shutil.disk_usage(raiz).free
            if libre > libre_mejor:
                mejor, libre_mejor = Path(raiz), libre
        return mejor
    except (OSError, AttributeError):
        return None


def carpeta_musica() -> Path:
    """Carpeta base para la música.

    Si hay un segundo disco con más espacio (p. ej. E:), se usa ese para no
    llenar el disco del sistema; si no, la carpeta Música del usuario.
    """
    unidad = _unidad_con_mas_espacio()
    if unidad is not None:
        return unidad / CARPETA_BASE_NOMBRE
    return Path.home() / "Music" / CARPETA_BASE_NOMBRE


def buscar_binario(nombre: str) -> str | None:
    """Busca primero el binario incluido con la app y luego en el PATH."""
    exe = f"{nombre}.exe" if os.name == "nt" else nombre
    incluido = carpeta_recursos() / "bin" / exe
    if incluido.is_file():
        return str(incluido)
    return shutil.which(nombre)


def preparar_entorno() -> None:
    """Pone los binarios incluidos (ffmpeg, ffprobe, deno) al inicio del PATH.

    audio-separator y pydub llaman a "ffmpeg" por nombre, así que debe estar
    en el PATH aunque William no tenga FFmpeg instalado en Windows.
    """
    carpeta_bin = carpeta_recursos() / "bin"
    if carpeta_bin.is_dir():
        actual = os.environ.get("PATH", "")
        if str(carpeta_bin) not in actual.split(os.pathsep):
            os.environ["PATH"] = str(carpeta_bin) + os.pathsep + actual


def carpeta_modelos() -> Path:
    """Modelos de separación, en la carpeta privada de la app (siempre escribible).

    Los modelos incluidos en el instalador se copian ahí la primera vez; los
    que no vienen incluidos (p. ej. el de máxima calidad) se descargan ahí.
    """
    destino = carpeta_datos_app() / "modelos"
    destino.mkdir(parents=True, exist_ok=True)
    incluidos = carpeta_recursos() / "modelos"
    if incluidos.is_dir():
        for archivo in incluidos.iterdir():
            copia = destino / archivo.name
            if archivo.is_file() and (not copia.exists() or copia.stat().st_size != archivo.stat().st_size):
                try:
                    shutil.copy2(archivo, copia)
                except OSError:
                    pass
    return destino


@dataclass
class Preferencias:
    carpeta_descargas: str = field(default_factory=lambda: str(carpeta_musica() / "Descargas"))
    carpeta_separadas: str = field(default_factory=lambda: str(carpeta_musica() / "Pistas separadas"))
    formato_descarga: str = "original"
    genero: str = "Otros"
    modo_separacion: str = "voz_rapido"
    formato_pistas: str = "FLAC"
    carpeta_mezclas: str = field(default_factory=lambda: str(carpeta_musica() / "Mezclas"))
    formato_mezcla: str = "MP3"
    exportar_audition: bool = False
    final_apoteosico: bool = True
    escala_letra: float = 1.25
    tema: str = "oscuro"
    tutorial: bool = True
    buscar_actualizaciones: bool = True
    ultima_busqueda: float = 0.0
    bienvenida_vista: bool = False
    salida_audio: str = ""  # nombre de la salida elegida; "" = la predeterminada de Windows
    volumen: int = 80  # 0–100
    silencio: bool = False
    correo_recomendaciones: str = "ma.tobar.mi@gmail.com"  # a quién se envían las ideas e informes
    # música propia del PC que se ve en la biblioteca del editor (idea 4945effc)
    carpetas_biblioteca: list[str] = field(default_factory=list)
    canciones_biblioteca: list[str] = field(default_factory=list)

    @classmethod
    def ruta(cls) -> Path:
        return carpeta_datos_app() / "preferencias.json"

    @classmethod
    def cargar(cls) -> "Preferencias":
        try:
            datos = json.loads(cls.ruta().read_text(encoding="utf-8"))
            validos = {k: v for k, v in datos.items() if k in cls.__dataclass_fields__}
            prefs = cls(**validos)
        except (OSError, ValueError, TypeError):
            return cls()
        for campo in ("carpetas_biblioteca", "canciones_biblioteca"):  # un archivo editado a mano no rompe nada
            valor = getattr(prefs, campo)
            setattr(prefs, campo, [str(x) for x in valor if isinstance(x, str) and x] if isinstance(valor, list) else [])
        # 0.6.x guardaba el correo anterior de Matías (o vacío): pasar al actual
        if prefs.correo_recomendaciones.strip().lower() in ("", "matias.shen99@gmail.com"):
            prefs.correo_recomendaciones = cls.__dataclass_fields__["correo_recomendaciones"].default
        return prefs

    def guardar(self) -> None:
        try:
            self.ruta().write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass  # No poder guardar preferencias nunca debe romper la app.
