"""
seg_editor.py — Segmentation contour editor overlay for the EchoAI Review Workstation.

SegEditor is a transparent QWidget that sits directly on top of VideoWidget.
When activated it draws ~12 draggable control points on the LV contour for
the currently displayed frame.  The user can drag any point to reshape the
contour; releasing emits mask_edited(frame_idx, mask) so the caller can
update VideoWidget's masks array and repaint.

Coordinate spaces
-----------------
mask space   : integer (col, row) in the mask's own pixel grid (e.g. 112×112)
screen space : float (x, y) in the overlay widget's pixel coordinates

The overlay always covers the exact same rectangle as the video image inside
VideoWidget. The caller must resize / reposition SegEditor whenever the video
widget changes size (call sync_geometry()).
"""

from __future__ import annotations

import math
import numpy as np
import cv2

from PyQt6.QtCore import Qt, QPointF, pyqtSignal, QRectF
from PyQt6.QtGui import (
    QColor, QPainter, QPen, QBrush, QPolygonF, QPainterPath,
)
from PyQt6.QtWidgets import QWidget


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
_NUM_CONTROL_POINTS = 12      # evenly sampled around the contour
_POINT_RADIUS = 7             # screen pixels; hit area for dragging
_CONTOUR_COLOR = QColor("#FFD700")   # gold
_POINT_COLOR   = QColor("#FFFFFF")
_POINT_BORDER  = QColor("#FFD700")
_FILL_ALPHA    = 50
_LINE_WIDTH    = 2


# ---------------------------------------------------------------------------
# SegEditor
# ---------------------------------------------------------------------------

