"""
EchoAI Review Workstation — Settings dialog.

Provides a tabbed interface for General, Export Defaults, Display, and
AI Model configuration.  The AI Model tab is password-protected at runtime;
the password is never stored in config files or logs.
"""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from config import AppConfig, save as save_config
from i18n import tr


class SettingsDialog(QDialog):
    """Application-wide settings dialog with four configuration tabs."""

    # Emitted after any successful save so the running app can update itself
    settings_saved = pyqtSignal(object)  # carries the saved AppConfig

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        self.setWindowTitle(tr("Settings"))
        self.setMinimumSize(560, 520)
        self.resize(640, 560)

        self._config: AppConfig = AppConfig.load()
        self._unlocked: bool = False

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(12, 12, 12, 12)
        root_layout.setSpacing(8)

        self._tabs = QTabWidget()
        root_layout.addWidget(self._tabs)

        self._build_general_tab()
        self._build_import_defaults_tab()
        self._build_review_defaults_tab()
        self._build_export_tab()
        self._build_ai_tab()

        # Bottom close button
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        close_btn = QPushButton(tr("Close"))
        close_btn.setProperty("class", "primary")
        close_btn.setFixedWidth(100)
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        root_layout.addLayout(btn_row)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_tab(self, name: str) -> None:
        """Switch to the named tab. name: 'general','import','review','export','echonet'."""
        mapping = {
            "general": 0,
            "import":  1,
            "review":  2,
            "export":  3,
            "echonet": 4,
        }
        idx = mapping.get(name.lower(), -1)
        if idx >= 0:
            self._tabs.setCurrentIndex(idx)

    # ------------------------------------------------------------------
    # Tab 1 — General
    # ------------------------------------------------------------------

    def _build_general_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        lang_row = QHBoxLayout()
        lang_row.addWidget(QLabel(tr("Language:")))
        self._lang_combo = QComboBox()
        langs = ["English", "Français", "Deutsch", "日本語", "中文"]
        self._lang_combo.addItems(langs)
        idx = self._lang_combo.findText(self._config.language)
        if idx >= 0:
            self._lang_combo.setCurrentIndex(idx)
        lang_row.addWidget(self._lang_combo)
        lang_row.addStretch()
        layout.addLayout(lang_row)

        theme_row = QHBoxLayout()
        theme_row.addWidget(QLabel(tr("Theme:")))
        self._theme_combo = QComboBox()
        themes = ["Dark Gray (Default)", "High Contrast Dark"]
        self._theme_combo.addItems(themes)
        idx = self._theme_combo.findText(self._config.theme)
        if idx >= 0:
            self._theme_combo.setCurrentIndex(idx)
        theme_row.addWidget(self._theme_combo)
        theme_row.addStretch()
        layout.addLayout(theme_row)

        self._autosave_chk = QCheckBox(tr("Auto-save tuning settings on case close"))
        self._autosave_chk.setChecked(True)
        layout.addWidget(self._autosave_chk)

        layout.addStretch()

        save_row = QHBoxLayout()
        save_row.addStretch()
        save_btn = QPushButton(tr("Save"))
        save_btn.setProperty("class", "primary")
        save_btn.setFixedWidth(100)
        save_btn.clicked.connect(self._save_general)
        save_row.addWidget(save_btn)
        layout.addLayout(save_row)

        self._tabs.addTab(tab, tr("General"))

    def _save_general(self) -> None:
        prev_lang = self._config.language
        self._config.language = self._lang_combo.currentText()
        self._config.theme = self._theme_combo.currentText()
        save_config(self._config)
        self.settings_saved.emit(self._config)
        if self._config.language != prev_lang:
            QMessageBox.information(
                self, tr("Saved"),
                tr("General settings saved.\n\n"
                   "Theme is applied immediately.\n"
                   "Language change will take effect after restarting the application.")
            )
        else:
            QMessageBox.information(self, tr("Saved"), tr("General settings saved. Theme applied immediately."))

    def _restore_defaults(self) -> None:
        reply = QMessageBox.question(
            self, tr("Restore Defaults"),
            tr("Reset all settings to factory defaults?\nThis will overwrite your current settings."),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        default = AppConfig()
        # Preserve AI model paths — those are intentionally user-set
        default.weights_seg = self._config.weights_seg
        default.weights_ef = self._config.weights_ef
        save_config(default)
        self._config = default
        # Refresh General tab
        self._lang_combo.setCurrentText(default.language)
        self._theme_combo.setCurrentText(default.theme)
        # Refresh Import Defaults tab
        self._physician_edit.setText(default.default_physician)
        self._pid_prefix_edit.setText(default.patient_id_prefix)
        self._auto_detect_chk.setChecked(default.auto_detect_view)
        # Refresh Review Defaults tab
        self._fps_spin.setValue(default.playback_fps)
        self._zoom_spin.setValue(default.default_zoom)
        self._seg_on_open_chk.setChecked(default.show_seg_overlay_on_open)
        self._beat_chart_chk.setChecked(default.show_beat_chart_on_open)
        # Refresh Export Defaults tab
        self._export_path_edit.setText(str(default.export_dir))
        self.settings_saved.emit(default)
        QMessageBox.information(self, tr("Defaults Restored"), tr("All settings have been reset to factory defaults."))

    # ------------------------------------------------------------------
    # Tab 2 — Export Defaults
    # ------------------------------------------------------------------

    def _build_export_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        format_group = QGroupBox(tr("Default Output Format"))
        format_layout = QVBoxLayout(format_group)
        self._fmt_dicom_radio = QRadioButton(tr("DICOM"))
        self._fmt_avi_radio = QRadioButton(tr("AVI"))
        if self._config.default_export_format == "AVI":
            self._fmt_avi_radio.setChecked(True)
        else:
            self._fmt_dicom_radio.setChecked(True)
        fmt_btn_group = QButtonGroup(self)
        fmt_btn_group.addButton(self._fmt_dicom_radio)
        fmt_btn_group.addButton(self._fmt_avi_radio)
        format_layout.addWidget(self._fmt_dicom_radio)
        format_layout.addWidget(self._fmt_avi_radio)
        layout.addWidget(format_group)

        comp_group = QGroupBox(tr("Default Compression"))
        comp_layout = QVBoxLayout(comp_group)
        self._comp_lossless_radio = QRadioButton(tr("Lossless"))
        self._comp_j2k_radio = QRadioButton(tr("JPEG 2000"))
        self._comp_jpeg_radio = QRadioButton(tr("JPEG Baseline"))
        comp_map = {"lossless": self._comp_lossless_radio, "j2k": self._comp_j2k_radio, "jpeg": self._comp_jpeg_radio}
        (comp_map.get(self._config.default_compression) or self._comp_lossless_radio).setChecked(True)
        comp_btn_group = QButtonGroup(self)
        for rb in (self._comp_lossless_radio, self._comp_j2k_radio, self._comp_jpeg_radio):
            comp_btn_group.addButton(rb)
            comp_layout.addWidget(rb)
        layout.addWidget(comp_group)

        self._seg_mask_chk = QCheckBox(tr("Include segmentation mask by default"))
        self._seg_mask_chk.setChecked(self._config.include_seg_overlay)
        layout.addWidget(self._seg_mask_chk)

        self._lvef_chk = QCheckBox(tr("Include LVEF annotation by default"))
        self._lvef_chk.setChecked(self._config.include_lvef_overlay)
        layout.addWidget(self._lvef_chk)

        path_row = QHBoxLayout()
        path_row.addWidget(QLabel(tr("Output path:")))
        self._export_path_edit = QLineEdit(str(self._config.export_dir))
        path_row.addWidget(self._export_path_edit)
        browse_btn = QPushButton(tr("Browse…"))
        browse_btn.clicked.connect(self._browse_export_path)
        path_row.addWidget(browse_btn)
        layout.addLayout(path_row)

        layout.addStretch()

        save_row = QHBoxLayout()
        save_row.addStretch()
        save_btn = QPushButton(tr("Save"))
        save_btn.setProperty("class", "primary")
        save_btn.setFixedWidth(100)
        save_btn.clicked.connect(self._save_export)
        save_row.addWidget(save_btn)
        layout.addLayout(save_row)

        self._tabs.addTab(tab, tr("Export Defaults"))

    def _browse_export_path(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Select Output Directory", self._export_path_edit.text(),
        )
        if chosen:
            self._export_path_edit.setText(chosen)

    def _save_export(self) -> None:
        from pathlib import Path as _P
        self._config.export_dir = _P(self._export_path_edit.text().strip() or str(self._config.export_dir))
        if self._fmt_avi_radio.isChecked():
            self._config.default_export_format = "AVI"
        else:
            self._config.default_export_format = "DICOM"
        if self._comp_j2k_radio.isChecked():
            self._config.default_compression = "j2k"
        elif self._comp_jpeg_radio.isChecked():
            self._config.default_compression = "jpeg"
        else:
            self._config.default_compression = "lossless"
        self._config.include_seg_overlay = self._seg_mask_chk.isChecked()
        self._config.include_lvef_overlay = self._lvef_chk.isChecked()
        save_config(self._config)
        self.settings_saved.emit(self._config)
        QMessageBox.information(self, tr("Saved"), tr("Export defaults saved."))

    # ------------------------------------------------------------------
    # Tab 3 — Review Defaults (merged Display + overlay settings)
    # ------------------------------------------------------------------

    def _build_review_defaults_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        overlay_group = QGroupBox(tr("Default Overlay Mode"))
        overlay_layout = QVBoxLayout(overlay_group)
        self._overlay_contour_radio = QRadioButton(tr("Contour"))
        self._overlay_filled_radio = QRadioButton(tr("Filled"))
        self._overlay_both_radio = QRadioButton(tr("Both"))
        mode_map = {"contour": self._overlay_contour_radio, "fill": self._overlay_filled_radio, "both": self._overlay_both_radio}
        (mode_map.get(self._config.overlay_mode) or self._overlay_contour_radio).setChecked(True)
        overlay_btn_group = QButtonGroup(self)
        for rb in (self._overlay_contour_radio, self._overlay_filled_radio, self._overlay_both_radio):
            overlay_btn_group.addButton(rb)
            overlay_layout.addWidget(rb)
        layout.addWidget(overlay_group)

        # Show overlays when case opens
        self._seg_on_open_chk = QCheckBox(tr("Show segmentation overlay when case opens"))
        self._seg_on_open_chk.setChecked(self._config.show_seg_overlay_on_open)
        self._seg_on_open_chk.setToolTip(tr("If enabled, the LV segmentation overlay is visible immediately on case load"))
        layout.addWidget(self._seg_on_open_chk)

        # Show beat chart when case opens
        self._beat_chart_chk = QCheckBox(tr("Show Beat-to-Beat Chart by default"))
        self._beat_chart_chk.setChecked(self._config.show_beat_chart_on_open)
        layout.addWidget(self._beat_chart_chk)

        # Playback speed
        fps_row = QHBoxLayout()
        fps_row.addWidget(QLabel(tr("Playback speed (fps):")))
        self._fps_spin = QSpinBox()
        self._fps_spin.setRange(1, 120)
        self._fps_spin.setValue(self._config.playback_fps)
        self._fps_spin.setSuffix(" fps")
        self._fps_spin.setToolTip(tr("Set the video playback frame rate (1–120 fps)"))
        fps_row.addWidget(self._fps_spin)
        fps_row.addStretch()
        layout.addLayout(fps_row)

        # Default zoom level
        zoom_row = QHBoxLayout()
        zoom_row.addWidget(QLabel(tr("Default zoom level:")))
        self._zoom_spin = QDoubleSpinBox()
        self._zoom_spin.setRange(0.5, 4.0)
        self._zoom_spin.setSingleStep(0.25)
        self._zoom_spin.setDecimals(2)
        self._zoom_spin.setValue(self._config.default_zoom)
        self._zoom_spin.setSuffix("×")
        self._zoom_spin.setToolTip(tr("Initial zoom when opening a case (1.0 = fit to view)"))
        zoom_row.addWidget(self._zoom_spin)
        zoom_row.addStretch()
        layout.addLayout(zoom_row)

        layout.addStretch()

        save_row = QHBoxLayout()
        save_row.addStretch()
        save_btn = QPushButton(tr("Save"))
        save_btn.setProperty("class", "primary")
        save_btn.setFixedWidth(100)
        save_btn.clicked.connect(self._save_review_defaults)
        save_row.addWidget(save_btn)
        layout.addLayout(save_row)

        self._tabs.addTab(tab, tr("Review Defaults"))

    def _save_review_defaults(self) -> None:
        self._config.playback_fps = self._fps_spin.value()
        self._config.default_zoom = self._zoom_spin.value()
        self._config.show_seg_overlay_on_open = self._seg_on_open_chk.isChecked()
        self._config.show_beat_chart_on_open = self._beat_chart_chk.isChecked()
        if self._overlay_filled_radio.isChecked():
            self._config.overlay_mode = "fill"
        elif self._overlay_both_radio.isChecked():
            self._config.overlay_mode = "both"
        else:
            self._config.overlay_mode = "contour"
        save_config(self._config)
        self.settings_saved.emit(self._config)
        QMessageBox.information(self, tr("Saved"), tr("Review defaults saved."))

    # ------------------------------------------------------------------
    # Tab 2 — Import Defaults
    # ------------------------------------------------------------------

    def _build_import_defaults_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        # Default physician
        phys_row = QHBoxLayout()
        phys_row.addWidget(QLabel(tr("Default physician name:")))
        self._physician_edit = QLineEdit(self._config.default_physician)
        self._physician_edit.setPlaceholderText(tr("e.g. Dr. Smith"))
        phys_row.addWidget(self._physician_edit)
        layout.addLayout(phys_row)

        # Patient ID prefix
        pid_row = QHBoxLayout()
        pid_row.addWidget(QLabel(tr("Patient ID prefix:")))
        self._pid_prefix_edit = QLineEdit(self._config.patient_id_prefix)
        self._pid_prefix_edit.setPlaceholderText(tr("e.g. ECHO- (prepended to auto-generated IDs)"))
        pid_row.addWidget(self._pid_prefix_edit)
        layout.addLayout(pid_row)

        # Default browse directory
        browse_row = QHBoxLayout()
        browse_row.addWidget(QLabel(tr("Default browse directory:")))
        self._browse_dir_edit = QLineEdit(self._config.default_browse_dir)
        self._browse_dir_edit.setPlaceholderText(tr("e.g. C:\\Users\\you\\EchoData"))
        browse_row.addWidget(self._browse_dir_edit)
        browse_dir_btn = QPushButton(tr("Browse…"))
        browse_dir_btn.setFixedWidth(80)
        browse_dir_btn.clicked.connect(self._pick_browse_dir)
        browse_row.addWidget(browse_dir_btn)
        layout.addLayout(browse_row)

        # Auto-detect view
        self._auto_detect_chk = QCheckBox(tr("Auto-detect apical 4-chamber (A4C) view on import"))
        self._auto_detect_chk.setChecked(self._config.auto_detect_view)
        self._auto_detect_chk.setToolTip(
            tr("When enabled, EchoNet will automatically determine if the imported "
               "video is an A4C view. Disable to always treat as A4C.")
        )
        layout.addWidget(self._auto_detect_chk)

        layout.addStretch()

        # Save button
        save_row = QHBoxLayout()
        save_row.addStretch()
        save_btn = QPushButton(tr("Save"))
        save_btn.setProperty("class", "primary")
        save_btn.setFixedWidth(100)
        save_btn.clicked.connect(self._save_import_defaults)
        save_row.addWidget(save_btn)
        layout.addLayout(save_row)

        # Factory reset separator
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("color: #48484C;")
        layout.addWidget(line)

        restore_lbl = QLabel(tr("Reset ALL settings to factory defaults (AI model paths preserved):"))
        restore_lbl.setWordWrap(True)
        restore_lbl.setStyleSheet("color: #8A8A90; font-size: 12px;")
        layout.addWidget(restore_lbl)

        restore_btn = QPushButton(tr("Restore All Defaults"))
        restore_btn.setFixedWidth(180)
        restore_btn.setProperty("class", "destructive")
        restore_btn.clicked.connect(self._restore_defaults)
        layout.addWidget(restore_btn)

        self._tabs.addTab(tab, tr("Import Defaults"))

    def _pick_browse_dir(self) -> None:
        """Open a folder picker and put the chosen path into the browse-dir field."""
        current = self._browse_dir_edit.text().strip() or str(Path.home())
        chosen = QFileDialog.getExistingDirectory(self, tr("Select Default Browse Directory"), current)
        if chosen:
            self._browse_dir_edit.setText(chosen)

    def _save_import_defaults(self) -> None:
        self._config.default_physician = self._physician_edit.text().strip()
        self._config.patient_id_prefix = self._pid_prefix_edit.text().strip()
        self._config.auto_detect_view = self._auto_detect_chk.isChecked()
        self._config.default_browse_dir = self._browse_dir_edit.text().strip()
        save_config(self._config)
        self.settings_saved.emit(self._config)
        QMessageBox.information(self, tr("Saved"), tr("Import defaults saved."))

    # ------------------------------------------------------------------
    # Tab 4 — AI Model (password-protected)
    # ------------------------------------------------------------------

    def _build_ai_tab(self) -> None:
        self._ai_tab_widget = QWidget()
        self._ai_tab_outer_layout = QVBoxLayout(self._ai_tab_widget)
        self._ai_tab_outer_layout.setContentsMargins(16, 16, 16, 16)
        self._ai_tab_outer_layout.setSpacing(0)

        self._ai_content = QWidget()
        self._ai_tab_outer_layout.addWidget(self._ai_content)

        self._render_ai_locked()
        self._tabs.addTab(self._ai_tab_widget, tr("AI Model"))

    def _clear_ai_content(self) -> None:
        old_layout = self._ai_content.layout()
        if old_layout is not None:
            while old_layout.count():
                item = old_layout.takeAt(0)
                widget = item.widget()
                if widget is not None:
                    widget.deleteLater()
            QWidget().setLayout(old_layout)

    def _render_ai_locked(self) -> None:
        self._clear_ai_content()
        layout = QVBoxLayout(self._ai_content)
        layout.setSpacing(12)

        lock_lbl = QLabel(tr("🔒 AI Model configuration is password-protected."))
        italic_font = QFont()
        italic_font.setItalic(True)
        lock_lbl.setFont(italic_font)
        layout.addWidget(lock_lbl)

        layout.addWidget(QLabel(tr("Enter password to unlock:")))

        pw_row = QHBoxLayout()
        self._pw_edit = QLineEdit()
        self._pw_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._pw_edit.setPlaceholderText(tr("Password"))
        self._pw_edit.returnPressed.connect(self._try_unlock)
        pw_row.addWidget(self._pw_edit)

        unlock_btn = QPushButton(tr("Unlock"))
        unlock_btn.clicked.connect(self._try_unlock)
        pw_row.addWidget(unlock_btn)
        layout.addLayout(pw_row)

        self._pw_error_lbl = QLabel("")
        self._pw_error_lbl.setProperty("class", "warning")
        self._pw_error_lbl.setVisible(False)
        layout.addWidget(self._pw_error_lbl)

        layout.addStretch()

    def _render_ai_unlocked(self) -> None:
        self._clear_ai_content()
        layout = QVBoxLayout(self._ai_content)
        layout.setSpacing(12)

        header_lbl = QLabel(tr("🔓 AI Model Settings"))
        bold_font = QFont()
        bold_font.setBold(True)
        header_lbl.setFont(bold_font)
        layout.addWidget(header_lbl)

        from config import is_stub
        status_text = tr("Model status: Stub mode") if is_stub(self._config) else tr("Model status: Real inference")
        layout.addWidget(QLabel(status_text))

        layout.addWidget(QLabel(tr("Segmentation weights (.pt):")))
        seg_row = QHBoxLayout()
        self._seg_path_edit = QLineEdit(self._config.weights_seg)
        self._seg_path_edit.setPlaceholderText(tr("Path to segmentation weights file…"))
        seg_row.addWidget(self._seg_path_edit)
        seg_browse_btn = QPushButton(tr("Browse…"))
        seg_browse_btn.clicked.connect(self._browse_seg_weights)
        seg_row.addWidget(seg_browse_btn)
        layout.addLayout(seg_row)

        layout.addWidget(QLabel(tr("EF model weights (.pt):")))
        ef_row = QHBoxLayout()
        self._ef_path_edit = QLineEdit(self._config.weights_ef)
        self._ef_path_edit.setPlaceholderText(tr("Path to EF model weights file…"))
        ef_row.addWidget(self._ef_path_edit)
        ef_browse_btn = QPushButton(tr("Browse…"))
        ef_browse_btn.clicked.connect(self._browse_ef_weights)
        ef_row.addWidget(ef_browse_btn)
        layout.addLayout(ef_row)

        action_row = QHBoxLayout()
        save_btn = QPushButton(tr("Save Model Paths"))
        save_btn.setProperty("class", "primary")
        save_btn.clicked.connect(self._save_model_paths)
        action_row.addWidget(save_btn)

        clear_btn = QPushButton(tr("Clear (return to stub mode)"))
        clear_btn.setProperty("class", "destructive")
        clear_btn.clicked.connect(self._clear_model_paths)
        action_row.addWidget(clear_btn)
        action_row.addStretch()
        layout.addLayout(action_row)

        restart_lbl = QLabel(tr("App restart required to apply new model weights."))
        italic_font = QFont()
        italic_font.setItalic(True)
        restart_lbl.setFont(italic_font)
        layout.addWidget(restart_lbl)

        layout.addStretch()

    def _try_unlock(self) -> None:
        entered = self._pw_edit.text()
        if entered == "54007":
            self._unlocked = True
            self._render_ai_unlocked()
        else:
            self._pw_error_lbl.setText(tr("Incorrect password."))
            self._pw_error_lbl.setVisible(True)
            self._pw_edit.clear()
            self._pw_edit.setFocus()

    def _browse_seg_weights(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Segmentation Weights", self._seg_path_edit.text(),
            "PyTorch weights (*.pt);;All files (*)",
        )
        if path:
            self._seg_path_edit.setText(path)

    def _browse_ef_weights(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select EF Model Weights", self._ef_path_edit.text(),
            "PyTorch weights (*.pt);;All files (*)",
        )
        if path:
            self._ef_path_edit.setText(path)

    def _save_model_paths(self) -> None:
        seg_path = self._seg_path_edit.text().strip()
        ef_path = self._ef_path_edit.text().strip()

        missing: list[str] = []
        if seg_path and not Path(seg_path).exists():
            missing.append(f"Segmentation weights not found:\n  {seg_path}")
        if ef_path and not Path(ef_path).exists():
            missing.append(f"EF model weights not found:\n  {ef_path}")

        if missing:
            QMessageBox.warning(self, tr("File Not Found"), "\n\n".join(missing))
            return

        self._config.weights_seg = seg_path
        self._config.weights_ef = ef_path
        save_config(self._config)
        QMessageBox.information(self, tr("Saved"), tr("Model paths saved. Restart the application to apply."))

    def _clear_model_paths(self) -> None:
        self._seg_path_edit.clear()
        self._ef_path_edit.clear()
