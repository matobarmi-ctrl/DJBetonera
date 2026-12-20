"""Íconos de línea al estilo «neón» (dibujados aquí mismo en SVG: no pesan nada ni se descargan).

Los botones siguen escribiéndose con un símbolo al comienzo («▶ Escuchar», «⬇  &Descargar»…):
`poner()` cambia ese símbolo por su ícono del color del tema y deja el texto limpio. Si el
símbolo no tiene ícono, el botón queda tal cual.
"""

from __future__ import annotations

from PySide6.QtCore import QSize
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QAbstractButton, QWidget

_L = 'fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'
_R = 'fill="{c}"'

# nombre → contenido SVG (lienzo de 24×24)
FORMAS = {
    "play": f'<path {_R} d="M8 5.5v13a1 1 0 0 0 1.5.9l10-6.5a1 1 0 0 0 0-1.7l-10-6.5A1 1 0 0 0 8 5.5z"/>',
    "pausa": f'<rect {_R} x="6" y="5" width="4" height="14" rx="1.2"/><rect {_R} x="14" y="5" width="4" height="14" rx="1.2"/>',
    "stop": f'<rect {_R} x="6" y="6" width="12" height="12" rx="2"/>',
    "inicio": f'<path {_L} d="M6 5v14"/><path {_R} d="M19 6.2v11.6a.8.8 0 0 1-1.2.7L9.5 12.7a.8.8 0 0 1 0-1.4l8.3-5.8a.8.8 0 0 1 1.2.7z"/>',
    "atras": f'<path {_R} d="M16 6.2v11.6a.8.8 0 0 1-1.2.7L6.5 12.7a.8.8 0 0 1 0-1.4l8.3-5.8a.8.8 0 0 1 1.2.7z"/>',
    "mas": f'<path {_L} d="M12 5v14M5 12h14"/>',
    "menos": f'<path {_L} d="M5 12h14"/>',
    "descargar": f'<path {_L} d="M12 4v11M7 10l5 5 5-5M5 20h14"/>',
    "buscar": f'<circle {_L} cx="11" cy="11" r="6.5"/><path {_L} d="M16 16l4.5 4.5"/>',
    "tijera": f'<circle {_L} cx="6" cy="7" r="3"/><circle {_L} cx="6" cy="17" r="3"/><path {_L} d="M8.6 8.6L20 18M8.6 15.4L20 6"/>',
    "carpeta": f'<path {_L} d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "guardar": f'<path {_L} d="M5 4h11l3 3v12a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1z"/><path {_L} d="M8 4v5h7V4M8 20v-6h8v6"/>',
    "deshacer": f'<path {_L} d="M9 7L5 11l4 4"/><path {_L} d="M5 11h9a5 5 0 0 1 0 10h-2"/>',
    "rehacer": f'<path {_L} d="M15 7l4 4-4 4"/><path {_L} d="M19 11h-9a5 5 0 0 0 0 10h2"/>',
    "repetir": f'<path {_L} d="M17 2l3 3-3 3"/><path {_L} d="M4 11V9a4 4 0 0 1 4-4h12"/><path {_L} d="M7 22l-3-3 3-3"/><path {_L} d="M20 13v2a4 4 0 0 1-4 4H4"/>',
    "chat": f'<path {_L} d="M4 5h16a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H10l-5 4v-4H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1z"/>',
    "bicho": f'<rect {_L} x="7" y="8" width="10" height="12" rx="5"/><path {_L} d="M9 8a3 3 0 0 1 6 0M12 12v8M3 13h4M17 13h4M4 7l3 2M20 7l-3 2M4 20l3-2M20 20l-3-2"/>',
    "foco": f'<path {_L} d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/>',
    "campana": f'<path {_L} d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z"/><path {_L} d="M10 21h4"/>',
    "ecualizador": f'<path {_L} d="M6 4v16M12 4v16M18 4v16"/><rect {_R} x="3.5" y="13" width="5" height="3" rx="1.5"/><rect {_R} x="9.5" y="7" width="5" height="3" rx="1.5"/><rect {_R} x="15.5" y="15" width="5" height="3" rx="1.5"/>',
    "estrella": f'<path {_L} d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8L3.5 9.7l5.9-.9z"/>',
    "visto": f'<path {_L} d="M5 12.5l4.5 4.5L19 7"/>',
    "copiar": f'<rect {_L} x="8" y="8" width="12" height="12" rx="2"/><path {_L} d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
    "sobre": f'<rect {_L} x="3" y="5" width="18" height="14" rx="2"/><path {_L} d="M3.5 6.5L12 13l8.5-6.5"/>',
    "basura": f'<path {_L} d="M4 7h16M10 7V4h4v3M6 7l1 13h10l1-13M10 11v6M14 11v6"/>',
    "duplicar": f'<rect {_L} x="8" y="8" width="12" height="12" rx="2"/><rect {_L} x="4" y="4" width="12" height="12" rx="2"/>',
    "cerrar": f'<path {_L} d="M6 6l12 12M18 6L6 18"/>',
    "metronomo": f'<path {_L} d="M9 3h6l4 18H5z"/><path {_L} d="M12 16l5-9M5 17h14"/>',
    "toque": f'<circle {_R} cx="12" cy="12" r="2.5"/><path {_L} d="M8 8a5.5 5.5 0 0 0 0 8M16 8a5.5 5.5 0 0 1 0 8M5 5a9.5 9.5 0 0 0 0 14M19 5a9.5 9.5 0 0 1 0 14"/>',
    "sol": f'<circle {_L} cx="12" cy="12" r="4"/><path {_L} d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    "luna": f'<path {_L} d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
    "nota": f'<path {_L} d="M9 18V5l11-2v13"/><circle {_R} cx="6.5" cy="18" r="2.5"/><circle {_R} cx="17.5" cy="16" r="2.5"/>',
    "audifonos": f'<path {_L} d="M4 15v-3a8 8 0 0 1 16 0v3"/><rect {_R} x="3" y="14" width="4.5" height="7" rx="1.5"/><rect {_R} x="16.5" y="14" width="4.5" height="7" rx="1.5"/>',
}

