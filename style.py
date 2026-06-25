"""
EchoAI Review Workstation — dark neutral theme stylesheet (PyQt6).

Usage:
    from style import STYLESHEET
    app.setStyleSheet(STYLESHEET)
"""

STYLESHEET = """
/* ── 1. Global defaults ─────────────────────────────────────────────── */
* {
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
    color: #E8E8EA;
}

/* ── 2. Window / dialog / widget backgrounds ────────────────────────── */
QMainWindow,
QDialog,
QWidget {
    background-color: #1C1C1E;
}

/* ── 3. Menu bar ────────────────────────────────────────────────────── */
QMenuBar {
    background-color: #0C1628;
    font-size: 15px;
    font-weight: 500;
    min-height: 36px;
}

QMenuBar::item {
    padding: 8px 18px;
    background-color: transparent;
}

/* ── 4. Menu bar item — selected (hover) ───────────────────────────── */
QMenuBar::item:selected {
    background-color: #2A2A2E;
}

/* ── 4b. Menu bar item — checked (active section) ──────────────────── */
QMenuBar::item:checked {
    background-color: #B54F08;
    color: #FFFFFF;
    border-bottom: 2px solid #FF8035;
}

/* ── 5. Drop-down menu ──────────────────────────────────────────────── */
QMenu {
    background-color: #2A2A2E;
    border: 1px solid #48484C;
}

QMenu::item {
    padding: 6px 24px 6px 16px;
}

QMenu::item:selected {
    background-color: #B54F08;
}

/* ── 6. Status bar ──────────────────────────────────────────────────── */
QStatusBar {
    background-color: #0C1628;
    border-top: 1px solid #1E3050;
}

/* ── 7. QPushButton — default ───────────────────────────────────────── */
QPushButton {
    background-color: #2A2A2E;
    color: #C8CDD4;
    border: 1px solid #E8650A;
    border-radius: 6px;
    padding: 7px 18px;
}

QPushButton:hover {
    background-color: #333337;
    border: 1px solid #FF8035;
}

QPushButton:pressed {
    background-color: #3A3A40;
}

QPushButton:disabled {
    color: #58585C;
    border-color: #38383C;
}

/* ── 8. QPushButton — primary ───────────────────────────────────────── */
QPushButton[class="primary"] {
    background-color: #B54F08;
    color: #FFFFFF;
    border: none;
    border-radius: 6px;
    padding: 7px 18px;
}

QPushButton[class="primary"]:hover {
    background-color: #D05E10;
}

QPushButton[class="primary"]:pressed {
    background-color: #8A3A04;
}

/* ── 9. QPushButton — destructive (orange accent, not red) ──────────── */
QPushButton[class="destructive"] {
    background-color: #2A2A2E;
    color: #E07840;
    border: 1px solid #E07840;
    border-radius: 6px;
    padding: 7px 18px;
}

QPushButton[class="destructive"]:hover {
    background-color: #3A2E28;
}

QPushButton[class="destructive"]:pressed {
    background-color: #44352A;
}

/* ── 10. QPushButton — overlay on ──────────────────────────────────── */
QPushButton[class="overlay-on"] {
    background-color: #3A6050;
    color: #FFFFFF;
    border: none;
    border-radius: 6px;
    padding: 7px 18px;
}

QPushButton[class="overlay-on"]:hover {
    background-color: #4A7060;
}

/* ── 11. QPushButton — overlay off ─────────────────────────────────── */
QPushButton[class="overlay-off"] {
    background-color: #2A2A2E;
    color: #8A8A90;
    border: 1px solid #48484C;
    border-radius: 6px;
    padding: 7px 18px;
}

QPushButton[class="overlay-off"]:hover {
    background-color: #333337;
}

/* ── 12. QPushButton — section header ──────────────────────────────── */
QPushButton[class="section-header"] {
    background-color: #2A2A2E;
    border: none;
    border-left: 3px solid #E8650A;
    border-radius: 0px;
    text-align: left;
    font-weight: 600;
    padding: 7px 14px;
    color: #E8E8EA;
}

QPushButton[class="section-header"]:hover {
    background-color: #333337;
}

/* ── 13. QPushButton — playback ─────────────────────────────────────── */
QPushButton[class="playback"] {
    background-color: #333337;
    color: #C8D4E0;
    border: 1px solid #58585C;
    border-radius: 6px;
    font-size: 19px;
    font-weight: 700;
    min-width: 44px;
    min-height: 38px;
    padding: 4px 10px;
}

QPushButton[class="playback"]:hover {
    background-color: #3C3C42;
    border-color: #E8650A;
}

QPushButton[class="playback"]:pressed {
    background-color: #44444A;
}

/* ── 14. QPushButton — playback primary ─────────────────────────────── */
QPushButton[class="playback-primary"] {
    background-color: #B54F08;
    color: #FFFFFF;
    border: none;
    border-radius: 6px;
    font-size: 22px;
    font-weight: 700;
    min-width: 52px;
    min-height: 38px;
    padding: 4px 12px;
}

QPushButton[class="playback-primary"]:hover {
    background-color: #D05E10;
}

QPushButton[class="playback-primary"]:pressed {
    background-color: #8A3A04;
}

/* ── 15. QPushButton — home button ──────────────────────────────────── */
QPushButton[class="home-btn"] {
    background-color: transparent;
    color: #8A8A90;
    border: 1px solid #48484C;
    border-radius: 6px;
    padding: 7px 18px;
}

QPushButton[class="home-btn"]:hover {
    background-color: #2A2A2E;
    color: #C0C0C6;
}

QPushButton[class="home-btn"]:pressed {
    background-color: #333337;
}

/* ── 16. QFrame — card ──────────────────────────────────────────────── */
QFrame[class="card-frame"] {
    background-color: #2A2A2E;
    border: 1px solid #48484C;
    border-radius: 12px;
}

QFrame[class="card-frame"]:hover {
    background-color: #333337;
    border: 1px solid #E8650A;
}

/* ── 17. QLabel — card emoji ─────────────────────────────────────────── */
QLabel[class="card-emoji"] {
    font-size: 48px;
    background-color: transparent;
    border: none;
}

/* ── 18. QLabel — card title ─────────────────────────────────────────── */
QLabel[class="card-title"] {
    font-size: 15px;
    font-weight: 600;
    background-color: transparent;
    border: none;
}

/* ── 19. QLabel — title ──────────────────────────────────────────────── */
QLabel[class="title"] {
    font-size: 26px;
    font-weight: 700;
    background-color: transparent;
    border: none;
}

/* ── 20. QLabel — subtitle ───────────────────────────────────────────── */
QLabel[class="subtitle"] {
    font-size: 14px;
    color: #8A8A90;
    background-color: transparent;
    border: none;
}

/* ── 21. QLabel — section title ─────────────────────────────────────── */
QLabel[class="section-title"] {
    font-size: 15px;
    font-weight: 600;
    background-color: transparent;
    border: none;
}

/* ── 22. QLabel — warning ────────────────────────────────────────────── */
QLabel[class="warning"] {
    color: #E6A020;
    background-color: transparent;
    border: none;
}

/* ── 23. QLabel — result value ───────────────────────────────────────── */
QLabel[class="result-value"] {
    color: #C8CDD4;
    font-weight: 600;
    font-size: 14px;
    background-color: transparent;
    border: none;
}

/* ── 24. QLabel — last opened (clickable link style) ────────────────── */
QLabel[class="last-opened"] {
    color: #E8650A;
    text-decoration: underline;
    background-color: transparent;
    border: none;
}

/* ── 25. QLabel — estimate ───────────────────────────────────────────── */
QLabel[class="estimate"] {
    color: #8A8A90;
    font-size: 12px;
    font-style: italic;
    background-color: transparent;
    border: none;
}

/* ── 26. Input widgets ────────────────────────────────────────────────── */
QLineEdit,
QTextEdit,
QDateEdit,
QSpinBox {
    background-color: #2A2A2E;
    color: #E8E8EA;
    border: 1px solid #48484C;
    border-radius: 6px;
    padding: 6px 10px;
    selection-background-color: #B54F08;
}

QLineEdit:focus,
QTextEdit:focus,
QDateEdit:focus,
QSpinBox:focus {
    border: 1px solid #E8650A;
}

QSpinBox::up-button,
QSpinBox::down-button {
    background-color: #333337;
    border: none;
    width: 16px;
}

QDateEdit::drop-down {
    background-color: #333337;
    border: none;
    width: 20px;
}

/* ── 27. QComboBox ───────────────────────────────────────────────────── */
QComboBox {
    background-color: #2A2A2E;
    color: #E8E8EA;
    border: 1px solid #48484C;
    border-radius: 6px;
    padding: 6px 10px;
    selection-background-color: #B54F08;
}

QComboBox:focus {
    border: 1px solid #E8650A;
}

QComboBox::drop-down {
    border: none;
    width: 20px;
    background-color: transparent;
}

QComboBox::down-arrow {
    width: 10px;
    height: 10px;
}

QComboBox QAbstractItemView {
    background-color: #2A2A2E;
    border: 1px solid #48484C;
    selection-background-color: #B54F08;
    outline: none;
}

/* ── 28. Table widgets ───────────────────────────────────────────────── */
QTableWidget,
QTableView {
    background-color: #1C1C1E;
    alternate-background-color: #242428;
    gridline-color: #38383C;
    border: 1px solid #48484C;
    selection-background-color: #B54F08;
    selection-color: #FFFFFF;
}

QTableWidget::item,
QTableView::item {
    padding: 4px 8px;
}

QTableWidget::item:selected,
QTableView::item:selected {
    background-color: #B54F08;
    color: #FFFFFF;
}

/* ── 29. Header view ─────────────────────────────────────────────────── */
QHeaderView::section {
    background-color: #141416;
    color: #8A8A90;
    border: none;
    border-bottom: 1px solid #48484C;
    font-weight: 600;
    padding: 6px 8px;
}

QHeaderView::section:horizontal {
    border-right: 1px solid #38383C;
}

/* ── 30. QSlider ─────────────────────────────────────────────────────── */
QSlider::groove:horizontal {
    background-color: #38383C;
    height: 4px;
    border-radius: 2px;
}

QSlider::groove:vertical {
    background-color: #38383C;
    width: 4px;
    border-radius: 2px;
}

QSlider::sub-page:horizontal {
    background-color: #E8650A;
    border-radius: 2px;
}

QSlider::add-page:vertical {
    background-color: #E8650A;
    border-radius: 2px;
}

QSlider::handle:horizontal,
QSlider::handle:vertical {
    background-color: #E8650A;
    border: 2px solid #FF8035;
    width: 14px;
    height: 14px;
    border-radius: 7px;
    margin: -5px 0;
}

QSlider::handle:horizontal:hover,
QSlider::handle:vertical:hover {
    background-color: #FF8035;
}

/* ── 31. QProgressBar ────────────────────────────────────────────────── */
QProgressBar {
    background-color: #2A2A2E;
    border: 1px solid #48484C;
    border-radius: 4px;
    text-align: center;
    color: #E8E8EA;
    height: 12px;
}

QProgressBar::chunk {
    background-color: #E8650A;
    border-radius: 3px;
}

/* ── 32. QRadioButton / QCheckBox ────────────────────────────────────── */
QRadioButton,
QCheckBox {
    spacing: 8px;
    color: #E8E8EA;
}

QRadioButton::indicator,
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1px solid #58585C;
    border-radius: 3px;
    background-color: #2A2A2E;
}

QRadioButton::indicator {
    border-radius: 8px;
}

QRadioButton::indicator:checked,
QCheckBox::indicator:checked {
    background-color: #E8650A;
    border-color: #E8650A;
}

QRadioButton::indicator:hover,
QCheckBox::indicator:hover {
    border-color: #E8650A;
}

/* ── 33. QGroupBox ───────────────────────────────────────────────────── */
QGroupBox {
    border: 1px solid #48484C;
    border-radius: 6px;
    color: #8A8A90;
    margin-top: 12px;
    padding-top: 8px;
    font-weight: 600;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 0 6px;
    color: #8A8A90;
}

/* ── 34. QSplitter ───────────────────────────────────────────────────── */
QSplitter::handle {
    background-color: #38383C;
}

QSplitter::handle:horizontal {
    width: 2px;
}

QSplitter::handle:vertical {
    height: 2px;
}

QSplitter::handle:hover {
    background-color: #E8650A;
}

/* ── 35. QScrollBar ──────────────────────────────────────────────────── */
QScrollBar:vertical {
    background-color: #1C1C1E;
    width: 8px;
    border: none;
    margin: 0;
}

QScrollBar::handle:vertical {
    background-color: #48484C;
    border-radius: 4px;
    min-height: 24px;
}

QScrollBar::handle:vertical:hover {
    background-color: #E8650A;
}

QScrollBar::add-line:vertical,
QScrollBar::sub-line:vertical {
    height: 0px;
    background: none;
    border: none;
}

QScrollBar::add-page:vertical,
QScrollBar::sub-page:vertical {
    background: none;
}

QScrollBar:horizontal {
    background-color: #1C1C1E;
    height: 8px;
    border: none;
    margin: 0;
}

QScrollBar::handle:horizontal {
    background-color: #48484C;
    border-radius: 4px;
    min-width: 24px;
}

QScrollBar::handle:horizontal:hover {
    background-color: #E8650A;
}

QScrollBar::add-line:horizontal,
QScrollBar::sub-line:horizontal {
    width: 0px;
    background: none;
    border: none;
}

QScrollBar::add-page:horizontal,
QScrollBar::sub-page:horizontal {
    background: none;
}

/* ── 36. QTabWidget pane ─────────────────────────────────────────────── */
QTabWidget::pane {
    border: 1px solid #48484C;
    background-color: #1C1C1E;
}

/* ── 37. QTabBar tabs ────────────────────────────────────────────────── */
QTabBar::tab {
    background-color: #2A2A2E;
    color: #8A8A90;
    padding: 8px 20px;
    border: 1px solid #48484C;
    border-bottom: none;
    margin-right: 2px;
}

QTabBar::tab:selected {
    background-color: #1C1C1E;
    color: #E8E8EA;
    border-top: 2px solid #E8650A;
}

QTabBar::tab:hover:!selected {
    background-color: #333337;
    color: #C0C0C6;
}

/* ── 38. QMessageBox / QProgressDialog ───────────────────────────────── */
QMessageBox,
QProgressDialog {
    background-color: #2A2A2E;
    border: 1px solid #48484C;
    border-radius: 8px;
}

QMessageBox QLabel,
QProgressDialog QLabel {
    color: #E8E8EA;
    background-color: transparent;
}

/* ── 39. QToolTip ────────────────────────────────────────────────────── */
QToolTip {
    background-color: #2C2C2E;
    color: #EBEBF5;
    border: 1px solid #E8650A;
    border-radius: 4px;
    padding: 4px 8px;
    font-size: 12px;
}

/* ── 40. QWidget — nav bar container ────────────────────────────────── */
QWidget#navBar {
    background-color: #0C1628;
    border-bottom: 2px solid #E8650A;
}

/* ── 41. QPushButton — nav bar buttons ──────────────────────────────── */
QPushButton[class="nav-btn"] {
    background-color: transparent;
    color: #8090A8;
    border: none;
    border-bottom: 3px solid transparent;
    border-radius: 0px;
    padding: 8px 18px;
    font-size: 14px;
    font-weight: 500;
}

QPushButton[class="nav-btn"]:hover {
    color: #FFFFFF;
    background-color: #152040;
}

QPushButton[class="nav-btn"]:checked {
    color: #FFFFFF;
    background-color: #152040;
    border-bottom: 3px solid #E8650A;
    font-weight: 700;
}

QPushButton[class="nav-btn"]:pressed {
    background-color: #0E1830;
}

/* ── 42. QPushButton — nav selected (legacy class, kept for compatibility) ── */
QPushButton[class="nav-active"] {
    background-color: #B54F08;
    color: #FFFFFF;
    border: none;
    border-radius: 0px;
    padding: 8px 18px;
    font-weight: 600;
}

QPushButton[class="nav-active"]:hover {
    background-color: #D05E10;
}
"""

