"""Motor de mezcla: todas las canciones al mismo tempo, cortadas en compases.

Idea central (lo que evita que "se desincronicen"):
- Cada canción se acelera o desacelera al TEMPO BASE sin cambiar el tono
  (Rubber Band, a través de pedalboard).
- Cada canción empieza en el primer tiempo de un compás y dura un número
  ENTERO de compases. Toda la línea de tiempo se lleva en compases, así que
  las entradas y salidas caen siempre sobre el pulso.

Transiciones: fundido, corte en el compás, filtro (DJ) y eco que se apaga.
Efectos por canción: eco a tempo, reverberación, efecto radio.
"Final apoteósico": 4 compases de subida (redoble, ruido que sube y filtro)
seguidos de un golpe final con reverberación y eco larguísimos.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

from . import analisis, audio, separador
from .audio import SR
from .tareas import ErrorParaUsuario

VERSIONES = {
    "completa": "Canción completa",
    "sin_voz": "Sin voz (instrumental)",
    "solo_voz": "Solo voz (a capela)",
    "ritmo": "Solo ritmo (batería y bajo)",
}
TRANSICIONES = {
    "fundido": "Fundido suave",
    "filtro": "Filtro de DJ",
    "eco": "Eco que se apaga",
    "corte": "Corte en el compás",
}
EFECTOS = {
    "ninguno": "Sin efecto",
    "eco": "Eco a tempo",
    "reverb": "Reverberación (sala grande)",
    "radio": "Efecto radio antigua",
}
NIVEL_OBJETIVO_DB = -17.0

Avisar = Callable[[float | None, str], None]


@dataclass
class Elemento:
    archivo: str
    bpm: float
    primer_compas: float
    duracion: float
    version: str = "completa"
    inicio_compas: int = 0  # compases que se saltan desde el primer compás
    compases: int | None = None  # None = hasta el final de la canción
    transicion: str = "fundido"  # cómo ENTRA esta canción (se ignora en la primera)
    compases_transicion: int = 8
    efecto: str = "ninguno"
    ganancia_db: float = 0.0

    @property
    def nombre(self) -> str:
        return Path(self.archivo).stem


@dataclass
class Proyecto:
    elementos: list[Elemento] = field(default_factory=list)
    bpm_base: float = 120.0
    final_apoteosico: bool = True
    carpeta_separadas: str = ""

    def guardar(self, ruta: Path | str) -> None:
        Path(ruta).write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def cargar(cls, ruta: Path | str) -> "Proyecto":
        datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
        elementos = [Elemento(**e) for e in datos.pop("elementos", [])]
        return cls(elementos=elementos, **datos)

    def bpm_sugerido(self) -> float:
        if not self.elementos:
            return 120.0
        return round(float(np.median([e.bpm for e in self.elementos])), 1)


# --------------------------------------------------------------------------
# Versiones (usando las pistas separadas)
# --------------------------------------------------------------------------

def pistas_separadas(archivo: Path | str, carpeta_separadas: Path | str) -> dict[str, Path]:
    archivo = Path(archivo)
    carpeta = separador.carpeta_salida_para(archivo, Path(carpeta_separadas))
    encontradas: dict[str, Path] = {}
    if not carpeta.is_dir():
        return encontradas
    for p in carpeta.iterdir():
        if p.suffix.lower() in separador.EXTENSIONES_AUDIO:
            clave = separador.clave_de_pista(p.stem)
            if clave:
                encontradas[clave] = p
    return encontradas


def versiones_disponibles(archivo: Path | str, carpeta_separadas: Path | str) -> list[str]:
    p = pistas_separadas(archivo, carpeta_separadas)
    disp = ["completa"]
    if "instrumental" in p or {"drums", "bass", "other"} <= p.keys():
        disp.append("sin_voz")
    if "vocals" in p:
        disp.append("solo_voz")
    if {"drums", "bass"} <= p.keys():
        disp.append("ritmo")
    return disp


def archivos_version(e: Elemento, carpeta_separadas: str) -> list[Path]:
    """Archivos que forman una versión (se suman): la canción, o sus pistas separadas."""
    if e.version == "completa":
        return [Path(e.archivo)]
    p = pistas_separadas(e.archivo, carpeta_separadas)
    if e.version == "sin_voz":
        if "instrumental" in p:
            return [p["instrumental"]]
        claves = [k for k in ("drums", "bass", "other", "guitar", "piano") if k in p]
    elif e.version == "solo_voz":
        claves = ["vocals"]
    elif e.version == "ritmo":
        claves = ["drums", "bass"]
    else:
        raise ErrorParaUsuario(f"Versión desconocida: {e.version}")
    if not claves or any(k not in p for k in claves):
        raise ErrorParaUsuario(f"«{e.nombre}» no tiene esa versión. Sepárala primero en la pestaña 2.")
    return [p[k] for k in claves]


def cargar_version(e: Elemento, carpeta_separadas: str) -> np.ndarray:
    partes = [audio.cargar(a) for a in archivos_version(e, carpeta_separadas)]
    n = min(x.shape[1] for x in partes)
    return sum(x[:, :n] for x in partes)


# --------------------------------------------------------------------------
# Utilidades de audio
# --------------------------------------------------------------------------

def muestras_compases(compases: float, bpm: float) -> int:
    return int(round(compases * 4 * 60.0 / bpm * SR))


def ajustar_tempo(x: np.ndarray, bpm_origen: float, bpm_destino: float, semitonos: float = 0.0) -> np.ndarray:
    factor = bpm_destino / bpm_origen
    if abs(factor - 1.0) < 0.0005 and not semitonos:
        return x
    from pedalboard import time_stretch

    # Motor R2 con transientes nítidos (high_quality=False): el motor R3 suena un poco más
    # suave, pero corre los golpes graves (bombo) hasta ±40 ms, lo que desincroniza.
    # Medido en tests/test_mezclador.py::test_bombo_en_el_compas.
    return time_stretch(np.ascontiguousarray(x, dtype=np.float32), SR, stretch_factor=factor,
                        pitch_shift_in_semitones=float(semitonos), high_quality=False, transient_mode="crisp")


def ajustar_largo(x: np.ndarray, n: int) -> np.ndarray:
    if x.shape[1] >= n:
        return x[:, :n]
    return np.pad(x, ((0, 0), (0, n - x.shape[1])))


def nivel_db(x: np.ndarray) -> float:
    """Nivel RMS (dB) de las partes con sonido; ignora silencios."""
    mono = x.mean(axis=0)
    ventana = int(0.4 * SR)
    if len(mono) < ventana:
        rms = np.sqrt(np.mean(mono ** 2) + 1e-12)
        return 20 * math.log10(rms)
    n = len(mono) // ventana
    bloques = np.sqrt(np.mean(mono[: n * ventana].reshape(n, ventana) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(bloques)
    activos = db[db > db.max() - 30]
    return float(10 * np.log10(np.mean(10 ** (activos / 10))))


def nivelar(x: np.ndarray, ganancia_extra_db: float = 0.0) -> np.ndarray:
    g = np.clip(NIVEL_OBJETIVO_DB - nivel_db(x), -12, 12) + ganancia_extra_db
    return x * np.float32(10 ** (g / 20))


def barrido(x: np.ndarray, tipo: str, desde_hz: float, hasta_hz: float, bloques: int = 96) -> np.ndarray:
    """Filtro cuyo corte se mueve suavemente (escala logarítmica) a lo largo del audio."""
    from pedalboard import HighpassFilter, LowpassFilter

    if x.shape[1] == 0:
        return x
    filtro = (HighpassFilter if tipo == "paso_alto" else LowpassFilter)(cutoff_frequency_hz=desde_hz)
    salida = np.empty_like(x)
    limites = np.linspace(0, x.shape[1], bloques + 1).astype(int)
    for i in range(bloques):
        a, b = limites[i], limites[i + 1]
        if b <= a:
            continue
        frac = (i + 0.5) / bloques
        filtro.cutoff_frequency_hz = float(desde_hz * (hasta_hz / desde_hz) ** frac)
        salida[:, a:b] = filtro(np.ascontiguousarray(x[:, a:b]), SR, reset=False)
    return salida


def rampa(n: int, desde: float, hasta: float, forma: str = "lineal") -> np.ndarray:
    t = np.linspace(0.0, 1.0, n, dtype=np.float32) if n > 0 else np.zeros(0, np.float32)
    if forma == "seno":  # potencia constante para fundidos
        t = np.sin(t * np.pi / 2)
    elif forma == "coseno":
        t = 1 - np.cos(t * np.pi / 2)
    return (desde + (hasta - desde) * t).astype(np.float32)


def desvanecer(n: int) -> np.ndarray:
    """1 → 0 con forma de coseno (potencia constante)."""
    return np.cos(np.linspace(0, np.pi / 2, n, dtype=np.float32)) if n > 0 else np.zeros(0, np.float32)


def aparecer(n: int) -> np.ndarray:
    """0 → 1 con forma de seno (potencia constante)."""
    return np.sin(np.linspace(0, np.pi / 2, n, dtype=np.float32)) if n > 0 else np.zeros(0, np.float32)


def aplicar_efecto(x: np.ndarray, efecto: str, bpm: float) -> np.ndarray:
    if efecto == "ninguno":
        return x
    from pedalboard import Delay, HighpassFilter, LowpassFilter, Pedalboard, Reverb

    pulso = 60.0 / bpm
    if efecto == "eco":
        cadena = Pedalboard([Delay(delay_seconds=pulso * 0.75, feedback=0.35, mix=0.22)])
    elif efecto == "reverb":
        cadena = Pedalboard([Reverb(room_size=0.8, damping=0.4, wet_level=0.22, dry_level=0.85, width=1.0)])
    elif efecto == "radio":
        cadena = Pedalboard([HighpassFilter(500), LowpassFilter(3500)])
    else:
        return x
    return cadena(np.ascontiguousarray(x), SR)


# --------------------------------------------------------------------------
# Sonidos sintetizados para el final apoteósico
# --------------------------------------------------------------------------

def _rng():
    return np.random.default_rng(21122026)


def _golpe_redoble(n_muestras: int) -> np.ndarray:
    t = np.arange(n_muestras) / SR
    ruido = _rng().standard_normal(n_muestras)
    return ((0.7 * ruido + 0.5 * np.sin(2 * np.pi * 185 * t)) * np.exp(-t / 0.06)).astype(np.float32)


def redoble(compases: int, bpm: float) -> np.ndarray:
    """Redoble que se acelera: negras → corcheas → semicorcheas → fusas, y crece en volumen."""
    total = muestras_compases(compases, bpm)
    y = np.zeros(total, np.float32)
    golpe = _golpe_redoble(int(0.12 * SR))
    pulso = 60.0 / bpm
    subdiv = [1, 2, 4, 8]
    for c in range(compases):
        div = subdiv[min(c * len(subdiv) // compases, len(subdiv) - 1)]
        paso = pulso / div
        n_golpes = int(round(4 * div))
        for g in range(n_golpes):
            t = c * 4 * pulso + g * paso
            i = int(round(t * SR))
            vol = 0.15 + 0.85 * (i / total) ** 1.5
            fin = min(total, i + len(golpe))
            y[i:fin] += vol * golpe[: fin - i]
    return np.stack([y, y]) * 0.45


def subida_ruido(compases: int, bpm: float) -> np.ndarray:
    n = muestras_compases(compases, bpm)
    ruido = _rng().standard_normal((2, n)).astype(np.float32) * 0.25
    ruido = barrido(ruido, "paso_bajo", 300, 14000)
    ruido = barrido(ruido, "paso_alto", 80, 2500)
    return ruido * rampa(n, 0.0, 1.0, "coseno") ** 2


def golpe_final() -> np.ndarray:
    n = int(3.0 * SR)
    t = np.arange(n) / SR
    f = 42 + 80 * np.exp(-t / 0.05)
    bombo = 0.9 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.9)
    platillo = _rng().standard_normal(n) * np.exp(-t / 1.4) * 0.3
    from pedalboard import HighpassFilter

    platillo = HighpassFilter(4000)(platillo.astype(np.float32)[None, :], SR)[0]
    y = (bombo + platillo).astype(np.float32)
    return np.stack([y, y])


def final_apoteosico(clip: np.ndarray, bpm: float, avisar: Avisar | None = None) -> np.ndarray:
    """Reemplaza los últimos compases del clip por una subida + golpe final con cola."""
    from pedalboard import Delay, Pedalboard, Reverb

    compas = muestras_compases(1, bpm)
    total_compases = clip.shape[1] // compas
    if total_compases < 8:
        return clip
    fin_subida = (total_compases - 1) * compas
    ini_subida = fin_subida - 4 * compas
    cuerpo = clip[:, :fin_subida].copy()

    # 1) Subida: la música se va filtrando y sube un poco de volumen, con redoble y ruido.
    tramo = barrido(cuerpo[:, ini_subida:], "paso_alto", 30, 900)
    tramo *= rampa(tramo.shape[1], 1.0, 1.35)
    tramo += redoble(4, bpm)[:, : tramo.shape[1]] + subida_ruido(4, bpm)[:, : tramo.shape[1]]
    cuerpo[:, ini_subida:] = tramo

    # 2) Golpe final: un pulso de la música (de un compás "lleno") + bombo y platillo,
    #    lanzado a una reverberación y un eco enormes que se apagan solos.
    pulso = compas // 4
    acorde = clip[:, ini_subida - 4 * compas: ini_subida - 4 * compas + pulso].copy()
    acorde *= desvanecer(acorde.shape[1])
    cola = int(7.0 * SR)
    impacto = np.zeros((2, pulso + cola), np.float32)
    impacto[:, :pulso] += acorde
    gf = golpe_final()
    impacto[:, : gf.shape[1]] += gf
    efecto = Pedalboard([
        Delay(delay_seconds=60.0 / bpm * 0.75, feedback=0.45, mix=0.35),
        Reverb(room_size=0.97, damping=0.25, wet_level=0.55, dry_level=0.8, width=1.0),
    ])
    impacto = efecto(impacto, SR)
    impacto *= np.concatenate([np.ones(impacto.shape[1] - int(2.5 * SR), np.float32),
                               desvanecer(int(2.5 * SR))])
    return np.concatenate([cuerpo, impacto], axis=1)


# --------------------------------------------------------------------------
# Transiciones
# --------------------------------------------------------------------------

def aplicar_salida(cola: np.ndarray, tipo: str, bpm: float) -> np.ndarray:
    """Procesa los últimos compases de la canción que se va."""
    n = cola.shape[1]
    if n == 0:
        return cola
    if tipo == "fundido":
        return cola * desvanecer(n)
    if tipo == "filtro":
        y = barrido(cola, "paso_alto", 30, 1800)
        return y * np.concatenate([np.ones(n - n // 4, np.float32), desvanecer(n // 4)])
    if tipo == "eco":
        from pedalboard import Delay

        # El primer compás de la salida suena y se "lanza" a un eco a tempo
        # (corchea con puntillo) que se va repitiendo y apagando solo.
        m = min(muestras_compases(1, bpm), n)
        envio = np.zeros_like(cola)
        envio[:, :m] = cola[:, :m] * np.concatenate([np.ones(m - m // 4, np.float32), desvanecer(m // 4)])
        humedo = Delay(delay_seconds=60.0 / bpm * 0.75, feedback=0.6, mix=1.0)(envio, SR)
        seco = np.zeros_like(cola)
        seco[:, :m] = cola[:, :m] * desvanecer(m)
        return seco + humedo * rampa(n, 0.9, 0.0)
    return cola


def aplicar_entrada(cabeza: np.ndarray, tipo: str) -> np.ndarray:
    """Procesa los primeros compases de la canción que entra."""
    n = cabeza.shape[1]
    if n == 0:
        return cabeza
    if tipo == "filtro":
        y = barrido(cabeza, "paso_bajo", 250, 18000)
        return y * np.sqrt(aparecer(n))
    return cabeza * aparecer(n)


# --------------------------------------------------------------------------
# Render
# --------------------------------------------------------------------------

@dataclass
class ClipListo:
    elemento: Elemento
    audio: np.ndarray
    compases: int
    inicio_compas: int = 0  # posición en la mezcla, en compases


def preparar_clip(e: Elemento, bpm_base: float, carpeta_separadas: str) -> ClipListo:
    original = cargar_version(e, carpeta_separadas)
    seg_compas = 4 * 60.0 / e.bpm
    inicio = e.primer_compas + e.inicio_compas * seg_compas
    disponibles = int((original.shape[1] / SR - inicio) / seg_compas)
    compases = disponibles if e.compases is None else max(1, min(e.compases, disponibles))
    if compases < 2:
        raise ErrorParaUsuario(f"«{e.nombre}» es demasiado corta desde el punto elegido.")
    a = int(round(inicio * SR))
    b = a + int(round(compases * seg_compas * SR))
    tramo = original[:, a:b]
    estirado = ajustar_tempo(tramo, e.bpm, bpm_base)
    estirado = ajustar_largo(estirado, muestras_compases(compases, bpm_base))
    estirado = nivelar(estirado, e.ganancia_db)
    estirado = aplicar_efecto(estirado, e.efecto, bpm_base)
    return ClipListo(e, estirado.astype(np.float32), compases)


def planificar(clips: list[ClipListo]) -> None:
    """Asigna a cada clip su posición (en compases) en la mezcla."""
    for i, c in enumerate(clips):
        if i == 0:
            c.inicio_compas = 0
        else:
            previo = clips[i - 1]
            solapa = 0 if c.elemento.transicion == "corte" else c.elemento.compases_transicion
            solapa = max(0, min(solapa, previo.compases // 2, c.compases // 2))
            c.elemento.compases_transicion = solapa
            c.inicio_compas = previo.inicio_compas + previo.compases - solapa


def masterizar(mezcla: np.ndarray) -> np.ndarray:
    from pedalboard import Compressor, Limiter, Pedalboard

    cadena = Pedalboard([Compressor(threshold_db=-16, ratio=2.0, attack_ms=15, release_ms=250),
                         Limiter(threshold_db=-1.0, release_ms=120)])
    y = cadena(np.ascontiguousarray(mezcla, dtype=np.float32), SR)
    pico = float(np.abs(y).max()) or 1.0
    return (y * min(1.0, 0.891 / pico)).astype(np.float32)


def mezclar(proyecto: Proyecto, avisar: Avisar | None = None) -> tuple[np.ndarray, list[ClipListo]]:
    avisar = avisar or (lambda p, m: None)
    if not proyecto.elementos:
        raise ErrorParaUsuario("Agrega al menos una canción a la mezcla.")
    bpm = float(proyecto.bpm_base)
    if not 60 <= bpm <= 200:
        raise ErrorParaUsuario("El tempo base debe estar entre 60 y 200 BPM.")
    n = len(proyecto.elementos)
    clips: list[ClipListo] = []
    for i, e in enumerate(proyecto.elementos):
        avisar(80 * i / n, f"Ajustando al tempo: {e.nombre} ({i + 1} de {n})…")
        clips.append(preparar_clip(e, bpm, proyecto.carpeta_separadas))
    planificar(clips)

    avisar(82, "Armando las transiciones…")
    compas = muestras_compases(1, bpm)
    for i in range(1, len(clips)):
        solapa = clips[i].elemento.compases_transicion
        tipo = clips[i].elemento.transicion
        prev, act = clips[i - 1], clips[i]
        if solapa == 0:  # corte: micro-fundido de 5 ms para que no haga "clic"
            m = int(0.005 * SR)
            prev.audio[:, -m:] *= rampa(m, 1.0, 0.0)
            act.audio[:, :m] *= rampa(m, 0.0, 1.0)
            continue
        largo = muestras_compases(solapa, bpm)
        prev.audio[:, -largo:] = aplicar_salida(prev.audio[:, -largo:], tipo, bpm)
        act.audio[:, :largo] = aplicar_entrada(act.audio[:, :largo], tipo)

    if proyecto.final_apoteosico:
        avisar(88, "Preparando el final apoteósico…")
        clips[-1].audio = final_apoteosico(clips[-1].audio, bpm)

    avisar(92, "Juntando todo…")
    largo_total = max(c.inicio_compas * compas + c.audio.shape[1] for c in clips)
    mezcla = np.zeros((2, largo_total), np.float32)
    for c in clips:
        a = muestras_compases(c.inicio_compas, bpm)
        mezcla[:, a:a + c.audio.shape[1]] += c.audio
    avisar(96, "Masterizando (nivel y limitador)…")
    return masterizar(mezcla), clips


# --------------------------------------------------------------------------
# Funciones que se ejecutan en el proceso aparte (tareas.TareaEnProceso)
# --------------------------------------------------------------------------

def tarea_analizar(avisar: Avisar, archivo: str) -> dict:
    avisar(None, f"Detectando el ritmo de «{Path(archivo).stem}»…")
    try:
        a = analisis.analizar(archivo)
    except (OSError, ValueError) as e:
        raise ErrorParaUsuario(str(e)) from e
    return asdict(a)


def tarea_analizar_lista(avisar: Avisar, archivos: list[str]) -> list[dict]:
    resultados = []
    for i, archivo in enumerate(archivos):
        avisar(100 * i / len(archivos), f"Detectando el ritmo de «{Path(archivo).stem}» "
                                         f"({i + 1} de {len(archivos)})…")
        try:
            resultados.append({"archivo": archivo, **asdict(analisis.analizar(archivo))})
        except (OSError, ValueError) as e:
            resultados.append({"archivo": archivo, "error": str(e)})
    return resultados


def tarea_mezclar(avisar: Avisar, proyecto: dict, salida: str, formato: str,
                  carpeta_audition: str | None = None) -> list[str]:
    elementos = [Elemento(**e) for e in proyecto.pop("elementos")]
    p = Proyecto(elementos=elementos, **proyecto)
    mezcla, clips = mezclar(p, avisar)
    avisar(98, "Guardando la mezcla…")
    archivos = [str(audio.guardar(mezcla, salida, formato))]
    if carpeta_audition:
        archivos += exportar_audition(clips, p.bpm_base, Path(carpeta_audition))
    return archivos


def exportar_audition(clips: list[ClipListo], bpm: float, carpeta: Path) -> list[str]:
    """Una pista WAV por canción, ya al tempo base y con silencio antes, para que en
    Audition basta con soltarlas todas en 0:00 de una sesión multipista."""
    import soundfile as sf

    carpeta.mkdir(parents=True, exist_ok=True)
    compas = muestras_compases(1, bpm)
    rutas = []
    lineas = [f"Mezcla a {bpm:g} BPM · 1 compás = {4 * 60 / bpm:.4f} s", "",
              "En Audition: nueva sesión multipista a 44100 Hz, arrastra todos los WAV a",
              "pistas distintas y alinéalos en 0:00. Ya quedan sincronizados.",
              "En Audition puedes activar la regla en Compases y tiempos con este BPM.", ""]
    for i, c in enumerate(clips, 1):
        nombre = f"{i:02d} - {separador.nombre_seguro(c.elemento.nombre)}.wav"
        ruta = carpeta / nombre
        silencio = c.inicio_compas * compas
        with sf.SoundFile(ruta, "w", SR, 2, subtype="PCM_24") as f:
            bloque = np.zeros((SR * 10, 2), np.float32)
            restante = silencio
            while restante > 0:
                k = min(restante, len(bloque))
                f.write(bloque[:k])
                restante -= k
            f.write(np.clip(c.audio.T, -1, 1))
        rutas.append(str(ruta))
        seg = silencio / SR
        lineas.append(f"{nombre}: entra en el compás {c.inicio_compas + 1} "
                      f"({int(seg // 60)}:{seg % 60:05.2f}), dura {c.compases} compases")
    (carpeta / "LEEME.txt").write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return rutas
