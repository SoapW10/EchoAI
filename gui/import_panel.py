"""
import_panel.py — EchoAI Review Workstation

The ImportPanel lets the user pick a medical video or DICOM file, fill in
case metadata, and save the record to the database before proceeding to the
review/viewer screen.
"""

import os
import datetime
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import Qt, QDate, pyqtSignal
from PyQt6.QtWidgets import (
    QWidget,
    QLabel,
    QPushButton,
    QLineEdit,
    QTextEdit,
    QDateEdit,
    QFrame,
    QSplitter,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QFileDialog,
    QMessageBox,
    QSizePolicy,
)

from services import video_service, case_service
from i18n import tr
from config import AppConfig, save as save_config

# ---------------------------------------------------------------------------
# File filter used in the Browse dialog
# ---------------------------------------------------------------------------
_FILE_FILTER = (
    "Medical & Video Files "
    "(*.dcm *.avi *.mp4 *.mov *.mkv *.wmv *.mpg *.mpeg *.m2v *.ts *.mxf);;"
    "DICOM Files (*.dcm);;"
    "AVI Files (*.avi);;"
    "MP4 Files (*.mp4);;"
    "QuickTime Files (*.mov);;"
    "Matroska Files (*.mkv);;"
    "Windows Media Video (*.wmv);;"
    "MPEG Files (*.mpg *.mpeg *.m2v);;"
    "Transport Stream (*.ts);;"
    "MXF Files (*.mxf);;"
    "All Files (*)"
)


