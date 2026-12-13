"""Crisp HiDPI antialiased monochrome SVG icon engine (PySide6.QtSvg)."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

# All icons use strict viewBox="0 0 24 24" with >=2px safe padding (coords in 2..22)
# and simple, verified geometric primitives (no complex arcs that could clip).
SVG_PATHS: dict[str, str] = {
    "home": (
        '<polyline points="3 11 12 3 21 11"/>'
        '<polyline points="5 10 5 20 19 20 19 10"/>'
        '<rect x="9.5" y="14" width="5" height="6"/>'
    ),
    "notes": (
        '<polygon points="6 3 15 3 19 7 19 21 6 21"/>'
        '<polyline points="15 3 15 7 19 7"/>'
        '<line x1="9" y1="12" x2="16" y2="12"/>'
        '<line x1="9" y1="16" x2="14" y2="16"/>'
    ),
    "sparkles": (
        '<polygon points="12 3 14 9 20 11 14 13 12 19 10 13 4 11 10 9"/>'
        '<line x1="18" y1="4" x2="18" y2="7"/>'
        '<line x1="16.5" y1="5.5" x2="19.5" y2="5.5"/>'
    ),
    "play": '<polygon points="6 4 20 12 6 20"/>',
    "chevron_down": '<polyline points="6 9 12 15 18 9"/>',
    "chevron_right": '<polyline points="9 6 15 12 9 18"/>',
    "save": (
        '<polygon points="4 4 16 4 20 8 20 20 4 20"/>'
        '<rect x="7.5" y="13" width="9" height="7"/>'
        '<rect x="8" y="4" width="7" height="5"/>'
    ),
    "shield": '<polygon points="12 3 19 6 19 12 12 21 5 12 5 6"/>',
    "sliders": (
        '<line x1="5" y1="20" x2="5" y2="14"/>'
        '<line x1="5" y1="10" x2="5" y2="4"/>'
        '<line x1="12" y1="20" x2="12" y2="11"/>'
        '<line x1="12" y1="7" x2="12" y2="4"/>'
        '<line x1="19" y1="20" x2="19" y2="16"/>'
        '<line x1="19" y1="12" x2="19" y2="4"/>'
        '<line x1="3" y1="14" x2="7" y2="14"/>'
        '<line x1="10" y1="7" x2="14" y2="7"/>'
        '<line x1="17" y1="16" x2="21" y2="16"/>'
    ),
    "layers": (
        '<polygon points="12 3 3 8 12 13 21 8"/>'
        '<polyline points="3 12.5 12 17.5 21 12.5"/>'
        '<polyline points="3 16.5 12 21.5 21 16.5"/>'
    ),
    "folder": '<polygon points="3 6 10 6 12 8.5 21 8.5 21 19 3 19"/>',
    "cpu": (
        '<rect x="6" y="6" width="12" height="12" rx="2"/>'
        '<rect x="9.5" y="9.5" width="5" height="5"/>'
        '<line x1="9" y1="3" x2="9" y2="6"/><line x1="15" y1="3" x2="15" y2="6"/>'
        '<line x1="9" y1="18" x2="9" y2="21"/><line x1="15" y1="18" x2="15" y2="21"/>'
        '<line x1="3" y1="9" x2="6" y2="9"/><line x1="3" y1="15" x2="6" y2="15"/>'
        '<line x1="18" y1="9" x2="21" y2="9"/><line x1="18" y1="15" x2="21" y2="15"/>'
    ),
    "gauge": (
        '<circle cx="12" cy="13" r="8"/>'
        '<line x1="12" y1="13" x2="16" y2="9"/>'
        '<circle cx="12" cy="13" r="1.5"/>'
    ),
    "terminal": (
        '<rect x="3" y="4" width="18" height="16" rx="2"/>'
        '<polyline points="7 9 10.5 12 7 15"/>'
        '<line x1="12.5" y1="15" x2="17" y2="15"/>'
    ),
    "settings": (
        '<circle cx="12" cy="12" r="3.5"/>'
        '<circle cx="12" cy="12" r="7.5"/>'
        '<line x1="12" y1="2.5" x2="12" y2="4.5"/>'
        '<line x1="12" y1="19.5" x2="12" y2="21.5"/>'
        '<line x1="2.5" y1="12" x2="4.5" y2="12"/>'
        '<line x1="19.5" y1="12" x2="21.5" y2="12"/>'
    ),
    "search": (
        '<circle cx="10.5" cy="10.5" r="6.5"/>'
        '<line x1="15.5" y1="15.5" x2="20.5" y2="20.5"/>'
    ),
    "download": (
        '<polyline points="4 16 4 20 20 20 20 16"/>'
        '<line x1="12" y1="4" x2="12" y2="15"/>'
        '<polyline points="8 11 12 15 16 11"/>'
    ),
    "refresh": (
        '<polyline points="19 4 19 9 14 9"/>'
        '<polyline points="5 20 5 15 10 15"/>'
        '<path d="M6.5 9.5A6.5 6.5 0 0 1 18.5 8.5"/>'
        '<path d="M17.5 14.5A6.5 6.5 0 0 1 5.5 15.5"/>'
    ),
    "external_link": (
        '<polyline points="15 4 20 4 20 9"/>'
        '<line x1="11" y1="13" x2="20" y2="4"/>'
        '<polyline points="18 14 18 20 4 20 4 6 10 6"/>'
    ),
    "check_circle": (
        '<circle cx="12" cy="12" r="9"/>'
        '<polyline points="8 12.5 11 15.5 16.5 9"/>'
    ),
    "alert_triangle": (
        '<polygon points="12 3.5 21 19.5 3 19.5"/>'
        '<line x1="12" y1="9.5" x2="12" y2="13.5"/>'
        '<circle cx="12" cy="16.5" r="0.6"/>'
    ),
    "x_circle": (
        '<circle cx="12" cy="12" r="9"/>'
        '<line x1="9" y1="9" x2="15" y2="15"/>'
        '<line x1="15" y1="9" x2="9" y2="15"/>'
    ),
    "github": (
        '<circle cx="12" cy="12" r="9"/>'
        '<polyline points="9.5 9.5 7 12 9.5 14.5"/>'
        '<polyline points="14.5 9.5 17 12 14.5 14.5"/>'
        '<line x1="11.2" y1="15.5" x2="12.8" y2="8.5"/>'
    ),
    "globe": (
        '<circle cx="12" cy="12" r="9"/>'
        '<line x1="3" y1="12" x2="21" y2="12"/>'
        '<ellipse cx="12" cy="12" rx="4" ry="9"/>'
    ),
    "power": (
        '<line x1="12" y1="3.5" x2="12" y2="11.5"/>'
        '<path d="M7.5 6.5A7.5 7.5 0 1 0 16.5 6.5"/>'
    ),
    "sidebar": (
        '<line x1="4" y1="7" x2="20" y2="7"/>'
        '<line x1="4" y1="12" x2="20" y2="12"/>'
        '<line x1="4" y1="17" x2="20" y2="17"/>'
    ),
    "copy": (
        '<rect x="9" y="9" width="11" height="11" rx="2"/>'
        '<polyline points="6 15 4 15 4 4 15 4 15 6"/>'
    ),
    "restore": (
        '<polyline points="4 5 4 10 9 10"/>'
        '<path d="M5.5 10A7.5 7.5 0 1 1 6 16.5"/>'
    ),
    "zap": '<polygon points="13 3 4 13.5 11.5 13.5 11 21 20 10.5 12.5 10.5"/>',
}

_CACHE: dict[tuple[str, str, int], QPixmap] = {}


def svg_pixmap(name: str, color: str = "#eef2f7", size: int = 16) -> QPixmap:
    key = (name, color, size)
    if key in _CACHE:
        return _CACHE[key]
    body = SVG_PATHS.get(name, SVG_PATHS["sparkles"])
    px = size * 2
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{px}" height="{px}" '
        f'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.8" '
        f'stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
    )
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    # Render into full physical pixel rect BEFORE setting DPR so icon is NEVER clipped!
    renderer.render(painter, QRectF(0.0, 0.0, float(px), float(px)))
    painter.end()
    pm.setDevicePixelRatio(2.0)
    _CACHE[key] = pm
    return pm


def svg_icon(name: str, color: str = "#eef2f7", size: int = 16) -> QIcon:
    return QIcon(svg_pixmap(name, color=color, size=size))