# símbolo con el que empieza el texto del botón → ícono
GLIFOS = {
    "▶": "play", "⏸": "pausa", "■": "stop", "⏮": "inicio", "◀": "atras",
    "+": "mas", "＋": "mas", "−": "menos", "⬇": "descargar", "🔍": "buscar", "✂": "tijera",
    "📁": "carpeta", "📂": "carpeta", "💾": "guardar", "↶": "deshacer", "↷": "rehacer", "⟳": "repetir",
    "💬": "chat", "🐞": "bicho", "💡": "foco", "🔔": "campana", "🎛": "ecualizador", "🪄": "estrella",
    "✔": "visto", "📋": "copiar", "✉": "sobre", "🗑": "basura", "⧉": "duplicar", "✕": "cerrar",
    "🥁": "metronomo", "👆": "toque", "☀": "sol", "☾": "luna", "🎧": "audifonos", "♪": "nota",
}

# nombre para lectores de pantalla de los botones que quedan solo con ícono
NOMBRES = {"inicio": "Ir al comienzo", "mas": "Más", "menos": "Menos", "metronomo": "Metrónomo",
           "deshacer": "Deshacer", "rehacer": "Rehacer", "basura": "Eliminar", "cerrar": "Cerrar",
           "repetir": "Actualizar", "play": "Escuchar", "stop": "Detener"}

_colores = {"normal": "#F5F3FF", "acento": "#12142B"}
_tamano = 20
_cache: dict[tuple[str, str], QIcon] = {}


def _ruta_svg(nombre: str, color: str):
    from ..config import carpeta_datos_app

    carpeta = carpeta_datos_app() / "interfaz"
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"icono_{nombre}_{color.lstrip('#')}.svg"
    if not ruta.exists():
        ruta.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 24 24">'
                        + FORMAS[nombre].replace("{c}", color) + "</svg>", encoding="utf-8")
    return ruta


def icono(nombre: str, color: str) -> QIcon:
    clave = (nombre, color)
    if clave not in _cache:
        try:
            _cache[clave] = QIcon(QPixmap(str(_ruta_svg(nombre, color))))
        except OSError:
            _cache[clave] = QIcon()
    return _cache[clave]


def separar(texto: str) -> tuple[str | None, str]:
    """«⬇  &Descargar» → ("descargar", "&Descargar"). Si no hay símbolo conocido: (None, texto)."""
    limpio = texto.lstrip()
    if not limpio:
        return None, texto
    primero, _, resto = limpio.partition(" ")
    nombre = GLIFOS.get(primero.replace("\ufe0f", ""))
    if nombre is None:
        return None, texto
    return nombre, resto.strip()


def _pintar(boton: QAbstractButton) -> None:
    nombre = boton.property("icono")
    if not nombre:
        return
    principal = boton.objectName() == "principal"
    boton.setIcon(icono(nombre, _colores["acento" if principal else "normal"]))
    boton.setIconSize(QSize(_tamano, _tamano))


def poner(boton: QAbstractButton, texto: str | None = None) -> None:
    """Pone el texto del botón cambiando su símbolo inicial por el ícono que corresponde."""
    texto = boton.text() if texto is None else texto
    nombre, resto = separar(texto)
    if nombre is None:
        if boton.property("icono"):
            boton.setProperty("icono", None)
            boton.setIcon(QIcon())
        boton.setText(texto)
        return
    boton.setProperty("icono", nombre)
    boton.setText(resto)
    if not resto and not boton.accessibleName():
        boton.setAccessibleName(NOMBRES.get(nombre, nombre))
    _pintar(boton)


def aplicar(raiz: QWidget, texto: str, texto_acento: str, escala: float) -> None:
    """Pone o recolorea los íconos de todos los botones (al iniciar y al cambiar tema o letra)."""
    global _tamano
    _colores["normal"], _colores["acento"] = texto, texto_acento
    _tamano = max(14, int(round(15 * escala)))
    aplicar_a(raiz)


def aplicar_a(raiz: QWidget) -> None:
    """Íconos para una ventana que se abre después (con los colores del tema actual)."""
    for boton in raiz.findChildren(QAbstractButton):
        if boton.property("icono"):
            _pintar(boton)
        elif type(boton).__name__ == "QPushButton":
            poner(boton)
