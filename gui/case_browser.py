from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QTableWidget, QTableWidgetItem, QMessageBox,
    QHeaderView, QAbstractItemView
)
from PyQt6.QtCore import pyqtSignal, QTimer, Qt

from services import case_service
from i18n import tr


class CaseBrowserPanel(QWidget):
    case_selected = pyqtSignal(str)  # emits case_id string

    def __init__(self, parent=None):
        super().__init__(parent)

        self._cases = []
        self._sort_column = -1
        self._sort_ascending = True

        self._build_ui()
        self._connect_signals()
        self.refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        # --- Title row ---
        title_row = QHBoxLayout()
        title_label = QLabel(tr("Case Browser"))
        title_label.setProperty("class", "section-title")
        title_row.addWidget(title_label)
        title_row.addStretch()
        self._refresh_btn = QPushButton(tr("↻ Refresh"))
        title_row.addWidget(self._refresh_btn)
        layout.addLayout(title_row)

        # --- Search row ---
        search_row = QHBoxLayout()
        search_label = QLabel(tr("Search:"))
        search_row.addWidget(search_label)
        self._search_edit = QLineEdit()
        self._search_edit.setPlaceholderText(tr("Filter cases..."))
        search_row.addWidget(self._search_edit)
        self._clear_btn = QPushButton(tr("Clear"))
        search_row.addWidget(self._clear_btn)
        layout.addLayout(search_row)

        # --- Table ---
        self._table = QTableWidget(0, 6)
        self._table.setHorizontalHeaderLabels(
            [tr("Date"), tr("Case Name"), tr("Patient"), tr("Physician"), tr("Frames"), tr("Study Date")]
        )
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setAlternatingRowColors(True)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.horizontalHeader().setSectionsClickable(True)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        layout.addWidget(self._table)

        # --- Buttons row ---
        btn_row = QHBoxLayout()
        self._open_btn = QPushButton(tr("Open Selected"))
        self._open_btn.setProperty("class", "primary")
        btn_row.addWidget(self._open_btn)
        self._delete_btn = QPushButton(tr("Delete"))
        self._delete_btn.setProperty("class", "destructive")
        btn_row.addWidget(self._delete_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        # --- Search debounce timer ---
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(300)

    def _connect_signals(self):
        self._refresh_btn.clicked.connect(self.refresh)
        self._clear_btn.clicked.connect(self._clear_search)
        self._search_edit.textChanged.connect(self._on_search_text_changed)
        self._search_timer.timeout.connect(self._apply_search)
        self._open_btn.clicked.connect(self._open_selected)
        self._delete_btn.clicked.connect(self._delete_selected)
        self._table.doubleClicked.connect(self._on_double_click)
        self._table.horizontalHeader().sectionClicked.connect(self._on_header_clicked)

    # ------------------------------------------------------------------
    # Slots
    # ------------------------------------------------------------------

    def _clear_search(self):
        self._search_edit.clear()

    def _on_search_text_changed(self):
        # Restart the debounce timer each time text changes.
        # The actual search fires 300 ms after the user stops typing.
        self._search_timer.start()

    def _apply_search(self):
        search_text = self._search_edit.text()
        try:
            cases = case_service.list_cases(search=search_text)
        except Exception as exc:
            QMessageBox.warning(self, tr("Error"), tr("Failed to load cases:") + f"\n{exc}")
            cases = []
        self._cases = cases
        self._populate_table(cases)

    def _populate_table(self, cases):
        self._table.setRowCount(0)
        for case in cases:
            row = self._table.rowCount()
            self._table.insertRow(row)

            # Date — also stores case_id in UserRole so we can retrieve it later
            date_str = (case.created_at[:10] if case.created_at else "")
            date_item = QTableWidgetItem(date_str)
            date_item.setData(Qt.ItemDataRole.UserRole, case.case_id)
            self._table.setItem(row, 0, date_item)

            # Case Name
            self._table.setItem(row, 1, QTableWidgetItem(case.case_name or ""))

            # Patient (first + last)
            patient = f"{case.patient_first or ''} {case.patient_last or ''}".strip()
            self._table.setItem(row, 2, QTableWidgetItem(patient))

            # Physician
            self._table.setItem(row, 3, QTableWidgetItem(case.physician or ""))

            # Frames
            self._table.setItem(row, 4, QTableWidgetItem(str(case.frame_count)))

            # Study Date
            self._table.setItem(row, 5, QTableWidgetItem(case.study_date or ""))

    def _open_selected(self):
        selected_rows = self._table.selectedItems()
        if not selected_rows:
            QMessageBox.information(self, tr("No Selection"), tr("Please select a case to open."))
            return
        row = self._table.currentRow()
        case_id = self._table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        if case_id:
            self.case_selected.emit(str(case_id))

    def _on_double_click(self, index):
        row = index.row()
        item = self._table.item(row, 0)
        if item is None:
            return
        case_id = item.data(Qt.ItemDataRole.UserRole)
        if case_id:
            self.case_selected.emit(str(case_id))

    def _delete_selected(self):
        selected_rows = self._table.selectedItems()
        if not selected_rows:
            QMessageBox.information(self, tr("No Selection"), tr("Please select a case to delete."))
            return
        row = self._table.currentRow()
        item = self._table.item(row, 0)
        if item is None:
            return
        case_id = item.data(Qt.ItemDataRole.UserRole)
        case_name = self._table.item(row, 1).text() if self._table.item(row, 1) else str(case_id)

        reply = QMessageBox.question(
            self,
            tr("Confirm Delete"),
            tr("Are you sure you want to delete case '{case_name}'?\nThis action cannot be undone.").replace("{case_name}", case_name),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        try:
            case_service.delete_case(case_id)
        except Exception as exc:
            QMessageBox.warning(self, tr("Error"), tr("Failed to delete case:") + f"\n{exc}")
            return

        self.refresh()

    def _on_header_clicked(self, logical_index: int):
        # Toggle sort direction if the same column is clicked again.
        if self._sort_column == logical_index:
            self._sort_ascending = not self._sort_ascending
        else:
            self._sort_column = logical_index
            self._sort_ascending = True

        order = Qt.SortOrder.AscendingOrder if self._sort_ascending else Qt.SortOrder.DescendingOrder
        self._table.sortItems(logical_index, order)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def refresh(self):
        """Re-fetch cases using the current search text and repopulate the table."""
        self._apply_search()
