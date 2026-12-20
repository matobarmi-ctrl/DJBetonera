"""Informe de errores: un clic y Matías recibe lo necesario para arreglar el problema.

Junta la versión, el equipo y lo último del registro de errores (`registro.log`) y de cierres
inesperados (`cierres.log`, que escribe `faulthandler` si la app se cae de golpe). El informe
completo se guarda en el PC y se copia al portapapeles; el correo lleva un resumen que cabe en
un enlace (los enlaces muy largos no abren bien en Windows).
"""

from __future__ import annotations

import platform
import urllib.parse
import uuid
from datetime import datetime
from pathlib import Path

from . import __version__
from .config import carpeta_datos_app
from .recomendaciones import ASUNTO

MAX_ENLACE = 1900  # caracteres: ShellExecute y algunos navegadores cortan los enlaces más largos


def ruta_cierres() -> Path:
    return carpeta_datos_app() / "cierres.log"


def ruta_marca_en_uso() -> Path:
    return carpeta_datos_app() / "en_uso.txt"


def carpeta_informes() -> Path:
    ruta = carpeta_datos_app() / "informes"
    ruta.mkdir(parents=True, exist_ok=True)
    return ruta


def _cola(ruta: Path, maximo: int) -> str:
    try:
        texto = ruta.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return texto[-maximo:].strip()


def _errores_recientes(texto_registro: str, maximo: int) -> str:
    """Desde el último error (ERROR / CRITICAL) hacia el final; si no hay, nada."""
    lineas = texto_registro.splitlines()
    marcas = [i for i, linea in enumerate(lineas) if " ERROR " in linea or " CRITICAL " in linea]
    if not marcas:
        return ""
    return "\n".join(lineas[marcas[-1]:])[-maximo:]


class Informe:
    def __init__(self, nota: str = "", cierre_inesperado: bool = False):
        from .registro import ruta_registro

        self.id = uuid.uuid4().hex[:8]
        self.fecha = datetime.now().isoformat(timespec="seconds")
        self.nota = nota.strip()
        self.cierre_inesperado = cierre_inesperado
        self.registro = _cola(ruta_registro(), 30_000)
        self.cierres = _cola(ruta_cierres(), 6_000)

    def asunto(self) -> str:
        motivo = "cierre inesperado" if self.cierre_inesperado else "informe de errores"
        return f"{ASUNTO} Algo falló o se ve mal: {motivo} ({self.fecha[:10]})"

    def _cabecera(self) -> str:
        return (f"— Tipo: 🐞 Informe de errores{' (la app se cerró sola)' if self.cierre_inesperado else ''}\n"
                f"— Versión: DJ Betonera {__version__}\n"
                f"— Fecha: {self.fecha}\n"
                f"— Equipo: {platform.system()} {platform.release()} · Python {platform.python_version()}\n"
                f"— Código: {self.id}")

    def completo(self) -> str:
        partes = [self.nota or "(sin comentario)", "", self._cabecera()]
        if self.cierres:
            partes += ["", "=== Cierres inesperados (cierres.log) ===", self.cierres]
        partes += ["", "=== Registro (registro.log, lo último) ===", self.registro or "(vacío)"]
        return "\n".join(partes)

    def resumen(self, espacio: int) -> str:
        """Cuerpo corto para el enlace: comentario, datos y lo más reciente de los errores."""
        base = (f"{self.nota or 'Te envío el informe de errores de DJ Betonera.'}\n\n{self._cabecera()}\n\n"
                "(El informe completo quedó copiado: si quieres, pégalo aquí abajo con Ctrl+V.)\n")
        resto = max(0, espacio - len(base))
        detalle = ""
        if resto > 80:
            fuente = self.cierres or _errores_recientes(self.registro, 20_000) or self.registro
            if fuente:
                detalle = "\n--- Último error ---\n" + fuente[-(resto - 30):]
        return base + detalle

    def guardar(self) -> Path:
        ruta = carpeta_informes() / f"informe-{self.fecha[:19].replace(':', '')}-{self.id}.txt"
        ruta.write_text(self.completo(), encoding="utf-8")
        return ruta

    def enlace(self, correo: str) -> str:
        """Enlace de Gmail (o mailto) que no pasa de MAX_ENLACE caracteres."""
        es_gmail = correo.lower().endswith(("gmail.com", "googlemail.com"))

        def armar(cuerpo: str) -> str:
            if es_gmail:
                q = urllib.parse.urlencode({"view": "cm", "fs": "1", "to": correo, "su": self.asunto(),
                                            "body": cuerpo}, quote_via=urllib.parse.quote)
                return f"https://mail.google.com/mail/?{q}"
            q = urllib.parse.urlencode({"subject": self.asunto(), "body": cuerpo}, quote_via=urllib.parse.quote)
            return f"mailto:{urllib.parse.quote(correo, safe='@')}?{q}"

        espacio = 1500
        while espacio > 0:
            url = armar(self.resumen(espacio))
            if len(url) <= MAX_ENLACE:
                return url
            espacio -= 150
        return armar(self.resumen(0))


def marcar_inicio() -> bool:
    """Deja una marca mientras la app está abierta. Devuelve True si la vez anterior no se
    cerró bien (la marca seguía ahí)."""
    ruta = ruta_marca_en_uso()
    anterior = ruta.exists()
    try:
        ruta.write_text(datetime.now().isoformat(timespec="seconds"), encoding="utf-8")
    except OSError:
        pass
    return anterior


def marcar_cierre_normal() -> None:
    try:
        ruta_marca_en_uso().unlink()
    except OSError:
        pass
