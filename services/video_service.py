"""
video_service.py — EchoAI Review Workstation

Handles loading video and DICOM files into numpy arrays for review.
"""

import os
from pathlib import Path

import numpy as np
import cv2

try:
    import pydicom
    _PYDICOM_AVAILABLE = True
except ImportError:
    _PYDICOM_AVAILABLE = False

# All file extensions this service can handle.
SUPPORTED_EXTENSIONS = {
    ".dcm",
    ".avi",
    ".mp4",
    ".mov",
    ".mkv",
    ".wmv",
    ".mpg",
    ".mpeg",
    ".m2v",
    ".ts",
    ".mxf",
}

# Maps extensions to a human-readable label shown in the UI.
_FILE_TYPE_LABELS = {
    ".dcm": "DICOM",
    ".avi": "AVI Video",
    ".mp4": "MP4 Video",
    ".mov": "QuickTime Video",
    ".mkv": "Matroska Video",
    ".wmv": "Windows Media Video",
    ".mpg": "MPEG Video",
    ".mpeg": "MPEG Video",
    ".m2v": "MPEG-2 Video",
    ".ts": "MPEG Transport Stream",
    ".mxf": "MXF Video",
}


def get_file_type(path: str) -> str:
    """Return a human-readable file type string for the given path.

    Examples
    --------
    >>> get_file_type("clip.mp4")
    'MP4 Video'
    >>> get_file_type("echo.dcm")
    'DICOM'
    """
    ext = Path(path).suffix.lower()
    return _FILE_TYPE_LABELS.get(ext, "Unknown")


def get_preview_metadata(path: str) -> dict:
    """Return file metadata WITHOUT loading all frames.

    This is intentionally lightweight — it is called from the import panel
    to give the user a quick summary before they commit to a full load.

    Returns a dict with keys:
        frame_count, width, height, file_type, file_size_mb

    Only the first frame is read (or, for DICOM, only the dataset header).

    Raises
    ------
    FileNotFoundError
        If *path* does not exist on disk.
    ValueError
        If the file cannot be opened or has no readable frames.
    ImportError
        If a .dcm file is provided but pydicom is not installed.
    """
    path = str(path)
    if not os.path.exists(path):
        raise FileNotFoundError(f"File not found: {path}")

    ext = Path(path).suffix.lower()
    file_size_mb = round(os.path.getsize(path) / (1024 * 1024), 3)
    file_type = get_file_type(path)

    if ext == ".dcm":
        if not _PYDICOM_AVAILABLE:
            raise ImportError(
                "pydicom is required to open .dcm files. "
                "Install it with:  pip install pydicom"
            )
        ds = pydicom.dcmread(path, stop_before_pixels=False)

        # Number of frames — DICOM may store it as a string.
        if hasattr(ds, "NumberOfFrames"):
            frame_count = int(ds.NumberOfFrames)
        else:
            # Single-frame DICOM
            frame_count = 1

        rows = int(ds.Rows) if hasattr(ds, "Rows") else 0
        cols = int(ds.Columns) if hasattr(ds, "Columns") else 0

        return {
            "frame_count": frame_count,
            "width": cols,
            "height": rows,
            "file_type": file_type,
            "file_size_mb": file_size_mb,
        }

    # For all regular video formats, open with OpenCV and read the header.
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise ValueError(f"cv2.VideoCapture could not open file: {path}")

    try:
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        if fps <= 0:
            fps = 30.0

        # Read the first frame to confirm the file is actually readable.
        ok, _ = cap.read()
        if not ok:
            raise ValueError(
                f"File opened but no frames could be read: {path}"
            )
    finally:
        cap.release()

    return {
        "frame_count": frame_count,
        "width": width,
        "height": height,
        "fps": fps,
        "file_type": file_type,
        "file_size_mb": file_size_mb,
    }


