"""
EchoAI Review Workstation — EchoNet Analysis Panel.

This widget lives in the right-side panel of the case viewer.  It lets the
clinician run EchoNet-Dynamic analysis on the currently loaded echo study and
inspect the results (LVEF, EDV, ESV, per-beat breakdown) along with overlay
controls that drive the video widget.
"""

from __future__ import annotations

from typing import Optional

import numpy as np
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from config import AppConfig, resolve_weights
from workers.echonet_worker import EchoNetWorker
from i18n import tr


class EchoNetPanel(QWidget):
    """Panel for running and displaying EchoNet-Dynamic cardiac analysis.

    Signals
    -------
    overlay_changed(mode: str, on: bool)
        Emitted whenever the overlay mode or on/off state changes.
        ``mode`` is one of ``"contour"``, ``"filled"``, or ``"both"``.
    navigate_to_import()
        Emitted when the user chooses to import new data after a non-A4C warning.
    analysis_complete(result: dict)
        Emitted when analysis finishes successfully, carrying the full result dict.
    """

    overlay_changed = pyqtSignal(str, bool)   # (mode, on)
    navigate_to_import = pyqtSignal()
    analysis_complete = pyqtSignal(dict)       # full result dict

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def __init__(self, parent=None):
        super().__init__(parent)

        # --- State -------------------------------------------------------
        self._worker: Optional[EchoNetWorker] = None
        self._frames: Optional[np.ndarray] = None
        self._fps: float = 30.0
        self._case_id: str = ""
        self._result: Optional[dict] = None
        self._overlay_on: bool = False
        self._config = AppConfig.load()

        # --- Top-level layout -------------------------------------------
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 6, 8, 10)
        root.setSpacing(10)

        # ── (a) View classification status ───────────────────────────────
        view_title = QLabel(tr("View Classification"))
        view_title.setProperty("class", "section-title")
        root.addWidget(view_title)

        self._view_status_label = QLabel(tr("Not analyzed"))
        self._view_status_label.setStyleSheet("color: gray;")
        root.addWidget(self._view_status_label)

        # ── (b) Run button ────────────────────────────────────────────────
        self._run_btn = QPushButton(tr("▶  Run EchoNet Analysis"))
        self._run_btn.setProperty("class", "primary")
        self._run_btn.clicked.connect(self._run_analysis)
        root.addWidget(self._run_btn)

        # ── (c) Progress bar (hidden initially) ───────────────────────────
        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_bar.setVisible(False)
        root.addWidget(self._progress_bar)

        # ── (d) Analysis status label ─────────────────────────────────────
        self._status_label = QLabel("")
        self._status_label.setVisible(False)
        root.addWidget(self._status_label)

        # ── (e) Non-A4C warning button (hidden initially) ─────────────────
        self._non_a4c_btn = QPushButton(tr("⚠ Non-A4C View Detected"))
        self._non_a4c_btn.setProperty("class", "destructive")
        self._non_a4c_btn.setVisible(False)
        self._non_a4c_btn.clicked.connect(self._show_non_a4c_dialog)
        root.addWidget(self._non_a4c_btn)

        # ── (f) Results area (hidden initially) ───────────────────────────
        self._results_frame = QFrame()
        self._results_frame.setFrameShape(QFrame.Shape.StyledPanel)
        self._results_frame.setVisible(False)

        res_layout = QVBoxLayout(self._results_frame)
        res_layout.setSpacing(6)

        # LVEF — large display
        self._lbl_lvef = QLabel("LVEF: --.-%")
        self._lbl_lvef.setProperty("class", "result-value")
        res_layout.addWidget(self._lbl_lvef)

        # EDV / ESV row
        edv_esv_row = QHBoxLayout()
        self._lbl_edv = QLabel("EDV: -- mL")
        self._lbl_esv = QLabel("ESV: -- mL")
        edv_esv_row.addWidget(self._lbl_edv)
        edv_esv_row.addSpacing(16)
        edv_esv_row.addWidget(self._lbl_esv)
        edv_esv_row.addStretch()
        res_layout.addLayout(edv_esv_row)

        # Per-beat table: 5 rows x 4 cols (Cycle / LVEF / EDV / ESV)
        self._beat_table = QTableWidget(5, 4)
        self._beat_table.setHorizontalHeaderLabels([tr("Cycle"), tr("LVEF (%)"), tr("EDV (mL)"), tr("ESV (mL)")])
        self._beat_table.horizontalHeader().setStretchLastSection(True)
        self._beat_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._beat_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self._beat_table.setFixedHeight(160)
        res_layout.addWidget(self._beat_table)

        # Stub mode notice (italic, only shown when is_stub=True)
        self._stub_notice = QLabel(
            tr("Demo mode: results are synthetic, not from real model weights.")
        )
        self._stub_notice.setStyleSheet("font-style: italic; color: gray;")
        self._stub_notice.setWordWrap(True)
        self._stub_notice.setVisible(False)
        res_layout.addWidget(self._stub_notice)

        root.addWidget(self._results_frame)

        # ── (g) Overlay controls (disabled until analysis is done) ─────────
        overlay_section_label = QLabel(tr("Overlay"))
        overlay_section_label.setProperty("class", "section-title")
        root.addWidget(overlay_section_label)

        self._overlay_toggle_btn = QPushButton(tr("Overlay: OFF"))
        self._overlay_toggle_btn.setProperty("class", "overlay-off")
        self._overlay_toggle_btn.setCheckable(True)
        self._overlay_toggle_btn.setEnabled(False)
        self._overlay_toggle_btn.toggled.connect(self._on_overlay_toggle)
        root.addWidget(self._overlay_toggle_btn)

        mode_row = QHBoxLayout()
        self._rb_contour = QRadioButton(tr("Contour"))
        self._rb_filled = QRadioButton(tr("Filled"))
        self._rb_both = QRadioButton(tr("Both"))
        self._rb_contour.setChecked(True)

        self._overlay_mode_group = QButtonGroup(self)
        for rb in (self._rb_contour, self._rb_filled, self._rb_both):
            self._overlay_mode_group.addButton(rb)
            rb.setEnabled(False)
            rb.toggled.connect(self._on_overlay_mode_change)
            mode_row.addWidget(rb)
        mode_row.addStretch()
        root.addLayout(mode_row)

        root.addStretch()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def update_results(self, result: dict) -> None:
        """Refresh displayed LVEF/EDV/ESV values after a contour edit."""
        self._result = result
        self._show_result(result)

    def set_case(
        self,
        case_id: str,
        frames: np.ndarray,
        fps: float,
        existing_result: Optional[dict],
    ) -> None:
        """Load a new case into the panel.

        Parameters
        ----------
        case_id:
            Unique identifier for the case (used when saving analysis results).
        frames:
            Numpy array of video frames, shape (N, H, W) or (N, H, W, C).
        fps:
            Frames per second of the video.
        existing_result:
            A previously computed result dict to display immediately, or
            ``None`` to show the panel in the "not analyzed" state.
        """
        # Cancel any in-flight worker before switching cases.
        if self._worker is not None and self._worker.isRunning():
            self._worker.quit()
            self._worker.wait()
            self._worker = None

        self._case_id = case_id
        self._frames = frames
        self._fps = fps
        self._result = None

        if existing_result is not None:
            self._show_result(existing_result)
        else:
            self._reset_to_not_analyzed()

    # ------------------------------------------------------------------
    # Private — state resets
    # ------------------------------------------------------------------

    def _reset_to_not_analyzed(self) -> None:
        """Return every widget to the initial 'not yet run' state."""
        self._view_status_label.setText(tr("Not analyzed"))
        self._view_status_label.setStyleSheet("color: gray;")

        self._run_btn.setEnabled(True)

        self._progress_bar.setValue(0)
        self._progress_bar.setVisible(False)

        self._status_label.setText("")
        self._status_label.setVisible(False)

        self._non_a4c_btn.setVisible(False)

        self._results_frame.setVisible(False)
        self._stub_notice.setVisible(False)

        # Disable overlay controls
        self._overlay_toggle_btn.setEnabled(False)
        self._overlay_toggle_btn.setChecked(False)
        self._overlay_toggle_btn.setText(tr("Overlay: OFF"))
        self._overlay_toggle_btn.setProperty("class", "overlay-off")
        self._overlay_toggle_btn.style().unpolish(self._overlay_toggle_btn)
        self._overlay_toggle_btn.style().polish(self._overlay_toggle_btn)
        for rb in (self._rb_contour, self._rb_filled, self._rb_both):
            rb.setEnabled(False)

        self._overlay_on = False

    # ------------------------------------------------------------------
    # Private — analysis pipeline
    # ------------------------------------------------------------------

    def _run_analysis(self) -> None:
        """Kick off EchoNet analysis in a background worker thread."""
        if self._frames is None:
            QMessageBox.warning(
                self,
                tr("No Video Loaded"),
                tr("Please load a case with video frames before running analysis."),
            )
            return

        # Reload config so that the latest weights paths are picked up even if
        # the user has changed them after the panel was first constructed.
        self._config = AppConfig.load()

        # Resolve weights: user-configured paths first, then bundled defaults.
        weights_seg, weights_ef = resolve_weights(self._config)

        if not weights_seg or not weights_ef:
            self._show_missing_weights_dialog()
            return

        self._run_btn.setEnabled(False)
        self._status_label.setText(tr("Running analysis…"))
        self._status_label.setVisible(True)
        self._progress_bar.setValue(0)
        self._progress_bar.setVisible(True)
        self._non_a4c_btn.setVisible(False)

        self._worker = EchoNetWorker(
            case_id=self._case_id,
            frames=self._frames,
            fps=self._fps,
            weights_seg=weights_seg,
            weights_ef=weights_ef,
            parent=self,
        )
        self._worker.progress.connect(self._on_progress)
        self._worker.result.connect(self._on_result)
        self._worker.error.connect(self._on_error)
        self._worker.start()

    # ------------------------------------------------------------------
    # Private — worker slots
    # ------------------------------------------------------------------

    def _on_progress(self, v: int) -> None:
        """Receive a progress update (0-100) from the worker thread."""
        self._progress_bar.setValue(v)

    def _on_result(self, result: dict) -> None:
        """Receive the completed analysis result from the worker thread."""
        self._progress_bar.setVisible(False)
        self._status_label.setVisible(False)
        self._run_btn.setEnabled(True)

        self._result = result
        self._show_result(result)
        self.analysis_complete.emit(result)

    def _on_error(self, msg: str) -> None:
        """Receive an error message from the worker thread."""
        self._progress_bar.setVisible(False)
        self._status_label.setVisible(False)
        self._run_btn.setEnabled(True)

        QMessageBox.warning(
            self,
            tr("EchoNet Analysis Error"),
            tr("Analysis failed:") + f"\n\n{msg}",
        )

    # ------------------------------------------------------------------
    # Private — display helpers
    # ------------------------------------------------------------------

    def _show_result(self, result: dict) -> None:
        """Populate all result widgets from a result dict and show them.

        Expected keys in *result*:
            is_stub, is_a4c, lvef_mean, edv_mean, esv_mean, per_beat
        """
        lvef_mean = result.get("lvef_mean", 0.0)
        edv_mean = result.get("edv_mean", 0.0)
        esv_mean = result.get("esv_mean", 0.0)
        is_a4c = result.get("is_a4c", True)
        is_stub = result.get("is_stub", False)
        per_beat: list[dict] = result.get("per_beat", [])

        # Update view classification status
        if is_a4c:
            self._view_status_label.setText(tr("A4C view confirmed"))
            self._view_status_label.setStyleSheet("color: green;")
        else:
            self._view_status_label.setText(tr("Non-A4C view detected"))
            self._view_status_label.setStyleSheet("color: orange;")

        # Update LVEF / EDV / ESV labels
        self._lbl_lvef.setText(f"LVEF: {lvef_mean:.1f}%")
        self._lbl_edv.setText(f"EDV: {edv_mean:.1f} mL")
        self._lbl_esv.setText(f"ESV: {esv_mean:.1f} mL")

        # Populate per-beat table (up to 5 rows)
        beats_to_show = per_beat[:5]
        self._beat_table.setRowCount(len(beats_to_show))
        for row, beat in enumerate(beats_to_show):
            self._beat_table.setItem(row, 0, QTableWidgetItem(str(beat.get("cycle", row))))
            self._beat_table.setItem(row, 1, QTableWidgetItem(f"{beat.get('lvef', 0.0):.1f}"))
            self._beat_table.setItem(row, 2, QTableWidgetItem(f"{beat.get('edv', 0.0):.1f}"))
            self._beat_table.setItem(row, 3, QTableWidgetItem(f"{beat.get('esv', 0.0):.1f}"))
            # Center-align all cells
            for col in range(4):
                item = self._beat_table.item(row, col)
                if item is not None:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

        # Show / hide stub notice
        self._stub_notice.setVisible(bool(is_stub))

        # Show non-A4C warning button if needed
        self._non_a4c_btn.setVisible(not bool(is_a4c))

        # Reveal the results frame
        self._results_frame.setVisible(True)

        # Enable overlay controls now that we have a result
        self._overlay_toggle_btn.setEnabled(True)
        for rb in (self._rb_contour, self._rb_filled, self._rb_both):
            rb.setEnabled(True)

    # ------------------------------------------------------------------
    # Private — overlay helpers
    # ------------------------------------------------------------------

    def _current_overlay_mode(self) -> str:
        """Return the currently selected overlay mode string."""
        if self._rb_filled.isChecked():
            return "filled"
        if self._rb_both.isChecked():
            return "both"
        return "contour"

    def _on_overlay_toggle(self, checked: bool) -> None:
        """Handle the overlay on/off toggle button."""
        self._overlay_on = checked

        if checked:
            self._overlay_toggle_btn.setText(tr("Overlay: ON"))
            self._overlay_toggle_btn.setProperty("class", "overlay-on")
        else:
            self._overlay_toggle_btn.setText(tr("Overlay: OFF"))
            self._overlay_toggle_btn.setProperty("class", "overlay-off")

        # Force Qt to re-apply the stylesheet for the property change
        self._overlay_toggle_btn.style().unpolish(self._overlay_toggle_btn)
        self._overlay_toggle_btn.style().polish(self._overlay_toggle_btn)

        self.overlay_changed.emit(self._current_overlay_mode(), self._overlay_on)

    def _on_overlay_mode_change(self) -> None:
        """Handle a change in the Contour / Filled / Both radio buttons."""
        # Only emit when the button that just became checked fires the signal,
        # not the one that was unchecked (which also emits toggled=False).
        rb = self.sender()
        if rb is not None and not rb.isChecked():
            return

        self.overlay_changed.emit(self._current_overlay_mode(), self._overlay_on)

    # ------------------------------------------------------------------
    # Private — dialogs
    # ------------------------------------------------------------------

    def _show_missing_weights_dialog(self) -> None:
        """Warn the user that model weights could not be located."""
        dlg = QDialog(self)
        dlg.setWindowTitle(tr("Model Weights Not Found"))

        layout = QVBoxLayout(dlg)

        message = QLabel(
            tr("EchoNet model weights could not be located.\n\n"
               "The default weights were not found in the application folder, "
               "and no custom weights have been configured.\n\n"
               "Please go to Settings → EchoNet and provide the paths to your "
               "segmentation and EF model weight files (.pt).")
        )
        message.setWordWrap(True)
        layout.addWidget(message)

        buttons = QDialogButtonBox()
        settings_btn = buttons.addButton(
            tr("Open Settings"), QDialogButtonBox.ButtonRole.AcceptRole
        )
        cancel_btn = buttons.addButton(
            tr("Cancel"), QDialogButtonBox.ButtonRole.RejectRole
        )
        layout.addWidget(buttons)

        settings_btn.clicked.connect(dlg.accept)
        cancel_btn.clicked.connect(dlg.reject)

        outcome = dlg.exec()
        if outcome == QDialog.DialogCode.Accepted:
            # Ask the main window to open the Settings dialog on the EchoNet tab.
            # Walk up the widget tree to find MainWindow.
            parent = self.parent()
            while parent is not None:
                if hasattr(parent, "open_settings"):
                    parent.open_settings(tab="echonet")
                    break
                parent = parent.parent()

    def _show_non_a4c_dialog(self) -> None:
        """Show a warning dialog when a non-A4C view is detected.

        The user can choose to proceed anyway (dismiss the dialog) or to import
        new data (which emits ``navigate_to_import``).
        """
        dlg = QDialog(self)
        dlg.setWindowTitle(tr("Non-A4C View Warning"))

        layout = QVBoxLayout(dlg)

        message = QLabel(
            tr("A non-apical-4-chamber (non-A4C) view was detected.\n\n"
               "EchoNet-Dynamic is trained on A4C views. Results from other "
               "views may be unreliable.\n\n"
               "How would you like to proceed?")
        )
        message.setWordWrap(True)
        layout.addWidget(message)

        buttons = QDialogButtonBox()
        proceed_btn = buttons.addButton(
            tr("Proceed Anyway"), QDialogButtonBox.ButtonRole.AcceptRole
        )
        import_btn = buttons.addButton(
            tr("Import New Data"), QDialogButtonBox.ButtonRole.RejectRole
        )
        layout.addWidget(buttons)

        # Wire up the buttons
        proceed_btn.clicked.connect(dlg.accept)
        import_btn.clicked.connect(dlg.reject)

        outcome = dlg.exec()
        if outcome == QDialog.DialogCode.Rejected:
            # User chose "Import New Data"
            self.navigate_to_import.emit()
