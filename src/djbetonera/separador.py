"""Separación de pistas (voz, batería, bajo, guitarra, piano…) con audio-separator.

audio-separator reúne los modelos de Ultimate Vocal Remover y Demucs v4 en una
sola librería mantenida (el repositorio original de Demucs quedó archivado en
2025). Todo corre en el computador, sin internet, una vez que los modelos
están descargados.

La separación se ejecuta en un PROCESO aparte para que:
- la interfaz nunca se congele,
- el botón "Cancelar" pueda detenerla de verdad,
- un error del modelo no cierre la aplicación.
"""

from __future__ import annotations

import multiprocessing as mp
import queue
import re
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import config

# Nombre de cada pista en español (claves según audio-separator).
NOMBRES_PISTAS = {
    "vocals": "Voz",
    "instrumental": "Música sin voz",
    "drums": "Batería",
    "bass": "Bajo",
    "guitar": "Guitarra",
    "piano": "Piano",
    "other": "Otros instrumentos",
}


@dataclass(frozen=True)
class Modo:
    clave: str
    nombre: str
    descripcion: str
    modelo: str
    pistas: tuple[str, ...]
    # Cantidad de barras de progreso que reporta el modelo (para un % total suave).
    pasos: int = 1
    relativo_cpu: float = 1.0  # tiempo aproximado relativo al modo rápido
    parametros: dict = field(default_factory=dict)


MODOS: dict[str, Modo] = {
    m.clave: m
    for m in (
        Modo(
            "voz_rapido",
            "Voz y música · rápido",
            "Separa la voz del resto de la canción. Ideal para karaoke o para usar la voz en otra mezcla.",
            "UVR-MDX-NET-Inst_HQ_3.onnx",
            ("vocals", "instrumental"),
        ),
        Modo(
            "voz_calidad",
            "Voz y música · máxima calidad (muy lento)",
            "El mejor modelo disponible para la voz. En computadores sencillos puede tardar 30 minutos o más por canción.",
            "model_bs_roformer_ep_317_sdr_12.9755.ckpt",
            ("vocals", "instrumental"),
            relativo_cpu=6.0,
        ),
        Modo(
            "banda_4",
            "Banda en 4 pistas",
            "Voz, batería, bajo y el resto de los instrumentos por separado.",
            "htdemucs.yaml",
            ("vocals", "drums", "bass", "other"),
            relativo_cpu=1.2,
            parametros={"demucs_params": {"segment_size": "Default", "shifts": 1, "overlap": 0.25,
                                          "segments_enabled": True}},
        ),
        Modo(
            "banda_6",
            "Banda en 6 instrumentos",
            "Voz, batería, bajo, guitarra, piano y otros. La guitarra y el piano son experimentales.",
            "htdemucs_6s.yaml",
            ("vocals", "drums", "bass", "guitar", "piano", "other"),
            relativo_cpu=1.2,
            parametros={"demucs_params": {"segment_size": "Default", "shifts": 1, "overlap": 0.25,
                                          "segments_enabled": True}},
        ),
    )
}

FORMATOS_PISTAS = ("FLAC", "WAV", "MP3")
EXTENSIONES_AUDIO = {".mp3", ".wav", ".flac", ".ogg", ".opus", ".m4a", ".aac", ".webm", ".wma", ".aiff", ".aif"}


@dataclass
class Avance:
    tipo: str  # "estado" | "progreso" | "listo" | "error"
    porcentaje: float | None = None
    mensaje: str = ""
    archivos: list[str] = field(default_factory=list)


class SeparacionCancelada(Exception):
    pass


class ErrorSeparacion(Exception):
    pass


def nombre_seguro(texto: str) -> str:
    texto = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", texto).strip(" .")
    return texto[:120] or "cancion"


def nombre_carpeta(stem: str) -> str:
    """Nombre corto para la carpeta de pistas de una canción. Windows no admite rutas de más
    de 260 caracteres, y los títulos de YouTube pueden ser muy largos."""
    return nombre_seguro(stem)[:60].strip(" .") or "cancion"


def carpeta_salida_para(archivo: Path, carpeta_base: Path) -> Path:
    return carpeta_base / nombre_carpeta(archivo.stem)


def nombres_salida(archivo: Path, modo: Modo) -> dict[str, str]:
    """Dentro de la carpeta de la canción, cada pista se llama solo «Voz», «Bajo», etc."""
    return {p: NOMBRES_PISTAS[p] for p in modo.pistas}


