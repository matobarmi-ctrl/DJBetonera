"""Línea de tiempo multipista al estilo Audition: regla en compases, pistas, clips con onda."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QCursor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsItem,
    QGraphicsLineItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ... import mezclador as mz
from ...audio import SR
from ...editor.motor import PICOS_POR
from ...editor.sesion import Clip

if TYPE_CHECKING:
    from .pestana_editor import PestanaEditor

MIME = "application/x-djbetonera-audio"
ALTO_PISTA = 104
ANCHO_CABECERA = 224  # columna con el nombre, M/S/✕ y volumen de cada pista
ALTO_REGLA = 34
BORDE = 9  # píxeles sensibles en los bordes del clip


def color(hexa: str, factor: float = 1.0, alfa: int = 255) -> QColor:
    c = QColor(hexa)
    if factor != 1.0:
        c = c.lighter(int(100 * factor)) if factor > 1 else c.darker(int(100 / factor))
    c.setAlpha(alfa)
    return c


# ---------------------------------------------------------------------------
# Clip
# ---------------------------------------------------------------------------

class ClipItem(QGraphicsItem):
    def __init__(self, vista: "VistaPistas", clip: Clip):
        super().__init__()
        self.vista = vista
        self.clip_id = clip.id
        self._modo = ""
        self._orig: dict = {}
        self._editado = False
        self._cache_onda: tuple | None = None
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.ItemUsesExtendedStyleOption, True)  # para dibujar solo lo visible
        self.setAcceptHoverEvents(True)
        self.setToolTip(clip.nombre)
        self.sincronizar()

    @property
    def clip(self) -> Clip:
        return self.vista.editor.sesion.clip(self.clip_id)

    @property
    def ancho(self) -> float:
        s = self.vista.editor.sesion
        c = self.clip
        if c is None:  # el clip ya no existe (se abrió otra mezcla): se quita en el próximo reconstruir
            return 4.0
        return max(4.0, c.duracion * s.bpm / 60.0 * self.vista.px_pulso)

    def sincronizar(self) -> None:
        c = self.clip
        if c is None:
            return
        s = self.vista.editor.sesion
        self.prepareGeometryChange()
        fila = max(0, s.indice_pista(c.pista))
        self.setPos(c.inicio * self.vista.px_pulso, fila * ALTO_PISTA + 3)
        self.setZValue(2 if self.isSelected() else 1)
        self.update()

    def boundingRect(self) -> QRectF:  # noqa: N802
        return QRectF(0, 0, self.ancho, ALTO_PISTA - 6)

    # ----------------------------------------------------------- dibujo
    def _valores_onda(self, w: float) -> np.ndarray | None:
        """Altura de la onda por cada columna de 2 px (vectorizado y en caché)."""
        c = self.clip
        ed = self.vista.editor
        picos = ed.motor.picos(c, ed.sesion.bpm)
        if picos is None or len(picos) == 0:
            return None
        clave = (round(w), round(c.desde, 3), round(c.duracion, 3), id(picos))
        if self._cache_onda and self._cache_onda[0] == clave:
            return self._cache_onda[1]
        columnas = max(1, int(w / 2))
        i0 = c.desde * SR / PICOS_POR
        i1 = (c.desde + c.duracion) * SR / PICOS_POR
        inicios = np.clip(np.linspace(i0, i1, columnas, endpoint=False).astype(np.int64), 0, len(picos) - 1)
        valores = np.maximum.reduceat(picos, inicios) if len(inicios) else np.zeros(0, np.float32)
        # reduceat con índices repetidos devuelve un solo valor: está bien para el dibujo
        valores = np.clip(valores.astype(np.float32), 0, 1)
        valores[inicios >= len(picos) - 1] = 0
        self._cache_onda = (clave, valores)
        return valores

    def _onda(self, w: float, h: float, x0: float = 0.0, x1: float | None = None) -> QPainterPath | None:
        """Camino de la onda solo entre x0 y x1 (la parte visible): rápido aunque el clip mida
        decenas de miles de píxeles con mucho zoom."""
        valores = self._valores_onda(w)
        if valores is None:
            return None
        x1 = w if x1 is None else x1
        a = max(0, int(x0 // 2) - 1)
        b = min(len(valores), int(x1 // 2) + 2)
        if b <= a:
            return QPainterPath()
        medio = 18 + (h - 18) / 2
        alto = (h - 22) / 2
        xs = np.arange(a, b) * 2.0
        tramo = valores[a:b]
        camino = QPainterPath()
        camino.moveTo(float(xs[0]), medio)
        for x, v in zip(xs, tramo):
            camino.lineTo(float(x), float(medio - v * alto))
        for x, v in zip(xs[::-1], tramo[::-1]):
            camino.lineTo(float(x), float(medio + v * alto))
        camino.closeSubpath()
        return camino

    def paint(self, p: QPainter, _opt, _w=None) -> None:
        c = self.clip
        if c is None:
            return
        ed = self.vista.editor
        pista = ed.sesion.pista(c.pista)
        base = pista.color if pista else "#888888"
        w, h = self.ancho, ALTO_PISTA - 6
        tema = ed.colores
        p.setRenderHint(QPainter.Antialiasing, True)
        cuerpo = QRectF(0, 0, w, h)
        p.setPen(Qt.NoPen)
        p.setBrush(color(base, 0.55 if tema["oscuro"] else 1.35))
        p.drawRoundedRect(cuerpo, 5, 5)
        # franja del título
        p.setBrush(color(base, 0.8 if tema["oscuro"] else 1.1))
        p.drawRoundedRect(QRectF(0, 0, w, 18), 5, 5)
        lista = ed.motor.lista(c, ed.sesion.bpm)
        visible = getattr(_opt, "exposedRect", None)
        if visible is not None and not visible.isEmpty():
            onda = self._onda(w, h, visible.left(), visible.right()) if lista else None
        else:
            onda = self._onda(w, h) if lista else None
        if onda is not None:
            p.setBrush(color(base, 1.2 if tema["oscuro"] else 0.6))
            p.drawPath(onda)
        else:
            p.setBrush(QBrush(color(base, 1.2, 120), Qt.BDiagPattern))
            p.drawRect(QRectF(0, 18, w, h - 18))
        # fundidos
        px_s = ed.sesion.bpm / 60.0 * self.vista.px_pulso
        fi, fo = c.fundido_entrada * px_s, c.fundido_salida * px_s
        p.setPen(QPen(QColor(tema["texto"]), 2))
        if fi > 1:
            p.drawLine(QPointF(0, h), QPointF(fi, 18))
        if fo > 1:
            p.drawLine(QPointF(w - fo, 18), QPointF(w, h))
        # manijas de fundido (cuadritos arriba, como Audition)
        p.setBrush(QColor(tema["texto"]))
        p.setPen(QPen(QColor(tema["fondo"]), 1))
        for x in (fi, w - fo):
            p.drawRect(QRectF(min(max(x - 5, 0), w - 10), 19, 10, 10))
        # textos
        p.setPen(QColor(tema["texto"]))
        fuente = QFont(p.font())
        fuente.setBold(True)
        fuente.setPointSizeF(max(8.0, fuente.pointSizeF() * 0.85))
        p.setFont(fuente)
        texto = c.nombre if lista else f"{c.nombre}  ·  preparando…"
        if c.efecto != "ninguno":
            texto += f"   [fx {mz.EFECTOS[c.efecto].split(' (')[0].lower()}]"
        if c.version != "completa":
            texto += f"   [{mz.VERSIONES[c.version].split(' (')[0].lower()}]"
        p.drawText(QRectF(6, 0, max(0, w - 12), 18), Qt.AlignVCenter | Qt.AlignLeft, texto)
        # borde (seleccionado = grueso, color de foco)
        p.setBrush(Qt.NoBrush)
        if self.isSelected():
            p.setPen(QPen(QColor(tema["foco"]), 3))
        else:
            p.setPen(QPen(color(base, 1.4 if tema["oscuro"] else 0.7), 1.5))
        p.drawRoundedRect(cuerpo.adjusted(1, 1, -1, -1), 5, 5)

    # ----------------------------------------------------------- mouse
    def _zona(self, pos: QPointF) -> str:
        c = self.clip
        w = self.ancho
        px_s = self.vista.editor.sesion.bpm / 60.0 * self.vista.px_pulso
        fi, fo = c.fundido_entrada * px_s, w - c.fundido_salida * px_s
        if 17 <= pos.y() <= 32:
            if abs(pos.x() - fi) <= 8:
                return "fundido_entrada"
            if abs(pos.x() - fo) <= 8:
                return "fundido_salida"
        if pos.x() <= BORDE:
            return "recortar_izq"
        if pos.x() >= w - BORDE:
            return "recortar_der"
        return "mover"

    def hoverMoveEvent(self, e) -> None:  # noqa: N802
        zona = self._zona(e.pos())
        cursores = {"recortar_izq": Qt.SizeHorCursor, "recortar_der": Qt.SizeHorCursor,
                    "fundido_entrada": Qt.PointingHandCursor, "fundido_salida": Qt.PointingHandCursor,
                    "mover": Qt.OpenHandCursor}
        self.setCursor(QCursor(cursores[zona]))
        consejos = {
            "recortar_izq": ("Recortar el inicio", "Arrastra el borde hacia la derecha para que el clip empiece más tarde."),
            "recortar_der": ("Recortar el final", "Arrastra el borde hacia la izquierda para que el clip termine antes."),
            "fundido_entrada": ("Fundido de entrada", "Arrastra el cuadrito hacia la derecha para que el sonido entre de a poco."),
            "fundido_salida": ("Fundido de salida", "Arrastra el cuadrito hacia la izquierda para que el sonido se vaya apagando."),
            "mover": (self.clip.nombre, "Arrástralo para moverlo (también a otra pista). Clic derecho: efectos, versión, "
                                        "dividir, duplicar. Doble clic: todas sus propiedades."),
        }
        titulo, texto = consejos[zona]
        self.setToolTip(f"<table width='380'><tr><td><b>💡 {titulo}</b><br>{texto}</td></tr></table>")

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.RightButton:
            self.vista.seleccionar(self.clip_id)
            self.vista.menu_clip(self.clip_id, e.screenPos())
            e.accept()
            return
        if e.button() != Qt.LeftButton:
            return
        self.vista.seleccionar(self.clip_id)
        self._modo = self._zona(e.pos())
        c = self.clip
        self._orig = {"inicio": c.inicio, "desde": c.desde, "duracion": c.duracion, "pista": c.pista,
                      "fi": c.fundido_entrada, "fo": c.fundido_salida, "x": e.scenePos().x(),
                      "y": e.scenePos().y(), "local_x": e.pos().x()}
        self._editado = False
        if self._modo == "mover":
            self.setCursor(QCursor(Qt.ClosedHandCursor))
        e.accept()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if not self._modo:
            return
        ed = self.vista.editor
        s = ed.sesion
        c = self.clip
        o = self._orig
        dx_pulsos = (e.scenePos().x() - o["x"]) / self.vista.px_pulso
        if not self._editado:
            if abs(e.scenePos().x() - o["x"]) < 3 and abs(e.scenePos().y() - o["y"]) < 3:
                return
            ed.guardar_historial()
            self._editado = True
        imantar = self.vista.imantar
        largo_fuente = ed.motor.duracion_fuente(c, s.bpm)
        if self._modo == "mover":
            c.inicio = max(0.0, imantar(o["inicio"] + dx_pulsos))
            fila = int(e.scenePos().y() // ALTO_PISTA)
            if 0 <= fila < len(s.pistas):
                c.pista = s.pistas[fila].id
        elif self._modo == "recortar_izq":
            nuevo_inicio = max(0.0, imantar(o["inicio"] + dx_pulsos))
            delta = s.segundos(nuevo_inicio - o["inicio"])
            delta = max(delta, -o["desde"])  # no antes del comienzo del audio
            delta = min(delta, o["duracion"] - 0.1)
            c.inicio = o["inicio"] + s.pulsos(delta)
            c.desde = o["desde"] + delta
            c.duracion = o["duracion"] - delta
        elif self._modo == "recortar_der":
            fin = imantar(o["inicio"] + s.pulsos(o["duracion"]) + dx_pulsos)
            dur = max(0.1, s.segundos(fin - o["inicio"]))
            if largo_fuente is not None:
                dur = min(dur, largo_fuente - c.desde)
            c.duracion = dur
        elif self._modo in ("fundido_entrada", "fundido_salida"):
            px_s = s.bpm / 60.0 * self.vista.px_pulso
            x = o["local_x"] + (e.scenePos().x() - o["x"])
            if self._modo == "fundido_entrada":
                valor = x / px_s
            else:
                valor = (self.ancho - x) / px_s
            if self.vista.unidad_iman:
                paso = s.segundos(self.vista.unidad_iman)
                valor = round(valor / paso) * paso
            otro = c.fundido_salida if self._modo == "fundido_entrada" else c.fundido_entrada
            valor = float(np.clip(valor, 0.0, max(0.0, c.duracion - otro)))
            if self._modo == "fundido_entrada":
                c.fundido_entrada = valor
            else:
                c.fundido_salida = valor
        self._cache_onda = None
        self.sincronizar()
        ed.al_mover_clip(self.clip_id)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if self._editado:
            self.vista.editor.sesion_editada(rehacer_audio=self._modo != "mover")
        self._modo = ""
        self.setCursor(QCursor(Qt.OpenHandCursor))
        e.accept()

    def mouseDoubleClickEvent(self, e) -> None:  # noqa: N802
        self.vista.editor.enfocar_propiedades()
        e.accept()


# ---------------------------------------------------------------------------
# Vista de pistas
# ---------------------------------------------------------------------------

class VistaPistas(QGraphicsView):
    seleccion = Signal(object)  # id de clip o None
    soltado = Signal(list, float, int)  # [{archivo, tipo}], pulso, pista_id
    buscar = Signal(float)  # pulso donde poner el cabezal

    def __init__(self, editor: "PestanaEditor"):
        super().__init__()
        self.editor = editor
        self.px_pulso = 10.0
        self.unidad_iman = 4.0  # pulsos (4 = compás); 0 = libre
        self.items: dict[int, ClipItem] = {}
        self.setScene(QGraphicsScene(self))
        self.setAcceptDrops(True)
        self.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.setViewportUpdateMode(QGraphicsView.BoundingRectViewportUpdate)
        self.setFrameShape(QFrame.NoFrame)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Línea de tiempo con las pistas de la mezcla")
        self.cabezal = QGraphicsLineItem()
        self.cabezal.setZValue(10)
        self.scene().addItem(self.cabezal)
        self.scene().selectionChanged.connect(self._seleccion_cambiada)

    # ------------------------------------------------------------ util
    def imantar(self, pulsos: float) -> float:
        if not self.unidad_iman:
            return pulsos
        return round(pulsos / self.unidad_iman) * self.unidad_iman

    def pulso_en(self, x_escena: float) -> float:
        return max(0.0, x_escena / self.px_pulso)

    def reconstruir(self) -> None:
        s = self.editor.sesion
        vivos = {c.id for c in s.clips}
        for cid in list(self.items):
            if cid not in vivos:
                self.scene().removeItem(self.items.pop(cid))
        for c in s.clips:
            if c.id not in self.items:
                item = ClipItem(self, c)
                self.items[c.id] = item
                self.scene().addItem(item)
            else:
                self.items[c.id]._cache_onda = None
                self.items[c.id].sincronizar()
        self.ajustar_escena()

    def ajustar_escena(self) -> None:
        s = self.editor.sesion
        ancho = max(s.duracion_pulsos() + 64, self.viewport().width() / self.px_pulso + 16) * self.px_pulso
        alto = max(len(s.pistas) * ALTO_PISTA, self.viewport().height() - 2)
        self.scene().setSceneRect(0, 0, ancho, alto)
        self.mover_cabezal(self.editor.cabezal_pulsos)
        self.viewport().update()

    def refrescar_clip(self, clip_id: int) -> None:
        item = self.items.get(clip_id)
        if item:
            item._cache_onda = None
            item.sincronizar()

    def mover_cabezal(self, pulsos: float, seguir: bool = False) -> None:
        x = pulsos * self.px_pulso
        alto = self.scene().sceneRect().height()
        self.cabezal.setPen(QPen(QColor("#FF4D4D"), 2))
        self.cabezal.setLine(x, 0, x, alto)
        if seguir:
            izq = self.horizontalScrollBar().value()
            ancho = self.viewport().width()
            if x > izq + ancho * 0.85 or x < izq:
                self.horizontalScrollBar().setValue(int(x - ancho * 0.15))

    def seleccionar(self, clip_id: int | None) -> None:
        self.scene().clearSelection()
        if clip_id is not None and clip_id in self.items:
            self.items[clip_id].setSelected(True)

    def seleccionado(self) -> int | None:
        sel = [i for i in self.scene().selectedItems() if isinstance(i, ClipItem)]
        return sel[0].clip_id if sel else None

    def _seleccion_cambiada(self) -> None:
        for item in self.items.values():
            item.setZValue(2 if item.isSelected() else 1)
        self.seleccion.emit(self.seleccionado())

    def zoom(self, factor: float, ancla_x: float | None = None) -> None:
        viejo = self.px_pulso
        self.px_pulso = float(np.clip(self.px_pulso * factor, 0.5, 80.0))
        if ancla_x is None:
            ancla_x = self.viewport().width() / 2
        pulso = (self.horizontalScrollBar().value() + ancla_x) / viejo
        for item in self.items.values():
            item._cache_onda = None
            item.sincronizar()
        self.ajustar_escena()
        self.horizontalScrollBar().setValue(int(pulso * self.px_pulso - ancla_x))
        self.editor.regla.update()

    # ---------------------------------------------------------- fondo
    def drawBackground(self, p: QPainter, rect: QRectF) -> None:  # noqa: N802
        tema = self.editor.colores
        s = self.editor.sesion
        p.fillRect(rect, QColor(tema["fondo"]))
        for i in range(len(s.pistas)):
            y = i * ALTO_PISTA
            p.fillRect(QRectF(rect.left(), y, rect.width(), ALTO_PISTA),
                       QColor(tema["superficie"] if i % 2 == 0 else tema["fondo"]))
            p.setPen(QPen(QColor(tema["borde"]), 1))
            p.drawLine(QPointF(rect.left(), y + ALTO_PISTA), QPointF(rect.right(), y + ALTO_PISTA))
        # líneas de compás y pulso
        primero = int(rect.left() / self.px_pulso)
        ultimo = int(rect.right() / self.px_pulso) + 1
        paso = 1 if self.px_pulso >= 8 else 4
        for pulso in range(primero - primero % paso, ultimo + 1, paso):
            x = pulso * self.px_pulso
            if pulso % 16 == 0:
                p.setPen(QPen(QColor(tema["texto2"]), 1))
            elif pulso % 4 == 0:
                p.setPen(QPen(QColor(tema["borde"]), 1))
            else:
                c = QColor(tema["borde"])
                c.setAlpha(70)
                p.setPen(QPen(c, 1))
            p.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))

    # ----------------------------------------------------------- eventos
    def mousePressEvent(self, e) -> None:  # noqa: N802
        item = self.itemAt(e.position().toPoint())
        if item is None or item is self.cabezal:
            self.scene().clearSelection()
            if e.button() == Qt.LeftButton:
                pos = self.mapToScene(e.position().toPoint())
                self.buscar.emit(self.imantar(self.pulso_en(pos.x())) if self.unidad_iman else self.pulso_en(pos.x()))
            e.accept()
            return
        super().mousePressEvent(e)

    def wheelEvent(self, e) -> None:  # noqa: N802
        if e.modifiers() & Qt.ControlModifier:
            self.zoom(1.25 if e.angleDelta().y() > 0 else 0.8, e.position().x())
            e.accept()
        elif e.modifiers() & Qt.ShiftModifier:
            barra = self.horizontalScrollBar()
            barra.setValue(barra.value() - e.angleDelta().y())
            e.accept()
        else:
            super().wheelEvent(e)

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self.ajustar_escena()

    def keyPressEvent(self, e) -> None:  # noqa: N802
        cid = self.seleccionado()
        if cid is None:
            super().keyPressEvent(e)
            return
        if e.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.editor.eliminar_clip()
        elif e.key() in (Qt.Key_Left, Qt.Key_Right):
            paso = self.unidad_iman or 1.0
            if e.modifiers() & Qt.ShiftModifier:
                paso = 16.0
            self.editor.mover_clip(cid, -paso if e.key() == Qt.Key_Left else paso)
        elif e.key() in (Qt.Key_Up, Qt.Key_Down):
            self.editor.cambiar_pista_clip(cid, -1 if e.key() == Qt.Key_Up else 1)
        else:
            super().keyPressEvent(e)

    # ------------------------------------------------------- arrastrar
    def _destino(self, punto) -> tuple[int, float]:
        pos = self.mapToScene(punto)
        fila = max(0, min(int(pos.y() // ALTO_PISTA), len(self.editor.sesion.pistas)))
        return fila, self.imantar(self.pulso_en(pos.x()))

    def dragEnterEvent(self, e) -> None:  # noqa: N802
        if e.mimeData().hasFormat(MIME) or e.mimeData().hasUrls():
            e.acceptProposedAction()
            self.destino_arrastre = self._destino(e.position().toPoint())
            self.viewport().update()
        else:
            e.ignore()

    def dragMoveEvent(self, e) -> None:  # noqa: N802
        if not (e.mimeData().hasFormat(MIME) or e.mimeData().hasUrls()):
            e.ignore()
            return
        e.acceptProposedAction()
        destino = self._destino(e.position().toPoint())
        if destino != getattr(self, "destino_arrastre", None):
            self.destino_arrastre = destino
            self.viewport().update()

    def dragLeaveEvent(self, e) -> None:  # noqa: N802
        self.destino_arrastre = None
        self.viewport().update()

    def drawForeground(self, p: QPainter, rect: QRectF) -> None:  # noqa: N802
        """Mientras se arrastra: la pista de destino se ilumina y una línea marca dónde cae."""
        destino = getattr(self, "destino_arrastre", None)
        if not destino:
            return
        fila, pulso = destino
        tema = self.editor.colores
        marca = QColor(tema["marca"])
        relleno = QColor(marca)
        relleno.setAlpha(45)
        y = fila * ALTO_PISTA
        p.fillRect(QRectF(rect.left(), y, rect.width(), ALTO_PISTA), relleno)
        p.setPen(QPen(marca, 3))
        x = pulso * self.px_pulso
        p.drawLine(QPointF(x, y), QPointF(x, y + ALTO_PISTA))
        s = self.editor.sesion
        texto = (f"Soltar en «{s.pistas[fila].nombre}», compás {int(pulso // 4) + 1}" if fila < len(s.pistas)
                 else "Soltar aquí para crear una pista nueva")
        p.setPen(QColor(tema["texto"]))
        ancho = p.fontMetrics().horizontalAdvance(texto) + 12
        visible = self.mapToScene(self.viewport().rect()).boundingRect()
        if x + 8 + ancho > visible.right():  # cerca del borde derecho: el aviso va a la izquierda de la línea
            p.drawText(QRectF(x - 8 - ancho, y + 4, ancho, 20), Qt.AlignRight | Qt.AlignVCenter, texto)
        else:
            p.drawText(QRectF(x + 8, y + 4, ancho, 20), Qt.AlignLeft | Qt.AlignVCenter, texto)

    def dropEvent(self, e) -> None:  # noqa: N802
        self.destino_arrastre = None
        self.viewport().update()
        pos = self.mapToScene(e.position().toPoint())
        s = self.editor.sesion
        fila = int(pos.y() // ALTO_PISTA)
        if fila >= len(s.pistas):
            fila = len(s.pistas)  # soltar abajo de todo crea una pista nueva
        datos: list[dict] = []
        if e.mimeData().hasFormat(MIME):
            datos = json.loads(bytes(e.mimeData().data(MIME)).decode("utf-8"))
        else:
            datos = [{"archivo": u.toLocalFile(), "tipo": "cancion"} for u in e.mimeData().urls()
                     if u.isLocalFile()]
        if datos:
            if fila == len(s.pistas):
                self.editor.agregar_pista()
            self.soltado.emit(datos, self.imantar(self.pulso_en(pos.x())), s.pistas[fila].id)
            e.acceptProposedAction()

    # ------------------------------------------------------------ menú
    def menu_clip(self, clip_id: int, pos_pantalla) -> None:
        ed = self.editor
        c = ed.sesion.clip(clip_id)
        if c is None:
            return
        menu = QMenu(self)
        sub_fx = menu.addMenu("Efecto")
        for clave, texto in mz.EFECTOS.items():
            a = sub_fx.addAction(texto)
            a.setCheckable(True)
            a.setChecked(c.efecto == clave)
            a.triggered.connect(lambda _=False, k=clave: ed.cambiar_propiedad(clip_id, "efecto", k))
        if c.tipo == "cancion":
            sub_v = menu.addMenu("Versión")
            for clave in ed.versiones_de(c):
                a = sub_v.addAction(mz.VERSIONES[clave])
                a.setCheckable(True)
                a.setChecked(c.version == clave)
                a.triggered.connect(lambda _=False, k=clave: ed.cambiar_propiedad(clip_id, "version", k))
        menu.addSeparator()
        menu.addAction("Dividir en el cabezal\tS", ed.dividir_clip)
        menu.addAction("Duplicar\tCtrl+D", ed.duplicar_clip)
        menu.addAction("Quitar fundidos", lambda: ed.quitar_fundidos(clip_id))
        menu.addSeparator()
        menu.addAction("Eliminar\tSupr", ed.eliminar_clip)
        menu.exec(pos_pantalla)


# ---------------------------------------------------------------------------
# Regla
# ---------------------------------------------------------------------------

class Regla(QWidget):
    def __init__(self, editor: "PestanaEditor", vista: VistaPistas):
        super().__init__()
        self.editor = editor
        self.vista = vista
        self.setFixedHeight(ALTO_REGLA)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Haz clic para mover el cabezal")
        vista.horizontalScrollBar().valueChanged.connect(lambda _: self.update())

    def paintEvent(self, _e) -> None:  # noqa: N802
        tema = self.editor.colores
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(tema["superficie"]))
        desplaz = self.vista.horizontalScrollBar().value()
        px = self.vista.px_pulso
        compas_px = 4 * px
        cada = 1
        while compas_px * cada < 46:
            cada *= 2
        primero = int(desplaz / compas_px)
        p.setPen(QColor(tema["texto"]))
        fuente = QFont(self.font())
        fuente.setPointSizeF(max(8.0, fuente.pointSizeF() * 0.85))
        p.setFont(fuente)
        compas = primero - primero % cada
        while compas * compas_px - desplaz < self.width():
            x = compas * compas_px - desplaz
            p.setPen(QPen(QColor(tema["texto2"]), 1))
            p.drawLine(int(x), self.height() - 12, int(x), self.height())
            p.setPen(QColor(tema["texto"]))
            p.drawText(int(x) + 4, 4, 60, self.height() - 14, Qt.AlignLeft | Qt.AlignTop, str(compas + 1))
            compas += cada
        # marcador del cabezal
        x = self.editor.cabezal_pulsos * px - desplaz
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FF4D4D"))
        tri = QPainterPath()
        tri.moveTo(x - 7, self.height() - 12)
        tri.lineTo(x + 7, self.height() - 12)
        tri.lineTo(x, self.height())
        tri.closeSubpath()
        p.drawPath(tri)
        p.end()

    def _buscar(self, x: float) -> None:
        pulso = max(0.0, (x + self.vista.horizontalScrollBar().value()) / self.vista.px_pulso)
        self.vista.buscar.emit(self.vista.imantar(pulso) if self.vista.unidad_iman else pulso)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        self._buscar(e.position().x())

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if e.buttons() & Qt.LeftButton:
            self._buscar(e.position().x())


# ---------------------------------------------------------------------------
# Cabeceras de pista
# ---------------------------------------------------------------------------

class CabeceraPista(QFrame):
    def __init__(self, editor: "PestanaEditor", pista_id: int):
        super().__init__()
        self.editor = editor
        self.pista_id = pista_id
        p = editor.sesion.pista(pista_id)
        self.setFixedHeight(ALTO_PISTA)
        self.setObjectName("cabeceraPista")
        self.setStyleSheet(f"QFrame#cabeceraPista {{ border-left: 8px solid {p.color}; "
                           f"border-bottom: 1px solid {editor.colores['borde']}; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 4, 6, 4)
        lay.setSpacing(3)
        fila = QHBoxLayout()
        self.nombre = QLineEdit(p.nombre)
        self.nombre.setAccessibleName("Nombre de la pista")
        self.nombre.editingFinished.connect(self._renombrar)
        self.btn_m = QPushButton("M")
        self.btn_m.setCheckable(True)
        self.btn_m.setChecked(p.silencio)
        self.btn_m.setToolTip("Silenciar esta pista (Mute)")
        self.btn_m.setAccessibleName(f"Silenciar {p.nombre}")
        self.btn_s = QPushButton("S")
        self.btn_s.setCheckable(True)
        self.btn_s.setChecked(p.solo)
        self.btn_s.setToolTip("Escuchar solo esta pista (Solo)")
        self.btn_s.setAccessibleName(f"Solo {p.nombre}")
        self.btn_x = QPushButton("✕")
        self.btn_x.setToolTip("Eliminar esta pista y sus clips")
        self.btn_x.setAccessibleName(f"Eliminar {p.nombre}")
        for b in (self.btn_m, self.btn_s, self.btn_x):
            b.setFixedSize(34, 30)
            b.setObjectName("botonPista")
        from .. import iconos

        iconos.poner(self.btn_x)
        self.btn_m.toggled.connect(lambda v: self.editor.cambiar_pista(self.pista_id, "silencio", v))
        self.btn_s.toggled.connect(lambda v: self.editor.cambiar_pista(self.pista_id, "solo", v))
        self.btn_x.clicked.connect(lambda: self.editor.eliminar_pista(self.pista_id))
        fila.addWidget(self.nombre, 1)
        for b in (self.btn_m, self.btn_s, self.btn_x):
            fila.addWidget(b)
        lay.addLayout(fila)
        fila2 = QHBoxLayout()
        self.vol = QSlider(Qt.Horizontal)
        self.vol.setRange(-30, 6)
        self.vol.setValue(int(round(p.volumen_db)))
        self.vol.setAccessibleName(f"Volumen de {p.nombre}")
        self.vol.setToolTip("Volumen de la pista")
        self.lbl_vol = QPushButton(f"{p.volumen_db:+.0f} dB")
        self.lbl_vol.setFlat(True)
        self.lbl_vol.setToolTip("Clic para volver a 0 dB")
        self.lbl_vol.setFixedWidth(70)
        self.lbl_vol.setObjectName("botonPista")
        self.lbl_vol.clicked.connect(lambda: self.vol.setValue(0))
        self.vol.valueChanged.connect(self._volumen)
        fila2.addWidget(self.vol, 1)
        fila2.addWidget(self.lbl_vol)
        lay.addLayout(fila2)
        from ..textos_ayuda import aplicar_cabecera_pista

        aplicar_cabecera_pista(self)

    def _renombrar(self) -> None:
        self.editor.cambiar_pista(self.pista_id, "nombre", self.nombre.text().strip() or "Pista")

    def _volumen(self, v: int) -> None:
        self.lbl_vol.setText(f"{v:+d} dB")
        self.editor.cambiar_pista(self.pista_id, "volumen_db", float(v))


class Cabeceras(QScrollArea):
    def __init__(self, editor: "PestanaEditor", vista: VistaPistas):
        super().__init__()
        self.editor = editor
        self.setFixedWidth(ANCHO_CABECERA)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.NoFrame)
        vista.verticalScrollBar().valueChanged.connect(self.verticalScrollBar().setValue)
        self.reconstruir()

    def reconstruir(self) -> None:
        cont = QWidget()
        lay = QVBoxLayout(cont)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        for p in self.editor.sesion.pistas:
            lay.addWidget(CabeceraPista(self.editor, p.id))
        lay.addStretch(1)
        self.setWidget(cont)


def formato_tiempo(segundos: float, bpm: float) -> str:
    segundos = max(0.0, segundos)
    pulsos = segundos * bpm / 60.0
    compas = int(pulsos // 4) + 1
    pulso = int(pulsos % 4) + 1
    m, s = divmod(segundos, 60)
    return f"{int(m)}:{s:04.1f}  ·  {compas}.{pulso}"
