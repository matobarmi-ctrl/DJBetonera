"""Temas visuales «neón» (azul noche y violeta) con alto contraste (WCAG AA o mejor en todos los textos).

Contrastes medidos (ver tests/test_contraste.py):
- Oscuro: texto 16.5:1, secundario 10.9:1, botón principal 6.2:1 (7.5:1 en su otro extremo), bordes 3.9:1.
- Claro: texto 17:1, secundario 10:1, botón principal 6.2:1, color de marca 6.7:1.
Mínimos WCAG 2.1 AA: 4.5:1 para texto y 3:1 para bordes y controles.
El foco del teclado siempre se ve con un borde grueso de color distinto.
"""

from __future__ import annotations

TEMAS = {
    "oscuro": {
        "fondo": "#12142B",
        "superficie": "#1E2142",
        "borde": "#7D78B8",
        "texto": "#F5F3FF",
        "texto2": "#C9C5EC",
        "acento": "#B57BFF",
        "acento2": "#8FA2FF",  # el botón principal y la barra de avance van de violeta a azul
        "marca": "#C99BFF",
        "texto_acento": "#12142B",
        "foco": "#4FE0F5",
        "error": "#FF8FA3",
        "exito": "#6EE7B7",
        "deshabilitado": "#8D89B5",
    },
    "claro": {
        "fondo": "#F6F4FF",
        "superficie": "#FFFFFF",
        "borde": "#6E6A92",
        "texto": "#17152B",
        "texto2": "#3E3A5C",
        "acento": "#B57BFF",
        "acento2": "#8FA2FF",
        "marca": "#6A2BD1",
        "texto_acento": "#17152B",
        "foco": "#006E9E",
        "error": "#B00020",
        "exito": "#1B6E2A",
        "deshabilitado": "#6E6A92",
    },
}

TAMANO_BASE_PT = 11.0


def _flechas(color: str) -> dict[str, str]:
    """Escribe flechas SVG del color del tema (las flechas nativas no respetan los colores)."""
    from ..config import carpeta_datos_app

    carpeta = carpeta_datos_app() / "interfaz"
    carpeta.mkdir(parents=True, exist_ok=True)
    formas = {"arriba": "M1 9 L8 2 L15 9", "abajo": "M1 2 L8 9 L15 2", "visto": "M2 6 L6 10 L14 1"}
    rutas = {}
    for nombre, d in formas.items():
        ruta = carpeta / f"flecha_{nombre}_{color.lstrip('#')}.svg"
        if not ruta.exists():
            ruta.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="11" viewBox="0 0 16 11">'
                            f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2.6" '
                            f'stroke-linecap="round" stroke-linejoin="round"/></svg>', encoding="utf-8")
        rutas[nombre] = ruta.as_posix()
    return rutas


def _interruptor(c: dict) -> dict[str, str]:
    """Casillas con forma de interruptor (como «Repeat songs»): apagado y encendido."""
    from ..config import carpeta_datos_app

    carpeta = carpeta_datos_app() / "interfaz"
    carpeta.mkdir(parents=True, exist_ok=True)
    clave = f"{c['texto2']}{c['acento']}{c['acento2']}{c['fondo']}".replace("#", "")
    dibujos = {
        "apagado": (f'<rect x="1" y="1" width="42" height="22" rx="11" fill="none" stroke="{c["texto2"]}" '
                    f'stroke-width="2"/><circle cx="12" cy="12" r="6.5" fill="{c["texto2"]}"/>'),
        "encendido": ('<defs><linearGradient id="g" x1="0" x2="1"><stop offset="0" stop-color="'
                      f'{c["acento"]}"/><stop offset="1" stop-color="{c["acento2"]}"/></linearGradient></defs>'
                      '<rect x="0" y="0" width="44" height="24" rx="12" fill="url(#g)"/>'
                      f'<circle cx="32" cy="12" r="7.5" fill="{c["fondo"]}"/>'),
    }
    rutas = {}
    for nombre, cuerpo in dibujos.items():
        ruta = carpeta / f"interruptor_{nombre}_{clave}.svg"
        if not ruta.exists():
            ruta.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="44" height="24" viewBox="0 0 44 24">'
                            f"{cuerpo}</svg>", encoding="utf-8")
        rutas[nombre] = ruta.as_posix()
    return rutas


