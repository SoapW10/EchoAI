# ECHOAI REVIEW WORKSTATION — Production Build

import sys
import os

_FROZEN = getattr(sys, 'frozen', False)

# Skip venv relaunch when running as a PyInstaller frozen executable.
if not _FROZEN:
    _VENV_PYTHON = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                ".venv", "Scripts", "python.exe")
    if os.path.isfile(_VENV_PYTHON) and os.path.abspath(sys.executable) != os.path.abspath(_VENV_PYTHON):
        os.execv(_VENV_PYTHON, [_VENV_PYTHON] + sys.argv)
        sys.exit()  # os.execv replaces the process; this line is never reached

# Register torch's DLL directory with Windows BEFORE Qt loads.
# Qt6 alters the DLL search path on startup, which can prevent torch's
# c10.dll from finding its own dependencies later. os.add_dll_directory()
# adds a permanent extra search path that survives Qt's changes.
if _FROZEN:
    # Frozen build: torch DLLs are bundled alongside the app
    _TORCH_LIB = os.path.join(sys._MEIPASS, "torch", "lib")
else:
    # Dev mode: torch DLLs live inside the project .venv
    _TORCH_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               ".venv", "Lib", "site-packages", "torch", "lib")
if os.path.isdir(_TORCH_LIB) and hasattr(os, "add_dll_directory"):
    os.add_dll_directory(_TORCH_LIB)

import logging
from pathlib import Path

from PyQt6.QtWidgets import QApplication

from config import AppConfig, save as save_config, is_stub
from db.database import init_db
from style import get_stylesheet
from i18n import set_language
from gui.main_window import MainWindow


# Set up logging
log_dir = Path.home() / ".echoai" / "logs"
log_dir.mkdir(parents=True, exist_ok=True)

log_format = "%(asctime)s %(levelname)s %(name)s %(message)s"

logging.basicConfig(
    filename=str(log_dir / "echoai.log"),
    level=logging.INFO,
    format=log_format,
)

# Also send errors to the console
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.ERROR)
console_handler.setFormatter(logging.Formatter(log_format))
logging.getLogger().addHandler(console_handler)

logger = logging.getLogger(__name__)


def main():
    # Load application configuration
    cfg = AppConfig.load()

    # Apply language before any widgets are created
    set_language(cfg.language)

    # Initialize the database (creates DB file and tables on first run)
    init_db(str(cfg.db_path))

    # Create the Qt application
    app = QApplication(sys.argv)
    app.setApplicationName("EchoAI Review Workstation")
    app.setOrganizationName("EchoAI")

    # Apply the application-wide stylesheet
    app.setStyleSheet(get_stylesheet(cfg.theme))

    # Create and show the main window
    window = MainWindow(cfg=cfg)
    window.show()

    logger.info(
        f"EchoAI started. DB: {cfg.db_path}. Stub mode: {is_stub(cfg)}"
    )

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
