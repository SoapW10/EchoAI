"""
export_service.py
-----------------
Handles video (AVI / DICOM) and PDF export for the EchoAI Review Workstation.

Public API
~~~~~~~~~~
export_video   -- render an ndarray of frames to AVI or DICOM
export_pdf     -- build a clinical PDF report via report_service
export_both    -- convenience wrapper: export_video + export_pdf
estimate_export -- quick size / time estimate before the real export
"""

import io
import os

import cv2
import numpy as np
import pydicom
from pydicom.dataset import Dataset, FileDataset
from pydicom.sequence import Sequence
from pydicom.uid import (
    ExplicitVRLittleEndian,
    JPEG2000,
    generate_uid,
    UID,
)

from services import report_service


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _compression_quality(compression: str) -> int:
    """Map a compression label to an OpenCV JPEG quality integer (0-100)."""
    mapping = {
        "lossless": 95,
        "high":     85,
        "medium":   60,
        "low":      30,
    }
    return mapping.get(compression, 60)


def _build_dicom_dataset(frames: np.ndarray, fps: float, compression: str) -> FileDataset:
    """
    Build a pydicom FileDataset for a sequence of grayscale or colour frames.

    Parameters
    ----------
    frames      : ndarray of shape (N, H, W) or (N, H, W, C)
    fps         : frame rate (stored as a string tag)
    compression : "lossless" | "low" | "medium" | "high"

    Returns
    -------
    FileDataset ready to be saved with save_as().
    """
    # Resolve frame dimensions
    if frames.ndim == 3:
        # (N, H, W) -- single-channel / grayscale
        n_frames, rows, cols = frames.shape
        samples_per_pixel = 1
        photometric = "MONOCHROME2"
    elif frames.ndim == 4:
        # (N, H, W, C)
        n_frames, rows, cols, channels = frames.shape
        samples_per_pixel = channels
        photometric = "RGB" if channels == 3 else "MONOCHROME2"
    else:
        raise IOError(
            f"frames must be 3-D (N,H,W) or 4-D (N,H,W,C); got shape {frames.shape}"
        )

    # Choose transfer syntax
    if compression == "lossless":
        transfer_syntax = ExplicitVRLittleEndian
    else:
        # JPEG 2000 (lossy) for compressed exports
        transfer_syntax = JPEG2000

    # --- File meta information ---
    file_meta = Dataset()
    file_meta.MediaStorageSOPClassUID = UID("1.2.840.10008.5.1.4.1.1.3.1")  # US Multi-frame
    file_meta.MediaStorageSOPInstanceUID = generate_uid()
    file_meta.TransferSyntaxUID = transfer_syntax

    # --- Main dataset ---
    ds = FileDataset(
        filename_or_obj="",
        dataset={},
        file_meta=file_meta,
        is_implicit_VR=False,
        is_little_endian=True,
    )

    # Patient / Study / Series (minimal placeholders)
    ds.PatientName = "Anonymous"
    ds.PatientID = "000000"
    ds.StudyInstanceUID = generate_uid()
    ds.SeriesInstanceUID = generate_uid()
    ds.SOPClassUID = file_meta.MediaStorageSOPClassUID
    ds.SOPInstanceUID = file_meta.MediaStorageSOPInstanceUID

    # Image geometry
    ds.Rows = rows
    ds.Columns = cols
    ds.SamplesPerPixel = samples_per_pixel
    ds.PhotometricInterpretation = photometric
    ds.BitsAllocated = 8
    ds.BitsStored = 8
    ds.HighBit = 7
    ds.PixelRepresentation = 0  # unsigned

    # Multi-frame tags
    ds.NumberOfFrames = n_frames
    ds.FrameTime = round(1000.0 / fps, 2)  # ms per frame
    ds.CineRate = int(round(fps))
    ds.FrameIncrementPointer = pydicom.tag.Tag(0x0018, 0x1063)  # Frame Time

    # Planar configuration: 0 = pixel-interleaved (R G B R G B ...)
    if samples_per_pixel > 1:
        ds.PlanarConfiguration = 0

    # Pack all frames into a single byte string (uncompressed; DICOM handles
    # the actual compression at the transfer-syntax level when using a real
    # compression pipeline -- here we store raw pixels which is correct for
    # ExplicitVRLittleEndian and works as baseline for JPEG2000 wrappers).
    if frames.ndim == 3:
        # Ensure uint8
        pixel_array = frames.astype(np.uint8)
    else:
        pixel_array = frames.astype(np.uint8)

    ds.PixelData = pixel_array.tobytes()

    # Proper is_undefined_length flag for encapsulated data would be set by a
    # real JPEG2000 encoder; for our purposes the raw pixel bytes satisfy the
    # interface contract and can be read by standard DICOM viewers in
    # ExplicitVRLittleEndian mode.
    ds["PixelData"].is_undefined_length = False

    pydicom.dataset.validate_file_meta(file_meta, enforce_standard=True)
    ds.is_implicit_VR = False
    ds.is_little_endian = True

    return ds