def clave_de_pista(stem: str) -> str | None:
    """«Voz» o «Mi canción - Voz» (nombre antiguo) → «vocals»."""
    por_nombre = {v: k for k, v in NOMBRES_PISTAS.items()}
    return por_nombre.get(stem) or por_nombre.get(stem.rsplit(" - ", 1)[-1])


# --------------------------------------------------------------------------
# Proceso hijo
# --------------------------------------------------------------------------

def _instalar_reporte_tqdm(cola: "mp.Queue", pasos: int) -> None:
    """Reemplaza tqdm por una versión que informa el avance a la interfaz.

    Debe llamarse ANTES de importar audio_separator, porque sus módulos hacen
    `from tqdm import tqdm` al importarse.
    """
    import tqdm as tqdm_mod

    original = tqdm_mod.tqdm
    estado = {"barras_completas": 0, "ultimo_envio": 0.0}

    class TqdmReporte(original):  # type: ignore[misc, valid-type]
        def __init__(self, *args, **kwargs):
            kwargs["disable"] = False
            kwargs.setdefault("file", open(_devnull(), "w"))  # noqa: SIM115
            super().__init__(*args, **kwargs)
            self._es_descarga = kwargs.get("unit") == "iB"

        def update(self, n=1):
            r = super().update(n)
            self._reportar()
            return r

        def _reportar(self, forzar: bool = False):
            ahora = time.monotonic()
            if not forzar and ahora - estado["ultimo_envio"] < 0.25:
                return
            estado["ultimo_envio"] = ahora
            frac = (self.n / self.total) if self.total else 0.0
            if self._es_descarga:
                cola.put(Avance("estado", frac * 100,
                                "Descargando el modelo de separación (solo la primera vez)…"))
                return
            total = (estado["barras_completas"] + min(frac, 1.0)) / max(pasos, 1)
            cola.put(Avance("progreso", min(total * 100, 99.0), "Separando pistas…"))

        def close(self):
            if not getattr(self, "_cerrada", False):
                self._cerrada = True
                if not self._es_descarga and self.total and self.n >= self.total:
                    estado["barras_completas"] += 1
            return super().close()

    tqdm_mod.tqdm = TqdmReporte  # type: ignore[assignment]
    try:  # algunos módulos usan tqdm.auto
        import tqdm.auto as tqdm_auto

        tqdm_auto.tqdm = TqdmReporte  # type: ignore[assignment]
    except ImportError:
        pass


def _devnull() -> str:
    import os

    return os.devnull


def _trabajo_separacion(cola: "mp.Queue", archivo: str, clave_modo: str, carpeta_salida: str,
                        formato: str, carpeta_modelos: str) -> None:
    modo = MODOS[clave_modo]
    config.preparar_entorno()
    try:
        _instalar_reporte_tqdm(cola, modo.pasos)
        cola.put(Avance("estado", None, "Cargando el modelo de separación…"))
        import logging

        from audio_separator.separator import Separator

        salida = Path(carpeta_salida)
        salida.mkdir(parents=True, exist_ok=True)
        sep = Separator(
            log_level=logging.WARNING,
            model_file_dir=carpeta_modelos,
            output_dir=str(salida),
            output_format=formato,
            output_bitrate="320k" if formato == "MP3" else None,
            **modo.parametros,
        )
        sep.load_model(model_filename=modo.modelo)
        cola.put(Avance("progreso", 0, "Separando pistas…"))
        nombres = nombres_salida(Path(archivo), modo)
        archivos = sep.separate(archivo, custom_output_names=nombres)
        rutas = [str(salida / Path(a).name) if not Path(a).is_absolute() else a for a in archivos]
        cola.put(Avance("listo", 100, "¡Separación terminada!", rutas))
    except MemoryError:
        cola.put(Avance("error", mensaje="El computador se quedó sin memoria. Cierra otros programas "
                                         "o prueba el modo «Voz y música · rápido»."))
    except Exception as e:  # noqa: BLE001 - todo error debe llegar a la interfaz
        detalle = "".join(traceback.format_exception_only(type(e), e)).strip()
        cola.put(Avance("error", mensaje=_traducir_error(detalle), archivos=[detalle]))