def hoja_estilo(tema: str, escala: float) -> str:
    c = TEMAS.get(tema, TEMAS["oscuro"])
    flechas = _flechas(c["texto"])
    switch = _interruptor(c)
    degradado = f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {c['acento']}, stop:1 {c['acento2']})"
    pt = TAMANO_BASE_PT * escala
    grande = pt * 1.25
    titulo = pt * 1.6
    # Punto medio entre la app «grande» de antes y Audition: controles más bajos y menos relleno,
    # para que la línea de tiempo tenga espacio en una pantalla de notebook (1366×768).
    alto_boton = int(18 + 12 * escala)
    alto_campo = int(pt * 1.75)
    redondo = int(alto_boton / 2) + 5  # píldora (Qt dibuja esquinas rectas si el radio pasa de la mitad del alto)
    redondo_compacto = int(alto_boton * 0.4) + 3
    return f"""
    QWidget {{
        background: {c['fondo']};
        color: {c['texto']};
        font-size: {pt:.1f}pt;
    }}
    QLabel {{ background: transparent; }}
    QLabel#titulo {{ font-size: {titulo:.1f}pt; font-weight: 700; color: {c['marca']}; }}
    QLabel#subtitulo, QLabel.secundario, QLabel#detalle, QLabel#pie {{ color: {c['texto2']}; }}
    QLabel#estado {{ font-size: {grande:.1f}pt; }}
    QLabel#estado[tipo="error"] {{ color: {c['error']}; font-weight: 600; }}
    QLabel#estado[tipo="exito"] {{ color: {c['exito']}; font-weight: 600; }}
    QLabel#seccion {{ font-size: {grande:.1f}pt; font-weight: 700; }}

    QTabWidget::pane {{ border: 2px solid {c['borde']}; border-radius: 14px; top: 6px; }}
    QTabBar::tab {{
        background: {c['superficie']}; color: {c['texto']};
        padding: 5px 20px; margin-right: 6px;
        border: 2px solid {c['borde']}; border-radius: {int(pt * 1.1)}px;
        font-size: {pt * 1.1:.1f}pt; font-weight: 600;
    }}
    QTabBar::tab:hover {{ border-color: {c['marca']}; }}
    QTabBar::tab:selected {{ background: {degradado}; color: {c['texto_acento']}; border-color: {c['acento']}; }}
    QTabBar::tab:focus {{ border: 3px solid {c['foco']}; }}
    QTabWidget#pestanasLaterales QTabBar::tab {{ padding: 3px 14px; font-size: {pt:.1f}pt; }}

    QLineEdit, QComboBox, QListWidget, QSpinBox, QDoubleSpinBox {{
        background: {c['superficie']}; color: {c['texto']};
        border: 2px solid {c['borde']}; border-radius: 10px; padding: 3px 10px;
        selection-background-color: {c['acento']}; selection-color: {c['texto_acento']};
    }}
    QLineEdit {{ min-height: {alto_campo}px; }}
    QComboBox, QSpinBox, QDoubleSpinBox {{ min-height: {alto_campo}px; }}
    QCheckBox {{ spacing: 10px; padding: 3px; font-weight: 600; border: 2px solid transparent;
                 border-radius: 8px; }}
    QCheckBox::indicator {{
        width: {int(36 * escala)}px; height: {int(20 * escala)}px; image: url({switch['apagado']});
    }}
    QCheckBox::indicator:checked {{ image: url({switch['encendido']}); }}
    QGroupBox:disabled, QLabel:disabled {{ color: {c['deshabilitado']}; }}
    QAbstractSpinBox {{ padding-right: {int(30 * escala)}px; }}
    QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{
        width: {int(26 * escala)}px; background: {c['fondo']}; border-left: 2px solid {c['borde']};
    }}
    QAbstractSpinBox::up-button {{ subcontrol-position: top right; border-top-right-radius: 6px;
                                   border-bottom: 1px solid {c['borde']}; }}
    QAbstractSpinBox::down-button {{ subcontrol-position: bottom right; border-bottom-right-radius: 6px; }}
    QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover {{ background: {c['superficie']}; }}
    QAbstractSpinBox::up-arrow {{ image: url({flechas['arriba']}); width: {int(12 * escala)}px; height: {int(8 * escala)}px; }}
    QAbstractSpinBox::down-arrow {{ image: url({flechas['abajo']}); width: {int(12 * escala)}px; height: {int(8 * escala)}px; }}
    QComboBox::drop-down {{ width: {int(30 * escala)}px; border-left: 2px solid {c['borde']}; }}
    QComboBox::down-arrow {{ image: url({flechas['abajo']}); width: {int(12 * escala)}px; height: {int(8 * escala)}px; }}
    QComboBox QAbstractItemView {{
        background: {c['superficie']}; color: {c['texto']};
        selection-background-color: {c['acento']}; selection-color: {c['texto_acento']};
    }}
    QListWidget::item {{ padding: 5px; }}
    QListWidget::item:selected {{ background: {c['acento']}; color: {c['texto_acento']}; }}

    QPushButton {{
        background: {c['superficie']}; color: {c['texto']};
        border: 2px solid {c['borde']}; border-radius: {redondo}px;
        padding: 4px 16px; min-height: {alto_boton}px; font-weight: 600;
    }}
    QPushButton:hover {{ border-color: {c['marca']}; background: {c['fondo']}; }}
    QPushButton:pressed {{ border-color: {c['acento2']}; }}
    QPushButton#principal {{
        background: {degradado}; color: {c['texto_acento']};
        border-color: {c['acento']}; font-size: {grande:.1f}pt; padding: 6px 26px;
    }}
    QPushButton#principal:hover {{ border-color: {c['texto']}; }}
    QPushButton#principal[compacto="true"] {{ font-size: {pt * 1.05:.1f}pt; padding: 2px 18px;
                                               border-radius: {redondo_compacto + 4}px; }}
    QPushButton:disabled {{ color: {c['deshabilitado']}; border-color: {c['deshabilitado']};
                            background: {c['fondo']}; }}
    QPushButton#principal:disabled {{ background: {c['superficie']}; color: {c['deshabilitado']}; }}

    QLineEdit:focus, QComboBox:focus, QListWidget:focus, QPushButton:focus,
    QSpinBox:focus, QDoubleSpinBox:focus,
    QRadioButton:focus, QCheckBox:focus {{
        border: 3px solid {c['foco']};
    }}

    QRadioButton {{ spacing: 10px; padding: 3px; font-weight: 600; border: 2px solid transparent;
                    border-radius: 8px; }}
    QRadioButton::indicator {{
        width: {int(16 * escala)}px; height: {int(16 * escala)}px;
        border: 2px solid {c['texto2']}; border-radius: {int(8 * escala) + 2}px;
        background: {c['superficie']};
    }}
    QRadioButton::indicator:checked {{
        background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
            stop:0 {c['acento2']}, stop:0.35 {c['marca']}, stop:0.62 {c['marca']}, stop:0.7 {c['superficie']});
        border-color: {c['marca']};
    }}
    QRadioButton::indicator:disabled {{ border-color: {c['deshabilitado']}; }}

    QGroupBox {{
        border: 2px solid {c['borde']}; border-radius: 14px; margin-top: {int(pt * 1.6)}px;
        padding: 10px; font-weight: 700;
    }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 14px; padding: 0 6px; }}

    QProgressBar {{
        border: 2px solid {c['borde']}; border-radius: {int(10 * escala)}px; background: {c['superficie']};
        min-height: {int(18 * escala)}px; text-align: center; color: {c['texto']}; font-weight: 700;
    }}
    QProgressBar::chunk {{ background: {degradado}; border-radius: {int(8 * escala)}px; }}

    QFrame#zonaArrastre {{
        border: 3px dashed {c['borde']}; border-radius: 18px; background: {c['superficie']};
    }}
    QFrame#zonaArrastre[activa="true"] {{ border-color: {c['marca']}; }}

    QLabel#reloj {{ color: {c['marca']}; background: {c['fondo']};
                    border: 2px solid {c['marca']}; border-radius: 10px; padding: 2px 12px; }}
    QPushButton:checked {{ background: {degradado}; color: {c['texto_acento']}; border-color: {c['acento']}; }}
    QPushButton#botonCompacto {{ min-height: {int(alto_boton * 0.8)}px; padding: 2px 10px;
                                 border-radius: {redondo_compacto}px; }}
    QPushButton#botonPista {{ min-height: 0px; padding: 2px 4px; font-size: {pt * 0.85:.1f}pt; }}
    QPushButton#botonPista {{ border-radius: 8px; }}
    QPushButton#botonPista:checked {{ background: {degradado}; color: {c['texto_acento']}; border-color: {c['acento']}; }}
    QFrame#cabeceraPista {{ background: {c['superficie']}; }}
    QFrame#cabeceraPista QLineEdit {{ min-height: 0px; padding: 2px 6px; font-size: {pt * 0.9:.1f}pt; }}
    QTreeWidget {{ background: {c['superficie']}; color: {c['texto']}; border: 2px solid {c['borde']};
                   border-radius: 8px; padding: 4px; }}
    QTreeWidget::item {{ padding: 4px 2px; }}
    QTreeWidget::item:selected {{ background: {c['acento']}; color: {c['texto_acento']}; }}
    QTreeWidget:focus {{ border: 3px solid {c['foco']}; }}
    QSlider::groove:horizontal {{ height: 6px; background: {c['borde']}; border-radius: 3px; }}
    QSlider::sub-page:horizontal {{ background: {degradado}; border-radius: 3px; }}
    QSlider::handle:horizontal {{
        background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
            stop:0 {c['texto']}, stop:0.45 {c['texto']}, stop:0.55 {c['acento']}, stop:1 {c['acento']});
        width: 18px; margin: -7px 0; border-radius: 9px;
    }}
    QSlider:focus {{ border: 2px solid {c['foco']}; border-radius: 4px; }}
    QSplitter::handle {{ background: {c['borde']}; }}
    QSplitter::handle:horizontal {{ width: 4px; }}
    QSplitter::handle:vertical {{ height: 4px; }}
    QMenu {{ background: {c['superficie']}; color: {c['texto']}; border: 2px solid {c['borde']}; padding: 4px; }}
    QMenu::item {{ padding: 6px 24px; }}
    QMenu::item:selected {{ background: {c['acento']}; color: {c['texto_acento']}; }}
    QGraphicsView {{ border: 2px solid {c['borde']}; }}
    QToolTip {{ background: {c['superficie']}; color: {c['texto']}; border: 2px solid {c['marca']};
                padding: 8px; font-size: {pt:.1f}pt; }}
    QScrollBar:vertical {{ width: {int(14 * escala)}px; background: {c['fondo']}; }}
    QScrollBar::handle:vertical {{ background: {c['borde']}; border-radius: 6px; min-height: 30px; }}
    QScrollBar::handle:vertical:hover {{ background: {c['marca']}; }}
    """
