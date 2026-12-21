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
import time
from collections import OrderedDict
from dataclasses import dataclass
import os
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


def limpiar_cache(maximo_gb: float = 6.0) -> None:
    """Borra los archivos de caché menos usados si se pasa del máximo.

    Se llama al iniciar, ANTES de abrir ninguno: en Windows no se puede borrar un
    archivo que está mapeado en memoria. Igual se ignora cualquier archivo en uso."""
    try:
        archivos = []
        for p in carpeta_cache().glob("*.npy"):
            try:
                st = p.stat()
                archivos.append((max(st.st_atime, st.st_mtime), st.st_size, p))
            except OSError:
                continue
        archivos.sort()
        total = sum(t for _, t, _ in archivos)
        limite = maximo_gb * 1024 ** 3
        for _, tamano, p in archivos:
            if total <= limite:
                break
            try:
                p.unlink()
                total -= tamano
            except OSError:
                pass  # en uso u otro problema: se intentará la próxima vez
    except OSError:
        pass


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


MAX_PROCESADOS_BYTES = 700 * 1024 * 1024  # clips con efecto guardados en RAM (8 GB en el PC de William)


class Motor:
    def __init__(self, limpiar: bool = True):
        if limpiar:
            limpiar_cache()
        self._fuentes: dict[str, np.ndarray] = {}
        self._picos: dict[str, np.ndarray] = {}
        self._procesados: "OrderedDict[str, np.ndarray]" = OrderedDict()
        self._candado = threading.Lock()
        self._claves: dict[tuple, tuple[float, str]] = {}  # caché corta de clave_fuente
        self.carpeta_separadas = ""
        # El trabajo pesado (ajustar al tempo, efectos) corre en un proceso aparte cuando hay
        # `servidor` (en la app); sin él (pruebas, o dentro del mismo proceso aparte), aquí mismo.
        self.servidor = None

    # ------------------------------------------------------------ claves
    VIGENCIA_CLAVE_S = 2.0

    def clave_fuente(self, c: Clip, bpm: float) -> str:
        return self._calcular_clave(c, bpm)

    def _clave_recordada(self, c: Clip, bpm: float) -> str:
        """Igual que `clave_fuente`, pero recordada unos segundos. Solo para DIBUJAR: la línea de tiempo
        la pide en cada repintado de cada clip y calcularla lee el disco (fecha del archivo y carpeta de
        pistas separadas), lo que en Windows, con antivirus, se nota al escuchar y al mover clips.
        Escuchar y exportar usan siempre la clave exacta."""
        datos = (c.tipo, c.archivo, c.version, round(c.bpm_fuente or 0, 3), round(c.primer_compas, 4),
                 round(bpm, 3), c.tono, self.carpeta_separadas)
        ahora = time.monotonic()
        guardada = self._claves.get(datos)
        if guardada is not None and ahora - guardada[0] < self.VIGENCIA_CLAVE_S:
            return guardada[1]
        clave = self._calcular_clave(c, bpm)
        if len(self._claves) > 2000:
            self._claves.clear()
        self._claves[datos] = (ahora, clave)
        return clave

    def olvidar_claves(self) -> None:
        """Tras separar o cambiar archivos: recalcular las claves ya."""
        self._claves.clear()

    def _calcular_clave(self, c: Clip, bpm: float) -> str:
        try:
            mtime = int(Path(c.archivo).stat().st_mtime)
        except OSError:
            mtime = 0
        if c.tipo == "cancion":
            pistas = ""
            if c.version != "completa" and self.carpeta_separadas:
                # si se vuelve a separar la canción, las pistas cambian y la caché debe notarlo
                encontradas = mz.pistas_separadas(c.archivo, self.carpeta_separadas)
                try:
                    pistas = ",".join(f"{k}:{int(p.stat().st_mtime)}" for k, p in sorted(encontradas.items()))
                except OSError:
                    pistas = "?"
            return _hash("cancion", c.archivo, mtime, c.version, round(c.bpm_fuente or 0, 3),
                         round(c.primer_compas, 4), round(bpm, 3), c.tono, pistas)
        return _hash("efecto", c.archivo, mtime, c.tono)

    def clave_procesado(self, c: Clip, bpm: float) -> str:
        return _hash(self.clave_fuente(c, bpm), c.efecto, round(c.desde, 4), round(c.duracion, 4), round(bpm, 3))

    # ----------------------------------------------------------- fuentes
    def lista(self, c: Clip, bpm: float) -> bool:
        return self._clave_recordada(c, bpm) in self._fuentes

    def fuente(self, c: Clip, bpm: float) -> np.ndarray | None:
        return self._fuentes.get(self.clave_fuente(c, bpm))

    def picos(self, c: Clip, bpm: float) -> np.ndarray | None:
        return self._picos.get(self._clave_recordada(c, bpm))

    def preparar(self, c: Clip, bpm: float, carpeta_separadas: str = "", avisar=None) -> np.ndarray:
        """Carga (y si es canción, ajusta al tempo) la fuente del clip. Puede tardar: llamar
        desde un hilo de trabajo, nunca desde la interfaz."""
        clave = self.clave_fuente(c, bpm)
        if clave in self._fuentes:
            return self._fuentes[clave]
        ruta = carpeta_cache() / f"{clave}.npy"
        ruta_picos = carpeta_cache() / f"{clave}.picos.npy"
        if ruta.exists() and ruta_picos.exists():
            datos = self._abrir_cache(ruta, ruta_picos, clave)
            if datos is not None:
                return datos

        if c.tipo == "cancion":
            # Por trozos y directo a disco: memoria fija aunque la canción dure una hora.
            elemento = SimpleNamespace(archivo=c.archivo, version=c.version, nombre=c.nombre)
            archivos = [str(a) for a in mz.archivos_version(elemento, carpeta_separadas or self.carpeta_separadas)]
            self.preparador(archivos, c.primer_compas, c.bpm_fuente or bpm, bpm, c.tono, str(ruta), avisar)
            datos = self._abrir_cache(ruta, ruta_picos, clave)
            if datos is None:
                raise OSError("No se pudo preparar la canción (¿disco lleno?).")
            return datos
        else:
            datos = audio.cargar(c.archivo)
            if c.tono:
                datos = mz.ajustar_tempo(datos, 1.0, 1.0, c.tono)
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

    def preparador(self, archivos, primer_compas, bpm_fuente, bpm, tono, ruta, avisar=None) -> int:
        if self.servidor is not None:
            from .servidor import PREPARAR

            return self.servidor.llamar(PREPARAR, archivos, primer_compas, bpm_fuente, bpm, tono, ruta,
                                        avisar=avisar)
        from .preparacion import preparar_a_disco

        return preparar_a_disco(archivos, primer_compas, bpm_fuente, bpm, tono, ruta, avisar)

    def _abrir_cache(self, ruta: Path, ruta_picos: Path, clave: str) -> np.ndarray | None:
        from .preparacion import leer_largo

        try:
            datos = np.load(ruta, mmap_mode="r")
            picos = np.load(ruta_picos)
        except (OSError, ValueError):
            return None
        largo = leer_largo(ruta)
        if largo is not None and largo < datos.shape[1]:
            datos = datos[:, :largo]  # vista: no copia nada
        with self._candado:
            self._fuentes[clave], self._picos[clave] = datos, picos
        return datos

    def procesado(self, c: Clip, bpm: float) -> np.ndarray | None:
        if c.efecto == "ninguno":
            return None
        clave = self.clave_procesado(c, bpm)
        datos = self._procesados.get(clave)
        if datos is not None:
            with self._candado:
                if clave in self._procesados:
                    self._procesados.move_to_end(clave)  # usado hace poco
        return datos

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
        ruta = carpeta_cache() / f"{clave}.fx.npy"
        procesado = None
        if ruta.exists():
            try:
                procesado = np.load(ruta, mmap_mode="r")
            except (OSError, ValueError):
                procesado = None
        if procesado is None:
            if self.servidor is not None:
                from .servidor import EFECTO

                ruta_fuente = carpeta_cache() / f"{self.clave_fuente(c, bpm)}.npy"
                self.servidor.llamar(EFECTO, str(ruta_fuente), int(fuente.shape[1]), a, b, c.efecto, bpm, str(ruta))
                procesado = np.load(ruta, mmap_mode="r")
            else:
                tramo = np.ascontiguousarray(fuente[:, a:b], dtype=np.float32)
                procesado = mz.aplicar_efecto(tramo, c.efecto, bpm).astype(np.float32)
                try:
                    np.save(ruta.with_name(ruta.stem + ".parcial.npy"), procesado)
                    os.replace(ruta.with_name(ruta.stem + ".parcial.npy"), ruta)
                except OSError:
                    pass
        with self._candado:
            self._procesados[clave] = procesado
            # límite por tamaño (no por cantidad): se descartan los menos usados
            while (sum(a.nbytes for a in self._procesados.values()) > MAX_PROCESADOS_BYTES
                   and len(self._procesados) > 1):
                self._procesados.popitem(last=False)

    def duracion_fuente(self, c: Clip, bpm: float) -> float | None:
        f = self.fuente(c, bpm)
        return None if f is None else f.shape[1] / SR

    # ------------------------------------------------------------ mezcla
    def entradas(self, s: Sesion, solo_pista: int | None = None) -> list[Entrada]:
        """Foto de la sesión lista para mezclar. Los clips aún no preparados se omiten.
        Con `solo_pista` se toma solo esa pista (ignorando Mute/Solo), para exportarla aparte."""
        audibles = s.pistas_audibles() if solo_pista is None else {solo_pista}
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