def _traducir_error(detalle: str) -> str:
    d = detalle.lower()
    if "no such file" in d or ("not found" in d and "model" not in d):
        return "No se encontró el archivo de la canción. ¿Lo moviste o lo borraste?"
    if "ffmpeg" in d:
        return "Falta el componente de audio (FFmpeg). Reinstala DJ Betonera."
    if any(c in d for c in ("connection", "urlopen", "timed out", "resolve", "proxy")):
        return ("No se pudo descargar el modelo de separación. Conéctate a internet "
                "la primera vez que uses este modo.")
    if "out of memory" in d or "cannot allocate" in d:
        return "El computador se quedó sin memoria. Prueba el modo «Voz y música · rápido»."
    if "no space left" in d:
        return "El disco está lleno. Libera espacio e inténtalo de nuevo."
    if ("invalid" in d and "audio" in d) or "decode" in d:
        return "No se pudo leer ese archivo de audio. Prueba con otro formato (MP3, WAV, FLAC)."
    return "No se pudo separar la canción. Inténtalo de nuevo o prueba otro modo."


# --------------------------------------------------------------------------
# API para la interfaz
# --------------------------------------------------------------------------

class TareaSeparacion:
    """Ejecuta una separación en un proceso aparte y entrega su avance."""

    def __init__(self, archivo: Path | str, clave_modo: str, carpeta_base: Path | str,
                 formato: str = "FLAC", carpeta_modelos: Path | str | None = None):
        self.archivo = Path(archivo)
        if not self.archivo.is_file():
            raise ErrorSeparacion("No se encontró el archivo de la canción.")
        if self.archivo.suffix.lower() not in EXTENSIONES_AUDIO:
            raise ErrorSeparacion("Ese archivo no parece ser de audio.")
        if clave_modo not in MODOS:
            raise ErrorSeparacion(f"Modo desconocido: {clave_modo}")
        if formato not in FORMATOS_PISTAS:
            raise ErrorSeparacion(f"Formato desconocido: {formato}")
        self.modo = MODOS[clave_modo]
        self.formato = formato
        self.carpeta_salida = carpeta_salida_para(self.archivo, Path(carpeta_base))
        self.carpeta_modelos = str(carpeta_modelos or config.carpeta_modelos())
        ctx = mp.get_context("spawn")  # igual en Windows y Linux; seguro con PyInstaller
        self._cola: mp.Queue = ctx.Queue()
        self._proceso = ctx.Process(
            target=_trabajo_separacion,
            args=(self._cola, str(self.archivo), clave_modo, str(self.carpeta_salida),
                  formato, self.carpeta_modelos),
            daemon=True,
        )
        self.terminada = False

    def iniciar(self) -> None:
        self._proceso.start()

    def leer_avances(self) -> list[Avance]:
        """Devuelve los avances pendientes sin bloquear (llamar periódicamente)."""
        avances: list[Avance] = []
        while True:
            try:
                av = self._cola.get_nowait()
            except queue.Empty:
                break
            avances.append(av)
            if av.tipo in ("listo", "error"):
                self.terminada = True
        if not self.terminada and not self._proceso.is_alive() and self._proceso.exitcode not in (None,):
            # El proceso murió sin avisar (p. ej. falta de memoria del sistema).
            try:
                avances.extend(self._vaciar_restante())
            finally:
                if not self.terminada:
                    self.terminada = True
                    avances.append(Avance("error", mensaje="La separación se detuvo inesperadamente. "
                                                           "Prueba el modo «Voz y música · rápido»."))
        return avances

    def _vaciar_restante(self) -> list[Avance]:
        resto = []
        while True:
            try:
                av = self._cola.get(timeout=0.2)
            except queue.Empty:
                return resto
            resto.append(av)
            if av.tipo in ("listo", "error"):
                self.terminada = True

    def cancelar(self) -> None:
        if self._proceso.is_alive():
            self._proceso.terminate()
            self._proceso.join(timeout=5)
        self.terminada = True

    def esperar(self, al_avanzar: Callable[[Avance], None] | None = None,
                intervalo: float = 0.2) -> Avance:
        """Uso sin interfaz (pruebas/consola): bloquea hasta terminar."""
        ultimo = Avance("estado")
        while True:
            for av in self.leer_avances():
                ultimo = av
                if al_avanzar:
                    al_avanzar(av)
            if self.terminada:
                self._proceso.join(timeout=5)
                return ultimo
            time.sleep(intervalo)
