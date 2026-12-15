"""Verifica que los temas cumplan los mínimos de contraste WCAG 2.1 AA."""

import pytest

from djbetonera.ui.estilos import TEMAS


def _luminancia(hexa: str) -> float:
    h = hexa.lstrip("#")
    canales = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in canales]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contraste(a: str, b: str) -> float:
    la, lb = sorted((_luminancia(a), _luminancia(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


TEXTO = [("texto", "fondo"), ("texto", "superficie"), ("texto2", "fondo"), ("texto2", "superficie"),
         ("texto_acento", "acento"), ("error", "fondo"), ("exito", "fondo"), ("marca", "fondo"),
         ("deshabilitado", "fondo")]
CONTROLES = [("borde", "fondo"), ("borde", "superficie"), ("foco", "fondo"), ("foco", "superficie"),
             ("marca", "superficie")]


@pytest.mark.parametrize("tema", list(TEMAS))
def test_texto_aa(tema):
    c = TEMAS[tema]
    for fg, bg in TEXTO:
        assert contraste(c[fg], c[bg]) >= 4.5, f"{tema}: {fg} sobre {bg}"


@pytest.mark.parametrize("tema", list(TEMAS))
def test_controles_aa(tema):
    c = TEMAS[tema]
    for fg, bg in CONTROLES:
        assert contraste(c[fg], c[bg]) >= 3.0, f"{tema}: {fg} sobre {bg}"