def sumar_metronomo(bloque: np.ndarray, pos: int, bpm: float) -> None:
    """Suma un clic en cada pulso (más agudo en el primer pulso de cada compás)."""
    pulso = 60.0 / bpm * SR
    largo = int(0.03 * SR)
    t = np.arange(largo) / SR
    env = np.exp(-t / 0.008).astype(np.float32)
    primero = int(np.floor((pos - largo) / pulso)) + 1
    k = max(primero, 0)
    while k * pulso < pos + bloque.shape[1]:
        inicio = int(round(k * pulso))
        f = 1760.0 if k % 4 == 0 else 1100.0
        clic = (0.35 * np.sin(2 * np.pi * f * t) * env).astype(np.float32)
        a = max(inicio, pos)
        b = min(inicio + largo, pos + bloque.shape[1])
        if b > a:
            bloque[:, a - pos:b - pos] += clic[a - inicio:b - inicio]
        k += 1


def exportar_pistas(s: Sesion, motor: Motor, carpeta: Path | str,
                    avisar: Callable[[float, str], None] | None = None) -> list[Path]:
    """Un WAV por pista, todos desde 0:00 y del mismo largo: en Audition se alinean solos."""
    import soundfile as sf

    from ..separador import nombre_seguro

    avisar = avisar or (lambda p, m: None)
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    todas = motor.entradas(s, solo_pista=None)
    if not todas:
        raise ValueError("No hay nada que exportar: agrega clips a las pistas.")
    total = max(e.inicio + e.largo for p in s.pistas for e in motor.entradas(s, solo_pista=p.id)) + SR // 2
    rutas = []
    con_audio = [p for p in s.pistas if motor.entradas(s, solo_pista=p.id)]
    for i, p in enumerate(con_audio, 1):
        entradas = motor.entradas(s, solo_pista=p.id)
        ruta = carpeta / f"{i:02d} - {nombre_seguro(p.nombre)}.wav"
        with sf.SoundFile(ruta, "w", SR, 2, subtype="PCM_24") as f:
            bloque = SR * 10
            for pos in range(0, total, bloque):
                n = min(bloque, total - pos)
                f.write(np.clip(mezclar_bloque(entradas, pos, n), -1, 1).T)
                avisar(100 * ((i - 1) + (pos + n) / total) / len(con_audio), f"Exportando «{p.nombre}»…")
        rutas.append(ruta)
    (carpeta / "LEEME.txt").write_text(
        f"Pistas exportadas desde DJ Betonera a {s.bpm:g} BPM (1 compás = {240 / s.bpm:.4f} s).\n\n"
        "En Audition: crea una sesión multipista de 44100 Hz, arrastra cada WAV a una pista y ponlos todos\n"
        "en 0:00. Quedan sincronizados. Puedes poner la regla en «Compases y tiempos» con este BPM.\n",
        encoding="utf-8")
    return rutas


