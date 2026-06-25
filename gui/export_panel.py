"""
export_panel.py — EchoAI Review Workstation

Panel that lets a clinician choose export options (video format, compression,
overlays, output path) and kick off an export job in a background thread.
"""

from __future__ import annotations

import os
from typing import Optional

import numpy as np
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from workers.export_worker import ExportWorker
from services import case_service
from services import video_service
from services import export_service
from gui.case_browser import CaseBrowserPanel
from i18n import tr


def _render_chart_png(per_beat: list) -> "bytes | None":
    """Render a simple LVEF-per-beat bar chart to PNG bytes using Pillow.

    Returns None if per_beat is empty or Pillow is unavailable.
    """
    try:
        from PIL import Image, ImageDraw, ImageFont

        beats = [b.get("lvef") or b.get("ef") for b in per_beat if (b.get("lvef") or b.get("ef")) is not None]
        if not beats:
            return None

        W, H = 600, 300
        PAD_L, PAD_R, PAD_T, PAD_B = 60, 20, 20, 40
        chart_w = W - PAD_L - PAD_R
        chart_h = H - PAD_T - PAD_B

        img = Image.new("RGB", (W, H), color=(28, 28, 30))
        draw = ImageDraw.Draw(img)

        y_min, y_max = 0.0, max(100.0, max(beats) * 1.1)
        n = len(beats)
        bar_w = max(4, chart_w // (n * 2))

        def to_px(val: float) -> int:
            frac = (val - y_min) / (y_max - y_min)
            return int(PAD_T + chart_h * (1.0 - frac))

        # Grid lines at 20% intervals
        for pct in range(0, 101, 20):
            py = to_px(float(pct))
            draw.line([(PAD_L, py), (W - PAD_R, py)], fill=(72, 72, 76), width=1)
            draw.text((2, py - 6), f"{pct}%", fill=(138, 138, 144))

        # Bars
        for i, val in enumerate(beats):
            x_center = PAD_L + int((i + 0.5) * chart_w / n)
            x0 = x_center - bar_w // 2
            x1 = x_center + bar_w // 2
            y_top = to_px(val)
            y_base = to_px(0.0)
            draw.rectangle([x0, y_top, x1, y_base], fill=(110, 136, 164))
            draw.text((x_center - 4, H - PAD_B + 4), str(i + 1), fill=(138, 138, 144))

        # Axis labels
        draw.line([(PAD_L, PAD_T), (PAD_L, H - PAD_B)], fill=(72, 72, 76), width=1)
        draw.line([(PAD_L, H - PAD_B), (W - PAD_R, H - PAD_B)], fill=(72, 72, 76), width=1)
        draw.text((PAD_L + 4, 4), "EF (%)", fill=(235, 235, 245))
        draw.text((W // 2 - 30, H - 14), "Cardiac Cycle", fill=(235, 235, 245))

        import io
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return None


class ExportPanel(QWidget):
    """Panel for configuring and running case exports.

    Supports three output modes:
    - Video file only  (AVI or DICOM, lossless or compressed)
    - PDF report only
    - Video + PDF report

    Progress and status are shown inside the panel; no signals are emitted
    to parent widgets.
    """

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def __init__(self, parent=None):
        super().__init__(parent)

        from config import AppConfig as _AppConfig
        self._cfg = _AppConfig.load()

        # --- Instance state -------------------------------------------
        self._selected_case_id: Optional[str] = None
        self._worker: Optional[ExportWorker] = None
        self._frames: Optional[np.ndarray] = None
        self._analysis: Optional[dict] = None

        # --- Top-level layout -----------------------------------------
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(16)

        # ── Section title ──────────────────────────────────────────────
        title = QLabel(tr("Export Case"))
        title.setProperty("class", "section-title")
        root.addWidget(title)

        # ── Case selector row ──────────────────────────────────────────
        case_row = QHBoxLayout()
        case_row.setSpacing(8)

        case_lbl = QLabel(tr("Case:"))
        case_row.addWidget(case_lbl)

        self._case_combo = QComboBox()
        self._case_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self._case_combo.setMinimumWidth(200)
        case_row.addWidget(self._case_combo, stretch=1)

        change_btn = QPushButton(tr("Change Case"))
        change_btn.clicked.connect(self._open_case_browser_dialog)
        case_row.addWidget(change_btn)

        root.addLayout(case_row)

        # ── Horizontal separator ───────────────────────────────────────
        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setFrameShadow(QFrame.Shadow.Sunken)
        root.addWidget(separator)

        # ── Export Type group ──────────────────────────────────────────
        export_type_box = QGroupBox(tr("Export Type"))
        export_type_layout = QVBoxLayout(export_type_box)

        self._rb_video = QRadioButton(tr("Video File Only"))
        self._rb_pdf = QRadioButton(tr("Report (PDF) Only"))
        self._rb_both = QRadioButton(tr("Video + Report (PDF)"))
        self._rb_both.setChecked(True)  # default

        self._export_type_group = QButtonGroup(self)
        for rb in (self._rb_video, self._rb_pdf, self._rb_both):
            self._export_type_group.addButton(rb)
            rb.toggled.connect(self._on_export_type_changed)
            export_type_layout.addWidget(rb)

        root.addWidget(export_type_box)

        # ── Video Format group ─────────────────────────────────────────
        self._video_format_box = QGroupBox(tr("Video Format"))
        video_format_layout = QVBoxLayout(self._video_format_box)

        self._rb_dicom = QRadioButton(tr("DICOM"))
        self._rb_avi = QRadioButton(tr("AVI"))
        if self._cfg.default_export_format == "AVI":
            self._rb_avi.setChecked(True)
        else:
            self._rb_dicom.setChecked(True)

        self._video_format_group = QButtonGroup(self)
        for rb in (self._rb_dicom, self._rb_avi):
            self._video_format_group.addButton(rb)
            rb.toggled.connect(self._update_estimate)
            video_format_layout.addWidget(rb)

        root.addWidget(self._video_format_box)

        # ── Compression group ──────────────────────────────────────────
        self._compression_box = QGroupBox(tr("Compression"))
        compression_layout = QVBoxLayout(self._compression_box)

        self._rb_lossless = QRadioButton(tr("Lossless"))
        self._rb_compressed = QRadioButton(tr("Compressed"))
        if self._cfg.default_compression in ("j2k", "jpeg"):
            self._rb_compressed.setChecked(True)
        else:
            self._rb_lossless.setChecked(True)

        self._compression_group = QButtonGroup(self)
        for rb in (self._rb_lossless, self._rb_compressed):
            self._compression_group.addButton(rb)
            rb.toggled.connect(self._on_compression_changed)
            compression_layout.addWidget(rb)

        # Child quality options — shown only when Compressed is selected
        self._quality_widget = QWidget()
        quality_layout = QVBoxLayout(self._quality_widget)
        quality_layout.setContentsMargins(16, 4, 0, 0)
        quality_layout.setSpacing(4)

        # Codec sub-options
        codec_lbl = QLabel(tr("Codec:"))
        quality_layout.addWidget(codec_lbl)

        self._rb_jpeg2000 = QRadioButton(tr("JPEG 2000"))
        self._rb_jpeg2000.setChecked(True)
        self._rb_jpeg_baseline = QRadioButton(tr("JPEG Baseline"))

        self._codec_group = QButtonGroup(self)
        for rb in (self._rb_jpeg2000, self._rb_jpeg_baseline):
            self._codec_group.addButton(rb)
            rb.toggled.connect(self._update_estimate)
            quality_layout.addWidget(rb)

        # Quality level sub-options
        quality_lbl = QLabel(tr("Quality:"))
        quality_layout.addWidget(quality_lbl)

        self._rb_quality_low = QRadioButton(tr("Low"))
        self._rb_quality_medium = QRadioButton(tr("Medium"))
        self._rb_quality_high = QRadioButton(tr("High"))
        self._rb_quality_medium.setChecked(True)

        self._quality_level_group = QButtonGroup(self)
        for rb in (self._rb_quality_low, self._rb_quality_medium, self._rb_quality_high):
            self._quality_level_group.addButton(rb)
            rb.toggled.connect(self._update_estimate)
            quality_layout.addWidget(rb)

        compression_layout.addWidget(self._quality_widget)
        self._quality_widget.setEnabled(False)  # disabled until Compressed is chosen

        root.addWidget(self._compression_box)

        # ── Overlays group ─────────────────────────────────────────────
        overlays_box = QGroupBox(tr("Include Overlays in Export"))
        overlays_layout = QVBoxLayout(overlays_box)

        self._chk_seg = QCheckBox(tr("Segmentation mask"))
        self._chk_seg.setChecked(self._cfg.include_seg_overlay)
        overlays_layout.addWidget(self._chk_seg)

        self._chk_lvef = QCheckBox(tr("LVEF annotation"))
        self._chk_lvef.setChecked(self._cfg.include_lvef_overlay)
        overlays_layout.addWidget(self._chk_lvef)

        root.addWidget(overlays_box)

        # ── Output path row ────────────────────────────────────────────
        path_row = QHBoxLayout()
        path_row.setSpacing(8)

        path_lbl = QLabel(tr("Output Path:"))
        path_row.addWidget(path_lbl)

        self._path_edit = QLineEdit(str(self._cfg.export_dir))
        path_row.addWidget(self._path_edit, stretch=1)

        browse_btn = QPushButton(tr("Browse…"))
        browse_btn.clicked.connect(self._browse_output_path)
        path_row.addWidget(browse_btn)

        root.addLayout(path_row)

        # ── Estimate label ─────────────────────────────────────────────
        self._estimate_lbl = QLabel(tr("Estimated size: —"))
        self._estimate_lbl.setProperty("class", "estimate")
        root.addWidget(self._estimate_lbl)

        # ── Export button ──────────────────────────────────────────────
        self._export_btn = QPushButton(tr("Export"))
        self._export_btn.setProperty("class", "primary")
        self._export_btn.clicked.connect(self._do_export)
        root.addWidget(self._export_btn)

        # ── Progress bar (hidden initially) ────────────────────────────
        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_bar.setVisible(False)
        root.addWidget(self._progress_bar)

        # ── Status label ───────────────────────────────────────────────
        self._status_lbl = QLabel("")
        self._status_lbl.setVisible(False)
        root.addWidget(self._status_lbl)

        root.addStretch()

        # Initial state: connect combo change, do first estimate
        self._case_combo.currentIndexChanged.connect(self._on_case_combo_changed)
        self._update_estimate()

    # ------------------------------------------------------------------
    # showEvent — refresh case list whenever the panel becomes visible
    # ------------------------------------------------------------------

    def showEvent(self, event):
        """Re-populate the case combo box each time the panel is shown."""
        super().showEvent(event)
        self._populate_case_combo()

    def refresh_from_config(self, cfg) -> None:
        """Update UI fields that can change without reopening the panel."""
        self._cfg = cfg
        self._path_edit.setText(str(cfg.export_dir))
        # Reflect format/compression/overlay defaults from saved settings
        if cfg.default_export_format == "AVI":
            self._rb_avi.setChecked(True)
        else:
            self._rb_dicom.setChecked(True)
        if cfg.default_compression in ("j2k", "jpeg"):
            self._rb_compressed.setChecked(True)
        else:
            self._rb_lossless.setChecked(True)
        self._chk_seg.setChecked(cfg.include_seg_overlay)
        self._chk_lvef.setChecked(cfg.include_lvef_overlay)

    # ------------------------------------------------------------------
    # Private — helpers
    # ------------------------------------------------------------------

    def _populate_case_combo(self):
        """Fetch all cases from the database and fill the combo box."""
        # Block the signal so _on_case_combo_changed isn't fired during repopulation
        self._case_combo.blockSignals(True)

        previous_id = self._selected_case_id
        self._case_combo.clear()

        try:
            cases = case_service.list_cases()
        except Exception:
            cases = []

        restore_index = 0
        for i, case in enumerate(cases):
            label = f"{case.case_name or ''} — {case.patient_first or ''} {case.patient_last or ''}".strip(" —")
            self._case_combo.addItem(label, userData=case.case_id)
            if case.case_id == previous_id:
                restore_index = i

        self._case_combo.blockSignals(False)

        if self._case_combo.count() > 0:
            self._case_combo.setCurrentIndex(restore_index)
            # Manually trigger load for the restored selection
            self._on_case_combo_changed(restore_index)

    def _current_mode(self) -> str:
        """Return the selected export mode: 'video', 'pdf', or 'both'."""
        if self._rb_video.isChecked():
            return "video"
        if self._rb_pdf.isChecked():
            return "pdf"
        return "both"

    def _current_fmt(self) -> str:
        """Return the selected video format string: 'DICOM' or 'AVI'."""
        return "AVI" if self._rb_avi.isChecked() else "DICOM"

    def _current_compression(self) -> str:
        """Return the compression label used by export_service."""
        if self._rb_lossless.isChecked():
            return "lossless"
        # Map quality level radio to export_service compression label
        if self._rb_quality_low.isChecked():
            return "low"
        if self._rb_quality_high.isChecked():
            return "high"
        return "medium"

    def _video_included(self) -> bool:
        """Return True when the current export mode includes a video file."""
        return self._current_mode() in ("video", "both")

    # ------------------------------------------------------------------
    # Private — slots connected to UI widgets
    # ------------------------------------------------------------------

    def _on_export_type_changed(self):
        """Show/enable the video-only groups only when video is included."""
        include_video = self._video_included()
        self._video_format_box.setEnabled(include_video)
        self._compression_box.setEnabled(include_video)
        self._update_estimate()

    def _on_compression_changed(self):
        """Enable quality child options only when Compressed is selected."""
        is_compressed = self._rb_compressed.isChecked()
        self._quality_widget.setEnabled(is_compressed)
        self._update_estimate()

    def _browse_output_path(self):
        """Open a folder chooser and put the chosen path in _path_edit."""
        current = self._path_edit.text().strip()
        chosen = QFileDialog.getExistingDirectory(
            self,
            "Select Output Folder",
            current if os.path.isdir(current) else "",
        )
        if chosen:
            # Normalise to forward slashes and ensure trailing separator
            chosen = chosen.replace("\\", "/")
            if not chosen.endswith("/"):
                chosen += "/"
            self._path_edit.setText(chosen)

    # ------------------------------------------------------------------
    # _update_estimate
    # ------------------------------------------------------------------

    def _update_estimate(self):
        """Recalculate the size/time estimate and update _estimate_lbl."""
        mode = self._current_mode()

        if mode == "pdf":
            # PDF-only: size estimate is not frame-based
            self._estimate_lbl.setText("Estimated size: PDF report (size varies)")
            return

        frame_count = len(self._frames) if self._frames is not None else 120
        fmt = self._current_fmt()
        compression = self._current_compression()

        try:
            size_str, time_str = export_service.estimate_export(frame_count, fmt, compression)
        except Exception:
            size_str, time_str = "—", "—"

        if mode == "both":
            self._estimate_lbl.setText(
                f"Estimated size: {size_str} (video) + PDF report  |  Est. time: {time_str}"
            )
        else:
            self._estimate_lbl.setText(
                f"Estimated size: {size_str}  |  Est. time: {time_str}"
            )

    # ------------------------------------------------------------------
    # _on_case_combo_changed
    # ------------------------------------------------------------------

    def _on_case_combo_changed(self, index: int):
        """Load the case selected in the combo box."""
        if index < 0 or self._case_combo.count() == 0:
            return

        case_id = self._case_combo.itemData(index)
        if not case_id:
            return

        self._selected_case_id = str(case_id)

        # Attempt to load the video so we have a real frame count for estimates
        try:
            case = case_service.get_case(self._selected_case_id)
            if case and case.file_path:
                frames, _fps, _meta = video_service.load_video(case.file_path)
                self._frames = frames
            else:
                self._frames = None
        except Exception:
            # Non-fatal — just use the placeholder frame count for estimates
            self._frames = None

        self._update_estimate()

    # ------------------------------------------------------------------
    # _open_case_browser_dialog
    # ------------------------------------------------------------------

    def _open_case_browser_dialog(self):
        """Open a dialog containing the CaseBrowserPanel for case selection."""
        dlg = QDialog(self)
        dlg.setWindowTitle("Select Case")
        dlg.resize(800, 500)

        layout = QVBoxLayout(dlg)

        browser = CaseBrowserPanel(parent=dlg)
        layout.addWidget(browser)

        def on_case_selected(case_id: str):
            self._selected_case_id = case_id
            # Refresh the combo and restore to the newly selected case
            self._case_combo.blockSignals(True)
            self._populate_case_combo_silent(select_case_id=case_id)
            self._case_combo.blockSignals(False)
            # Trigger load for the selected case
            idx = self._case_combo.findData(case_id)
            if idx >= 0:
                self._case_combo.setCurrentIndex(idx)
                self._on_case_combo_changed(idx)
            dlg.accept()

        browser.case_selected.connect(on_case_selected)
        dlg.exec()

    def _populate_case_combo_silent(self, select_case_id: Optional[str] = None):
        """Re-populate the combo without triggering _on_case_combo_changed."""
        self._case_combo.clear()
        try:
            cases = case_service.list_cases()
        except Exception:
            cases = []

        target_index = 0
        for i, case in enumerate(cases):
            label = f"{case.case_name or ''} — {case.patient_first or ''} {case.patient_last or ''}".strip(" —")
            self._case_combo.addItem(label, userData=case.case_id)
            if case.case_id == select_case_id:
                target_index = i

        if self._case_combo.count() > 0:
            self._case_combo.setCurrentIndex(target_index)

    # ------------------------------------------------------------------
    # _do_export
    # ------------------------------------------------------------------

    def _do_export(self):
        """Validate inputs, build export_params, and start the ExportWorker."""
        # Guard: already exporting
        if self.is_exporting():
            QMessageBox.information(
                self,
                "Export In Progress",
                "An export is already running. Please wait for it to finish or cancel it.",
            )
            return

        # Validate: case selected
        if not self._selected_case_id:
            QMessageBox.warning(
                self,
                "No Case Selected",
                "Please select a case before exporting.",
            )
            return

        # Validate: output path
        output_path = self._path_edit.text().strip()
        if not output_path:
            QMessageBox.warning(
                self,
                "No Output Path",
                "Please enter or browse to an output folder.",
            )
            return

        # Ensure the output directory exists before we hand it to the worker
        try:
            os.makedirs(output_path, exist_ok=True)
        except OSError as exc:
            QMessageBox.warning(
                self,
                "Invalid Output Path",
                f"Could not create output directory:\n{exc}",
            )
            return

        mode = self._current_mode()
        fmt = self._current_fmt()
        compression = self._current_compression()

        # Build file name stems from the case name or case_id
        case_stem = self._selected_case_id
        try:
            case = case_service.get_case(self._selected_case_id)
            if case and case.case_name:
                # Simple sanitisation: replace spaces and slashes
                case_stem = case.case_name.replace(" ", "_").replace("/", "-")
        except Exception:
            pass

        ext_map = {"DICOM": ".dcm", "AVI": ".avi"}
        video_ext = ext_map.get(fmt, ".dcm")

        video_output_path = os.path.join(output_path, f"{case_stem}{video_ext}")
        pdf_output_path = os.path.join(output_path, f"{case_stem}.pdf")

        # Collect case dict and analysis dict from loaded state / DB
        case_dict: dict = {}
        try:
            case_obj = case_service.get_case(self._selected_case_id)
            if case_obj is not None:
                case_dict = {
                    "case_id": case_obj.case_id,
                    "case_name": case_obj.case_name,
                    "patient_first": case_obj.patient_first,
                    "patient_last": case_obj.patient_last,
                    "dob": case_obj.dob,
                    "physician": case_obj.physician,
                    "study_date": case_obj.study_date,
                    "file_path": case_obj.file_path,
                    "file_type": case_obj.file_type,
                    "frame_count": case_obj.frame_count,
                    "fps": case_obj.fps,
                    "notes": case_obj.notes,
                }
        except Exception:
            pass

        # Load analysis from DB — self._analysis is only populated during live
        # analysis sessions; always prefer the DB record so exports work after
        # a case is closed and re-opened.
        analysis_dict: dict = {}
        try:
            import json as _json, numpy as _np
            analysis_row = case_service.get_analysis(self._selected_case_id)
            if analysis_row is not None:
                per_beat = _json.loads(analysis_row.per_beat_json) if analysis_row.per_beat_json else []
                lv_sizes = _json.loads(analysis_row.lv_sizes_json) if analysis_row.lv_sizes_json else []
                lv_masks = None
                mask_path = getattr(analysis_row, "mask_path", None)
                if mask_path and os.path.isfile(mask_path):
                    try:
                        lv_masks = _np.load(mask_path)
                    except Exception:
                        lv_masks = None
                analysis_dict = {
                    "lvef_mean": float(analysis_row.lvef_mean) if analysis_row.lvef_mean is not None else 0.0,
                    "edv_mean": float(analysis_row.edv_mean) if analysis_row.edv_mean is not None else 0.0,
                    "esv_mean": float(analysis_row.esv_mean) if analysis_row.esv_mean is not None else 0.0,
                    "per_beat": per_beat,
                    "lv_sizes": lv_sizes,
                    "lv_masks": lv_masks,
                    "ed_frame_idx": int(analysis_row.ed_frame_idx) if analysis_row.ed_frame_idx is not None else 0,
                    "es_frame_idx": int(analysis_row.es_frame_idx) if analysis_row.es_frame_idx is not None else 0,
                    "model_version": str(analysis_row.model_version) if analysis_row.model_version is not None else "",
                    "confidence": float(analysis_row.confidence) if analysis_row.confidence is not None else 0.0,
                    "is_a4c": bool(analysis_row.is_a4c),
                    "is_stub": False,
                }
        except Exception:
            analysis_dict = self._analysis if self._analysis is not None else {}

        # Try to load frames if not already loaded
        frames = self._frames
        fps = 30.0
        if frames is None:
            try:
                case_obj = case_service.get_case(self._selected_case_id)
                if case_obj and case_obj.file_path:
                    frames, fps, _meta = video_service.load_video(case_obj.file_path)
                    self._frames = frames
            except Exception as exc:
                QMessageBox.warning(
                    self,
                    "Video Load Error",
                    f"Could not load video frames for this case:\n{exc}\n\n"
                    "Video export requires the source file to be accessible.",
                )
                return
        else:
            # Try to get fps from case record
            try:
                case_obj = case_service.get_case(self._selected_case_id)
                if case_obj and case_obj.fps:
                    fps = float(case_obj.fps)
            except Exception:
                pass

        # Frame indices for PDF key frames
        total = len(frames) if frames is not None else 0
        ed_frame_idx = analysis_dict.get("ed_frame_idx", 0)
        es_frame_idx = analysis_dict.get("es_frame_idx", max(0, total // 2))
        typical_frame_idx = analysis_dict.get("typical_frame_idx", max(0, total // 4))

        # Render beat chart to PNG on the GUI thread before handing off to worker
        chart_png = _render_chart_png(analysis_dict.get("per_beat") or [])

        export_params = {
            "mode": mode,
            "case_dict": case_dict,
            "analysis_dict": analysis_dict,
            "frames": frames,
            "fps": fps,
            "lv_masks": analysis_dict.get("lv_masks"),
            "video_output_path": video_output_path,
            "pdf_output_path": pdf_output_path,
            "fmt": fmt,
            "compression": compression,
            "ed_frame_idx": ed_frame_idx,
            "es_frame_idx": es_frame_idx,
            "typical_frame_idx": typical_frame_idx,
            "include_seg_overlay": self._chk_seg.isChecked(),
            "include_lvef_overlay": self._chk_lvef.isChecked(),
            "chart_png": chart_png,
        }

        # Create and wire up the worker
        worker = ExportWorker(export_params, parent=self)
        worker.progress.connect(self._on_export_progress)
        worker.finished.connect(self._on_export_finished)
        worker.error.connect(self._on_export_error)

        self._worker = worker

        # Update UI to show in-progress state
        self._export_btn.setEnabled(False)
        self._progress_bar.setValue(0)
        self._progress_bar.setVisible(True)
        self._status_lbl.setText("Exporting…")
        self._status_lbl.setVisible(True)

        worker.start()

    # ------------------------------------------------------------------
    # Private — worker slots
    # ------------------------------------------------------------------

    def _on_export_progress(self, value: int):
        self._progress_bar.setValue(value)

    def _on_export_finished(self, output_path: str):
        self._worker = None
        self._progress_bar.setValue(100)
        self._export_btn.setEnabled(True)
        self._status_lbl.setText(f"Export complete: {output_path}")
        QMessageBox.information(
            self,
            "Export Complete",
            f"Export finished successfully.\n\nOutput: {output_path}",
        )

    def _on_export_error(self, message: str):
        self._worker = None
        self._progress_bar.setVisible(False)
        self._export_btn.setEnabled(True)
        self._status_lbl.setText(f"Export failed: {message}")
        QMessageBox.warning(
            self,
            "Export Error",
            f"Export failed:\n\n{message}",
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def is_exporting(self) -> bool:
        """Return True if an export worker is currently running."""
        return self._worker is not None and self._worker.isRunning()

    def cancel_export(self):
        """Cancel the in-progress export if one is running."""
        if self.is_exporting():
            self._worker.cancel()
            self._status_lbl.setText("Cancelling export…")
