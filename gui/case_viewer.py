"""
case_viewer.py — EchoAI Review Workstation

Main case-review panel.  Displays the echocardiogram video alongside tuning
controls, EchoNet analysis, and a beat-to-beat chart.

Layout (top-level):
    QVBoxLayout → QSplitter(Vertical)
        Top: QSplitter(Horizontal)
            Left (stretch=5): view toolbar + VideoWidget + playback buttons
            Right (stretch=5): scroll area with TuningPanel / EchoNetPanel
                               + "Close Case" button pinned at bottom
        Bottom widget (sizes=[500, 210]):
            Seek bar (full-width, aligned with beat chart x-axis)
            BeatChart (full-width)
"""

from __future__ import annotations

import json
import os
from typing import Optional

import numpy as np

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from services import case_service, video_service
from gui.video_widget import VideoWidget
from i18n import tr
from gui.tuning_panel import TuningPanel
from gui.beat_chart import BeatChart
from gui.echonet_panel import EchoNetPanel
from gui.seg_editor import SegEditor


# ---------------------------------------------------------------------------
# _CollapsibleSection
# ---------------------------------------------------------------------------

class _CollapsibleSection(QWidget):
    """A widget with a toggle-button header that shows or hides a body widget.

    Parameters
    ----------
    title:
        Text shown in the header button.
    body:
        The widget to show/hide when the header is clicked.
    expanded:
        Whether the body is visible initially.
    """

    def __init__(self, title: str, body: QWidget, expanded: bool = True, parent=None):
        super().__init__(parent)

        self._body = body

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Header button acts as the toggle
        self._toggle_btn = QPushButton()
        self._toggle_btn.setCheckable(True)
        self._toggle_btn.setChecked(expanded)
        self._toggle_btn.setFlat(True)
        self._toggle_btn.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        # Style the header so it looks like a section divider
        self._toggle_btn.setStyleSheet(
            "QPushButton {"
            "  text-align: left;"
            "  padding: 4px 8px;"
            "  font-weight: bold;"
            "  background-color: #2C2C2E;"
            "  color: #EBEBF5;"
            "  border: none;"
            "  border-bottom: 1px solid #48484C;"
            "}"
            "QPushButton:hover { background-color: #3A3A3C; }"
        )
        self._toggle_btn.clicked.connect(self._on_toggle)
        root.addWidget(self._toggle_btn)

        root.addWidget(body)

        # Set initial state
        body.setVisible(expanded)
        self._update_label(expanded)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _on_toggle(self, checked: bool):
        self._body.setVisible(checked)
        self._update_label(checked)

    def _update_label(self, expanded: bool):
        # Use a right-pointing triangle when collapsed, down-pointing when open
        arrow = "▼" if expanded else "▶"
        # Extract the section name from the current button text (strip arrows)
        current = self._toggle_btn.text()
        # Remove any leading arrow characters and whitespace
        name = current.lstrip("▼▶ ")
        self._toggle_btn.setText(f"{arrow}  {name}")

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------

    def set_title(self, title: str):
        """Replace the section title (preserves expand/collapse state)."""
        expanded = self._toggle_btn.isChecked()
        arrow = "▼" if expanded else "▶"
        self._toggle_btn.setText(f"{arrow}  {title}")


# ---------------------------------------------------------------------------
# CaseViewerPanel
# ---------------------------------------------------------------------------

# Factory-default tuning values used when no saved tuning exists for a case.
_FACTORY_BRIGHTNESS = 0
_FACTORY_CONTRAST = 10
_FACTORY_BLACK_LEVEL = -5
_FACTORY_GAMMA = 1.0

# Play-timer interval in milliseconds (≈30 fps)
_PLAY_INTERVAL_MS = 33


