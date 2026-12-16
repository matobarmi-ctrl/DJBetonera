"""Temas visuales con alto contraste (WCAG AA o mejor en todos los textos).

Contrastes medidos (ver tests/test_contraste.py):
- Oscuro: texto 16.6:1, secundario 9.9:1, botón principal 10:1, bordes 4:1.
- Claro: texto 17:1, secundario 10:1, botón principal 8.4:1, color de marca 5.3:1.
Mínimos WCAG 2.1 AA: 4.5:1 para texto y 3:1 para bordes y controles.
El foco del teclado siempre se ve con un borde grueso de color distinto.
"""

from __future__ import annotations

TEMAS = {
    "oscuro": {
        "fondo": "#141518",
        "superficie": "#1F2126",
        "borde": "#73777F",
        "texto": "#F4F4F5",
        "texto2": "#C9CBD1",
        "acento": "#FFB020",
        "marca": "#FFB020",
        "texto_acento": "#141518",
        "foco": "#5CC8FF",
        "error": "#FF8A80",
        "exito": "#7CE38B",
        "deshabilitado": "#8A8D94",
    },
    "claro": {
        "fondo": "#FAFAF7",
        "superficie": "#FFFFFF",
        "borde": "#6B6F78",
        "texto": "#17181B",
        "texto2": "#3F4248",
        "acento": "#F5A100",
        "marca": "#9A5800",
        "texto_acento": "#17181B",
        "foco": "#0057B8",
        "error": "#B00020",
        "exito": "#1B6E2A",
        "deshabilitado": "#6B6F78",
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


def hoja_estilo(tema: str, escala: float) -> str:
    c = TEMAS.get(tema, TEMAS["oscuro"])
    flechas = _flechas(c["texto"])
    visto = _flechas("#FFFFFF" if tema == "claro" else c["texto_acento"])["visto"]
    pt = TAMANO_BASE_PT * escala
    grande = pt * 1.25
    titulo = pt * 1.6
    alto_boton = int(28 + 16 * escala)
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

    QTabWidget::pane {{ border: 2px solid {c['borde']}; border-radius: 10px; top: -2px; }}
    QTabBar::tab {{
        background: {c['superficie']}; color: {c['texto']};
        padding: 12px 26px; margin-right: 6px;
        border: 2px solid {c['borde']}; border-bottom: none;
        border-top-left-radius: 10px; border-top-right-radius: 10px;
        font-size: {grande:.1f}pt; font-weight: 600;
    }}
    QTabBar::tab:selected {{ background: {c['acento']}; color: {c['texto_acento']}; }}
    QTabBar::tab:focus {{ border: 3px solid {c['foco']}; }}
    QTabWidget#pestanasLaterales QTabBar::tab {{ padding: 6px 16px; font-size: {pt:.1f}pt; }}

    QLineEdit, QComboBox, QListWidget, QSpinBox, QDoubleSpinBox {{
        background: {c['superficie']}; color: {c['texto']};
        border: 2px solid {c['borde']}; border-radius: 8px; padding: 8px 10px;
        selection-background-color: {c['acento']}; selection-color: {c['texto_acento']};
    }}
    QLineEdit {{ min-height: {alto_boton - 20}px; }}
    QComboBox, QSpinBox, QDoubleSpinBox {{ min-height: {alto_boton - 20}px; }}
    QCheckBox {{ spacing: 12px; padding: 6px; font-weight: 600; border: 2px solid transparent;
                 border-radius: 8px; }}
    QCheckBox::indicator {{
        width: {int(18 * escala)}px; height: {int(18 * escala)}px;
        border: 2px solid {c['texto2']}; border-radius: 5px; background: {c['superficie']};
    }}
    QCheckBox::indicator:checked {{ background: {c['marca']}; border-color: {c['marca']}; image: url({visto}); }}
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
    QListWidget::item {{ padding: 8px; }}
    QListWidget::item:selected {{ background: {c['acento']}; color: {c['texto_acento']}; }}

    QPushButton {{
        background: {c['superficie']}; color: {c['texto']};
        border: 2px solid {c['borde']}; border-radius: 10px;
        padding: 8px 18px; min-height: {alto_boton}px; font-weight: 600;
    }}
    QPushButton:hover {{ border-color: {c['marca']}; }}
    QPushButton#principal {{
        background: {c['acento']}; color: {c['texto_acento']};
        border-color: {c['acento']}; font-size: {grande:.1f}pt; padding: 10px 28px;
    }}
    QPushButton:disabled {{ color: {c['deshabilitado']}; border-color: {c['deshabilitado']};
                            background: {c['fondo']}; }}
    QPushButton#principal:disabled {{ background: {c['superficie']}; color: {c['deshabilitado']}; }}

    QLineEdit:focus, QComboBox:focus, QListWidget:focus, QPushButton:focus,
    QSpinBox:focus, QDoubleSpinBox:focus,
    QRadioButton:focus, QCheckBox:focus {{
        border: 3px solid {c['foco']};
    }}

    QRadioButton {{ spacing: 12px; padding: 6px; font-weight: 600; border: 2px solid transparent;
                    border-radius: 8px; }}
    QRadioButton::indicator {{
        width: {int(16 * escala)}px; height: {int(16 * escala)}px;
        border: 2px solid {c['texto2']}; border-radius: {int(8 * escala) + 2}px;
        background: {c['superficie']};
    }}
    QRadioButton::indicator:checked {{
        background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
            stop:0 {c['marca']}, stop:0.55 {c['marca']}, stop:0.65 {c['superficie']});
        border-color: {c['marca']};
    }}
    QRadioButton::indicator:disabled {{ border-color: {c['deshabilitado']}; }}

    QGroupBox {{
        border: 2px solid {c['borde']}; border-radius: 10px; margin-top: {int(pt * 1.6)}px;
        padding: 14px; font-weight: 700;
    }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 14px; padding: 0 6px; }}

    QProgressBar {{
        border: 2px solid {c['borde']}; border-radius: 8px; background: {c['superficie']};
        min-height: {int(18 * escala)}px; text-align: center; color: {c['texto']}; font-weight: 700;
    }}
    QProgressBar::chunk {{ background: {c['marca']}; border-radius: 6px; }}

    QFrame#zonaArrastre {{
        border: 3px dashed {c['borde']}; border-radius: 12px; background: {c['superficie']};
    }}
    QFrame#zonaArrastre[activa="true"] {{ border-color: {c['marca']}; }}

    QLabel#reloj {{ color: {c['marca']}; background: {c['superficie']};
                    border: 2px solid {c['borde']}; border-radius: 8px; padding: 6px 12px; }}
    QPushButton:checked {{ background: {c['marca']}; color: {c['fondo']}; border-color: {c['marca']}; }}
    QPushButton#botonCompacto {{ min-height: {int(alto_boton * 0.7)}px; padding: 4px 10px; }}
    QPushButton#botonPista {{ min-height: 0px; padding: 2px 4px; font-size: {pt * 0.85:.1f}pt; }}
    QPushButton#botonPista:checked {{ background: {c['marca']}; color: {c['fondo']}; border-color: {c['marca']}; }}
    QFrame#cabeceraPista {{ background: {c['superficie']}; }}
    QFrame#cabeceraPista QLineEdit {{ min-height: 0px; padding: 2px 6px; font-size: {pt * 0.9:.1f}pt; }}
    QTreeWidget {{ background: {c['superficie']}; color: {c['texto']}; border: 2px solid {c['borde']};
                   border-radius: 8px; padding: 4px; }}
    QTreeWidget::item {{ padding: 4px 2px; }}
    QTreeWidget::item:selected {{ background: {c['acento']}; color: {c['texto_acento']}; }}
    QTreeWidget:focus {{ border: 3px solid {c['foco']}; }}
    QSlider::groove:horizontal {{ height: 6px; background: {c['borde']}; border-radius: 3px; }}
    QSlider::handle:horizontal {{ background: {c['marca']}; width: 16px; margin: -6px 0; border-radius: 8px; }}
    QSlider:focus {{ border: 2px solid {c['foco']}; border-radius: 4px; }}
    QSplitter::handle {{ background: {c['borde']}; }}
    QSplitter::handle:horizontal {{ width: 4px; }}
    QSplitter::handle:vertical {{ height: 4px; }}
    QMenu {{ background: {c['superficie']}; color: {c['texto']}; border: 2px solid {c['borde']}; padding: 4px; }}
    QMenu::item {{ padding: 8px 26px; }}
    QMenu::item:selected {{ background: {c['acento']}; color: {c['texto_acento']}; }}
    QGraphicsView {{ border: 2px solid {c['borde']}; }}
    QToolTip {{ background: {c['superficie']}; color: {c['texto']}; border: 2px solid {c['marca']};
                padding: 8px; font-size: {pt:.1f}pt; }}
    QScrollBar:vertical {{ width: {int(14 * escala)}px; background: {c['fondo']}; }}
    QScrollBar::handle:vertical {{ background: {c['borde']}; border-radius: 6px; min-height: 30px; }}
    """
