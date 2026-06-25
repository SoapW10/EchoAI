from PyQt6.QtWidgets import QWidget, QVBoxLayout, QStackedWidget
from PyQt6.QtCore import pyqtSignal

from gui.case_browser import CaseBrowserPanel
from gui.case_viewer import CaseViewerPanel


class ReviewPanel(QWidget):
    navigate_to_import = pyqtSignal()
    case_name_changed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._stack = QStackedWidget()
        layout.addWidget(self._stack)

        self._browser = CaseBrowserPanel()
        self._stack.addWidget(self._browser)  # page 0

        self._viewer = CaseViewerPanel()
        self._stack.addWidget(self._viewer)  # page 1

        self._stack.setCurrentIndex(0)

        self._browser.case_selected.connect(self.load_case)
        self._viewer.navigate_to_browser.connect(self.show_browser)
        self._viewer.navigate_to_import.connect(self.navigate_to_import)
        self._viewer.case_name_changed.connect(self.case_name_changed)

    def show_browser(self):
        self._browser.refresh()
        self._stack.setCurrentIndex(0)
        self.case_name_changed.emit("")

    def load_case(self, case_id: str):
        self._stack.setCurrentIndex(1)
        self._viewer.load_case(case_id)
