"""Ideas y problemas que William anota desde la app, para mejorarla.

Se guardan en un archivo JSON en la carpeta de datos de la app (nunca se pierden) y,
si hay un correo configurado, se pueden enviar con un asunto fijo
«[DJ Betonera] …» para que una revisión (persona o agente) las encuentre fácil.
"""

from __future__ import annotations

import json
import os
import platform
import urllib.parse
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from . import __version__
from .config import carpeta_datos_app

TIPOS = {
    "idea": "💡 Idea o mejora",
    "problema": "🐞 Algo falló o se ve mal",
    "gusta": "❤️ Algo que me gustó",
}
ASUNTO = "[DJ Betonera]"
CORREO_PREDETERMINADO = "matias.shen99@gmail.com"


@dataclass
class Recomendacion:
    texto: str
    tipo: str = "idea"
    fecha: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    version: str = __version__
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    enviada: bool = False

    def asunto(self) -> str:
        corto = " ".join(self.texto.split())[:60]
        return f"{ASUNTO} {TIPOS.get(self.tipo, 'Idea').split(' ', 1)[1]}: {corto}"

    def cuerpo(self) -> str:
        return (f"{self.texto.strip()}\n\n"
                f"— Tipo: {TIPOS.get(self.tipo, self.tipo)}\n"
                f"— Versión: DJ Betonera {self.version}\n"
                f"— Fecha: {self.fecha}\n"
                f"— Equipo: {platform.system()} {platform.release()}\n"
                f"— Código: {self.id}")


def ruta_archivo() -> Path:
    return carpeta_datos_app() / "recomendaciones.json"


def cargar(ruta: Path | None = None) -> list[Recomendacion]:
    ruta = ruta or ruta_archivo()
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    lista = []
    for d in datos if isinstance(datos, list) else []:
        try:
            lista.append(Recomendacion(**{k: v for k, v in d.items() if k in Recomendacion.__dataclass_fields__}))
        except TypeError:
            continue
    return lista


def guardar_todas(lista: list[Recomendacion], ruta: Path | None = None) -> None:
    ruta = ruta or ruta_archivo()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_suffix(".tmp")
    temporal.write_text(json.dumps([asdict(r) for r in lista], ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporal, ruta)


def agregar(texto: str, tipo: str = "idea", ruta: Path | None = None) -> Recomendacion:
    texto = texto.strip()
    if not texto:
        raise ValueError("Escribe tu idea antes de guardarla.")
    r = Recomendacion(texto=texto, tipo=tipo if tipo in TIPOS else "idea")
    lista = cargar(ruta)
    lista.insert(0, r)
    guardar_todas(lista, ruta)
    return r


def marcar_enviada(id_: str, ruta: Path | None = None) -> None:
    lista = cargar(ruta)
    for r in lista:
        if r.id == id_:
            r.enviada = True
    guardar_todas(lista, ruta)


def enlace_gmail(r: Recomendacion, correo: str) -> str:
    q = urllib.parse.urlencode({"view": "cm", "fs": "1", "to": correo, "su": r.asunto(), "body": r.cuerpo()},
                               quote_via=urllib.parse.quote)
    return f"https://mail.google.com/mail/?{q}"


def enlace_correo(r: Recomendacion, correo: str) -> str:
    q = urllib.parse.urlencode({"subject": r.asunto(), "body": r.cuerpo()}, quote_via=urllib.parse.quote)
    return f"mailto:{urllib.parse.quote(correo, safe='@')}?{q}"
