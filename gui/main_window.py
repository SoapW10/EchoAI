"""
main_window.py — EchoAI Review Workstation

Top-level application window. Hosts a QStackedWidget with four pages
(Home, Import, Review, Export) and a menu bar that lets the user jump
between them directly.
"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenuBar,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from gui.home_screen import HomeScreen
from gui.import_panel import ImportPanel
from gui.review_panel import ReviewPanel
from gui.export_panel import ExportPanel
from i18n import tr
from config import AppConfig

# ── Page index constants ───────────────────────────────────────────────────────
_PAGE_HOME = 0
_PAGE_IMPORT = 1
_PAGE_REVIEW = 2
_PAGE_EXPORT = 3


class MainWindow(QMainWindow):
    """Main application window for the EchoAI Review Workstation.

    Manages navigation between the four top-level screens (Home, Import,
    Review, Export) via a menu bar and a QStackedWidget.
    """

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def __init__(self, parent: QWidget | None = None, cfg: AppConfig | None = None) -> None:
        super().__init__(parent)

        self.setWindowTitle(tr("EchoAI Review Workstation"))
        self.setMinimumSize(1024, 768)
        self.resize(1400, 900)

        # ── Pages ─────────────────────────────────────────────────────
        self._home = HomeScreen()
        self._import = ImportPanel()
        if cfg is not None:
            self._import.set_config(cfg)
        self._review = ReviewPanel()
        self._export = ExportPanel()

        self._stack = QStackedWidget()
        self._stack.addWidget(self._home)    # index 0 — _PAGE_HOME
        self._stack.addWidget(self._import)  # index 1 — _PAGE_IMPORT
        self._stack.addWidget(self._review)  # index 2 — _PAGE_REVIEW
        self._stack.addWidget(self._export)  # index 3 — _PAGE_EXPORT
        # Central widget is a container so the nav bar sits above the stack
        self._central = QWidget()
        self._central_layout = QVBoxLayout(self._central)
        self._central_layout.setContentsMargins(0, 0, 0, 0)
        self._central_layout.setSpacing(0)
        # nav_bar is added after it's built (below); placeholder here
        self.setCentralWidget(self._central)

        # ── Status bar ────────────────────────────────────────────────
        self._status_case = QLabel(tr("No case open"))
        self._status_mode = QLabel("")

        self._status_progress = QProgressBar()
        self._status_progress.setMaximumWidth(200)
        self._status_progress.hide()

        status_bar = QStatusBar(self)
        status_bar.addWidget(self._status_case)
        status_bar.addWidget(QLabel("|"))
        status_bar.addWidget(self._status_mode)
        status_bar.addPermanentWidget(self._status_progress)
        self.setStatusBar(status_bar)

        # ── Custom nav bar (QPushButtons — CSS-controllable on all platforms) ─
        # QMenuBar::item:checked is ignored by the Windows native style engine,
        # so we use a plain widget with QPushButtons for reliable highlighting.
        nav_bar = QWidget()
        nav_bar.setObjectName("navBar")
        nav_bar.setFixedHeight(44)
        nav_layout = QHBoxLayout(nav_bar)
        nav_layout.setContentsMargins(0, 0, 0, 0)
        nav_layout.setSpacing(0)

        def _make_nav_btn(label: str) -> QPushButton:
            btn = QPushButton(label)
            btn.setProperty("class", "nav-btn")
            btn.setCheckable(True)
            btn.setAutoExclusive(True)  # only one checked at a time
            btn.setFixedHeight(44)
            btn.setMinimumWidth(90)
            return btn

        self._nav_import_btn = _make_nav_btn(tr("Import"))
        self._nav_import_btn.clicked.connect(lambda: self._go(_PAGE_IMPORT))
        nav_layout.addWidget(self._nav_import_btn)

        self._nav_review_btn = _make_nav_btn(tr("Review"))
        self._nav_review_btn.clicked.connect(lambda: self._go(_PAGE_REVIEW))
        nav_layout.addWidget(self._nav_review_btn)

        self._nav_export_btn = _make_nav_btn(tr("Export"))
        self._nav_export_btn.clicked.connect(lambda: self._go(_PAGE_EXPORT))
        nav_layout.addWidget(self._nav_export_btn)

        settings_btn = QPushButton(tr("Settings"))
        settings_btn.setProperty("class", "nav-btn")
        settings_btn.setFixedHeight(44)
        settings_btn.setMinimumWidth(90)
        settings_btn.clicked.connect(self._show_settings)
        nav_layout.addWidget(settings_btn)

        help_btn = QPushButton(tr("Help"))
        help_btn.setProperty("class", "nav-btn")
        help_btn.setFixedHeight(44)
        help_btn.setMinimumWidth(70)
        help_btn.clicked.connect(self._show_help)
        nav_layout.addWidget(help_btn)

        nav_layout.addStretch()

        home_btn = QPushButton(tr("⌂  Home"))
        home_btn.setProperty("class", "home-btn")
        home_btn.clicked.connect(self._go_home)
        nav_layout.addWidget(home_btn)

        exit_btn = QPushButton(tr("Exit"))
        exit_btn.setProperty("class", "nav-btn")
        exit_btn.setFixedHeight(44)
        exit_btn.setMinimumWidth(60)
        exit_btn.clicked.connect(self.close)
        nav_layout.addWidget(exit_btn)

        # Map page index → nav button for highlighting
        self._nav_buttons = {
            _PAGE_IMPORT: self._nav_import_btn,
            _PAGE_REVIEW: self._nav_review_btn,
            _PAGE_EXPORT: self._nav_export_btn,
        }

        # Empty menu bar (keeps standard window behaviour; hidden on Windows)
        menu_bar = QMenuBar(self)
        menu_bar.setFixedHeight(0)  # collapse — nav bar replaces it visually
        self.setMenuBar(menu_bar)

        # Add nav bar + stack to the central container
        self._central_layout.addWidget(nav_bar)
        self._central_layout.addWidget(self._stack, stretch=1)

        # ── Signal wiring ─────────────────────────────────────────────
        self._home.navigate_to_import.connect(lambda: self._go(_PAGE_IMPORT))
        self._home.navigate_to_review.connect(lambda: self._go(_PAGE_REVIEW))
        self._home.navigate_to_export.connect(lambda: self._go(_PAGE_EXPORT))
        self._home.navigate_to_viewer.connect(self._open_case)

        self._import.navigate_to_viewer.connect(self._open_case)
        self._import.navigate_to_review.connect(lambda: self._go(_PAGE_REVIEW))

        self._review.navigate_to_import.connect(lambda: self._go(_PAGE_IMPORT))
        self._review.case_name_changed.connect(self._on_case_name_changed)

        # ── Start on the home page ────────────────────────────────────
        self._stack.setCurrentIndex(_PAGE_HOME)

    # ------------------------------------------------------------------
    # Navigation helpers
    # ------------------------------------------------------------------

    def _go(self, page: int) -> None:
        """Switch to the requested page, triggering any page-specific setup."""
        if page == _PAGE_REVIEW:
            # Show the case browser rather than a blank viewer
            self._review.show_browser()
        elif page == _PAGE_EXPORT:
            # Trigger the export panel to refresh its case list
            self._export.showEvent(None)
        elif page == _PAGE_HOME:
            self._home.refresh()

        self._stack.setCurrentIndex(page)
        self._update_nav_highlight(page)

    def _update_nav_highlight(self, active_page: int) -> None:
        """Visually mark the active section button and uncheck all others."""
        for page, btn in self._nav_buttons.items():
            btn.setChecked(page == active_page)

    def _open_case(self, case_id: str) -> None:
        """Load a specific case in the review panel and navigate to it."""
        self._review.load_case(case_id)
        self._stack.setCurrentIndex(_PAGE_REVIEW)
        self._update_nav_highlight(_PAGE_REVIEW)

    def _go_home(self) -> None:
        """Navigate back to the home screen with guards for unsaved state."""
        current = self._stack.currentIndex()

        if current == _PAGE_HOME:
            return

        if current == _PAGE_REVIEW:
            # Ask the user whether to save before leaving the review screen
            reply = QMessageBox.question(
                self,
                tr("Unsaved Changes"),
                tr("Save changes to the current case before leaving Review?"),
                QMessageBox.StandardButton.Save
                | QMessageBox.StandardButton.Discard
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if reply == QMessageBox.StandardButton.Cancel:
                return
            if reply == QMessageBox.StandardButton.Save:
                # ReviewPanel is responsible for saving; trigger via its viewer
                # if it exposes a save method.  Gracefully skip if not present.
                if hasattr(self._review, "save_current_case"):
                    self._review.save_current_case()

        elif current == _PAGE_EXPORT and self._export.is_exporting():
            # Build a custom three-button dialog for the export-in-progress case
            msg = QMessageBox(self)
            msg.setWindowTitle(tr("Export In Progress"))
            msg.setText(tr("An export is currently running."))
            msg.setInformativeText(tr("What would you like to do?"))
            cancel_btn = msg.addButton(
                tr("Cancel Export"), QMessageBox.ButtonRole.DestructiveRole
            )
            bg_btn = msg.addButton(
                tr("Keep in Background"), QMessageBox.ButtonRole.AcceptRole
            )
            stay_btn = msg.addButton(
                tr("Stay Here"), QMessageBox.ButtonRole.RejectRole
            )
            msg.setDefaultButton(stay_btn)
            msg.exec()

            clicked = msg.clickedButton()
            if clicked == stay_btn:
                return
            if clicked == cancel_btn:
                self._export.cancel_export()
            # bg_btn falls through — navigate home without cancelling

        self._go(_PAGE_HOME)

    # ------------------------------------------------------------------
    # Slot handlers
    # ------------------------------------------------------------------

    def _on_case_name_changed(self, name: str) -> None:
        """Update the status-bar case label when the review panel signals a change."""
        self._status_case.setText(name if name else tr("No case open"))

    def _show_settings(self) -> None:
        """Open the settings dialog and propagate any saved changes live."""
        self.open_settings()

    def open_settings(self, tab: str = "") -> None:
        """Open the settings dialog, optionally jumping to a named tab.

        tab can be "general", "import", "review", "export", or "echonet".
        """
        from gui.settings_dialog import SettingsDialog  # deferred to avoid cycles

        dlg = SettingsDialog(self)
        dlg.settings_saved.connect(self._on_settings_saved)
        if tab:
            dlg.set_tab(tab)
        dlg.exec()

    def _on_settings_saved(self, cfg) -> None:
        """Apply setting changes that can take effect without a restart."""
        from PyQt6.QtWidgets import QApplication
        from style import get_stylesheet

        # Reapply stylesheet immediately when theme changes
        QApplication.instance().setStyleSheet(get_stylesheet(cfg.theme))

        # Update playback timer interval if the Review panel has a case open
        viewer = self._review._viewer
        if hasattr(viewer, "_play_timer") and cfg.playback_fps > 0:
            interval_ms = max(1, int(1000.0 / cfg.playback_fps))
            viewer._play_timer.setInterval(interval_ms)

        # Refresh the export panel's output path field
        if hasattr(self._export, "refresh_from_config"):
            self._export.refresh_from_config(cfg)

        # Propagate updated config to import panel (browse dir may have changed)
        self._import.set_config(cfg)

    def _show_help(self) -> None:
        """Show a brief help dialog with usage instructions."""
        QMessageBox.information(
            self,
            tr("EchoAI Review Workstation — Help"),
            (
                "<b>Navigation</b><br>"
                "Use the menu bar or the cards on the Home screen to move between "
                "Import, Review, and Export pages.<br><br>"
                "<b>Home button (&#8962;)</b><br>"
                "Click the Home button in the top-right corner of the menu bar to "
                "return to the Home screen at any time.  If you are in the Review "
                "screen with unsaved changes you will be prompted to save or discard "
                "them first.<br><br>"
                "<b>Video viewer — zoom &amp; pan</b><br>"
                "Scroll the mouse wheel to zoom in/out.  Click and drag to pan the "
                "image when zoomed in.  Double-click to reset the view.<br><br>"
                "<b>Beat chart</b><br>"
                "Drag the beat-marker handles left or right to adjust beat boundaries. "
                "Right-click a marker to delete it.  Use the toolbar buttons to add "
                "new markers or reset to the auto-detected positions.<br><br>"
                "<b>Export</b><br>"
                "Exports run in the background.  You can navigate away and the export "
                "will continue.  A progress bar is shown in the status bar while an "
                "export is active."
            ),
        )

    # ------------------------------------------------------------------
    # Window events
    # ------------------------------------------------------------------

    def closeEvent(self, event) -> None:  # type: ignore[override]
        """Guard against closing while an export is running."""
        if self._export.is_exporting():
            reply = QMessageBox.question(
                self,
                tr("Export Running"),
                tr("Export still running. Cancel it and exit?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self._export.cancel_export()
                event.accept()
            else:
                event.ignore()
        else:
            event.accept()