def load_video(path: str) -> tuple[np.ndarray, float, dict]:
    """Load a video or DICOM file into memory.

    Parameters
    ----------
    path:
        Absolute or relative path to the file. The extension determines
        which reader is used.

    Returns
    -------
    frames : np.ndarray
        Shape ``(N, H, W, 3)``, dtype ``uint8``, channel order **RGB**.
    fps : float
        Frames per second.  For DICOM files without a CineRate tag the
        value defaults to 30.0.
    metadata : dict
        Keys: ``frame_count``, ``width``, ``height``, ``file_type``,
        ``file_size_mb``.

    Raises
    ------
    FileNotFoundError
        If *path* does not exist.
    ValueError
        If the file cannot be opened or contains 0 frames.
    ImportError
        If a .dcm file is provided but pydicom is not installed.
    """
    path = str(path)
    if not os.path.exists(path):
        raise FileNotFoundError(f"File not found: {path}")

    ext = Path(path).suffix.lower()
    file_size_mb = round(os.path.getsize(path) / (1024 * 1024), 3)
    file_type = get_file_type(path)

    if ext == ".dcm":
        frames, fps = _load_dicom(path)
    else:
        frames, fps = _load_opencv(path)

    if frames is None or len(frames) == 0:
        raise ValueError(f"No frames were read from file: {path}")

    n, h, w = frames.shape[:3]
    metadata = {
        "frame_count": n,
        "width": w,
        "height": h,
        "file_type": file_type,
        "file_size_mb": file_size_mb,
    }
    return frames, fps, metadata


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _load_dicom(path: str) -> tuple[np.ndarray, float]:
    """Read a DICOM file and return (frames_rgb, fps).

    Handles both single-frame and multi-frame DICOM.
    Grayscale pixel data is replicated into 3 channels so the output is
    always RGB-shaped (H, W, 3).
    """
    if not _PYDICOM_AVAILABLE:
        raise ImportError(
            "pydicom is required to open .dcm files. "
            "Install it with:  pip install pydicom"
        )

    ds = pydicom.dcmread(path)

    # pixel_array shape is either (H, W) for single-frame or
    # (N, H, W) for multi-frame DICOM.
    try:
        pixel_array = ds.pixel_array
    except Exception as exc:
        raise ValueError(
            f"Could not read pixel data from DICOM file: {path}\n"
            f"pydicom error: {exc}"
        ) from exc

    # Normalise to uint8 so downstream code has a consistent dtype.
    pixel_array = _normalise_to_uint8(pixel_array)

    if pixel_array.ndim == 2:
        # Single-frame, grayscale (H, W) → (1, H, W, 3)
        pixel_array = np.stack([pixel_array] * 3, axis=-1)[np.newaxis]
    elif pixel_array.ndim == 3:
        if hasattr(ds, "NumberOfFrames") and int(ds.NumberOfFrames) > 1:
            # Multi-frame grayscale (N, H, W) → (N, H, W, 3)
            pixel_array = np.stack([pixel_array] * 3, axis=-1)
        else:
            # Single-frame colour (H, W, 3) — some DICOMs store this way.
            # Convert to (1, H, W, 3).
            if pixel_array.shape[-1] == 3:
                pixel_array = pixel_array[np.newaxis]
            else:
                # Treat as multi-frame grayscale with N=first dimension.
                pixel_array = np.stack([pixel_array] * 3, axis=-1)
    elif pixel_array.ndim == 4:
        # Multi-frame colour (N, H, W, 3) — already correct shape.
        pass
    else:
        raise ValueError(
            f"Unexpected pixel_array shape {pixel_array.shape} in: {path}"
        )

    # Frames must be uint8 RGB.
    frames: np.ndarray = pixel_array.astype(np.uint8)

    # FPS: use CineRate tag if present; otherwise default to 30.
    fps = 30.0
    if hasattr(ds, "CineRate"):
        try:
            fps = float(ds.CineRate)
        except (TypeError, ValueError):
            fps = 30.0
    # Some DICOM datasets store frame rate in RecommendedDisplayFrameRate.
    elif hasattr(ds, "RecommendedDisplayFrameRate"):
        try:
            fps = float(ds.RecommendedDisplayFrameRate)
        except (TypeError, ValueError):
            fps = 30.0

    if len(frames) == 0:
        raise ValueError(f"DICOM file has 0 frames: {path}")

    return frames, fps


def _load_opencv(path: str) -> tuple[np.ndarray, float]:
    """Read a regular video file with OpenCV and return (frames_rgb, fps)."""
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise ValueError(f"cv2.VideoCapture could not open file: {path}")

    fps = cap.get(cv2.CAP_PROP_FPS)
    if fps <= 0:
        # Some containers do not report FPS; fall back to 30.
        fps = 30.0

    frame_list = []
    try:
        while True:
            ok, bgr_frame = cap.read()
            if not ok:
                break
            # OpenCV reads in BGR order; convert to RGB for consistency.
            rgb_frame = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
            frame_list.append(rgb_frame)
    finally:
        cap.release()

    if len(frame_list) == 0:
        raise ValueError(
            f"cv2.VideoCapture opened the file but read 0 frames: {path}"
        )

    # Stack into (N, H, W, 3).
    frames = np.stack(frame_list, axis=0)
    return frames, float(fps)


def _normalise_to_uint8(array: np.ndarray) -> np.ndarray:
    """Scale *array* to the 0-255 range and cast to uint8.

    DICOM pixel data can be 12-bit, 16-bit, or even 32-bit integers.
    This function performs a min-max normalisation so that the full dynamic
    range maps to 0-255 without clipping.

    If the array is already uint8 it is returned unchanged (no copy).
    """
    if array.dtype == np.uint8:
        return array

    arr_min = float(array.min())
    arr_max = float(array.max())

    if arr_max == arr_min:
        # Constant image — just return zeros.
        return np.zeros_like(array, dtype=np.uint8)

    normalised = (array.astype(np.float32) - arr_min) / (arr_max - arr_min)
    return (normalised * 255).astype(np.uint8)
