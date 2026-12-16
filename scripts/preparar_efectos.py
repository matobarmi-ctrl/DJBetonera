"""Arma la biblioteca de efectos de DJ Betonera (carpeta efectos/).

Uso:
    python scripts/preparar_efectos.py RUTA/sfx-kit RUTA/sonic-pi

Fuentes (todas de dominio público, CC0 1.0):
- sfx-kit  · https://github.com/wyzowl/sfx-kit           (sonidos originales, CC0)
- Sonic Pi · https://github.com/sonic-pi-net/sonic-pi    (etc/samples: Freesound CC0)
- Sintetizados aquí mismo (bocinas, sirena, láser): CC0.

Se omiten a propósito loop_amen, loop_amen_full y loop_breakbeat de Sonic Pi:
aunque se publicaron como CC0 en Freesound, provienen de grabaciones comerciales
famosas cuyo origen de derechos no es claro.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
DESTINO = RAIZ / "efectos"
SR = 44100

SFX_KIT = {
    "Subidas y bajadas": ("risers-and-fallers", None),
    "Whooshes": ("whooshes", None),
    "Whooshes al revés": ("reverse-whooshes", None),
    "Golpes e impactos": ("impacts", None),
    "Golpes cinematográficos": ("cinematic-hits", None),
    "Bajos y booms": ("booms-and-bass", None),
    "Celebración": ("celebration", None),
    "Brillos": ("shimmers", None),
    "Remates": ("logo-stings", None),
}
SONIC_PI = {
    "Vinilo y scratch": ["vinyl_scratch", "vinyl_rewind", "vinyl_backspin", "vinyl_hiss"],
    "Bajos y booms": ["bass_drop_c", "misc_cineboom"],
    "Batería": ["drum_heavy_kick", "drum_bass_hard", "drum_snare_hard", "drum_snare_soft", "drum_roll",
                "drum_cymbal_open", "drum_cymbal_closed", "drum_cymbal_hard", "drum_splash_hard",
                "drum_tom_hi_hard", "drum_tom_mid_hard", "drum_tom_lo_hard", "drum_cowbell",
                "elec_hollow_kick", "elec_snare", "elec_hi_snare", "elec_cymbal", "perc_snap",
                "perc_bell"],
    "Loops de percusión": ["loop_compus", "loop_garzul", "loop_industrial", "loop_mika", "loop_safari",
                           "loop_tabla", "loop_perc1", "loop_perc2", "loop_electric", "loop_mehackit1",
                           "loop_mehackit2", "tbd_fxbed_loop"],
    "Golpes e impactos": ["perc_impact1", "perc_impact2"],
    "Whooshes": ["ambi_swoosh", "perc_swoosh", "ambi_dark_woosh"],
    "Ambientes": ["ambi_choir", "ambi_drone", "ambi_lunar_land", "ambi_glass_hum"],
}
NOMBRES = {  # nombres en español para los de Sonic Pi
    "vinyl_scratch": "Scratch de vinilo", "vinyl_rewind": "Rewind de vinilo",
    "vinyl_backspin": "Backspin de vinilo", "vinyl_hiss": "Ruido de vinilo (fondo)",
    "bass_drop_c": "Bass drop", "misc_cineboom": "Boom de cine", "drum_heavy_kick": "Bombo pesado",
    "drum_bass_hard": "Bombo fuerte", "drum_snare_hard": "Caja fuerte", "drum_snare_soft": "Caja suave",
    "drum_roll": "Redoble", "drum_cymbal_open": "Platillo abierto", "drum_cymbal_closed": "Platillo cerrado",
    "drum_cymbal_hard": "Platillo fuerte", "drum_splash_hard": "Splash", "drum_tom_hi_hard": "Tom agudo",
    "drum_tom_mid_hard": "Tom medio", "drum_tom_lo_hard": "Tom grave", "drum_cowbell": "Cencerro",
    "elec_hollow_kick": "Bombo electrónico", "elec_snare": "Caja electrónica",
    "elec_hi_snare": "Caja electrónica aguda", "elec_cymbal": "Platillo electrónico",
    "perc_snap": "Chasquido", "perc_bell": "Campana", "loop_compus": "Loop Compus",
    "loop_garzul": "Loop Garzul", "loop_industrial": "Loop industrial", "loop_mika": "Loop Mika",
    "loop_safari": "Loop safari", "loop_tabla": "Loop de tabla", "loop_perc1": "Loop percusión 1",
    "loop_perc2": "Loop percusión 2", "loop_electric": "Loop eléctrico", "loop_mehackit1": "Loop Mehackit 1",
    "loop_mehackit2": "Loop Mehackit 2", "tbd_fxbed_loop": "Loop de texturas",
    "perc_impact1": "Impacto 1", "perc_impact2": "Impacto 2", "ambi_swoosh": "Swoosh ambiente",
    "perc_swoosh": "Swoosh", "ambi_dark_woosh": "Whoosh oscuro", "ambi_choir": "Coro ambiente",
    "ambi_drone": "Drone", "ambi_lunar_land": "Paisaje lunar", "ambi_glass_hum": "Cristal",
}
TRADUCCION_SFX = {
    "riser": "Subida", "faller": "Bajada", "soft": "suave", "strong": "fuerte", "whoosh": "Whoosh",
    "reverse": "al revés", "fast": "rápido", "medium": "medio", "slow": "lento", "hard": "fuerte",
    "impact": "Impacto", "deep": "profundo", "heavy": "pesado", "firm": "firme", "cinematic": "Golpe de cine",
    "drum": "tambor", "metal": "metal", "slam": "golpe", "big": "grande", "massive": "enorme",
    "bass": "Bajo", "rumble": "retumbe", "long": "largo", "short": "corto", "celebration": "",
    "applause": "Aplausos", "small": "pocos", "confetti": "Confeti", "fireworks": "Fuegos artificiales",
    "popper": "Cotillón", "shimmer": "Brillo", "bright": "brillante", "sparkle": "destello",
    "sting": "Remate", "airy": "aéreo", "bold": "potente", "boom": "Boom", "sub": "sub",
}


def a_flac(origen: Path, destino: Path) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(origen), "-ar", str(SR), "-ac", "2",
                    "-af", "silenceremove=stop_periods=-1:stop_threshold=-70dB:stop_duration=0.3",
                    "-c:a", "flac", "-sample_fmt", "s16", str(destino)], check=True)


def nombre_sfx(stem: str) -> str:
    partes = [TRADUCCION_SFX.get(p, p) for p in stem.split("-")]
    partes = [p for p in partes if p]
    texto = " ".join(partes)
    return texto[:1].upper() + texto[1:]


def guardar(audio: np.ndarray, destino: Path) -> None:
    import soundfile as sf

    destino.parent.mkdir(parents=True, exist_ok=True)
    audio = audio / (np.abs(audio).max() + 1e-9) * 0.89
    sf.write(destino, np.stack([audio, audio], 1).astype(np.float32), SR, subtype="PCM_16", format="FLAC")


def sierra(f: np.ndarray) -> np.ndarray:
    fase = np.cumsum(f) / SR
    return 2 * (fase % 1.0) - 1


def bocina(golpes: list[tuple[float, float]], f0: float = 466.0) -> np.ndarray:
    """Bocina de DJ: varias sierras desafinadas, saturadas y filtradas."""
    from pedalboard import Distortion, HighpassFilter, LowpassFilter, Pedalboard, Reverb

    total = max(i + d for i, d in golpes) + 0.6
    t = np.arange(int(total * SR)) / SR
    y = np.zeros_like(t)
    for inicio, dur in golpes:
        mascara = (t >= inicio) & (t < inicio + dur)
        env = np.zeros_like(t)
        local = t[mascara] - inicio
        env[mascara] = np.minimum(1, local / 0.012) * np.minimum(1, (dur - local) / 0.04)
        caida = 1 - 0.06 * np.clip((t - inicio - dur + 0.08) / 0.08, 0, 1)  # el "bajón" final
        voz = sum(sierra(np.full_like(t, f0 * r) * caida) for r in (1.0, 1.006, 0.994, 1.5, 2.0))
        y += env * voz
    cadena = Pedalboard([HighpassFilter(250), Distortion(drive_db=12), LowpassFilter(4200),
                         Reverb(room_size=0.3, wet_level=0.12)])
    return cadena(y.astype(np.float32)[None, :], SR)[0]


def sirena(segundos: float = 3.0) -> np.ndarray:
    from pedalboard import Delay, Pedalboard

    t = np.arange(int(segundos * SR)) / SR
    f = 700 + 450 * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 5.5 * t)))  # dub siren
    f = f * (1 + 0.6 * t / segundos)
    y = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * 0.5 * np.minimum(1, (segundos - t) / 0.3)
    return Pedalboard([Delay(delay_seconds=0.27, feedback=0.45, mix=0.35)])(y.astype(np.float32)[None, :], SR)[0]


def laser(veces: int = 3) -> np.ndarray:
    from pedalboard import Delay, Pedalboard

    uno = int(0.25 * SR)
    t = np.arange(uno) / SR
    f = 3200 * np.exp(-t / 0.06) + 180
    disparo = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.12)
    y = np.zeros(uno * veces + SR)
    for k in range(veces):
        y[k * uno:(k + 1) * uno] += disparo
    return Pedalboard([Delay(delay_seconds=0.18, feedback=0.4, mix=0.3)])(y.astype(np.float32)[None, :], SR)[0]


def main(sfx_kit: Path, sonic_pi: Path) -> None:
    filas = []
    for categoria, (carpeta, _) in SFX_KIT.items():
        for wav in sorted((sfx_kit / "sounds" / carpeta).glob("*.wav")):
            destino = DESTINO / categoria / f"{nombre_sfx(wav.stem)}.flac"
            a_flac(wav, destino)
            filas.append((categoria, destino.stem, "sfx-kit", wav.name))
    for categoria, nombres in SONIC_PI.items():
        for n in nombres:
            origen = sonic_pi / "etc" / "samples" / f"{n}.flac"
            destino = DESTINO / categoria / f"{NOMBRES[n]}.flac"
            a_flac(origen, destino)
            filas.append((categoria, destino.stem, "Sonic Pi (Freesound CC0)", origen.name))
    hechos = {
        "Bocina de DJ (3 toques)": bocina([(0, 0.16), (0.22, 0.16), (0.44, 0.7)]),
        "Bocina de DJ (larga)": bocina([(0, 1.2)]),
        "Bocina de DJ (rápida)": bocina([(i * 0.13, 0.09) for i in range(6)], 523.0),
        "Sirena dub": sirena(),
        "Láser": laser(),
    }
    for nombre, y in hechos.items():
        guardar(y, DESTINO / "Bocinas y sirenas" / f"{nombre}.flac")
        filas.append(("Bocinas y sirenas", nombre, "DJ Betonera (sintetizado)", "—"))

    lineas = ["# Licencias de la biblioteca de efectos", "",
              "Todos los sonidos de esta carpeta son de dominio público (CC0 1.0 Universal):",
              "https://creativecommons.org/publicdomain/zero/1.0/", "",
              "- **sfx-kit**: https://github.com/wyzowl/sfx-kit (CC0).",
              "- **Sonic Pi**: https://github.com/sonic-pi-net/sonic-pi/tree/main/etc/samples "
              "(Freesound, CC0; ver su README).",
              "- **DJ Betonera**: sintetizados por `scripts/preparar_efectos.py` (CC0).", "",
              "| Categoría | Sonido | Fuente | Archivo original |", "|---|---|---|---|"]
    lineas += [f"| {c} | {n} | {f} | {o} |" for c, n, f, o in filas]
    (DESTINO / "LICENCIAS.md").write_text("\n".join(lineas) + "\n", encoding="utf-8")
    print(f"{len(filas)} efectos en {DESTINO}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