class CaseViewerPanel(QWidget):
    """Full-screen case review panel.

    Signals
    -------
    navigate_to_browser()
        Emitted when the panel wants to go back to the case browser.
    navigate_to_import()
        Emitted when the EchoNet panel requests the import screen.
    case_name_changed(str)
        Emitted with a formatted title string whenever a case is loaded or
        closed.  An empty string means "no case loaded".
    """

    navigate_to_browser = pyqtSignal()
    navigate_to_import = pyqtSignal()
    case_name_changed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)

        # ── State ──────────────────────────────────────────────────────────
        self._case_id: str = ""
        self._frames: Optional[np.ndarray] = None
        self._fps: float = 30.0
        self._playing: bool = False

        # ── Play timer ─────────────────────────────────────────────────────
        self._play_timer = QTimer(self)
        self._play_timer.setInterval(_PLAY_INTERVAL_MS)
        self._play_timer.timeout.connect(self._advance_frame)

        # ── Build UI ───────────────────────────────────────────────────────
        self._build_ui()
        self._connect_signals()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self):
        """Create all widgets and lay them out."""
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # ── Outer vertical splitter (top section vs beat chart) ────────────
        outer_splitter = QSplitter(Qt.Orientation.Vertical, self)
        outer_splitter.setChildrenCollapsible(False)
        root_layout.addWidget(outer_splitter)

        # ── Top section: horizontal splitter (video left, controls right) ──
        top_splitter = QSplitter(Qt.Orientation.Horizontal, outer_splitter)
        top_splitter.setChildrenCollapsible(False)

        # ── Left column: view toolbar + video + playback bar ───────────────
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(4, 4, 4, 4)
        left_layout.setSpacing(4)

        # View toolbar
        view_toolbar = QHBoxLayout()
        view_toolbar.setSpacing(4)

        from PyQt6.QtCore import QSize as _QSize
        from gui.icons import zoom_in_icon, zoom_out_icon, zoom_reset_icon
        zoom_in_btn = QPushButton()
        zoom_in_btn.setIcon(zoom_in_icon(26))
        zoom_in_btn.setIconSize(_QSize(26, 26))
        zoom_in_btn.setFixedWidth(42)
        zoom_in_btn.setFixedHeight(34)
        zoom_in_btn.setToolTip(tr("Zoom in (scroll wheel up also works)"))
        view_toolbar.addWidget(zoom_in_btn)
        self._zoom_in_btn = zoom_in_btn

        zoom_out_btn = QPushButton()
        zoom_out_btn.setIcon(zoom_out_icon(26))
        zoom_out_btn.setIconSize(_QSize(26, 26))
        zoom_out_btn.setFixedWidth(42)
        zoom_out_btn.setFixedHeight(34)
        zoom_out_btn.setToolTip(tr("Zoom out (scroll wheel down also works)"))
        view_toolbar.addWidget(zoom_out_btn)
        self._zoom_out_btn = zoom_out_btn

        reset_btn = QPushButton()
        reset_btn.setIcon(zoom_reset_icon(26))
        reset_btn.setIconSize(_QSize(26, 26))
        reset_btn.setFixedWidth(42)
        reset_btn.setFixedHeight(34)
        reset_btn.setToolTip(tr("Reset zoom and pan to fit view"))
        view_toolbar.addWidget(reset_btn)
        self._reset_btn = reset_btn

        self._zoom_label = QLabel("1.0×")
        self._zoom_label.setFixedWidth(44)
        view_toolbar.addWidget(self._zoom_label)

        hint_label = QLabel(tr("Drag to pan"))
        hint_label.setStyleSheet("color: #8A8A90; font-size: 11px;")
        view_toolbar.addWidget(hint_label)

        view_toolbar.addStretch()

        self._seg_edit_btn = QPushButton("Edit Seg")
        self._seg_edit_btn.setToolTip(tr("Edit segmentation contour for current frame"))
        self._seg_edit_btn.setCheckable(True)
        self._seg_edit_btn.setEnabled(False)
        self._seg_edit_btn.setFixedWidth(90)
        view_toolbar.addWidget(self._seg_edit_btn)

        from gui.icons import screenshot_icon
        screenshot_btn = QPushButton()
        screenshot_btn.setIcon(screenshot_icon(26))
        screenshot_btn.setIconSize(_QSize(26, 26))
        screenshot_btn.setFixedWidth(42)
        screenshot_btn.setFixedHeight(34)
        screenshot_btn.setToolTip(tr("Save screenshot of the current video frame"))
        view_toolbar.addWidget(screenshot_btn)
        self._screenshot_btn = screenshot_btn

        left_layout.addLayout(view_toolbar)

        # Video widget + segmentation editor (editor overlays the video)
        video_container = QWidget()
        video_container_layout = QVBoxLayout(video_container)
        video_container_layout.setContentsMargins(0, 0, 0, 0)
        self._video = VideoWidget()
        video_container_layout.addWidget(self._video)

        # SegEditor is a child of video_container, positioned over _video
        self._seg_editor = SegEditor(video_container)
        self._seg_editor.hide()

        left_layout.addWidget(video_container, stretch=1)

        # Playback button bar — lives in the left column (same width as video)
        btn_bar = QHBoxLayout()
        btn_bar.setSpacing(4)

        first_btn = QPushButton("⏮")
        first_btn.setFixedWidth(44)
        first_btn.setFixedHeight(36)
        first_btn.setProperty("class", "playback")
        first_btn.setToolTip(tr("First frame"))
        btn_bar.addWidget(first_btn)
        self._first_btn = first_btn

        prev_btn = QPushButton("⏪")
        prev_btn.setFixedWidth(44)
        prev_btn.setFixedHeight(36)
        prev_btn.setProperty("class", "playback")
        prev_btn.setToolTip(tr("Previous frame"))
        btn_bar.addWidget(prev_btn)
        self._prev_btn = prev_btn

        self._play_btn = QPushButton("▶")
        self._play_btn.setFixedWidth(52)
        self._play_btn.setFixedHeight(36)
        self._play_btn.setProperty("class", "playback-primary")
        self._play_btn.setToolTip(tr("Play / Pause"))
        btn_bar.addWidget(self._play_btn)

        next_btn = QPushButton("⏩")
        next_btn.setFixedWidth(44)
        next_btn.setFixedHeight(36)
        next_btn.setProperty("class", "playback")
        next_btn.setToolTip(tr("Next frame"))
        btn_bar.addWidget(next_btn)
        self._next_btn = next_btn

        last_btn = QPushButton("⏭")
        last_btn.setFixedWidth(44)
        last_btn.setFixedHeight(36)
        last_btn.setProperty("class", "playback")
        last_btn.setToolTip(tr("Last frame"))
        btn_bar.addWidget(last_btn)
        self._last_btn = last_btn

        self._frame_label = QLabel("0 / 0")
        self._frame_label.setFixedWidth(80)
        self._frame_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        btn_bar.addWidget(self._frame_label)

        btn_bar.addStretch()
        left_layout.addLayout(btn_bar)

        # Seek bar is NOT in the left column — it lives full-width in the bottom pane
        # so it spans the same horizontal extent as the beat chart below it.
        self._seek_bar = QSlider(Qt.Orientation.Horizontal)
        self._seek_bar.setRange(0, 0)
        self._seek_bar.setValue(0)

        top_splitter.addWidget(left_widget)
        top_splitter.setStretchFactor(0, 5)

        # ── Right column: scroll area (tuning + echonet) + close button ────
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        # Scroll area
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(scroll_area.Shape.NoFrame)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        scroll_inner = QWidget()
        scroll_inner_layout = QVBoxLayout(scroll_inner)
        scroll_inner_layout.setContentsMargins(0, 0, 0, 0)
        scroll_inner_layout.setSpacing(0)

        # Tuning panel inside a collapsible section
        self._tuning = TuningPanel()
        tuning_section = _CollapsibleSection("Tuning", self._tuning, expanded=True)
        tuning_section.set_title("Tuning")
        scroll_inner_layout.addWidget(tuning_section)

        # EchoNet panel inside a collapsible section
        self._echonet = EchoNetPanel()
        echonet_section = _CollapsibleSection("EchoNet", self._echonet, expanded=False)
        echonet_section.set_title("EchoNet")
        scroll_inner_layout.addWidget(echonet_section)

        scroll_inner_layout.addStretch()

        scroll_area.setWidget(scroll_inner)
        right_layout.addWidget(scroll_area, stretch=1)

        # Action buttons — pinned outside the scroll area
        action_row = QHBoxLayout()
        action_row.setSpacing(4)
        action_row.setContentsMargins(0, 0, 0, 0)

        self._close_btn = QPushButton(tr("✕  Close Case"))
        self._close_btn.setToolTip(tr("Close this case and return to the case browser"))
        self._close_btn.setProperty("class", "destructive")
        self._close_btn.setFixedHeight(36)
        action_row.addWidget(self._close_btn)

        right_layout.addLayout(action_row)

        top_splitter.addWidget(right_widget)
        top_splitter.setStretchFactor(1, 5)

        outer_splitter.addWidget(top_splitter)

        # ── Bottom pane: seek bar + beat chart (both full-width) ──────────────
        # Wrapping them in a single QWidget makes their left/right edges identical,
        # so the seek bar (frame 0 … N-1) and the chart x-axis align.
        bottom_widget = QWidget()
        bottom_layout = QVBoxLayout(bottom_widget)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        bottom_layout.setSpacing(0)

        # Seek bar row — full width, aligned with chart plot area.
        # The left spacer (55px) matches pyqtgraph's left y-axis width so the
        # seek bar's frame-0 lines up with the chart's x=0 point.
        seek_row = QHBoxLayout()
        seek_row.setContentsMargins(0, 2, 4, 2)
        seek_row.setSpacing(0)
        seek_row.addSpacing(55)  # match pyqtgraph left axis width
        seek_row.addWidget(self._seek_bar)

        bottom_layout.addLayout(seek_row)

        self._beat_chart = BeatChart()
        bottom_layout.addWidget(self._beat_chart, stretch=1)

        outer_splitter.addWidget(bottom_widget)

        # Set initial sizes: large top section, compact bottom (seek bar + chart)
        outer_splitter.setSizes([500, 210])

    def _connect_signals(self):
        """Wire up all internal signal/slot connections."""
        # Zoom controls → video widget
        self._zoom_in_btn.clicked.connect(self._video.zoom_in)
        self._zoom_out_btn.clicked.connect(self._video.zoom_out)
        self._reset_btn.clicked.connect(self._video.reset_view)

        # Zoom change → label update
        self._video.zoom_changed.connect(self._on_zoom_changed)
        # Any view change (zoom or pan) → seg editor geometry sync
        self._video.view_changed.connect(self._on_video_view_changed)

        # Playback controls
        self._play_btn.clicked.connect(self._toggle_play)
        self._first_btn.clicked.connect(self._go_first)
        self._prev_btn.clicked.connect(self._step_back)
        self._next_btn.clicked.connect(self._step_forward)
        self._last_btn.clicked.connect(self._go_last)

        # Seek bar — stop playback when user grabs the slider, then seek.
        # valueChanged fires on both mouse drag and keyboard arrow keys.
        # Programmatic setValue() calls already use blockSignals(True) so no recursion.
        self._seek_bar.sliderPressed.connect(self._stop_playback)
        self._seek_bar.valueChanged.connect(self._seek_to_frame)

        # Tuning changes → update video display only (no live DB save)
        self._tuning.tuning_changed.connect(self._on_tuning_changed)

        # EchoNet signals
        self._echonet.analysis_complete.connect(self._on_analysis_complete)
        self._echonet.navigate_to_import.connect(self.navigate_to_import)
        self._echonet.overlay_changed.connect(self._video.set_overlay)

        # Beat chart click / drag → stop playback and seek video
        self._beat_chart.frame_requested.connect(self._on_chart_frame_requested)

        # Close button
        self._close_btn.clicked.connect(self._close_case)

        # Segmentation editor
        self._seg_edit_btn.toggled.connect(self._on_seg_edit_toggled)
        self._seg_editor.mask_edited.connect(self._on_mask_edited)

        # Screenshot
        self._screenshot_btn.clicked.connect(self._save_screenshot)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def load_case(self, case_id: str):
        """Load a case by its ID and populate all sub-widgets.

        Parameters
        ----------
        case_id:
            The UUID string identifying the case in the database.
        """
        # Stop playback before loading a new case
        self._stop_playback()

        # ── Fetch case record ──────────────────────────────────────────────
        case = case_service.get_case(case_id)
        if case is None:
            QMessageBox.warning(
                self,
                tr("Case Not Found"),
                tr("No case with ID {case_id} was found in the database.").replace("{case_id}", str(case_id)),
            )
            return

        # ── Load video frames ──────────────────────────────────────────────
        try:
            frames, fps, _meta = video_service.load_video(case.file_path)
        except FileNotFoundError:
            QMessageBox.warning(
                self,
                tr("File Not Found"),
                tr("File not found:") + f" {case.file_path}",
            )
            return

        # ── Populate video widget ──────────────────────────────────────────
        self._video.set_frames(frames)
        self._video.set_masks(None)   # clear any masks from the previous case
        self._seg_editor.deactivate()
        self._seg_edit_btn.setChecked(False)
        self._seg_edit_btn.setEnabled(False)
        self._seg_edit_btn.setText(tr("Edit Seg"))
        self._seek_bar.setRange(0, max(0, frames.shape[0] - 1))

        # ── Tuning ────────────────────────────────────────────────────────
        # Load factory defaults for this case (is_factory_default=True)
        factory_tuning = case_service.get_tuning(case_id, factory_default=True)
        if factory_tuning is not None:
            fac_b = factory_tuning.brightness
            fac_c = factory_tuning.contrast
            fac_bl = factory_tuning.black_level
            fac_g = factory_tuning.gamma
        else:
            fac_b = _FACTORY_BRIGHTNESS
            fac_c = _FACTORY_CONTRAST
            fac_bl = _FACTORY_BLACK_LEVEL
            fac_g = _FACTORY_GAMMA

        self._tuning.set_factory_defaults(fac_b, fac_c, fac_bl, fac_g)

        # Load the most recent saved (non-factory) tuning, fall back to factory
        saved_tuning = case_service.get_tuning(case_id, factory_default=False)
        if saved_tuning is not None:
            self._tuning.set_current(
                saved_tuning.brightness,
                saved_tuning.contrast,
                saved_tuning.black_level,
                saved_tuning.gamma,
            )
        else:
            self._tuning.set_current(fac_b, fac_c, fac_bl, fac_g)

        # Apply current tuning to the video widget
        b, c, bl, g = self._tuning.get_current()
        self._video.set_tuning(b, c, bl, g)

        # ── Existing analysis result ───────────────────────────────────────
        analysis_row = case_service.get_analysis(case_id)
        existing_result = self._analysis_row_to_dict(analysis_row)

        self._echonet.set_case(case_id, frames, fps, existing_result)
        self._beat_chart.set_results(existing_result)

        # Restore saved segmentation masks so the overlay works on re-open.
        if existing_result is not None:
            saved_masks = existing_result.get("lv_masks")
            self._video.set_masks(saved_masks)
            has_masks = saved_masks is not None and len(saved_masks) > 0
            self._seg_edit_btn.setEnabled(has_masks)

        # ── Reset view and seek to frame 0 ────────────────────────────────
        self._video.reset_view()
        self._seek_to_frame(0)

        # ── Store state ────────────────────────────────────────────────────
        self._case_id = case_id
        self._frames = frames
        self._fps = fps

        # Update the play timer interval based on actual FPS
        interval = max(1, int(1000.0 / fps)) if fps > 0 else _PLAY_INTERVAL_MS
        self._play_timer.setInterval(interval)

        # ── Emit title ─────────────────────────────────────────────────────
        title = f"{case.patient_first} {case.patient_last} — {case.case_name}"
        self.case_name_changed.emit(title)

    # ------------------------------------------------------------------
    # Private — analysis
    # ------------------------------------------------------------------

    def _on_analysis_complete(self, result: dict):
        """Called when EchoNetPanel finishes an analysis run.

        Updates the beat chart, overlay masks, and auto-saves tuning changes.
        """
        self._beat_chart.set_results(result)

        # Pass segmentation masks to the video widget for real overlay rendering.
        # lv_masks is (N, 112, 112) bool — present only in real (non-stub) results.
        lv_masks = result.get("lv_masks")
        self._video.set_masks(lv_masks)

        # Enable contour editing only when we have real masks
        has_masks = lv_masks is not None and len(lv_masks) > 0
        self._seg_edit_btn.setEnabled(has_masks)
        if not has_masks:
            self._seg_edit_btn.setChecked(False)

        # Auto-save current tuning if a case is loaded
        if self._case_id:
            b, c, bl, g = self._tuning.get_current()
            case_service.save_tuning(self._case_id, b, c, bl, g)

    # ------------------------------------------------------------------
    # Private — tuning
    # ------------------------------------------------------------------

    def _on_tuning_changed(self, brightness: int, contrast: int, black_level: int, gamma: float):
        """Apply updated tuning parameters to the video widget (no DB save)."""
        self._video.set_tuning(brightness, contrast, black_level, gamma)

    # ------------------------------------------------------------------
    # Private — segmentation editor
    # ------------------------------------------------------------------

    def _on_seg_edit_toggled(self, checked: bool):
        """Enter or exit segmentation edit mode."""
        if checked:
            masks = self._video._masks
            frame_idx = self._video.current_frame()
            if masks is None or frame_idx >= len(masks):
                self._seg_edit_btn.setChecked(False)
                return
            # Position and size the editor to cover the video widget exactly
            self._sync_seg_editor_geometry()
            self._seg_editor.set_image_rect(self._video_image_rect())
            self._seg_editor.activate(frame_idx, masks[frame_idx])
            self._seg_edit_btn.setText(tr("Done"))
        else:
            self._seg_editor.deactivate()
            self._seg_edit_btn.setText(tr("Edit Seg"))

    def _on_mask_edited(self, frame_idx: int, new_mask):
        """Receive an edited mask from SegEditor, update VideoWidget, and recompute metrics."""
        import math as _math
        masks = self._video._masks
        if masks is None or frame_idx >= len(masks):
            return
        masks[frame_idx] = new_mask
        self._video.set_masks(masks)

        # Recompute per-beat volumes from the updated mask areas.
        # This uses the same biplane proxy formula as echonet_service.
        if self._beat_chart._results is None:
            return
        result = dict(self._beat_chart._results)
        per_beat = list(result.get("per_beat", []))
        if not per_beat:
            return

        # Recompute lv_sizes from updated masks
        lv_sizes = masks.sum(axis=(1, 2)).astype(float)
        PIXEL_CM = 5.0 / 112.0
        PIXEL_CM2 = PIXEL_CM ** 2

        def _area_to_vol(area_px: float) -> float:
            if area_px <= 0:
                return 0.0
            area_cm2 = area_px * PIXEL_CM2
            length_cm = _math.sqrt(area_px) * PIXEL_CM
            return round((8 * area_cm2 ** 2) / (3 * _math.pi * length_cm), 1)

        updated_beats = []
        for beat in per_beat:
            ed_fr = beat.get("ed_frame", 0)
            es_fr = beat.get("es_frame", 0)
            ed_area = float(lv_sizes[ed_fr]) if ed_fr < len(lv_sizes) else 0.0
            es_area = float(lv_sizes[es_fr]) if es_fr < len(lv_sizes) else 0.0
            edv = _area_to_vol(ed_area)
            esv = _area_to_vol(es_area)
            lvef_beat = round(float(np.clip((edv - esv) / edv * 100 if edv > 0 else 0, 0, 100)), 1)
            updated_beat = dict(beat)
            updated_beat["edv"] = edv
            updated_beat["esv"] = esv
            updated_beat["lvef"] = lvef_beat
            updated_beats.append(updated_beat)

        lvef_mean = float(np.mean([b["lvef"] for b in updated_beats]))
        edv_mean = float(np.mean([b["edv"] for b in updated_beats]))
        esv_mean = float(np.mean([b["esv"] for b in updated_beats]))

        result["per_beat"] = updated_beats
        result["lv_sizes"] = lv_sizes.tolist()
        result["lvef_mean"] = round(lvef_mean, 2)
        result["edv_mean"] = round(edv_mean, 2)
        result["esv_mean"] = round(esv_mean, 2)

        self._beat_chart.set_results(result)
        # Update EchoNet panel display if it has a method to refresh results
        if hasattr(self._echonet, "update_results"):
            self._echonet.update_results(result)

    def _sync_seg_editor_geometry(self):
        """Position SegEditor to exactly overlap the VideoWidget."""
        video_in_container = self._video.geometry()
        self._seg_editor.setGeometry(video_in_container)

    def _video_image_rect(self):
        """Return the QRectF of the image inside VideoWidget in SegEditor coords.

        VideoWidget draws the frame centred with letterboxing; this computes
        the exact draw rectangle in VideoWidget-local coordinates and converts
        it to SegEditor-local coordinates (which == VideoWidget-local since the
        editor overlays the video exactly).
        """
        from PyQt6.QtCore import QRectF
        vw = self._video.width()
        vh = self._video.height()
        masks = self._video._masks
        if masks is None or len(masks) == 0:
            return QRectF(0, 0, vw, vh)
        mh, mw = masks[0].shape
        base_scale = min(vw / mw, vh / mh)
        draw_w = mw * base_scale * self._video._zoom
        draw_h = mh * base_scale * self._video._zoom
        x_off = (vw - draw_w) / 2 + self._video._pan_x
        y_off = (vh - draw_h) / 2 + self._video._pan_y
        return QRectF(x_off, y_off, draw_w, draw_h)

    def _on_video_view_changed(self):
        """Keep SegEditor geometry in sync when the video is zoomed or panned."""
        if self._seg_editor.is_active():
            self._sync_seg_editor_geometry()
            self._seg_editor.set_image_rect(self._video_image_rect())

    def resizeEvent(self, event):
        """Keep SegEditor geometry in sync when the window is resized."""
        super().resizeEvent(event)
        if self._seg_editor.is_active():
            self._sync_seg_editor_geometry()
            self._seg_editor.set_image_rect(self._video_image_rect())

    # ------------------------------------------------------------------
    # Private — playback
    # ------------------------------------------------------------------

    def _on_chart_frame_requested(self, n: int):
        """Stop playback and seek when user clicks or drags the beat chart."""
        self._stop_playback()
        self._seek_to_frame(n)

    def _seek_to_frame(self, n: int):
        """Jump to frame *n* and update all dependent widgets."""
        total = self._video.frame_count()
        if total == 0:
            return
        n = max(0, min(n, total - 1))

        # Block valueChanged to avoid recursion when seek is triggered programmatically.
        self._seek_bar.blockSignals(True)
        self._seek_bar.setValue(n)
        self._seek_bar.blockSignals(False)

        self._video.set_frame(n)
        self._frame_label.setText(f"{n} / {total}")
        self._beat_chart.set_current_frame(n)

    def _toggle_play(self):
        """Start or pause frame-by-frame playback."""
        if self._video.frame_count() == 0:
            return

        if self._playing:
            self._stop_playback()
        else:
            self._playing = True
            self._play_btn.setText("⏸")
            self._play_timer.start()

    def _stop_playback(self):
        """Stop the play timer and reset the play button."""
        self._playing = False
        self._play_timer.stop()
        self._play_btn.setText("▶")

    def _advance_frame(self):
        """Advance by one frame; wraps back to frame 0 after the last frame."""
        total = self._video.frame_count()
        if total == 0:
            return
        current = self._video.current_frame()
        next_frame = (current + 1) % total
        self._seek_to_frame(next_frame)

    def _step_back(self):
        """Step back by one frame (no wrap-around)."""
        total = self._video.frame_count()
        if total == 0:
            return
        current = self._video.current_frame()
        self._seek_to_frame(max(0, current - 1))

    def _step_forward(self):
        """Step forward by one frame (no wrap-around)."""
        total = self._video.frame_count()
        if total == 0:
            return
        current = self._video.current_frame()
        self._seek_to_frame(min(total - 1, current + 1))

    def _go_first(self):
        """Jump to the first frame and stop playback."""
        self._stop_playback()
        self._seek_to_frame(0)

    def _go_last(self):
        """Jump to the last frame and stop playback (prevents immediate wrap-around)."""
        total = self._video.frame_count()
        if total == 0:
            return
        self._stop_playback()
        self._seek_to_frame(total - 1)

    # ------------------------------------------------------------------
    # Private — zoom
    # ------------------------------------------------------------------

    def _on_zoom_changed(self, zoom: float):
        """Update the zoom label whenever the video widget zoom changes."""
        self._zoom_label.setText(f"{zoom:.1f}×")

    # ------------------------------------------------------------------
    # Private — screenshot
    # ------------------------------------------------------------------

    def _save_screenshot(self):
        """Save the current video frame (with overlay) to a PNG file."""
        import datetime as _dt
        from PyQt6.QtWidgets import QFileDialog
        from PyQt6.QtGui import QPixmap

        if self._video.frame_count() == 0:
            QMessageBox.information(self, tr("No Video"), tr("Load a case before taking a screenshot."))
            return

        default_name = f"echo_frame_{self._video.current_frame():04d}_{_dt.datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        path, _ = QFileDialog.getSaveFileName(
            self, tr("Save Screenshot"), default_name,
            tr("PNG Image (*.png);;All Files (*)")
        )
        if not path:
            return

        pixmap = self._video.grab()
        if pixmap.save(path, "PNG"):
            QMessageBox.information(self, tr("Screenshot Saved"), tr("Saved to:") + f"\n{path}")
        else:
            QMessageBox.warning(self, tr("Save Failed"), tr("Could not save screenshot to:") + f"\n{path}")

    # ------------------------------------------------------------------
    # Private — close case
    # ------------------------------------------------------------------

    def _close_case(self):
        """Prompt the user to save tuning changes and navigate back."""
        self._stop_playback()

        reply = QMessageBox.question(
            self,
            tr("Close Case"),
            tr("Save changes before closing?"),
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )

        if reply == QMessageBox.StandardButton.Cancel:
            return

        if reply == QMessageBox.StandardButton.Save:
            if self._case_id:
                b, c, bl, g = self._tuning.get_current()
                case_service.save_tuning(self._case_id, b, c, bl, g)

        # Reset all state
        self._case_id = ""
        self._frames = None
        self._fps = 30.0

        self._video.set_frames(None)
        self._beat_chart.set_results(None)

        self._seek_bar.setRange(0, 0)
        self._seek_bar.setValue(0)
        self._frame_label.setText("0 / 0")
        self._zoom_label.setText("1.0×")

        self.case_name_changed.emit("")
        self.navigate_to_browser.emit()

    def _delete_case(self):
        """Confirm and permanently delete the current case, then return to browser."""
        if not self._case_id:
            return

        case = case_service.get_case(self._case_id)
        label = case.case_name if case else self._case_id

        reply = QMessageBox.question(
            self,
            tr("Delete Case"),
            tr("Permanently delete case '{label}'?\n\nThis cannot be undone.").replace("{label}", label),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self._stop_playback()
        try:
            case_service.delete_case(self._case_id)
        except Exception as exc:
            QMessageBox.warning(self, tr("Delete Failed"), str(exc))
            return

        # Clear all state before navigating away
        self._case_id = ""
        self._frames = None
        self._fps = 30.0

        self._video.set_frames(None)
        self._beat_chart.set_results(None)
        self._seek_bar.setRange(0, 0)
        self._seek_bar.setValue(0)
        self._frame_label.setText("0 / 0")
        self._zoom_label.setText("1.0×")

        self.case_name_changed.emit("")
        self.navigate_to_browser.emit()

    # ------------------------------------------------------------------
    # Private — helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _analysis_row_to_dict(row) -> Optional[dict]:
        """Convert an AnalysisResult ORM row to the dict format widgets expect.

        Returns None if *row* is None.

        The dict has the same shape as EchoNetWorker result dicts:
            lvef_mean, edv_mean, esv_mean, per_beat, lv_sizes,
            ed_frame_idx, es_frame_idx, model_version, confidence,
            is_a4c, is_stub
        """
        if row is None:
            return None

        # per_beat and lv_sizes are stored as JSON strings in the DB.
        # ORM column names are per_beat_json / lv_sizes_json.
        try:
            per_beat = json.loads(row.per_beat_json) if row.per_beat_json else []
        except (TypeError, ValueError, json.JSONDecodeError):
            per_beat = []

        try:
            lv_sizes = json.loads(row.lv_sizes_json) if row.lv_sizes_json else []
        except (TypeError, ValueError, json.JSONDecodeError):
            lv_sizes = []

        # Load masks from disk if a path was saved.
        lv_masks = None
        mask_path = getattr(row, "mask_path", None)
        if mask_path and os.path.isfile(mask_path):
            try:
                lv_masks = np.load(mask_path)
            except Exception:
                lv_masks = None

        return {
            "lvef_mean": float(row.lvef_mean) if row.lvef_mean is not None else 0.0,
            "edv_mean": float(row.edv_mean) if row.edv_mean is not None else 0.0,
            "esv_mean": float(row.esv_mean) if row.esv_mean is not None else 0.0,
            "per_beat": per_beat,
            "lv_sizes": lv_sizes,
            "lv_masks": lv_masks,
            "ed_frame_idx": int(row.ed_frame_idx) if row.ed_frame_idx is not None else 0,
            "es_frame_idx": int(row.es_frame_idx) if row.es_frame_idx is not None else 0,
            "model_version": str(row.model_version) if row.model_version is not None else "",
            "confidence": float(row.confidence) if row.confidence is not None else 0.0,
            "is_a4c": bool(row.is_a4c),
            "is_stub": False,
        }
