"""
beat_chart.py — Beat-to-Beat Analysis chart widget for the EchoAI Review Workstation.

This module provides:
  - _DraggablePlot: a pg.PlotWidget subclass that emits a frame_requested signal
    whenever the user clicks or drags anywhere in the plot (no hit-radius restriction).
  - BeatChart: a QWidget that wraps _DraggablePlot, shows a placeholder when no
    results are loaded, draws per-beat metrics, and tracks the current video frame
    with a dashed vertical cursor line.
"""

import pyqtgraph as pg
from PyQt6.QtCore import Qt, pyqtSignal
from i18n import tr
from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from PyQt6.QtGui import QFont


# ---------------------------------------------------------------------------
# Axis / text colour constants
# ---------------------------------------------------------------------------
_AXIS_PEN_COLOR = "#48484C"
_TEXT_PEN_COLOR = "#8A8A90"
_LINE_COLOR = "#6E88A4"
_CURSOR_COLOR = "#E6A020"
_BG_COLOR = "#1C1C1E"


class _DraggablePlot(pg.PlotWidget):
    """
    A PlotWidget that emits frame_requested(int) on any left-click or drag.

    The signal carries the video frame index that corresponds to the x-position
    the user clicked / dragged to.  No hit-radius check is performed — any
    left-button event fires immediately.
    """

    frame_requested = pyqtSignal(int)

    def __init__(self, parent=None, bg_color: str = _BG_COLOR,
                 total_frames: int = 120, num_cycles: int = 5):
        super().__init__(parent=parent, background=bg_color)
        self._total_frames: int = total_frames
        self._num_cycles: int = num_cycles
        # Avoid division-by-zero; num_cycles is always >= 1 in practice.
        self._frames_per_cycle: float = total_frames / max(num_cycles, 1)
        self._dragging: bool = False

    # ------------------------------------------------------------------
    # Mouse event overrides
    # ------------------------------------------------------------------

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._emit_frame_at(event.pos())
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging:
            self._emit_frame_at(event.pos())
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
        super().mouseReleaseEvent(event)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _emit_frame_at(self, widget_pos):
        """Convert a widget-space QPoint to a data-space x value, then emit."""
        # Map the widget pixel position into plot (data) coordinates.
        view = self.plotItem.vb
        scene_pos = self.mapToScene(widget_pos)
        data_pos = view.mapSceneToView(scene_pos)
        frame = self._x_to_frame(data_pos.x())
        self.frame_requested.emit(frame)

    def _x_to_frame(self, x_pos: float) -> int:
        """Convert a plot x-coordinate (frame index space) to a clamped frame index."""
        return max(0, min(self._total_frames - 1, int(x_pos)))