def exportar(s: Sesion, motor: Motor, ruta: Path | str, formato: str,
             avisar: Callable[[float, str], None] | None = None) -> Path:
    avisar = avisar or (lambda p, m: None)
    entradas = motor.entradas(s)
    if not entradas:
        raise ValueError("No hay nada que exportar: agrega clips a las pistas.")
    from pedalboard import Compressor, Limiter, Pedalboard

    total = max(e.inicio + e.largo for e in entradas) + int(0.5 * SR)
    # Mismo sonido que mezclador.masterizar, pero de a trozos: la memoria no crece con el largo de
    # la mezcla. 1.ª pasada: mezclar + compresor + limitador a un archivo temporal (y medir el pico).
    # 2.ª pasada: ajustar el nivel final y codificar con FFmpeg.
    cadena = Pedalboard([Compressor(threshold_db=-16, ratio=2.0, attack_ms=15, release_ms=250),
                         Limiter(threshold_db=-1.0, release_ms=120)])
    temporal = carpeta_cache() / f"exportando-{os.getpid()}.npy"
    tmp = np.lib.format.open_memmap(temporal, mode="w+", dtype=np.float32, shape=(2, total))
    try:
        bloque = SR * 10
        pico = 0.0
        for pos in range(0, total, bloque):
            n = min(bloque, total - pos)
            y = cadena(np.ascontiguousarray(mezclar_bloque(entradas, pos, n), dtype=np.float32), SR, reset=False)
            tmp[:, pos:pos + n] = y
            pico = max(pico, float(np.abs(y).max()))
            avisar(75 * (pos + n) / total, "Mezclando y masterizando…")
        ganancia = np.float32(min(1.0, 0.891 / (pico or 1.0)))
        with audio.EscritorPorBloques(ruta, formato) as f:
            for pos in range(0, total, bloque):
                f.escribir(tmp[:, pos:pos + bloque] * ganancia)
                avisar(75 + 25 * min(total, pos + bloque) / total, "Guardando…")
        return Path(ruta)
    finally:
        tmp._mmap.close()
        del tmp
        try:
            temporal.unlink()
        except OSError:
            pass