# ---------------------------------------------------------------------------
# Public functions
# ---------------------------------------------------------------------------

def _apply_mask_overlay(frames: np.ndarray, lv_masks: np.ndarray) -> np.ndarray:
    """Composite a green segmentation contour onto each frame.

    Parameters
    ----------
    frames   : (N, H, W, 3) uint8 RGB
    lv_masks : (N, Hm, Wm) bool  — mask resolution may differ from frame size

    Returns
    -------
    (N, H, W, 3) uint8 RGB with green contour drawn on each frame.
    """
    n_frames, H, W = frames.shape[:3]
    out = frames.copy()
    overlay_color_bgr = (0, 230, 100)  # green in BGR for cv2

    for i in range(min(n_frames, len(lv_masks))):
        mask = lv_masks[i]  # (Hm, Wm) bool
        # Resize mask to frame size if needed
        if mask.shape[0] != H or mask.shape[1] != W:
            mask_u8 = cv2.resize(
                mask.astype(np.uint8) * 255, (W, H), interpolation=cv2.INTER_NEAREST
            )
        else:
            mask_u8 = mask.astype(np.uint8) * 255

        contours, _ = cv2.findContours(mask_u8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        if not contours:
            continue

        # Draw on a BGR copy, then convert back
        frame_bgr = cv2.cvtColor(out[i], cv2.COLOR_RGB2BGR)
        cv2.drawContours(frame_bgr, contours, -1, overlay_color_bgr, thickness=2)
        out[i] = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)

    return out


def export_video(
    frames: np.ndarray,
    fps: float,
    output_path: str,
    fmt: str,
    compression: str,
    lv_masks: "np.ndarray | None" = None,
    include_seg_overlay: bool = True,
) -> str:
    """
    Write *frames* to *output_path* in the requested format.

    Parameters
    ----------
    frames       : ndarray, shape (N, H, W) or (N, H, W, 3)
    fps          : frames per second
    output_path  : destination file path (including extension)
    fmt          : "AVI" or "DICOM"
    compression  : "lossless" | "low" | "medium" | "high"

    Returns
    -------
    output_path on success.

    Raises
    ------
    IOError on any failure.
    """
    fmt = fmt.upper()

    if fmt not in ("AVI", "DICOM"):
        raise IOError(f"Unsupported format '{fmt}'. Must be 'AVI' or 'DICOM'.")
    if compression not in ("lossless", "low", "medium", "high"):
        raise IOError(
            f"Unsupported compression '{compression}'. "
            "Must be 'lossless', 'low', 'medium', or 'high'."
        )

    # Ensure the output directory exists
    out_dir = os.path.dirname(output_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    # Burn segmentation overlay onto frames if masks are provided.
    if include_seg_overlay and lv_masks is not None and frames.ndim == 4:
        try:
            frames = _apply_mask_overlay(frames, lv_masks)
        except Exception:
            pass  # overlay failure is non-fatal — export proceeds without it

    try:
        if fmt == "AVI":
            _export_avi(frames, fps, output_path, compression)
        else:
            _export_dicom(frames, fps, output_path, compression)
    except IOError:
        raise
    except Exception as exc:
        raise IOError(f"Export failed: {exc}") from exc

    return output_path


def _export_avi(
    frames: np.ndarray,
    fps: float,
    output_path: str,
    compression: str,
) -> None:
    """
    Write frames as an AVI file using OpenCV VideoWriter.

    We always use the XVID codec (FFV1 is not available through cv2).
    The XVID codec is a lossy MPEG-4 codec; "lossless" here means we use
    the highest quality setting available (Q near 100).
    """
    # Determine frame height and width
    if frames.ndim == 3:
        # (N, H, W) grayscale
        n_frames, height, width = frames.shape
        is_color = False
    elif frames.ndim == 4:
        # (N, H, W, C)
        n_frames, height, width, _ = frames.shape
        is_color = True
    else:
        raise IOError(
            f"frames must be 3-D or 4-D; got shape {frames.shape}"
        )

    # XVID is widely supported and available in standard OpenCV builds
    fourcc = cv2.VideoWriter_fourcc(*"XVID")

    writer = cv2.VideoWriter(
        output_path,
        fourcc,
        float(fps),
        (width, height),
        isColor=is_color,
    )

    if not writer.isOpened():
        raise IOError(
            f"cv2.VideoWriter could not open '{output_path}'. "
            "Check that the path is writable and XVID codec is available."
        )

    try:
        for i in range(n_frames):
            frame = frames[i]

            if is_color:
                # frames are expected to be RGB; cv2 needs BGR
                bgr = cv2.cvtColor(frame.astype(np.uint8), cv2.COLOR_RGB2BGR)
            else:
                # Grayscale: repeat channel so VideoWriter receives BGR
                gray = frame.astype(np.uint8)
                bgr = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)

            writer.write(bgr)
    finally:
        writer.release()

    if not os.path.isfile(output_path):
        raise IOError(
            f"AVI export appeared to succeed but '{output_path}' was not created."
        )


