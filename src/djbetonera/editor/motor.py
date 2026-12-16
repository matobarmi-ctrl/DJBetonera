"""Motor de audio del editor: prepara las fuentes, mezcla en tiempo real y exporta.

- Cada canción se ajusta UNA vez al tempo base (Rubber Band R2) y se guarda en
  caché en disco (.npy). Se lee con mmap, así 10 canciones no llenan la RAM.
- Los clips con efecto (eco, reverb, radio) se procesan una vez y quedan en
  memoria; mientras se procesan, suenan sin efecto.
- `mezclar_bloque` suma los clips que suenan en un tramo: es lo único que corre
  en tiempo real, y es barato (sumas y multiplicaciones de numpy).
"""

from __future__ import annotations

import hashlib
import threading
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Callable

import numpy as np

from .. import audio, config
from .. import mezclador as mz
from ..audio import SR
from .sesion import Clip, Sesion

PICOS_POR = 512  # muestras por punto de la onda dibujada


def _hash(*partes) -> str:
    return hashlib.sha1("|".join(str(p) for p in partes).encode("utf-8")).hexdigest()[:20]  # noqa: S324


def carpeta_cache() -> Path:
    ruta = config.carpeta_datos_app() / "cache_audio"
    ruta.mkdir(parents=True, exist_ok=True)
    return ruta


def limpiar_cache(maximo_gb: float = 8.0) -> None:
    """Borra los archivos de caché más antiguos si se pasa del máximo."""
    archivos = sorted(carpeta_cache().glob("*.npy"), key=lambda p: p.stat().st_atime)
    total = sum(p.stat().st_size for p in archivos)
    while archivos and total > maximo_gb * 1024 ** 3:
        p = archivos.pop(0)
        total -= p.stat().st_size
        p.unlink(missing_ok=True)


@dataclass
class Entrada:
    """Un clip listo para sonar (todo en muestras)."""
    inicio: int
    largo: int
    fuente: np.ndarray
    desde: int
    ganancia: float
    fundido_entrada: int
    fundido_salida: int


class Motor:
    def __init__(self):
        self._fuentes: dict[str, np.ndarray] = {}
        self._picos: dict[str, np.ndarray] = {}
        self._procesados: dict[str, np.ndarray] = {}
        self._candado = threading.Lock()

    # ------------------------------------------------------------ claves
    @staticmethod
    def clave_fuente(c: Clip, bpm: float) -> str:
        try:
            mtime = int(Path(c.archivo).stat().st_mtime)
        except OSError:
            mtime = 0
        if c.tipo == "cancion":
            return _hash("cancion", c.archivo, mtime, c.version, round(c.bpm_fuente or 0, 3),
                         round(c.primer_compas, 4), round(bpm, 3))
        return _hash("efecto", c.archivo, mtime)

    @staticmethod
    def clave_procesado(c: Clip, bpm: float) -> str:
        return _hash(Motor.clave_fuente(c, bpm), c.efecto, round(c.desde, 4), round(c.duracion, 4), round(bpm, 3))

    # ----------------------------------------------------------- fuentes
    def lista(self, c: Clip, bpm: float) -> bool:
        return self.clave_fuente(c, bpm) in self._fuentes

    def fuente(self, c: Clip, bpm: float) -> np.ndarray | None:
        return self._fuentes.get(self.clave_fuente(c, bpm))

    def picos(self, c: Clip, bpm: float) -> np.ndarray | None:
        return self._picos.get(self.clave_fuente(c, bpm))

    def preparar(self, c: Clip, bpm: float, carpeta_separadas: str = "") -> np.ndarray:
        """Carga (y si es canción, ajusta al tempo) la fuente del clip. Puede tardar: llamar
        desde un hilo de trabajo, nunca desde la interfaz."""
        clave = self.clave_fuente(c, bpm)
        if clave in self._fuentes:
            return self._fuentes[clave]
        ruta = carpeta_cache() / f"{clave}.npy"
        ruta_picos = carpeta_cache() / f"{clave}.picos.npy"
        if ruta.exists() and ruta_picos.exists():
            try:
                datos = np.load(ruta, mmap_mode="r")
                picos = np.load(ruta_picos)
            except (OSError, ValueError):
                datos = None
            if datos is not None:
                with self._candado:
                    self._fuentes[clave], self._picos[clave] = datos, picos
                return datos

        if c.tipo == "cancion":
            elemento = SimpleNamespace(archivo=c.archivo, version=c.version, nombre=c.nombre)
            original = mz.cargar_version(elemento, carpeta_separadas)
            a = int(round(c.primer_compas * SR))
            tramo = original[:, a:]
            datos = mz.ajustar_tempo(tramo, c.bpm_fuente or bpm, bpm)
            datos = mz.nivelar(np.ascontiguousarray(datos, dtype=np.float32))
        else:
            datos = audio.cargar(c.archivo)
        datos = np.ascontiguousarray(datos, dtype=np.float32)
        picos = calcular_picos(datos)
        try:
            np.save(ruta, datos)
            np.save(ruta_picos, picos)
            datos = np.load(ruta, mmap_mode="r")
        except OSError:
            pass  # sin disco para caché: se queda en memoria
        with self._candado:
            self._fuentes[clave], self._picos[clave] = datos, picos
        return datos

    def procesado(self, c: Clip, bpm: float) -> np.ndarray | None:
        if c.efecto == "ninguno":
            return None
        return self._procesados.get(self.clave_procesado(c, bpm))

    def preparar_efecto(self, c: Clip, bpm: float) -> None:
        if c.efecto == "ninguno":
            return
        clave = self.clave_procesado(c, bpm)
        if clave in self._procesados:
            return
        fuente = self.fuente(c, bpm)
        if fuente is None:
            return
        a = int(round(c.desde * SR))
        b = a + int(round(c.duracion * SR))
        tramo = np.ascontiguousarray(fuente[:, a:b], dtype=np.float32)
        procesado = mz.aplicar_efecto(tramo, c.efecto, bpm).astype(np.float32)
        with self._candado:
            self._procesados[clave] = procesado
            if len(self._procesados) > 40:  # no acumular memoria sin límite
                self._procesados.pop(next(iter(self._procesados)))

    def duracion_fuente(self, c: Clip, bpm: float) -> float | None:
        f = self.fuente(c, bpm)
        return None if f is None else f.shape[1] / SR

    # ------------------------------------------------------------ mezcla
    def entradas(self, s: Sesion) -> list[Entrada]:
        """Foto de la sesión lista para mezclar. Los clips aún no preparados se omiten."""
        audibles = s.pistas_audibles()
        vol = {p.id: 10 ** (p.volumen_db / 20) for p in s.pistas}
        resultado = []
        for c in s.clips:
            if c.pista not in audibles:
                continue
            procesado = self.procesado(c, s.bpm)
            fuente = procesado if procesado is not None else self.fuente(c, s.bpm)
            if fuente is None:
                continue
            desde = 0 if procesado is not None else int(round(c.desde * SR))
            largo = min(int(round(c.duracion * SR)), max(0, fuente.shape[1] - desde))
            if largo <= 0:
                continue
            resultado.append(Entrada(
                inicio=int(round(s.segundos(c.inicio) * SR)), largo=largo, fuente=fuente, desde=desde,
                ganancia=vol.get(c.pista, 1.0) * 10 ** (c.ganancia_db / 20),
                fundido_entrada=min(largo, int(c.fundido_entrada * SR)),
                fundido_salida=min(largo, int(c.fundido_salida * SR))))
        return resultado


