"""
EchoAI Review Workstation — application configuration.

Uses only Python standard library: dataclasses, pathlib, json.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

__all__ = ["AppConfig", "load", "save", "is_stub", "resolve_weights"]

# Names of the bundled weight files inside the weights/ folder
_SEG_FILENAME = "deeplabv3_resnet50_random.pt"
_EF_FILENAME  = "r2plus1d_18_32_2_pretrained.pt"

CONFIG_PATH: Path = Path.home() / ".echoai" / "config.json"


@dataclass
class AppConfig:
    """Central configuration for the EchoAI application.

    Paths are stored as Path objects at runtime.  When persisted to JSON they
    are written as plain strings so the file is human-readable.
    """

    db_path: Path = field(
        default_factory=lambda: Path.home() / ".echoai" / "echoai.db"
    )
    export_dir: Path = field(
        default_factory=lambda: Path.home() / "EchoAI_Exports"
    )
    log_dir: Path = field(
        default_factory=lambda: Path.home() / ".echoai" / "logs"
    )
    weights_seg: str = ""
    weights_ef: str = ""

    # UI preferences
    language: str = "English"
    theme: str = "Dark Gray (Default)"
    playback_fps: int = 30
    default_export_format: str = "DICOM"
    default_compression: str = "lossless"
    include_seg_overlay: bool = True
    include_lvef_overlay: bool = True
    overlay_mode: str = "contour"

    # Import defaults
    default_physician: str = ""
    auto_detect_view: bool = True
    patient_id_prefix: str = ""
    default_browse_dir: str = ""   # starting directory for the Browse file dialog

    # Review defaults
    show_seg_overlay_on_open: bool = True
    show_beat_chart_on_open: bool = True
    default_zoom: float = 1.0

    @classmethod
    def load(cls) -> "AppConfig":
        """Read configuration from CONFIG_PATH if it exists.

        Returns a default AppConfig when the file is absent or cannot be
        parsed, so callers never have to handle a missing-config error path.
        """
        if not CONFIG_PATH.exists():
            return cls()

        try:
            with CONFIG_PATH.open("r", encoding="utf-8") as fh:
                data: dict = json.load(fh)
        except (OSError, json.JSONDecodeError):
            # Corrupted or unreadable file — fall back to defaults.
            return cls()

        # Convert path strings back to Path objects.
        db_path = Path(data["db_path"]) if "db_path" in data else cls.__dataclass_fields__["db_path"].default_factory()  # type: ignore[attr-defined]
        export_dir = Path(data["export_dir"]) if "export_dir" in data else cls.__dataclass_fields__["export_dir"].default_factory()  # type: ignore[attr-defined]
        log_dir = Path(data["log_dir"]) if "log_dir" in data else cls.__dataclass_fields__["log_dir"].default_factory()  # type: ignore[attr-defined]

        return cls(
            db_path=db_path,
            export_dir=export_dir,
            log_dir=log_dir,
            weights_seg=data.get("weights_seg", ""),
            weights_ef=data.get("weights_ef", ""),
            language=data.get("language", "English"),
            theme=data.get("theme", "Dark Gray (Default)"),
            playback_fps=int(data.get("playback_fps", 30)),
            default_export_format=data.get("default_export_format", "DICOM"),
            default_compression=data.get("default_compression", "lossless"),
            include_seg_overlay=bool(data.get("include_seg_overlay", True)),
            include_lvef_overlay=bool(data.get("include_lvef_overlay", True)),
            overlay_mode=data.get("overlay_mode", "contour"),
            default_physician=data.get("default_physician", ""),
            auto_detect_view=bool(data.get("auto_detect_view", True)),
            patient_id_prefix=data.get("patient_id_prefix", ""),
            default_browse_dir=data.get("default_browse_dir", ""),
            show_seg_overlay_on_open=bool(data.get("show_seg_overlay_on_open", True)),
            show_beat_chart_on_open=bool(data.get("show_beat_chart_on_open", True)),
            default_zoom=float(data.get("default_zoom", 1.0)),
        )


def save(config: AppConfig) -> None:
    """Persist *config* to CONFIG_PATH as JSON.

    Creates the parent directory if it does not already exist.
    All Path fields are serialised as strings.
    """
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)

    payload = {
        "db_path": str(config.db_path),
        "export_dir": str(config.export_dir),
        "log_dir": str(config.log_dir),
        "weights_seg": config.weights_seg,
        "weights_ef": config.weights_ef,
        "language": config.language,
        "theme": config.theme,
        "playback_fps": config.playback_fps,
        "default_export_format": config.default_export_format,
        "default_compression": config.default_compression,
        "include_seg_overlay": config.include_seg_overlay,
        "include_lvef_overlay": config.include_lvef_overlay,
        "overlay_mode": config.overlay_mode,
        "default_physician": config.default_physician,
        "auto_detect_view": config.auto_detect_view,
        "patient_id_prefix": config.patient_id_prefix,
        "default_browse_dir": config.default_browse_dir,
        "show_seg_overlay_on_open": config.show_seg_overlay_on_open,
        "show_beat_chart_on_open": config.show_beat_chart_on_open,
        "default_zoom": config.default_zoom,
    }

    with CONFIG_PATH.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)


def resolve_weights(config: AppConfig) -> tuple[str, str]:
    """Return (weights_seg, weights_ef) paths to use for analysis.

    Priority order:
      1. Paths explicitly set in config (user-provided via Settings)
      2. Bundled weights shipped inside the app (weights/ folder)
      3. Empty strings — caller should check and show a warning

    Works in both dev (weights/ next to config.py) and frozen exe
    (_internal/weights/ resolved via sys._MEIPASS).
    """
    def _valid(p: str) -> bool:
        return bool(p) and Path(p).is_file()

    seg = config.weights_seg
    ef  = config.weights_ef

    if _valid(seg) and _valid(ef):
        return seg, ef

    # Locate the bundled weights/ folder
    if getattr(sys, "frozen", False):
        # Frozen exe: PyInstaller puts datas into _MEIPASS/_internal/weights/
        base = Path(sys._MEIPASS) / "weights"
    else:
        # Dev: weights/ lives next to this file
        base = Path(__file__).parent / "weights"

    bundled_seg = base / _SEG_FILENAME
    bundled_ef  = base / _EF_FILENAME

    seg = str(bundled_seg) if bundled_seg.is_file() else ""
    ef  = str(bundled_ef)  if bundled_ef.is_file()  else ""

    return seg, ef


def is_stub(config: AppConfig) -> bool:
    """Return True when the application should run in stub / demo mode.

    Stub mode is active when either weights field is an empty string or when
    the referenced file does not exist on disk.  Both conditions mean that real
    inference cannot be performed.
    """
    def _missing(path_str: str) -> bool:
        return path_str == "" or not Path(path_str).exists()

    return _missing(config.weights_seg) or _missing(config.weights_ef)
