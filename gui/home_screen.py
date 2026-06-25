from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSpacerItem,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from services import case_service
from i18n import tr


class _CardWidget(QFrame):
    """A clickable card used on the home screen for main navigation actions."""

    clicked = pyqtSignal()

    def __init__(self, emoji: str, title: str, tooltip: str, parent=None):
        super().__init__(parent)

        # Visual / interaction properties
        self.setProperty("class", "card-frame")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setToolTip(tooltip)
        self.setFixedSize(230, 175)

        # Centred vertical layout
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(10)
        layout.setContentsMargins(14, 18, 14, 18)

        # Emoji label (large icon at the top of the card)
        emoji_label = QLabel(emoji)
        emoji_label.setProperty("class", "card-emoji")
        emoji_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(emoji_label)

        # Title label (descriptive text below the emoji)
        title_label = QLabel(title)
        title_label.setProperty("class", "card-title")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_label.setWordWrap(True)
        layout.addWidget(title_label)

    def mousePressEvent(self, event):
        """Emit clicked() when the user presses the left mouse button."""
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        # Always call the parent implementation so Qt can finish event handling
        super().mousePressEvent(event)


class HomeScreen(QWidget):
    """Home screen for the EchoAI Review Workstation.

    Displays three navigation cards (Import, Review, Export) and a
    'last opened' quick-link at the bottom that reads from the database.
    """

    navigate_to_import = pyqtSignal()
    navigate_to_review = pyqtSignal()
    navigate_to_export = pyqtSignal()
    # Emits the case_id string of the case the user wants to open
    navigate_to_viewer = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)

        # ── Root layout ──────────────────────────────────────────────────
        root = QVBoxLayout(self)
        root.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.setSpacing(24)
        root.setContentsMargins(40, 40, 40, 40)

        # ── Application title ────────────────────────────────────────────
        title_lbl = QLabel(tr("EchoAI Review Workstation"))
        title_lbl.setProperty("class", "title")
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(title_lbl)

        # ── Subtitle / product tier label ────────────────────────────────
        subtitle_lbl = QLabel(tr("Enterprise Medical Device Grade"))
        subtitle_lbl.setProperty("class", "subtitle")
        subtitle_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(subtitle_lbl)

        # ── 20 px vertical spacer ────────────────────────────────────────
        root.addItem(
            QSpacerItem(0, 20, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        )

        # ── Cards row ────────────────────────────────────────────────────
        cards_row = QHBoxLayout()
        cards_row.setSpacing(28)
        cards_row.setAlignment(Qt.AlignmentFlag.AlignCenter)

        import_card = _CardWidget(
            "📂",
            tr("Import New Case"),
            tr("Load a DICOM or video file"),
        )
        import_card.clicked.connect(self.navigate_to_import)
        cards_row.addWidget(import_card)

        review_card = _CardWidget(
            "🔍",
            tr("Review Existing Case"),
            tr("Browse and open saved cases"),
        )
        review_card.clicked.connect(self.navigate_to_review)
        cards_row.addWidget(review_card)

        export_card = _CardWidget(
            "💾",
            tr("Export Case"),
            tr("Export video as DICOM, AVI, or PDF"),
        )
        export_card.clicked.connect(self.navigate_to_export)
        cards_row.addWidget(export_card)

        root.addLayout(cards_row)

        # ── 16 px vertical spacer ────────────────────────────────────────
        root.addItem(
            QSpacerItem(0, 16, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        )

        # ── Last-opened section ──────────────────────────────────────────
        # _last_lbl is stored as an instance attribute so refresh() can update it.
        self._last_lbl = QLabel()
        self._last_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self._last_lbl)

        # Keep track of the most-recent case_id so mousePressEvent can emit it.
        self._last_case_id: str | None = None

        # Populate the label from the database on construction.
        self.refresh()

    # ── Public API ───────────────────────────────────────────────────────

    def refresh(self):
        """Re-query the database and update the last-opened label.

        Call this whenever a new case may have been imported so the home
        screen always shows up-to-date information.
        """
        cases = case_service.list_cases()

        if cases:
            # list_cases() returns rows ordered by created_at DESC, so the
            # first element is the most recently created case.
            most_recent = cases[0]
            self._last_case_id = most_recent.case_id

            first = most_recent.patient_first or ""
            last = most_recent.patient_last or ""
            name = most_recent.case_name or ""
            display = f"Last opened: {first} {last} — {name}".strip()

            self._last_lbl.setText(display)
            self._last_lbl.setProperty("class", "last-opened")
            # Make the label look clickable
            self._last_lbl.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        else:
            self._last_case_id = None
            self._last_lbl.setText(tr("No cases yet — import your first case"))
            self._last_lbl.setProperty("class", "subtitle")
            self._last_lbl.unsetCursor()

        # Force Qt to re-evaluate the stylesheet for the property change.
        self._last_lbl.style().unpolish(self._last_lbl)
        self._last_lbl.style().polish(self._last_lbl)

    # ── Event overrides ──────────────────────────────────────────────────

    def mousePressEvent(self, event):
        """Navigate to the viewer when the user clicks the last-opened label."""
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self._last_case_id is not None
        ):
            # Check whether the click landed on the last-opened label.
            label_rect = self._last_lbl.geometry()
            if label_rect.contains(event.pos()):
                self.navigate_to_viewer.emit(self._last_case_id)
        super().mousePressEvent(event)