class BeatChart(QWidget):
    """
    Beat-to-Beat Analysis panel.

    States
    ------
    No results  — placeholder label is visible; plot widget is hidden.
    Has results — plot widget is visible; placeholder is hidden;
                  cursor line tracks the current video frame.

    Signals
    -------
    frame_requested(int)  — forwarded from the inner _DraggablePlot so the
                            parent window can seek the video.
    """

    frame_requested = pyqtSignal(int)

    # Metric key -> human-readable label used in the combo-box and axis label.
    # Keys must match the per-beat dict keys produced by echonet_service.
    _METRICS = {
        "lvef": "Ejection Fraction (%)",
        "edv": "End-Diastolic Volume (mL)",
        "esv": "End-Systolic Volume (mL)",
    }

    def __init__(self, parent=None):
        super().__init__(parent)

        self._results: dict | None = None
        self._total_frames: int = 120
        self._num_cycles: int = 5
        self._frames_per_cycle: float = self._total_frames / self._num_cycles

        self._build_ui()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)

        # ---- Toolbar row ----
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)

        title = QLabel(tr("Beat-to-Beat Analysis"))
        title.setProperty("class", "section-title")
        font = title.font()
        font.setPointSize(11)
        font.setBold(True)
        title.setFont(font)
        toolbar.addWidget(title)

        toolbar.addStretch()

        self._metric_combo = QComboBox()
        for key, label in self._METRICS.items():
            self._metric_combo.addItem(label, userData=key)
        self._metric_combo.currentIndexChanged.connect(self._on_metric_changed)
        toolbar.addWidget(self._metric_combo)

        self._toggle_btn = QPushButton(tr("Hide Chart"))
        self._toggle_btn.setMinimumWidth(110)
        self._toggle_btn.clicked.connect(self._toggle_chart)
        toolbar.addWidget(self._toggle_btn)

        root.addLayout(toolbar)

        # ---- Placeholder label (shown when no results) ----
        self._placeholder_label = QLabel(
            tr("Run EchoNet Analysis to view beat-to-beat chart")
        )
        self._placeholder_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ph_font = QFont()
        ph_font.setItalic(True)
        self._placeholder_label.setFont(ph_font)
        self._placeholder_label.setStyleSheet(f"color: {_TEXT_PEN_COLOR};")
        self._placeholder_label.setVisible(True)
        root.addWidget(self._placeholder_label, stretch=1)

        # ---- Plot widget (hidden until results arrive) ----
        self._plot_widget = _DraggablePlot(
            parent=self,
            bg_color=_BG_COLOR,
            total_frames=self._total_frames,
            num_cycles=self._num_cycles,
        )
        self._plot_widget.setVisible(False)
        self._plot_widget.frame_requested.connect(self.frame_requested)
        root.addWidget(self._plot_widget, stretch=1)

        # ---- Playback cursor (draggable) ----
        self._cursor = pg.InfiniteLine(
            angle=90,
            movable=True,
            pen=pg.mkPen(
                color=_CURSOR_COLOR,
                width=2,
                style=Qt.PenStyle.DashLine,
            ),
            hoverPen=pg.mkPen(color="#FFAA00", width=3),
            label="",
        )
        self._cursor.sigPositionChanged.connect(self._on_cursor_dragged)
        self._plot_widget.addItem(self._cursor)
        self._cursor.hide()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_results(self, data: dict | None):
        """
        Load analysis results into the chart.

        Parameters
        ----------
        data:
            A dict containing at minimum:
              - "lv_sizes"  list[float]  — per-frame LV cavity size
              - "per_beat"  list[dict]   — one entry per cardiac cycle, each dict
                                           may contain keys "ef", "esv", "edv", "sv"
            Pass None to reset the widget to the no-results state.
        """
        if data is None:
            self._results = None
            self._placeholder_label.setVisible(True)
            self._plot_widget.setVisible(False)
            self._cursor.hide()
            return

        self._results = data

        # Derive frame / cycle counts from the data.
        lv_sizes = data.get("lv_sizes", [])
        per_beat = data.get("per_beat", [])
        self._total_frames = len(lv_sizes) if lv_sizes else 120
        self._num_cycles = len(per_beat) if per_beat else 5
        self._frames_per_cycle = self._total_frames / max(self._num_cycles, 1)

        # Propagate to the draggable plot so its coordinate mapping is correct.
        self._plot_widget._total_frames = self._total_frames
        self._plot_widget._num_cycles = self._num_cycles
        self._plot_widget._frames_per_cycle = self._frames_per_cycle

        # Reveal the plot; hide the placeholder.
        self._placeholder_label.setVisible(False)
        self._plot_widget.setVisible(True)
        self._cursor.show()

        # Draw the currently selected metric using index-based lookup
        keys = list(self._METRICS.keys())
        idx = self._metric_combo.currentIndex()
        metric_key = keys[idx] if 0 <= idx < len(keys) else "lvef"
        self._update_plot(metric_key)

    def set_current_frame(self, frame_idx: int):
        """
        Move the playback cursor to the given video frame.

        Does nothing when no results are loaded.
        """
        if self._results is None:
            return
        # Cursor x is in frame-index space (same as seek bar)
        self._cursor.blockSignals(True)
        self._cursor.setPos(float(frame_idx))
        self._cursor.blockSignals(False)

    # ------------------------------------------------------------------
    # Internal slots
    # ------------------------------------------------------------------

    def _on_metric_changed(self, index: int):
        if self._results is not None:
            # Use index-based lookup as the primary path — more reliable than currentData()
            keys = list(self._METRICS.keys())
            metric = keys[index] if 0 <= index < len(keys) else "lvef"
            self._update_plot(metric)

    def _toggle_chart(self):
        """Show/hide the plot widget and update the button label accordingly."""
        currently_visible = self._plot_widget.isVisible()
        self._plot_widget.setVisible(not currently_visible)
        self._toggle_btn.setText(tr("Show Chart") if currently_visible else tr("Hide Chart"))

    def _on_cursor_dragged(self):
        """Emit frame_requested when the user drags the cursor line."""
        frame = max(0, min(self._total_frames - 1, int(self._cursor.value())))
        self.frame_requested.emit(frame)

    # ------------------------------------------------------------------
    # Plot drawing
    # ------------------------------------------------------------------

    def _update_plot(self, metric: str):
        """
        Clear the plot and redraw the selected per-beat metric.

        The x-axis represents cardiac cycle number (starting at 1).
        Each cycle gets one data point drawn as a circle over a connecting line.
        After clearing, the cursor is re-added so it survives the clear.
        """
        pi = self._plot_widget.plotItem
        pi.clear()

        # Re-add the cursor after clear() removes all items.
        self._plot_widget.addItem(self._cursor)

        if self._results is None:
            return

        per_beat: list[dict] = self._results.get("per_beat", [])
        if not per_beat:
            return

        # Build x / y arrays — x is the center frame of each beat (frame-index space)
        x_vals = []
        y_vals = []
        tick_labels = []
        for i, beat in enumerate(per_beat):
            val = beat.get(metric)
            if val is not None:
                # Use ed_frame as the representative x position for this beat
                ed_frame = beat.get("ed_frame", int(i * self._frames_per_cycle))
                x_vals.append(float(ed_frame))
                y_vals.append(float(val))
                tick_labels.append((float(ed_frame), str(i + 1)))

        if not x_vals:
            return

        # Shared pen / brush.
        line_pen = pg.mkPen(color=_LINE_COLOR, width=2)
        scatter_pen = pg.mkPen(color=_LINE_COLOR)
        scatter_brush = pg.mkBrush(color=_BG_COLOR)

        # Connecting line.
        pi.plot(x_vals, y_vals, pen=line_pen)

        # Scatter points on top.
        scatter = pg.ScatterPlotItem(
            x=x_vals,
            y=y_vals,
            symbol="o",
            size=10,
            pen=scatter_pen,
            brush=scatter_brush,
        )
        pi.addItem(scatter)

        # ---- Axes styling ----
        axis_pen = pg.mkPen(color=_AXIS_PEN_COLOR)
        text_pen = _TEXT_PEN_COLOR

        for axis_name in ("left", "bottom", "right", "top"):
            ax = pi.getAxis(axis_name)
            ax.setPen(axis_pen)
            ax.setTextPen(text_pen)

        # Y-axis label (metric name).
        y_label = self._METRICS.get(metric, metric)
        pi.setLabel("left", y_label, color=text_pen)

        # X-axis: frame index, labelled by beat number at each ed_frame tick
        pi.setLabel("bottom", tr("Frame"), color=text_pen)
        pi.getAxis("bottom").setTicks([tick_labels])

        # X range spans the full video (same as seek bar: 0 .. total_frames-1)
        pi.setXRange(0, max(self._total_frames - 1, 1), padding=0)
