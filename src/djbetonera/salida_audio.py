"""Salida de sonido: qué parlante o audífono usar y a qué volumen.

La app suena por dos caminos:
- QtMultimedia (escuchar canciones y pistas en las listas y la biblioteca), que
  identifica las salidas por su nombre completo («Altavoces (Realtek…)»).
- PortAudio/sounddevice (el editor), que en Windows lista la misma salida varias
  veces, una por cada sistema de audio (MME, DirectSound, WASAPI…), y en MME
  corta el nombre a 31 caracteres.

Aquí se traduce el nombre elegido al dispositivo correcto de PortAudio.
"""

from __future__ import annotations

# Orden de preferencia en Windows: DirectSound y MME convierten solos la frecuencia de
# muestreo (WASAPI compartido falla si el parlante está a 48 kHz y la app manda 44,1 kHz).
PREFERENCIA_API = ("Windows DirectSound", "MME", "Windows WASAPI", "Windows WDM-KS")


def volumen_lineal(porcentaje: float) -> float:
    """0–100 % del deslizador → ganancia. Curva cuadrática: se siente pareja al oído."""
    p = max(0.0, min(100.0, float(porcentaje))) / 100.0
    return p * p


def _normalizar(texto: str) -> str:
    return " ".join((texto or "").lower().split())


def elegir_indice(nombre: str, dispositivos: list[dict], apis: list[dict]) -> int | None:
    """Índice de PortAudio para la salida llamada `nombre` (None = la predeterminada)."""
    if not nombre:
        return None
    buscado = _normalizar(nombre)
    candidatos = []
    for i, d in enumerate(dispositivos):
        if d.get("max_output_channels", 0) < 1:
            continue
        propio = _normalizar(d.get("name", ""))
        if not propio:
            continue
        # nombre igual, o recortado (MME corta a 31 caracteres), o uno contiene al otro
        if propio == buscado or buscado.startswith(propio) or propio.startswith(buscado) or buscado in propio:
            api = apis[d.get("hostapi", 0)]["name"] if d.get("hostapi", 0) < len(apis) else ""
            orden = PREFERENCIA_API.index(api) if api in PREFERENCIA_API else len(PREFERENCIA_API)
            exacto = 0 if propio == buscado else 1
            candidatos.append((orden, exacto, i))
    if not candidatos:
        return None
    return sorted(candidatos)[0][2]


def indice_portaudio(nombre: str) -> int | None:
    try:
        import sounddevice as sd

        return elegir_indice(nombre, list(sd.query_devices()), list(sd.query_hostapis()))
    except Exception:  # noqa: BLE001 - sin PortAudio o sin dispositivos: usar el predeterminado
        return None


def nombres_salidas() -> list[str]:
    """Salidas de sonido disponibles, con el nombre que muestra Windows."""
    try:
        from PySide6.QtMultimedia import QMediaDevices

        return [d.description() for d in QMediaDevices.audioOutputs()]
    except Exception:  # noqa: BLE001
        return []


def nombre_predeterminado() -> str:
    try:
        from PySide6.QtMultimedia import QMediaDevices

        d = QMediaDevices.defaultAudioOutput()
        return "" if d.isNull() else d.description()
    except Exception:  # noqa: BLE001
        return ""
