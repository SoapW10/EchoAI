import math
import numpy as np
import cv2

from PyQt6.QtCore import Qt, pyqtSignal, QRectF, QPointF
from PyQt6.QtGui import (
    QColor, QImage, QPainter, QPen, QBrush, QCursor, QPolygonF,
)
from PyQt6.QtWidgets import QWidget


class VideoWidget(QWidget):
    """Video display widget for the EchoAI Review Workstation.

    Displays video frames with brightness/contrast/gamma tuning,
    zoom/pan navigation, and an optional overlay (contour or fill ellipse).
    """

    zoom_changed = pyqtSignal(float)
    view_changed = pyqtSignal()  # emitted on any zoom or pan change

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(320, 320)

        # Frame storage
        self._frames = None          # np.ndarray shape (N, H, W, 3) uint8 RGB
        self._current_frame = 0

        # Tuning parameters
        self._brightness = 0
        self._contrast = 0
        self._black_level = 0
        self._gamma = 1.0

        # Overlay
        self._overlay_on = False
        self._overlay_mode = "contour"  # "contour" | "fill" | "both"

        # Segmentation masks — (N, H_mask, W_mask) bool array, or None for no masks.
        # The mask resolution (112x112) may differ from the video frame resolution,
        # so we scale mask coordinates to match the on-screen frame rectangle.
        self._masks: np.ndarray | None = None

        # Zoom / pan
        self._zoom = 1.0
        self._pan_x = 0
        self._pan_y = 0

        # Drag state
        self._drag_start = None          # QPointF where the drag began
        self._drag_pan_start = (0, 0)    # (_pan_x, _pan_y) at drag start

        self.setMouseTracking(True)

    # ------------------------------------------------------------------
    # Public API — data loading
    # ------------------------------------------------------------------

    def set_frames(self, frames: np.ndarray):
        """Store an (N, H, W, 3) uint8 RGB frame array and reset to frame 0."""
        self._frames = frames
        self._current_frame = 0
        self.update()

    def set_frame(self, index: int):
        """Jump to *index*, clamped to the valid range."""
        if self._frames is None:
            return
        n = self._frames.shape[0]
        self._current_frame = max(0, min(index, n - 1))
        self.update()

    # ------------------------------------------------------------------
    # Public API — image tuning
    # ------------------------------------------------------------------

    def set_tuning(
        self,
        brightness: int,
        contrast: int,
        black_level: int,
        gamma: float = 1.0,
    ):
        """Update brightness/contrast/black-level/gamma and redraw."""
        self._brightness = brightness
        self._contrast = contrast
        self._black_level = black_level
        self._gamma = gamma
        self.update()

    # ------------------------------------------------------------------
    # Public API — overlay
    # ------------------------------------------------------------------

    def set_overlay(self, mode: str, on: bool):
        """Enable/disable the overlay and choose its mode."""
        self._overlay_mode = mode
        self._overlay_on = on
        self.update()

    def set_masks(self, masks: "np.ndarray | None"):
        """Supply per-frame segmentation masks for overlay rendering.

        Parameters
        ----------
        masks:
            Boolean array of shape (N, H, W) where N matches the number of
            video frames. Each slice ``masks[i]`` is the LV mask for frame i.
            Pass None to remove any previously loaded masks.
        """
        self._masks = masks
        self.update()

    # ------------------------------------------------------------------
    # Public API — queries
    # ------------------------------------------------------------------

    def frame_count(self) -> int:
        """Return the total number of frames (0 if nothing loaded)."""
        if self._frames is None:
            return 0
        return self._frames.shape[0]

    def current_frame(self) -> int:
        """Return the index of the currently displayed frame."""
        return self._current_frame

    def get_frame_image(self, index: int) -> np.ndarray:
        """Return the tuning-adjusted frame at *index* as a (H, W, 3) uint8 array.

        Used by report_service to take frame snapshots.
        """
        if self._frames is None:
            raise ValueError("No frames loaded.")
        n = self._frames.shape[0]
        index = max(0, min(index, n - 1))
        return self._apply_tuning(self._frames[index])

    # ------------------------------------------------------------------
    # Zoom / pan — public controls
    # ------------------------------------------------------------------

    def zoom_in(self):
        """Zoom in by 25 %, clamped to 10x."""
        self._zoom = min(self._zoom * 1.25, 10.0)
        self._clamp_pan()
        self._update_cursor()
        self.zoom_changed.emit(self._zoom)
        self.update()

    def zoom_out(self):
        """Zoom out by 25 %; resets pan when zoom drops to 1x."""
        self._zoom /= 1.25
        if self._zoom <= 1.0:
            self._zoom = 1.0
            self._pan_x = 0
            self._pan_y = 0
        self._clamp_pan()
        self._update_cursor()
        self.zoom_changed.emit(self._zoom)
        self.update()

    def reset_view(self):
        """Reset zoom and pan to the default 1:1 view."""
        self._zoom = 1.0
        self._pan_x = 0
        self._pan_y = 0
        self._update_cursor()
        self.zoom_changed.emit(1.0)
        self.update()

    # ------------------------------------------------------------------
    # Mouse events
    # ------------------------------------------------------------------

    def wheelEvent(self, event):
        """Zoom centred on the cursor position so the pixel under the
        cursor stays fixed after the zoom step."""
        if self._frames is None:
            return

        angle = event.angleDelta().y()
        if angle == 0:
            return

        # Cursor position relative to widget
        cursor_x = event.position().x()
        cursor_y = event.position().y()

        old_zoom = self._zoom

        if angle > 0:
            new_zoom = min(self._zoom * 1.25, 10.0)
        else:
            new_zoom = self._zoom / 1.25
            if new_zoom <= 1.0:
                new_zoom = 1.0

        # Adjust pan so the point under the cursor stays fixed.
        # The mapping is:  screen_x = center_x + pan_x + (pixel_x - img_cx) * base_scale * zoom
        # Keeping screen_x fixed:  pan_x_new = pan_x_old + (screen_x - center_x) * (1 - new/old)
        factor = new_zoom / old_zoom
        widget_cx = self.width() / 2
        widget_cy = self.height() / 2

        self._pan_x = (self._pan_x + cursor_x - widget_cx) * factor - (cursor_x - widget_cx)
        self._pan_y = (self._pan_y + cursor_y - widget_cy) * factor - (cursor_y - widget_cy)

        if new_zoom == 1.0:
            self._pan_x = 0
            self._pan_y = 0

        self._zoom = new_zoom
        self._clamp_pan()
        self._update_cursor()
        self.zoom_changed.emit(self._zoom)
        self.view_changed.emit()
        self.update()

    def mousePressEvent(self, event):
        if self._zoom > 1.0 and event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = event.position()
            self._drag_pan_start = (self._pan_x, self._pan_y)
            self.setCursor(QCursor(Qt.CursorShape.ClosedHandCursor))

    def mouseMoveEvent(self, event):
        if self._drag_start is not None:
            delta = event.position() - self._drag_start
            self._pan_x = self._drag_pan_start[0] + delta.x()
            self._pan_y = self._drag_pan_start[1] + delta.y()
            self._clamp_pan()
            self.view_changed.emit()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._drag_start is not None:
            self._drag_start = None
            self._drag_pan_start = (0, 0)
            self._update_cursor()

    # ------------------------------------------------------------------
    # Paint
    # ------------------------------------------------------------------

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        w = self.width()
        h = self.height()

        # Background
        painter.fillRect(0, 0, w, h, QColor("#1C1C1E"))

        if self._frames is None:
            # Placeholder text
            painter.setPen(QColor("#888888"))
            painter.drawText(
                0, 0, w, h,
                Qt.AlignmentFlag.AlignCenter,
                "No video loaded",
            )
            return

        # --- Build the adjusted frame image ---
        frame_rgb = self._apply_tuning(self._frames[self._current_frame])
        img_h, img_w = frame_rgb.shape[:2]

        # Convert to QImage (RGB888 = 8-bit per channel, no alpha)
        # np.ascontiguousarray ensures the memory layout is C-contiguous.
        frame_contiguous = np.ascontiguousarray(frame_rgb)
        qimage = QImage(
            frame_contiguous.data,
            img_w,
            img_h,
            img_w * 3,
            QImage.Format.Format_RGB888,
        )

        # --- Compute draw geometry ---
        base_scale = min(w / img_w, h / img_h)
        draw_w = img_w * base_scale * self._zoom
        draw_h = img_h * base_scale * self._zoom

        x_off = (w - draw_w) / 2 + self._pan_x
        y_off = (h - draw_h) / 2 + self._pan_y

        target_rect = QRectF(x_off, y_off, draw_w, draw_h)

        # Draw frame
        painter.drawImage(
            target_rect,
            qimage,
            QRectF(0, 0, img_w, img_h),
        )

        # --- Overlay ---
        if self._overlay_on:
            self._draw_overlay(painter, target_rect, img_w, img_h)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _apply_tuning(self, frame: np.ndarray) -> np.ndarray:
        """Apply brightness / contrast / black-level / gamma to *frame*.

        Parameters
        ----------
        frame:
            (H, W, 3) uint8 RGB array.

        Returns
        -------
        (H, W, 3) uint8 RGB array with tuning applied.
        """
        adjusted = frame.astype(np.float32)

        # brightness shifts all values; contrast scales around 0;
        # black_level raises the floor.
        adjusted = adjusted * (1 + self._contrast / 100) + self._brightness + self._black_level
        adjusted = np.clip(adjusted, 0, 255)

        if self._gamma != 1.0:
            # Gamma correction: normalise to [0,1], raise to 1/gamma, scale back.
            adjusted = np.power(adjusted / 255.0, 1.0 / self._gamma) * 255.0
            adjusted = np.clip(adjusted, 0, 255)

        return adjusted.astype(np.uint8)

    def _draw_overlay(
        self,
        painter: QPainter,
        target_rect: QRectF,
        img_w: int,
        img_h: int,
    ):
        """Draw segmentation overlay for the current frame.

        If real masks are loaded (set via set_masks), renders the actual LV
        contour/fill from the mask.  Falls back to a placeholder ellipse when
        no masks are available so the overlay toggle still has visible effect.
        """
        overlay_color = QColor("#00E664")
        mode = self._overlay_mode.lower()

        if self._masks is not None and self._current_frame < len(self._masks):
            self._draw_mask_overlay(painter, target_rect, img_w, img_h, overlay_color, mode)
        else:
            self._draw_ellipse_overlay(painter, target_rect, overlay_color, mode)

    def _draw_mask_overlay(
        self,
        painter: QPainter,
        target_rect: QRectF,
        img_w: int,
        img_h: int,
        color: QColor,
        mode: str,
    ):
        """Render the real LV segmentation mask for the current frame."""
        mask = self._masks[self._current_frame]  # (H_mask, W_mask) bool
        mask_h, mask_w = mask.shape

        # Scale factors: mask pixel → on-screen pixel
        sx = target_rect.width() / mask_w
        sy = target_rect.height() / mask_h
        ox = target_rect.x()
        oy = target_rect.y()

        # Find the largest contour in the mask (the LV boundary).
        mask_u8 = mask.astype(np.uint8) * 255
        contours, _ = cv2.findContours(mask_u8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        if not contours:
            return

        # Use the largest contour by area
        contour = max(contours, key=cv2.contourArea)
        if len(contour) < 3:
            return

        # Build a QPolygonF by mapping mask coordinates → screen coordinates
        pts = contour[:, 0, :]  # (n_pts, 2) in (x, y) mask space
        polygon = QPolygonF()
        for px, py in pts:
            polygon.append(QPointF(ox + px * sx, oy + py * sy))

        if mode in ("fill", "filled", "both"):
            fill_color = QColor(color)
            fill_color.setAlpha(60)
            painter.setBrush(QBrush(fill_color))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPolygon(polygon)

        if mode in ("contour", "both"):
            pen = QPen(color)
            pen.setWidth(2)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPolygon(polygon)

    def _draw_ellipse_overlay(
        self,
        painter: QPainter,
        target_rect: QRectF,
        color: QColor,
        mode: str,
    ):
        """Fallback: draw a pulsing ellipse when no real masks are loaded."""
        phase = (self._current_frame % 30) / 30.0
        pulse = 0.5 + 0.5 * math.sin(2 * math.pi * phase)
        alpha = int(80 + pulse * 120)

        cx = target_rect.x() + target_rect.width() / 2
        cy = target_rect.y() + target_rect.height() / 2
        rx = target_rect.width() * 0.30
        ry = target_rect.height() * 0.30
        ellipse_rect = QRectF(cx - rx, cy - ry, rx * 2, ry * 2)

        if mode in ("fill", "filled", "both"):
            fill_color = QColor(color)
            fill_color.setAlpha(max(30, alpha // 3))
            painter.setBrush(QBrush(fill_color))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(ellipse_rect)

        if mode in ("contour", "both"):
            pen_color = QColor(color)
            pen_color.setAlpha(alpha)
            pen = QPen(pen_color)
            pen.setWidth(2)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(ellipse_rect)

    def _clamp_pan(self):
        """Constrain pan so the frame never drifts fully off-screen."""
        if self._frames is None:
            self._pan_x = 0
            self._pan_y = 0
            return

        img_h, img_w = self._frames.shape[1], self._frames.shape[2]
        w = self.width()
        h = self.height()

        base_scale = min(w / img_w, h / img_h)
        draw_w = img_w * base_scale * self._zoom
        draw_h = img_h * base_scale * self._zoom

        # Maximum pan is half the excess draw size beyond the widget.
        max_pan_x = max(0.0, (draw_w - w) / 2)
        max_pan_y = max(0.0, (draw_h - h) / 2)

        self._pan_x = max(-max_pan_x, min(self._pan_x, max_pan_x))
        self._pan_y = max(-max_pan_y, min(self._pan_y, max_pan_y))

    def _update_cursor(self):
        """Show an open-hand cursor when zoomed in, otherwise the default."""
        if self._zoom > 1.0:
            self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))
        else:
            self.unsetCursor()
