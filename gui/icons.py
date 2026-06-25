"""
icons.py — SVG toolbar icons for the EchoAI Review Workstation.

All icons are rendered from inline SVG at the requested size.
Color matches the GUI secondary text (#C8CDD4) on the dark background.
Style: clean geometric outlines, matching the iconexperience G_Collection look.
"""

from PyQt6.QtCore import QByteArray, QSize
from PyQt6.QtGui import QIcon, QPixmap, QPainter
from PyQt6.QtSvgWidgets import QSvgWidget
from PyQt6.QtSvg import QSvgRenderer

_ICON_COLOR = "#C8CDD4"   # matches GUI secondary text / toolbar tone

# ---------------------------------------------------------------------------
# Raw SVG strings
# ---------------------------------------------------------------------------

_SVG_ZOOM_IN = """\
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24">
  <circle cx="10" cy="10" r="6.5" fill="none" stroke="{c}" stroke-width="1.6"/>
  <line x1="7" y1="10" x2="13" y2="10" stroke="{c}" stroke-width="1.6" stroke-linecap="round"/>
  <line x1="10" y1="7" x2="10" y2="13" stroke="{c}" stroke-width="1.6" stroke-linecap="round"/>
  <line x1="15" y1="15" x2="20.5" y2="20.5" stroke="{c}" stroke-width="1.8" stroke-linecap="round"/>
</svg>""".replace("{c}", _ICON_COLOR)

_SVG_ZOOM_OUT = """\
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24">
  <circle cx="10" cy="10" r="6.5" fill="none" stroke="{c}" stroke-width="1.6"/>
  <line x1="7" y1="10" x2="13" y2="10" stroke="{c}" stroke-width="1.6" stroke-linecap="round"/>
  <line x1="15" y1="15" x2="20.5" y2="20.5" stroke="{c}" stroke-width="1.8" stroke-linecap="round"/>
</svg>""".replace("{c}", _ICON_COLOR)

_SVG_ZOOM_RESET = """\
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24">
  <circle cx="10" cy="10" r="6.5" fill="none" stroke="{c}" stroke-width="1.6"/>
  <line x1="15" y1="15" x2="20.5" y2="20.5" stroke="{c}" stroke-width="1.8" stroke-linecap="round"/>
  <text x="10" y="13.5" text-anchor="middle" font-size="7" font-family="sans-serif"
        font-weight="bold" fill="{c}">1:1</text>
</svg>""".replace("{c}", _ICON_COLOR)

_SVG_SCREENSHOT = """\
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24">
  <!-- Camera body -->
  <rect x="2" y="7" width="20" height="14" rx="2" ry="2"
        fill="none" stroke="{c}" stroke-width="1.6"/>
  <!-- Lens mount notch on top -->
  <path d="M9 7 L9 5 Q9 4 10 4 L14 4 Q15 4 15 5 L15 7"
        fill="none" stroke="{c}" stroke-width="1.6" stroke-linejoin="round"/>
  <!-- Lens circle -->
  <circle cx="12" cy="14" r="3.8" fill="none" stroke="{c}" stroke-width="1.6"/>
  <!-- Shutter dot -->
  <circle cx="19" cy="10" r="1" fill="{c}"/>
</svg>""".replace("{c}", _ICON_COLOR)


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _svg_to_icon(svg_str: str, size: int = 22) -> QIcon:
    """Render an SVG string into a QIcon at *size* × *size* pixels."""
    renderer = QSvgRenderer(QByteArray(svg_str.encode("utf-8")))
    pixmap = QPixmap(QSize(size, size))
    pixmap.fill(__import__("PyQt6.QtCore", fromlist=["Qt"]).Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    return QIcon(pixmap)


# ---------------------------------------------------------------------------
# Public API — call once per button; icons are cheap to recreate
# ---------------------------------------------------------------------------

def zoom_in_icon(size: int = 22) -> QIcon:
    return _svg_to_icon(_SVG_ZOOM_IN, size)

def zoom_out_icon(size: int = 22) -> QIcon:
    return _svg_to_icon(_SVG_ZOOM_OUT, size)

def zoom_reset_icon(size: int = 22) -> QIcon:
    return _svg_to_icon(_SVG_ZOOM_RESET, size)

def screenshot_icon(size: int = 22) -> QIcon:
    return _svg_to_icon(_SVG_SCREENSHOT, size)
