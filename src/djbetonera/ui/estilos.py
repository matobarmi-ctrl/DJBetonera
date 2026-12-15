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


def hoja_estilo(tema: str, escala: float) -> str:
    c = TEMAS.get(tema, TEMAS["oscuro"])
    pt = TAMANO_BASE_PT * escala
    grande = pt * 1.25
    titulo = pt * 1.9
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

    QLineEdit, QComboBox, QListWidget {{
        background: {c['superficie']}; color: {c['texto']};
        border: 2px solid {c['borde']}; border-radius: 8px; padding: 8px 10px;
        selection-background-color: {c['acento']}; selection-color: {c['texto_acento']};
    }}
    QLineEdit {{ min-height: {alto_boton - 20}px; }}
    QComboBox {{ min-height: {alto_boton - 20}px; }}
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

    QToolTip {{ background: {c['superficie']}; color: {c['texto']}; border: 2px solid {c['borde']};
                padding: 6px; }}
    QScrollBar:vertical {{ width: {int(14 * escala)}px; background: {c['fondo']}; }}
    QScrollBar::handle:vertical {{ background: {c['borde']}; border-radius: 6px; min-height: 30px; }}
    """