class ImportPanel(QWidget):
    """Panel for selecting a file, entering case information, and saving."""

    # Emitted after a successful save when the user wants to jump to the viewer.
    navigate_to_viewer = pyqtSignal(str)   # emits case_id

    # Emitted when the user chooses to discard unsaved work and go to review.
    navigate_to_review = pyqtSignal()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)

        # Internal state
        self._selected_path: str = ""
        self._selected_type: str = ""
        self._saved_case_id: Optional[str] = None   # KEY: tracks last save
        self._config: Optional[AppConfig] = None

        self._build_ui()

    def set_config(self, config: AppConfig) -> None:
        """Provide the app config so Browse can use and persist the last directory."""
        self._config = config

    def _build_ui(self) -> None:
        """Assemble the full widget layout."""
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Main splitter: left 400 px (file selection) / right 600 px (form)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(6)

        left_widget = self._build_left_panel()
        right_widget = self._build_right_panel()

        splitter.addWidget(left_widget)
        splitter.addWidget(right_widget)
        splitter.setSizes([400, 600])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)

        root_layout.addWidget(splitter)

    # ------------------------------------------------------------------
    # Left panel — file selection
    # ------------------------------------------------------------------

    def _build_left_panel(self) -> QWidget:
        """Build and return the left file-selection panel."""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        # Section title
        title = QLabel(tr("Import"))
        title.setProperty("class", "section-title")
        layout.addWidget(title)

        # Browse button
        browse_btn = QPushButton(tr("Browse…"))
        browse_btn.clicked.connect(self._browse)
        layout.addWidget(browse_btn)

        # Selected file label
        self._file_lbl = QLabel(tr("No file selected."))
        self._file_lbl.setWordWrap(True)
        layout.addWidget(self._file_lbl)

        # Info frame (hidden until a file is selected)
        self._info_frame = QFrame()
        self._info_frame.setFrameShape(QFrame.Shape.StyledPanel)
        info_layout = QFormLayout(self._info_frame)
        info_layout.setContentsMargins(8, 8, 8, 8)
        info_layout.setSpacing(6)

        self._type_lbl = QLabel("")
        self._frames_lbl = QLabel("")
        self._fps_lbl = QLabel("")
        self._size_lbl = QLabel("")

        info_layout.addRow(tr("Type:"), self._type_lbl)
        info_layout.addRow(tr("Frames:"), self._frames_lbl)
        info_layout.addRow(tr("FPS:"), self._fps_lbl)
        info_layout.addRow(tr("Size (MB):"), self._size_lbl)

        self._info_frame.setVisible(False)
        layout.addWidget(self._info_frame)

        # Warning label
        warning_lbl = QLabel(
            tr("⚠ File not copied. Original path stored as reference only.")
        )
        warning_lbl.setProperty("class", "warning")
        warning_lbl.setWordWrap(True)
        layout.addWidget(warning_lbl)

        layout.addStretch()
        return widget

    # ------------------------------------------------------------------
    # Right panel — case information form
    # ------------------------------------------------------------------

    def _build_right_panel(self) -> QWidget:
        """Build and return the right case-information form panel."""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        # Section title
        title = QLabel(tr("Case Information"))
        title.setProperty("class", "section-title")
        layout.addWidget(title)

        # Form layout for text fields
        form = QFormLayout()
        form.setSpacing(8)
        form.setContentsMargins(0, 0, 0, 0)

        self._case_name_edit = self._field(form, tr("Case Name"))
        self._first_name_edit = self._field(form, tr("Patient First Name"))
        self._last_name_edit = self._field(form, tr("Patient Last Name"))
        self._physician_edit = self._field(form, tr("Physician"))

        # DOB row
        dob_label = QLabel(tr("Date of Birth"))
        self._dob_edit = QDateEdit()
        self._dob_edit.setCalendarPopup(True)
        self._dob_edit.setDisplayFormat("yyyy-MM-dd")
        self._dob_edit.setDate(QDate(1980, 1, 1))
        form.addRow(dob_label, self._dob_edit)

        # Study Date row
        study_label = QLabel(tr("Study Date"))
        self._study_date_edit = QDateEdit()
        self._study_date_edit.setCalendarPopup(True)
        self._study_date_edit.setDisplayFormat("yyyy-MM-dd")
        self._study_date_edit.setDate(QDate.currentDate())
        form.addRow(study_label, self._study_date_edit)

        layout.addLayout(form)

        # Notes
        notes_label = QLabel(tr("Notes"))
        layout.addWidget(notes_label)
        self._notes_edit = QTextEdit()
        self._notes_edit.setMaximumHeight(70)
        self._notes_edit.setPlaceholderText(tr("Optional notes…"))
        layout.addWidget(self._notes_edit)

        # Auto-fill button
        auto_btn = QPushButton(tr("Use Auto-Generated Info"))
        auto_btn.clicked.connect(self._auto_fill)
        layout.addWidget(auto_btn)

        layout.addStretch()

        # Bottom button row
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        save_btn = QPushButton(tr("Save to Database"))
        save_btn.setProperty("class", "primary")
        save_btn.clicked.connect(self._save)

        review_btn = QPushButton(tr("Go to Review  →"))
        review_btn.setProperty("class", "primary")
        review_btn.clicked.connect(self._go_to_review)

        btn_row.addWidget(save_btn)
        btn_row.addWidget(review_btn)
        layout.addLayout(btn_row)

        return widget

    # ------------------------------------------------------------------
    # Helper: create a labelled QLineEdit and add it to a QFormLayout
    # ------------------------------------------------------------------

    def _field(self, form_layout: QFormLayout, label: str) -> QLineEdit:
        """Add a labelled QLineEdit row to *form_layout* and return the edit."""
        edit = QLineEdit()
        form_layout.addRow(QLabel(label), edit)
        return edit

    # ------------------------------------------------------------------
    # Slots
    # ------------------------------------------------------------------

    def _browse(self) -> None:
        """Open a file-picker dialog and update the UI with file metadata."""
        # Start in the configured default directory, falling back to last-used
        # directory (stored in config), then OS default if neither is set.
        start_dir = ""
        if self._config:
            start_dir = self._config.default_browse_dir or ""

        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("Select Medical or Video File"),
            start_dir,
            _FILE_FILTER,
        )

        # If the user cancelled, do nothing — no demo fallback.
        if not path:
            return

        # Remember this directory for the next Browse (item 2: persist last-used dir).
        if self._config:
            self._config.default_browse_dir = str(Path(path).parent)
            save_config(self._config)

        # Attempt to read lightweight metadata (no full frame load).
        try:
            meta = video_service.get_preview_metadata(path)
        except Exception as exc:
            QMessageBox.critical(
                self,
                tr("File Error"),
                tr("Could not read file metadata:") + f"\n{exc}",
            )
            return

        self._selected_path = path
        self._selected_type = meta.get("file_type", "Unknown")

        # Update file label with the short filename
        self._file_lbl.setText(os.path.basename(path))

        # Populate info frame labels
        self._type_lbl.setText(self._selected_type)
        self._frames_lbl.setText(str(meta.get("frame_count", "N/A")))

        fps_val = meta.get("fps", None)
        if fps_val is not None:
            self._fps_lbl.setText(f"{fps_val:.2f}")
        else:
            # get_preview_metadata does not return fps for DICOM; show dash
            self._fps_lbl.setText("—")

        self._size_lbl.setText(str(meta.get("file_size_mb", "N/A")))

        # Show the info frame now that we have data
        self._info_frame.setVisible(True)

        # If this is a DICOM file, try to pre-fill form from embedded tags
        if Path(path).suffix.lower() == ".dcm":
            self._fill_from_dicom(path)

        # New file selected — any previously saved case_id is stale
        self._saved_case_id = None

    def _fill_from_dicom(self, path: str) -> None:
        """Attempt to pre-fill the form fields from DICOM header tags."""
        try:
            import pydicom  # type: ignore
        except ImportError:
            return  # pydicom not available — silently skip

        try:
            ds = pydicom.dcmread(path, stop_before_pixels=True)
        except Exception:
            return  # Unreadable header — silently skip

        # Patient name (DICOM stores as "Last^First" or similar)
        if hasattr(ds, "PatientName"):
            name_str = str(ds.PatientName)
            parts = name_str.split("^")
            last = parts[0].strip() if len(parts) > 0 else ""
            first = parts[1].strip() if len(parts) > 1 else ""
            self._last_name_edit.setText(last)
            self._first_name_edit.setText(first)

        # Patient birth date (YYYYMMDD format in DICOM)
        if hasattr(ds, "PatientBirthDate"):
            dob_str = str(ds.PatientBirthDate).strip()
            if len(dob_str) == 8:
                try:
                    dob_date = QDate(
                        int(dob_str[0:4]),
                        int(dob_str[4:6]),
                        int(dob_str[6:8]),
                    )
                    if dob_date.isValid():
                        self._dob_edit.setDate(dob_date)
                except ValueError:
                    pass

        # Study date (YYYYMMDD)
        if hasattr(ds, "StudyDate"):
            study_str = str(ds.StudyDate).strip()
            if len(study_str) == 8:
                try:
                    study_date = QDate(
                        int(study_str[0:4]),
                        int(study_str[4:6]),
                        int(study_str[6:8]),
                    )
                    if study_date.isValid():
                        self._study_date_edit.setDate(study_date)
                except ValueError:
                    pass

        # Referring physician name
        if hasattr(ds, "ReferringPhysicianName"):
            physician_str = str(ds.ReferringPhysicianName).replace("^", " ").strip()
            if physician_str:
                self._physician_edit.setText(physician_str)

    def _auto_fill(self) -> None:
        """Generate a case name and fill placeholder patient fields."""
        today = datetime.date.today().strftime("%Y%m%d")

        # Base the case name on the selected filename if available, else generic
        if self._selected_path:
            base = Path(self._selected_path).stem
        else:
            base = "File"

        # Derive a sequential-looking suffix from a 4-digit padded number
        # (use seconds-of-day as a cheap unique suffix so repeated calls differ)
        suffix = str(datetime.datetime.now().second).zfill(2)
        case_name = f"Case_{suffix:0>4}_{base}_{today}"

        self._case_name_edit.setText(case_name)

        # Only fill patient fields if they are empty
        if not self._first_name_edit.text().strip():
            self._first_name_edit.setText("Unknown")
        if not self._last_name_edit.text().strip():
            self._last_name_edit.setText("Patient")

    def _save(self) -> None:
        """Validate and save the case to the database."""
        case_name = self._case_name_edit.text().strip()
        if not case_name:
            QMessageBox.warning(
                self,
                tr("Validation Error"),
                tr("Case Name is required before saving."),
            )
            return

        try:
            new_case = case_service.create_case(
                case_name=case_name,
                patient_first=self._first_name_edit.text().strip(),
                patient_last=self._last_name_edit.text().strip(),
                dob=self._dob_edit.date().toString("yyyy-MM-dd"),
                physician=self._physician_edit.text().strip(),
                study_date=self._study_date_edit.date().toString("yyyy-MM-dd"),
                file_path=self._selected_path,
                file_type=self._selected_type,
                frame_count=int(self._frames_lbl.text()) if self._frames_lbl.text().isdigit() else 0,
                fps=self._parse_fps(),
                notes=self._notes_edit.toPlainText().strip(),
            )
        except Exception as exc:
            QMessageBox.critical(
                self,
                tr("Save Error"),
                tr("Could not save case to database:") + f"\n{exc}",
            )
            return

        # Store the case_id so _go_to_review can navigate without a second save
        self._saved_case_id = new_case.case_id

        # Do NOT clear the form — user may still want "Go to Review"
        QMessageBox.information(
            self,
            tr("Case Saved"),
            tr("Case saved successfully."),
        )

    def _go_to_review(self) -> None:
        """Navigate to the viewer if saved, otherwise prompt to save first."""
        case_name = self._case_name_edit.text().strip()
        if not case_name:
            QMessageBox.warning(
                self,
                tr("Validation Error"),
                tr("Case Name is required before proceeding."),
            )
            return

        # If we already saved this session, navigate directly
        if self._saved_case_id is not None:
            case_id = self._saved_case_id
            self._saved_case_id = None   # consume it
            self.navigate_to_viewer.emit(case_id)
            return

        # Not yet saved — ask what the user wants to do
        reply = QMessageBox.question(
            self,
            tr("Save to Database First?"),
            tr("This case has not been saved. Would you like to save it before going to review?"),
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )

        if reply == QMessageBox.StandardButton.Save:
            # Save, then navigate to the viewer
            try:
                new_case = case_service.create_case(
                    case_name=case_name,
                    patient_first=self._first_name_edit.text().strip(),
                    patient_last=self._last_name_edit.text().strip(),
                    dob=self._dob_edit.date().toString("yyyy-MM-dd"),
                    physician=self._physician_edit.text().strip(),
                    study_date=self._study_date_edit.date().toString("yyyy-MM-dd"),
                    file_path=self._selected_path,
                    file_type=self._selected_type,
                    frame_count=int(self._frames_lbl.text()) if self._frames_lbl.text().isdigit() else 0,
                    fps=self._parse_fps(),
                    notes=self._notes_edit.toPlainText().strip(),
                )
            except Exception as exc:
                QMessageBox.critical(
                    self,
                    tr("Save Error"),
                    tr("Could not save case to database:") + f"\n{exc}",
                )
                return
            self.navigate_to_viewer.emit(new_case.case_id)

        elif reply == QMessageBox.StandardButton.Discard:
            # Navigate without saving
            self.navigate_to_review.emit()

        # Cancel: do nothing — user stays on this panel

    # ------------------------------------------------------------------
    # Private utility
    # ------------------------------------------------------------------

    def _parse_fps(self) -> float:
        """Parse the fps label text into a float, defaulting to 0.0."""
        text = self._fps_lbl.text().strip()
        if text in ("—", "", "N/A"):
            return 0.0
        try:
            return float(text)
        except ValueError:
            return 0.0