# High-Contrast Dark overrides (applied on top of STYLESHEET)
_HC_OVERRIDES = """
* { color: #FFFFFF; }
QMainWindow, QDialog, QWidget { background-color: #000000; }
QWidget#navBar { background-color: #060E1A; border-bottom: 2px solid #FFFFFF; }
QPushButton { background-color: #1A1A1A; color: #FFFFFF; border: 1px solid #FFFFFF; }
QPushButton:hover { background-color: #333333; }
QPushButton[class="primary"] { background-color: #CC5500; color: #FFFFFF; border: none; }
QPushButton[class="nav-btn"] { color: #CCCCCC; }
QPushButton[class="nav-btn"]:checked { color: #FFFFFF; border-bottom: 3px solid #E8650A; background-color: #0A1A2A; }
QLineEdit, QTextEdit, QDateEdit, QSpinBox, QComboBox {
    background-color: #1A1A1A; color: #FFFFFF; border: 1px solid #FFFFFF;
}
QTableWidget, QTableView { background-color: #000000; alternate-background-color: #111111; }
QHeaderView::section { background-color: #0A0A0A; color: #FFFFFF; }
QMenuBar { background-color: #060E1A; }
QStatusBar { background-color: #060E1A; }
QGroupBox { border: 1px solid #FFFFFF; color: #FFFFFF; }
QGroupBox::title { color: #FFFFFF; }
QTabBar::tab { background-color: #1A1A1A; color: #CCCCCC; border: 1px solid #FFFFFF; }
QTabBar::tab:selected { color: #FFFFFF; border-top: 2px solid #4FC3F7; background-color: #000000; }
QSlider::groove:horizontal { background-color: #333333; }
QSlider::sub-page:horizontal { background-color: #E8650A; }
QSlider::handle:horizontal { background-color: #E8650A; border: 2px solid #FFFFFF; }
QToolTip { background-color: #000000; color: #FFFFFF; border: 1px solid #FFFFFF; }
"""

STYLESHEET_HC = STYLESHEET + _HC_OVERRIDES


def get_stylesheet(theme: str) -> str:
    """Return the stylesheet string for the given theme name."""
    if theme == "High Contrast Dark":
        return STYLESHEET_HC
    return STYLESHEET