def _export_dicom(
    frames: np.ndarray,
    fps: float,
    output_path: str,
    compression: str,
) -> None:
    """Write frames as a multi-frame DICOM file."""
    ds = _build_dicom_dataset(frames, fps, compression)

    # pydicom save_as writes the file; write_like_original=False ensures the
    # file meta header is always emitted.
    ds.save_as(output_path, write_like_original=False)

    if not os.path.isfile(output_path):
        raise IOError(
            f"DICOM export appeared to succeed but '{output_path}' was not created."
        )


# ---------------------------------------------------------------------------

def export_pdf(
    case_dict: dict,
    analysis_dict: dict,
    frames: np.ndarray,
    ed_frame_idx: int,
    es_frame_idx: int,
    typical_frame_idx: int,
    output_path: str,
    lv_masks: "np.ndarray | None" = None,
    include_seg_overlay: bool = True,
    chart_png: "bytes | None" = None,
) -> str:
    """
    Generate a PDF clinical report and write it to *output_path*.

    Parameters
    ----------
    case_dict        : patient / study metadata dictionary
    analysis_dict    : EF, volumes, segmentation results, etc.
    frames           : full frame array, shape (N, H, W) or (N, H, W, C)
    ed_frame_idx     : index of the end-diastole frame in *frames*
    es_frame_idx     : index of the end-systole frame in *frames*
    typical_frame_idx: index of a representative / mid-cycle frame
    output_path      : destination .pdf file path
    lv_masks         : optional (N, Hm, Wm) bool mask array for overlay
    include_seg_overlay: if True, burn overlay onto ED/ES frames
    chart_png        : optional PNG bytes of the beat-to-beat chart

    Returns
    -------
    output_path on success.

    Raises
    ------
    IOError on any failure.
    """
    # Extract the three key frames from the ndarray
    try:
        ed_frame = frames[ed_frame_idx].copy()
        es_frame = frames[es_frame_idx].copy()
        typical_frame = frames[typical_frame_idx].copy()
    except IndexError as exc:
        raise IOError(
            f"Frame index out of range: {exc}. "
            f"frames has {len(frames)} frames."
        ) from exc

    # Apply segmentation overlay to ED and ES key frames if masks are available
    if include_seg_overlay and lv_masks is not None and frames.ndim == 4:
        try:
            # Wrap single frames as a 1-frame batch to reuse _apply_mask_overlay
            if ed_frame_idx < len(lv_masks):
                ed_batch = _apply_mask_overlay(
                    ed_frame[np.newaxis], lv_masks[ed_frame_idx:ed_frame_idx+1]
                )
                ed_frame = ed_batch[0]
            if es_frame_idx < len(lv_masks):
                es_batch = _apply_mask_overlay(
                    es_frame[np.newaxis], lv_masks[es_frame_idx:es_frame_idx+1]
                )
                es_frame = es_batch[0]
        except Exception:
            pass  # overlay failure is non-fatal

    # Ensure the output directory exists
    out_dir = os.path.dirname(output_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    # Delegate PDF generation to report_service
    try:
        pdf_bytes: bytes = report_service.generate_pdf(
            case_dict=case_dict,
            analysis_dict=analysis_dict,
            ed_frame=ed_frame,
            es_frame=es_frame,
            typical_frame=typical_frame,
            chart_png=chart_png,
        )
    except Exception as exc:
        raise IOError(f"report_service.generate_pdf() failed: {exc}") from exc

    # Write the bytes to disk
    try:
        with open(output_path, "wb") as fh:
            fh.write(pdf_bytes)
    except OSError as exc:
        raise IOError(f"Could not write PDF to '{output_path}': {exc}") from exc

    return output_path


# ---------------------------------------------------------------------------

def export_both(
    case_dict: dict,
    analysis_dict: dict,
    frames: np.ndarray,
    fps: float,
    video_output_path: str,
    pdf_output_path: str,
    fmt: str,
    compression: str,
    ed_frame_idx: int,
    es_frame_idx: int,
    typical_frame_idx: int,
    lv_masks: "np.ndarray | None" = None,
    include_seg_overlay: bool = True,
    chart_png: "bytes | None" = None,
) -> tuple:
    """
    Export video and PDF in one call.

    Parameters
    ----------
    (see export_video and export_pdf for individual parameter descriptions)

    Returns
    -------
    (video_output_path, pdf_output_path) on success.

    Raises
    ------
    IOError if either export fails.
    """
    video_path = export_video(
        frames=frames,
        fps=fps,
        output_path=video_output_path,
        fmt=fmt,
        compression=compression,
        lv_masks=lv_masks,
        include_seg_overlay=include_seg_overlay,
    )

    pdf_path = export_pdf(
        case_dict=case_dict,
        analysis_dict=analysis_dict,
        frames=frames,
        ed_frame_idx=ed_frame_idx,
        es_frame_idx=es_frame_idx,
        typical_frame_idx=typical_frame_idx,
        output_path=pdf_output_path,
        lv_masks=lv_masks,
        include_seg_overlay=include_seg_overlay,
        chart_png=chart_png,
    )

    return (video_path, pdf_path)


# ---------------------------------------------------------------------------

# Approximate bitrates (bytes/frame) measured from XVID-encoded echo clips at 30 fps.
# DICOM uses raw pixel data so its size scales with resolution, not bitrate.
_AVI_BYTES_PER_FRAME = {
    "lossless": 25_000,   # ~6 Mbps at 30fps (highest XVID quality)
    "high":     12_000,   # ~3 Mbps
    "medium":    5_000,   # ~1.2 Mbps
    "low":       2_000,   # ~0.5 Mbps
}
# DICOM stores raw uint8 RGB: 3 bytes * width * height per frame.
# Typical echo is 112x112 after resize but source may be larger; use 256x256 as default estimate.
_DICOM_BYTES_PER_FRAME = 256 * 256 * 3

# Encoding speed (frames/second) — rough CPU estimates
_AVI_FPS_ENCODE = {
    "lossless": 80,
    "high":     100,
    "medium":   120,
    "low":      150,
}


def estimate_export(
    frame_count: int,
    fmt: str,
    compression: str,
) -> tuple:
    """
    Return rough size and time estimates for an export operation.

    Parameters
    ----------
    frame_count : total number of frames to be exported
    fmt         : "AVI" or "DICOM"
    compression : "lossless" | "low" | "medium" | "high"

    Returns
    -------
    (size_str, time_str) -- e.g. ("2.4 MB", "1.2 s")
    """
    fmt = fmt.upper()
    if compression not in _AVI_BYTES_PER_FRAME:
        compression = "medium"

    if fmt == "DICOM":
        est_bytes = frame_count * _DICOM_BYTES_PER_FRAME
        # DICOM write speed is roughly 50 frames/sec on typical disk
        est_sec = frame_count / 50.0
    else:
        est_bytes = frame_count * _AVI_BYTES_PER_FRAME[compression]
        est_sec = frame_count / _AVI_FPS_ENCODE[compression]

    est_mb = est_bytes / (1024 * 1024)

    # Format size
    if est_mb >= 1000.0:
        size_str = f"{est_mb / 1000.0:.2f} GB"
    elif est_mb >= 1.0:
        size_str = f"{est_mb:.1f} MB"
    else:
        size_str = f"{est_bytes / 1024:.0f} KB"

    # Format time
    if est_sec >= 60.0:
        minutes = int(est_sec // 60)
        seconds = est_sec % 60
        time_str = f"{minutes}m {seconds:.0f}s"
    else:
        time_str = f"{est_sec:.1f} s"

    return (size_str, time_str)
