"""Modelo de una sesión multipista (lo que se guarda en un archivo .djbsesion).

Unidades:
- `inicio` de cada clip está en PULSOS (negras) de la línea de tiempo. Así,
  todo queda amarrado al ritmo aunque se cambie el tempo base.
- `desde` y `duracion` están en SEGUNDOS del audio ya ajustado al tempo base.
  Para las canciones, el segundo 0 es el primer compás de la canción.
- Al cambiar el tempo base, las canciones se reescalan (siguen siendo los
  mismos compases); los efectos de sonido no se estiran.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

COLORES_PISTA = ["#B57BFF", "#4FE0F5", "#FF7AC6", "#8FA2FF", "#6EE7B7", "#FFB86B", "#E58CFF", "#5B9BD5"]  # neón
EXTENSION = ".djbsesion"


@dataclass
class Pista:
    id: int
    nombre: str
    color: str
    volumen_db: float = 0.0
    silencio: bool = False
    solo: bool = False


@dataclass
class Clip:
    id: int
    pista: int
    archivo: str
    tipo: str  # "cancion" (se ajusta al tempo) | "efecto" (se usa tal cual)
    inicio: float  # pulsos en la línea de tiempo
    duracion: float  # segundos
    desde: float = 0.0  # segundos dentro del audio (ajustado al tempo)
    bpm_fuente: float | None = None
    primer_compas: float = 0.0  # segundos, en el archivo original
    version: str = "completa"
    fundido_entrada: float = 0.0  # segundos
    fundido_salida: float = 0.0  # segundos
    ganancia_db: float = 0.0
    efecto: str = "ninguno"
    nombre: str = ""
    tono: int = 0  # semitonos (sube o baja el tono sin cambiar la velocidad)

    def __post_init__(self):
        if not self.nombre:
            self.nombre = Path(self.archivo).stem

    def fin_pulsos(self, bpm: float) -> float:
        return self.inicio + self.duracion * bpm / 60.0


@dataclass
class Sesion:
    bpm: float = 120.0
    pistas: list[Pista] = field(default_factory=list)
    clips: list[Clip] = field(default_factory=list)
    siguiente_id: int = 1
    carpeta_separadas: str = ""

    # ---------------------------------------------------------------- ids
    def nuevo_id(self) -> int:
        i = self.siguiente_id
        self.siguiente_id += 1
        return i

    # ------------------------------------------------------------- pistas
    def agregar_pista(self, nombre: str | None = None) -> Pista:
        n = len(self.pistas)
        p = Pista(self.nuevo_id(), nombre or f"Pista {n + 1}", COLORES_PISTA[n % len(COLORES_PISTA)])
        self.pistas.append(p)
        return p

    def pista(self, pista_id: int) -> Pista | None:
        return next((p for p in self.pistas if p.id == pista_id), None)

    def indice_pista(self, pista_id: int) -> int:
        for i, p in enumerate(self.pistas):
            if p.id == pista_id:
                return i
        return -1

    def quitar_pista(self, pista_id: int) -> None:
        self.pistas = [p for p in self.pistas if p.id != pista_id]
        self.clips = [c for c in self.clips if c.pista != pista_id]

    def pistas_audibles(self) -> set[int]:
        hay_solo = any(p.solo for p in self.pistas)
        return {p.id for p in self.pistas if (p.solo if hay_solo else not p.silencio)}

    # -------------------------------------------------------------- clips
    def clip(self, clip_id: int) -> Clip | None:
        return next((c for c in self.clips if c.id == clip_id), None)

    def quitar_clip(self, clip_id: int) -> None:
        self.clips = [c for c in self.clips if c.id != clip_id]

    def duracion_pulsos(self) -> float:
        return max((c.fin_pulsos(self.bpm) for c in self.clips), default=0.0)

    def duracion_segundos(self) -> float:
        return self.duracion_pulsos() * 60.0 / self.bpm

    def segundos(self, pulsos: float) -> float:
        return pulsos * 60.0 / self.bpm

    def pulsos(self, segundos: float) -> float:
        return segundos * self.bpm / 60.0

    def dividir(self, clip_id: int, en_pulsos: float) -> Clip | None:
        """Corta un clip en dos en la posición indicada. Devuelve la segunda parte."""
        c = self.clip(clip_id)
        if c is None:
            return None
        corte = self.segundos(en_pulsos - c.inicio)
        if corte <= 0.05 or corte >= c.duracion - 0.05:
            return None
        nuevo = Clip(**{**asdict(c), "id": self.nuevo_id()})
        nuevo.inicio = en_pulsos
        nuevo.desde = c.desde + corte
        nuevo.duracion = c.duracion - corte
        nuevo.fundido_entrada = 0.0
        c.duracion = corte
        c.fundido_salida = 0.0
        self.clips.append(nuevo)
        return nuevo

    def duplicar(self, clip_id: int) -> Clip | None:
        c = self.clip(clip_id)
        if c is None:
            return None
        nuevo = Clip(**{**asdict(c), "id": self.nuevo_id()})
        nuevo.inicio = c.fin_pulsos(self.bpm)
        self.clips.append(nuevo)
        return nuevo

    def cambiar_bpm(self, nuevo: float) -> None:
        """Cambia el tempo base: las canciones mantienen sus compases (se estiran)."""
        factor = self.bpm / nuevo
        for c in self.clips:
            if c.tipo == "cancion":
                c.desde *= factor
                c.duracion *= factor
                c.fundido_entrada *= factor
                c.fundido_salida *= factor
        self.bpm = nuevo

    # -------------------------------------------------------- guardar/abrir
    def a_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def desde_json(cls, texto: str) -> "Sesion":
        d = json.loads(texto)
        pistas = [Pista(**p) for p in d.pop("pistas", [])]
        clips = [Clip(**c) for c in d.pop("clips", [])]
        return cls(pistas=pistas, clips=clips, **d)

    def guardar(self, ruta: Path | str, respaldo: bool = False) -> None:
        """Guarda de forma segura: escribe un archivo temporal y lo reemplaza de una vez, así un
        corte de luz a mitad de camino nunca deja el archivo a medias. Con `respaldo`, la versión
        anterior queda como .bak."""
        import os
        import shutil

        ruta = Path(ruta)
        temporal = ruta.with_name(ruta.name + ".tmp")
        with open(temporal, "w", encoding="utf-8") as f:
            f.write(json.dumps(asdict(self), indent=1, ensure_ascii=False))
            f.flush()
            os.fsync(f.fileno())
        if respaldo and ruta.exists():
            try:
                shutil.copy2(ruta, ruta.with_name(ruta.name + ".bak"))
            except OSError:
                pass
        os.replace(temporal, ruta)

    @classmethod
    def abrir(cls, ruta: Path | str) -> "Sesion":
        return cls.desde_json(Path(ruta).read_text(encoding="utf-8"))

    @classmethod
    def nueva(cls, pistas: int = 4, bpm: float = 120.0) -> "Sesion":
        s = cls(bpm=bpm)
        for _ in range(pistas):
            s.agregar_pista()
        return s
