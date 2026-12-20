"""Punto de entrada: `python -m djbetonera` o el ejecutable DJBetonera.exe."""

from __future__ import annotations

import multiprocessing
import sys


def main() -> int:
    multiprocessing.freeze_support()  # necesario para el .exe de Windows

    # En el .exe sin consola no hay stdout/stderr: algunas librerías escriben ahí.
    import os

    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115

    from .config import preparar_entorno

    preparar_entorno()
    from . import registro

    registro.instalar()

    if "--diagnostico" in sys.argv:
        from .diagnostico import ejecutar

        return ejecutar()

    from PySide6.QtGui import QFont, QIcon
    from PySide6.QtWidgets import QApplication

    from . import NOMBRE_APP
    from .ui.ventana import VentanaPrincipal

    app = QApplication(sys.argv)
    from .ui.tutorial import EstiloTutorial

    app.setStyle(EstiloTutorial())  # globos de ayuda con pausa y duración cómodas
    app.setApplicationName(NOMBRE_APP)
    app.setOrganizationName("DJBetonera")
    fuente = QFont("Segoe UI" if sys.platform == "win32" else app.font().family())
    app.setFont(fuente)
    from .config import carpeta_recursos

    icono = carpeta_recursos() / "recursos" / "icono.png"
    if icono.is_file():
        app.setWindowIcon(QIcon(str(icono)))

    from . import informes

    se_cerro_sola = informes.marcar_inicio()
    ventana = VentanaPrincipal()
    ventana.show()
    from PySide6.QtCore import QTimer

    from .ui.bienvenida import mostrar_si_corresponde

    QTimer.singleShot(400, lambda: mostrar_si_corresponde(ventana, ventana.prefs))
    if se_cerro_sola:
        from .ui.informe import ofrecer_tras_cierre

        QTimer.singleShot(1500, lambda: ofrecer_tras_cierre(ventana, ventana.prefs))
    codigo = app.exec()
    informes.marcar_cierre_normal()
    return codigo


if __name__ == "__main__":
    sys.exit(main())