class SegEditor(QWidget):
    """Transparent overlay for editing a single-frame LV segmentation mask.

    Signals
    -------
    mask_edited(frame_idx: int, mask: np.ndarray)
        Emitted after the user releases a control point.
        ``mask`` is a (H, W) bool array in mask coordinates.
    """

    mask_edited = pyqtSignal(int, object)  # (frame_idx, np.ndarray)

    def __init__(self, parent=None):
        super().__init__(parent)

        # Transparent, non-opaque, pass-through for non-edit clicks
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)

        # --- State ---
        self._active = False             # editing is enabled
        self._frame_idx: int = 0
        self._mask_shape: tuple = (112, 112)   # (H, W) of the mask array

        # The image rectangle inside the parent VideoWidget (in overlay coords).
        # This is updated by sync_geometry / set_image_rect.
        self._img_rect: QRectF = QRectF(0, 0, 100, 100)

        # Control points in MASK coordinates: list of [col, row] as float
        self._ctrl_pts: list[list[float]] = []

        # Drag state
        self._dragging_idx: int = -1
        self._drag_offset: QPointF = QPointF(0, 0)

        self.hide()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_image_rect(self, rect: QRectF):
        """Tell the editor where the video frame is drawn (in overlay widget coords)."""
        self._img_rect = rect
        self.update()

    def activate(self, frame_idx: int, mask: "np.ndarray"):
        """Enter edit mode for *frame_idx* using *mask* as the starting contour.

        Parameters
        ----------
        frame_idx : int
            Index into the video / masks array for the frame being edited.
        mask : np.ndarray
            Boolean array of shape (H, W) — the current LV mask.
        """
        self._frame_idx = frame_idx
        self._mask_shape = mask.shape
        self._ctrl_pts = self._extract_control_points(mask)
        self._active = True
        self.show()
        self.raise_()
        self.update()

    def deactivate(self):
        """Exit edit mode without emitting a signal."""
        self._active = False
        self._dragging_idx = -1
        self._ctrl_pts = []
        self.hide()
        self.update()

    def is_active(self) -> bool:
        return self._active

    # ------------------------------------------------------------------
    # Mouse events
    # ------------------------------------------------------------------

    def mousePressEvent(self, event):
        if not self._active or event.button() != Qt.MouseButton.LeftButton:
            return
        pos = event.position()
        idx = self._hit_test(pos)
        if idx >= 0:
            self._dragging_idx = idx
            # offset between click position and point centre (screen space)
            pt_screen = self._mask_to_screen(self._ctrl_pts[idx])
            self._drag_offset = QPointF(pt_screen.x() - pos.x(), pt_screen.y() - pos.y())
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if not self._active:
            return
        pos = event.position()
        if self._dragging_idx >= 0:
            # Move control point to new position, clamped to mask bounds
            adjusted = QPointF(pos.x() + self._drag_offset.x(),
                               pos.y() + self._drag_offset.y())
            mp = self._screen_to_mask(adjusted)
            h, w = self._mask_shape
            mp[0] = max(0.0, min(w - 1.0, mp[0]))
            mp[1] = max(0.0, min(h - 1.0, mp[1]))
            self._ctrl_pts[self._dragging_idx] = mp
            self.update()
        else:
            # Hover: change cursor when over a control point
            if self._hit_test(pos) >= 0:
                self.setCursor(Qt.CursorShape.OpenHandCursor)
            else:
                self.unsetCursor()

    def mouseReleaseEvent(self, event):
        if not self._active or event.button() != Qt.MouseButton.LeftButton:
            return
        if self._dragging_idx >= 0:
            self._dragging_idx = -1
            self.unsetCursor()
            # Rebuild mask from current control points and emit
            mask = self._build_mask()
            self.mask_edited.emit(self._frame_idx, mask)
            self.update()

    # ------------------------------------------------------------------
    # Paint
    # ------------------------------------------------------------------

    def paintEvent(self, event):
        if not self._active or not self._ctrl_pts:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Build a smooth closed curve through all control points
        pts_screen = [self._mask_to_screen(p) for p in self._ctrl_pts]
        path = self._build_spline_path(pts_screen)

        mode = "both"  # always show both fill and contour in edit mode

        # Fill
        fill_color = QColor(_CONTOUR_COLOR)
        fill_color.setAlpha(_FILL_ALPHA)
        painter.setBrush(QBrush(fill_color))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPath(path)

        # Contour
        pen = QPen(_CONTOUR_COLOR)
        pen.setWidth(_LINE_WIDTH)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

        # Control points
        for i, pt in enumerate(self._ctrl_pts):
            ps = self._mask_to_screen(pt)
            is_dragging = (i == self._dragging_idx)
            r = _POINT_RADIUS + (2 if is_dragging else 0)
            fill = QColor("#FFD700") if is_dragging else _POINT_COLOR
            border = _POINT_BORDER
            painter.setBrush(QBrush(fill))
            pen2 = QPen(border)
            pen2.setWidth(2)
            painter.setPen(pen2)
            painter.drawEllipse(QPointF(ps.x(), ps.y()), float(r), float(r))

    # ------------------------------------------------------------------
    # Private — coordinate conversion
    # ------------------------------------------------------------------

    def _mask_to_screen(self, pt: list) -> QPointF:
        """Convert mask-space [col, row] to overlay screen-space QPointF."""
        h, w = self._mask_shape
        rel_x = pt[0] / w
        rel_y = pt[1] / h
        sx = self._img_rect.x() + rel_x * self._img_rect.width()
        sy = self._img_rect.y() + rel_y * self._img_rect.height()
        return QPointF(sx, sy)

    def _screen_to_mask(self, pos: QPointF) -> list:
        """Convert overlay screen-space QPointF to mask-space [col, row]."""
        h, w = self._mask_shape
        rel_x = (pos.x() - self._img_rect.x()) / self._img_rect.width()
        rel_y = (pos.y() - self._img_rect.y()) / self._img_rect.height()
        return [rel_x * w, rel_y * h]

    # ------------------------------------------------------------------
    # Private — control point extraction
    # ------------------------------------------------------------------

    def _extract_control_points(self, mask: np.ndarray) -> list:
        """Sample N evenly-spaced points from the largest contour in *mask*."""
        mask_u8 = mask.astype(np.uint8) * 255
        contours, _ = cv2.findContours(mask_u8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        if not contours:
            # Fallback: points around a centred ellipse
            h, w = mask.shape
            cx, cy = w / 2, h / 2
            rx, ry = w * 0.3, h * 0.3
            pts = []
            for k in range(_NUM_CONTROL_POINTS):
                angle = 2 * math.pi * k / _NUM_CONTROL_POINTS
                pts.append([cx + rx * math.cos(angle), cy + ry * math.sin(angle)])
            return pts

        contour = max(contours, key=cv2.contourArea)
        pts = contour[:, 0, :]  # (n, 2) as (col, row)

        # Sample evenly by arc-length
        indices = np.linspace(0, len(pts) - 1, _NUM_CONTROL_POINTS, dtype=int)
        return [[float(pts[i][0]), float(pts[i][1])] for i in indices]

    # ------------------------------------------------------------------
    # Private — spline path
    # ------------------------------------------------------------------

    def _build_spline_path(self, screen_pts: list[QPointF]) -> QPainterPath:
        """Build a closed cubic Bezier spline through screen_pts."""
        n = len(screen_pts)
        if n < 2:
            return QPainterPath()

        path = QPainterPath()
        path.moveTo(screen_pts[0])

        for i in range(n):
            p0 = screen_pts[(i - 1) % n]
            p1 = screen_pts[i]
            p2 = screen_pts[(i + 1) % n]
            p3 = screen_pts[(i + 2) % n]

            # Catmull-Rom → cubic Bezier control points
            cp1x = p1.x() + (p2.x() - p0.x()) / 6
            cp1y = p1.y() + (p2.y() - p0.y()) / 6
            cp2x = p2.x() - (p3.x() - p1.x()) / 6
            cp2y = p2.y() - (p3.y() - p1.y()) / 6

            path.cubicTo(
                QPointF(cp1x, cp1y),
                QPointF(cp2x, cp2y),
                p2,
            )

        path.closeSubpath()
        return path

    # ------------------------------------------------------------------
    # Private — mask reconstruction
    # ------------------------------------------------------------------

    def _build_mask(self) -> np.ndarray:
        """Rasterize current control points into a (H, W) bool mask."""
        h, w = self._mask_shape
        mask = np.zeros((h, w), dtype=np.uint8)

        if len(self._ctrl_pts) < 3:
            return mask.astype(bool)

        # Densify the spline in mask space using the same Catmull-Rom formula
        pts = np.array(self._ctrl_pts, dtype=np.float32)
        n = len(pts)
        dense = []
        steps = max(4, 200 // n)  # points per segment
        for i in range(n):
            p0 = pts[(i - 1) % n]
            p1 = pts[i]
            p2 = pts[(i + 1) % n]
            p3 = pts[(i + 2) % n]
            for s in range(steps):
                t = s / steps
                t2 = t * t
                t3 = t2 * t
                # Catmull-Rom basis
                x = (0.5 * (
                    (-p0[0] + 3*p1[0] - 3*p2[0] + p3[0]) * t3
                    + (2*p0[0] - 5*p1[0] + 4*p2[0] - p3[0]) * t2
                    + (-p0[0] + p2[0]) * t
                    + 2*p1[0]
                ))
                y = (0.5 * (
                    (-p0[1] + 3*p1[1] - 3*p2[1] + p3[1]) * t3
                    + (2*p0[1] - 5*p1[1] + 4*p2[1] - p3[1]) * t2
                    + (-p0[1] + p2[1]) * t
                    + 2*p1[1]
                ))
                dense.append([int(round(x)), int(round(y))])

        contour_pts = np.array(dense, dtype=np.int32).reshape(-1, 1, 2)
        cv2.drawContours(mask, [contour_pts], -1, 255, thickness=cv2.FILLED)
        return mask.astype(bool)

    # ------------------------------------------------------------------
    # Private — hit test
    # ------------------------------------------------------------------

    def _hit_test(self, pos: QPointF) -> int:
        """Return the index of the control point under *pos*, or -1."""
        threshold = (_POINT_RADIUS + 4) ** 2
        for i, pt in enumerate(self._ctrl_pts):
            ps = self._mask_to_screen(pt)
            dx = ps.x() - pos.x()
            dy = ps.y() - pos.y()
            if dx * dx + dy * dy <= threshold:
                return i
        return -1