def calcular_picos(datos: np.ndarray) -> np.ndarray:
    """Máximo absoluto por bloque (mono), para dibujar la onda rápido."""
    mono = np.abs(datos).max(axis=0)
    n = len(mono) // PICOS_POR
    if n == 0:
        return np.array([float(mono.max()) if len(mono) else 0.0], np.float32)
    return mono[: n * PICOS_POR].reshape(n, PICOS_POR).max(axis=1).astype(np.float32)


def mezclar_bloque(entradas: list[Entrada], pos: int, n: int) -> np.ndarray:
    """Suma todos los clips que suenan entre `pos` y `pos + n` (muestras)."""
    salida = np.zeros((2, n), np.float32)
    fin = pos + n
    for e in entradas:
        a = max(pos, e.inicio)
        b = min(fin, e.inicio + e.largo)
        if b <= a:
            continue
        rel = np.arange(a - e.inicio, b - e.inicio)
        tramo = e.fuente[:, e.desde + rel[0]: e.desde + rel[-1] + 1]
        if tramo.shape[1] != len(rel):
            continue
        env = np.full(len(rel), e.ganancia, np.float32)
        if e.fundido_entrada > 0:
            m = rel < e.fundido_entrada
            env[m] *= np.sin(rel[m] / e.fundido_entrada * np.pi / 2)
        if e.fundido_salida > 0:
            restante = e.largo - rel
            m = restante < e.fundido_salida
            env[m] *= np.sin(np.clip(restante[m], 0, None) / e.fundido_salida * np.pi / 2)
        salida[:, a - pos:b - pos] += tramo * env
    return salida


def exportar(s: Sesion, motor: Motor, ruta: Path | str, formato: str,
             avisar: Callable[[float, str], None] | None = None) -> Path:
    avisar = avisar or (lambda p, m: None)
    entradas = motor.entradas(s)
    if not entradas:
        raise ValueError("No hay nada que exportar: agrega clips a las pistas.")
    total = max(e.inicio + e.largo for e in entradas) + int(0.5 * SR)
    mezcla = np.zeros((2, total), np.float32)
    bloque = SR * 10
    for pos in range(0, total, bloque):
        n = min(bloque, total - pos)
        mezcla[:, pos:pos + n] = mezclar_bloque(entradas, pos, n)
        avisar(80 * (pos + n) / total, "Mezclando…")
    avisar(85, "Masterizando (nivel y limitador)…")
    mezcla = mz.masterizar(mezcla)
    avisar(95, "Guardando…")
    return audio.guardar(mezcla, ruta, formato)
