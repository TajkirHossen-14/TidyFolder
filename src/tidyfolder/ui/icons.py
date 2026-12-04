"""Small line icons drawn in code so the app stays asset-light and theme-aware."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def _painter(size: int) -> tuple[QPixmap, QPainter]:
    ratio = 2
    pixmap = QPixmap(size * ratio, size * ratio)
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.scale(size / 24.0, size / 24.0)
    return pixmap, painter


def _pen(color: QColor, width: float = 1.8) -> QPen:
    pen = QPen(color, width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _draw_folder(painter: QPainter) -> None:
    path = QPainterPath()
    path.moveTo(3.6, 8.2)
    path.lineTo(3.6, 7.0)
    path.quadTo(3.6, 6.2, 4.5, 6.2)
    path.lineTo(9.2, 6.2)
    path.lineTo(11.1, 8.2)
    path.lineTo(19.5, 8.2)
    path.quadTo(20.4, 8.2, 20.4, 9.1)
    path.lineTo(20.4, 18.0)
    path.quadTo(20.4, 18.9, 19.5, 18.9)
    path.lineTo(4.5, 18.9)
    path.quadTo(3.6, 18.9, 3.6, 18.0)
    path.closeSubpath()
    painter.drawPath(path)
    painter.drawLine(QPointF(3.8, 11.4), QPointF(20.2, 11.4))


def _draw_eye(painter: QPainter) -> None:
    path = QPainterPath()
    path.moveTo(3.2, 12.0)
    path.cubicTo(7.0, 5.8, 17.0, 5.8, 20.8, 12.0)
    path.cubicTo(17.0, 18.2, 7.0, 18.2, 3.2, 12.0)
    painter.drawPath(path)
    painter.drawEllipse(QRectF(9.6, 9.6, 4.8, 4.8))
    painter.drawPoint(QPointF(13.2, 10.6))


def _draw_copy(painter: QPainter) -> None:
    painter.drawRoundedRect(QRectF(4.2, 3.9, 11.0, 11.0), 2.4, 2.4)
    painter.drawRoundedRect(QRectF(9.0, 9.0, 10.8, 10.8), 2.4, 2.4)


def _draw_clock(painter: QPainter) -> None:
    painter.drawEllipse(QRectF(3.6, 3.6, 16.8, 16.8))
    painter.drawLine(QPointF(12.0, 7.6), QPointF(12.0, 12.2))
    painter.drawLine(QPointF(12.0, 12.2), QPointF(15.7, 14.2))


def _draw_sliders(painter: QPainter) -> None:
    for y, x in ((6.4, 8.6), (12.0, 15.4), (17.6, 10.6)):
        painter.drawLine(QPointF(3.8, y), QPointF(20.2, y))
        painter.drawEllipse(QPointF(x, y), 2.1, 2.1)


_DRAWERS = {
    "organize": _draw_folder,
    "watch": _draw_eye,
    "duplicates": _draw_copy,
    "history": _draw_clock,
    "settings": _draw_sliders,
}


def nav_icon(kind: str, color: str, size: int = 20) -> QIcon:
    """Return a crisp monochrome icon for the navigation rail."""
    pixmap, painter = _painter(size)
    painter.setPen(_pen(QColor(color)))
    _DRAWERS[kind](painter)
    painter.end()
    return QIcon(pixmap)


def empty_folder_icon(color: str, accent: str, size: int = 88) -> QPixmap:
    """Large folder illustration for empty states."""
    pixmap, painter = _painter(size)
    painter.setPen(_pen(QColor(color), 1.2))
    painter.translate(0, 1.5)
    _draw_folder(painter)
    dot = QPen(QColor(accent), 1.7)
    dot.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(dot)
    painter.drawPoint(QPointF(20.0, 4.2))
    painter.drawPoint(QPointF(17.2, 3.2))
    painter.end()
    return pixmap


def empty_clock_icon(color: str, accent: str, size: int = 88) -> QPixmap:
    """Large clock illustration for an empty history view."""
    pixmap, painter = _painter(size)
    painter.setPen(_pen(QColor(color), 1.2))
    painter.drawEllipse(QRectF(3.4, 3.4, 17.2, 17.2))
    painter.drawLine(QPointF(12.0, 7.0), QPointF(12.0, 12.0))
    painter.drawLine(QPointF(12.0, 12.0), QPointF(15.8, 14.2))
    dot = QPen(QColor(accent), 1.7)
    dot.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(dot)
    painter.drawPoint(QPointF(20.2, 4.4))
    painter.drawPoint(QPointF(17.4, 3.1))
    painter.end()
    return pixmap


def empty_duplicates_icon(color: str, accent: str, size: int = 88) -> QPixmap:
    """Large overlapping-sheets illustration for the duplicate finder."""
    pixmap, painter = _painter(size)
    painter.setPen(_pen(QColor(color), 1.2))
    painter.drawRoundedRect(QRectF(4.0, 3.2, 11.6, 14.4), 2.2, 2.2)
    painter.drawRoundedRect(QRectF(8.4, 6.8, 11.6, 14.4), 2.2, 2.2)
    dot = QPen(QColor(accent), 1.7)
    dot.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(dot)
    painter.drawPoint(QPointF(20.4, 4.3))
    painter.drawPoint(QPointF(17.6, 3.0))
    painter.end()
    return pixmap


def notice_icon(kind: str, color: str, size: int = 28) -> QPixmap:
    """Return a small filled status badge for notice cards."""
    pixmap, painter = _painter(size)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color))
    painter.drawEllipse(QPointF(12.0, 12.0), 9.6, 9.6)
    mark = _pen(QColor("#FFFFFF"), 2.0)
    mark.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(mark)
    if kind == "success":
        painter.drawLine(QPointF(7.6, 12.2), QPointF(10.7, 15.2))
        painter.drawLine(QPointF(10.7, 15.2), QPointF(16.5, 8.9))
    elif kind == "warning":
        painter.drawLine(QPointF(12.0, 7.2), QPointF(12.0, 13.0))
        painter.drawPoint(QPointF(12.0, 16.7))
    elif kind == "danger":
        painter.drawLine(QPointF(8.8, 8.8), QPointF(15.2, 15.2))
        painter.drawLine(QPointF(15.2, 8.8), QPointF(8.8, 15.2))
    else:
        painter.drawLine(QPointF(12.0, 11.0), QPointF(12.0, 16.2))
        painter.drawPoint(QPointF(12.0, 7.6))
    painter.end()
    return pixmap
