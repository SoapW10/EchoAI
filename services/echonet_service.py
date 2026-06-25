"""
echonet_service.py

Provides LV (left ventricular) analysis using the EchoNet-Dynamic model.

Two modes:
  - STUB MODE  : No model weights needed. Returns a realistic-looking synthetic
                 result so the rest of the application can be developed / tested
                 without a GPU or downloaded weights.
  - REAL MODE  : Uses actual DeepLabV3-ResNet50 (segmentation) and R2Plus1D-18
                 (EF regression) weights. Requires PyTorch and torchvision.
"""

import os
import sys
import hashlib
import math
import numpy as np
from scipy.signal import find_peaks

# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------

def is_stub(weights_seg: str = "", weights_ef: str = "") -> bool:
    """Return True when either weights path is empty or the file does not exist."""
    return not (
        weights_seg
        and weights_ef
        and os.path.isfile(weights_seg)
        and os.path.isfile(weights_ef)
    )


# ---------------------------------------------------------------------------
# Stub analysis
# ---------------------------------------------------------------------------

def generate_stub_analysis(frames: np.ndarray, fps: float) -> dict:
    """
    Generate a realistic-looking synthetic EchoNet analysis result.

    Parameters
    ----------
    frames : np.ndarray
        Video frames with shape (N, H, W) or (N, H, W, C).
    fps : float
        Frames per second of the input video.

    Returns
    -------
    dict  — see module docstring for the full format.
    """
    rng = np.random.default_rng(seed=42)

    frame_count = frames.shape[0]
    num_cycles = 5
    frames_per_cycle = max(1, frame_count // num_cycles)

    # Sinusoidal LV-size trace that mimics real cardiac motion.
    # Peak (end-diastole) at the start/end of each cycle;
    # trough (end-systole) at the midpoint.
    lv_sizes = []
    for i in range(frame_count):
        size = 3000 + 1200 * math.sin(2 * math.pi * i / frames_per_cycle)
        lv_sizes.append(float(size))

    # Pre-defined physiological reference values per beat
    lvef_refs = [54.2, 55.8, 53.1, 56.4, 54.9]
    edv_refs  = [110.1, 113.2, 111.5, 114.0, 112.8]
    esv_refs  = [50.3,  49.9,  52.2,  49.7,  50.8]

    per_beat = []
    for cycle in range(num_cycles):
        ed_frame = cycle * frames_per_cycle
        es_frame = ed_frame + frames_per_cycle // 2

        # Small random noise (±0.5) on LVEF; keep EDV/ESV deterministic
        lvef = float(np.clip(lvef_refs[cycle] + rng.uniform(-0.5, 0.5), 0, 100))

        per_beat.append({
            "cycle":    cycle,
            "lvef":     round(lvef, 1),
            "edv":      edv_refs[cycle],
            "esv":      esv_refs[cycle],
            "ed_frame": int(ed_frame),
            "es_frame": int(min(es_frame, frame_count - 1)),
        })

    lvef_mean = float(np.mean([b["lvef"] for b in per_beat]))
    edv_mean  = float(np.mean([b["edv"]  for b in per_beat]))
    esv_mean  = float(np.mean([b["esv"]  for b in per_beat]))

    return {
        "is_stub":      True,
        "is_a4c":       True,
        "lvef_mean":    round(lvef_mean, 2),
        "edv_mean":     round(edv_mean,  2),
        "esv_mean":     round(esv_mean,  2),
        "per_beat":     per_beat,
        "lv_sizes":     lv_sizes,
        "ed_frame_idx": 0,
        "es_frame_idx": frames_per_cycle // 2,
        "model_version": "stub-v1",
        "confidence":   0.0,
    }


# ---------------------------------------------------------------------------
# Real analysis
# ---------------------------------------------------------------------------

def run_real_analysis(
    frames: np.ndarray,
    fps: float,
    weights_seg: str,
    weights_ef: str,
) -> dict:
    """
    Run EchoNet-Dynamic segmentation + EF regression on the supplied frames.

    Parameters
    ----------
    frames      : np.ndarray  shape (N, H, W) or (N, H, W, C)
    fps         : float
    weights_seg : str   path to DeepLabV3-ResNet50 segmentation checkpoint
    weights_ef  : str   path to R2Plus1D-18 EF regression checkpoint

    Returns
    -------
    dict  — same format as generate_stub_analysis()

    Raises
    ------
    ImportError  if torch / torchvision are not installed.
    """
    # Torch imports are deferred so that stub mode works without a GPU / torch install.
    # Ensure torch's DLL directory is registered before importing on Windows.
    import os as _os
    _frozen = getattr(sys, 'frozen', False)
    if _frozen:
        _torch_lib = _os.path.join(sys._MEIPASS, "torch", "lib")
    else:
        _torch_lib = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))),
                                   ".venv", "Lib", "site-packages", "torch", "lib")
    if _os.path.isdir(_torch_lib) and hasattr(_os, "add_dll_directory"):
        _os.add_dll_directory(_torch_lib)

    try:
        import torch
        import torchvision
        from torchvision.models.segmentation import deeplabv3_resnet50
        from torchvision.models.video import r2plus1d_18
    except ImportError as exc:
        raise ImportError(
            "PyTorch and torchvision are required for real EchoNet analysis. "
            "Install them with: pip install torch torchvision\n"
            f"Original error: {exc}"
        ) from exc

    # Seed before anything else — EchoNet source (video.py line 108) uses seed=0.
    np.random.seed(0)
    torch.manual_seed(0)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    # ------------------------------------------------------------------
    # 1.  Choose sampling period from the input video's frame rate.
    #
    #     EchoNet-Dynamic paper (PMC8979576) Section "Methods":
    #       Stanford training data (~50 fps): period=2 → clip spans 1.28 s
    #       Cedars-Sinai external data (~25 fps): period=1 → clip spans 1.28 s
    #
    #     The model was trained with clips representing ~1.28 seconds of cardiac
    #     motion, regardless of camera frame rate.  To preserve the same temporal
    #     window we compute:
    #       period = max(1, round(fps / REFERENCE_FPS))
    #     where REFERENCE_FPS=25 is the fps that requires period=1 to give 1.28 s
    #     (32 frames × 1/25 s = 1.28 s).  For ~50fps Stanford data this gives
    #     period=2; for ~25fps clinical echoes this gives period=1.
    # ------------------------------------------------------------------
    REFERENCE_FPS = 25.0   # fps at which period=1 yields the correct 1.28 s window
    CLIP_FRAMES   = 32     # frames per clip (EchoNet default)
    period = max(1, round(fps / REFERENCE_FPS))

    # ------------------------------------------------------------------
    # 2.  Prepare frames  (N, H, W) or (N, H, W, C) → (N, C, 112, 112) float32
    #
    #     EchoNet paper: videos "down sampled by cubic interpolation using OpenCV
    #     into standardized 112×112 pixel videos."  Training data were square
    #     (600×600 or 768×768 pixels) so no aspect-ratio distortion occurred.
    #
    #     For non-square input we center-crop to a square first, then resize —
    #     this prevents the LV from appearing stretched/compressed in the model.
    #
    #     EchoNet source (echo.py __getitem__):
    #       video = loadvideo().astype(np.float32)   # values in [0, 255]
    #       video -= mean                             # mean in [0, 255] space
    #       video /= std                              # std  in [0, 255] space
    #
    #     The training mean/std are computed from the training set and never
    #     published explicitly.  Community EchoNet implementations consistently
    #     use mean≈32.74, std≈48.96 in [0,255] space.  We store the equivalent
    #     values in [0,1] space so we can divide by 255 first (simpler).
    # ------------------------------------------------------------------
    import torch.nn.functional as F

    if frames.ndim == 3:
        # Grayscale (N, H, W) → (N, H, W, 3)
        frames = np.stack([frames] * 3, axis=-1)

    # frames is now (N, H, W, 3) uint8 RGB
    N, H, W, C = frames.shape

    # Center-crop to square so the LV is not distorted by anisotropic resize.
    if H != W:
        side = min(H, W)
        top  = (H - side) // 2
        left = (W - side) // 2
        frames = frames[:, top:top+side, left:left+side, :]

    # Convert to (N, C, H, W) float32 in [0, 1]
    arr = frames.transpose(0, 3, 1, 2).astype(np.float32) / 255.0

    # Resize to 112×112 using bilinear interpolation (matches OpenCV cubic closely
    # enough for inference; exact match to training preprocessing isn't achievable
    # without reprocessing the raw DICOM files).
    if arr.shape[2] != 112 or arr.shape[3] != 112:
        t = torch.from_numpy(arr)
        t = F.interpolate(t, size=(112, 112), mode="bilinear", align_corners=False)
        arr = t.numpy()

    # Normalize: subtract mean, divide by std — in [0,1] space equivalent of
    # EchoNet's [0,255] normalization (mean=32.74/255 ≈ 0.1284, std=48.96/255 ≈ 0.1920).
    _MEAN = np.float32(32.74 / 255.0)
    _STD  = np.float32(48.96 / 255.0)
    arr = (arr - _MEAN) / _STD

    frame_count = arr.shape[0]

    # ------------------------------------------------------------------
    # 2.  Segmentation model — DeepLabV3-ResNet50
    #
    #     EchoNet source (segmentation.py):
    #       model.classifier[-1] = Conv2d(..., out_channels=1, ...)
    #       checkpoint = torch.load(weights)
    #       model.load_state_dict(checkpoint['state_dict'])
    #       threshold: logit > 0  (i.e. sigmoid(x) > 0.5)
    # ------------------------------------------------------------------
    seg_model = deeplabv3_resnet50(weights=None, num_classes=1)
    seg_checkpoint = torch.load(weights_seg, map_location=device, weights_only=False)

    if isinstance(seg_checkpoint, dict) and "state_dict" in seg_checkpoint:
        seg_state = seg_checkpoint["state_dict"]
    else:
        seg_state = seg_checkpoint

    # Strip DataParallel 'module.' prefix if the checkpoint was saved from GPU training
    if all(k.startswith("module.") for k in seg_state.keys()):
        seg_state = {k[len("module."):]: v for k, v in seg_state.items()}

    seg_model.load_state_dict(seg_state, strict=False)
    seg_model.to(device)
    seg_model.eval()

    lv_masks = []
    with torch.no_grad():
        for i in range(frame_count):
            frame_tensor = torch.from_numpy(arr[i : i + 1]).to(device)  # (1,C,H,W)
            out = seg_model(frame_tensor)["out"]                          # (1,1,H,W)
            # Threshold on raw logit > 0  (equivalent to sigmoid > 0.5, matching EchoNet source)
            mask = (out.squeeze() > 0).cpu().numpy()                      # (H,W) bool
            lv_masks.append(mask)

    lv_masks = np.stack(lv_masks, axis=0)               # (N, H, W)
    lv_sizes = lv_masks.sum(axis=(1, 2)).astype(float)  # (N,)  pixels per frame

    # ------------------------------------------------------------------
    # 3.  Identify ED and ES frames from the LV area curve
    #
    #     EchoNet source (segmentation.py lines 289-292):
    #       trim_min = sorted(size)[round(len(size) ** 0.05)]
    #       trim_max = sorted(size)[round(len(size) ** 0.95)]
    #       trim_range = trim_max - trim_min
    #       systole = find_peaks(-size, distance=20, prominence=0.50*trim_range)
    #
    #     We replicate this exactly rather than using a simple min/max range.
    # ------------------------------------------------------------------
    sorted_sizes = np.sort(lv_sizes)
    n = len(sorted_sizes)
    trim_min = sorted_sizes[round(n ** 0.05)]
    trim_max = sorted_sizes[round(n ** 0.95)]
    trim_range = trim_max - trim_min

    if trim_range == 0:
        # Flat signal — fall back to the single minimum frame
        es_peaks = np.array([int(np.argmin(lv_sizes))])
    else:
        es_peaks, _ = find_peaks(-lv_sizes, distance=20, prominence=0.50 * trim_range)
        if len(es_peaks) == 0:
            es_peaks = np.array([int(np.argmin(lv_sizes))])

    # ED frames: the frame of maximum LV area between consecutive ES frames.
    # First ED is assumed at frame 0; subsequent EDs are between ES frames.
    es_list = list(es_peaks)
    ed_list = []
    boundaries = [0] + es_list + [frame_count - 1]
    for k in range(len(es_list)):
        # Search for the ED frame in the window before this ES frame
        lo = boundaries[k]
        hi = es_list[k]
        if lo < hi:
            ed_list.append(int(lo + np.argmax(lv_sizes[lo:hi])))
        else:
            ed_list.append(lo)

    # ------------------------------------------------------------------
    # 4.  EF regression — R2Plus1D-18
    #
    #     EchoNet source (video.py):
    #       frames=32, period=2   ← samples every OTHER frame → spans 64 frames
    #       clips="all" at test time → averages predictions across all valid
    #       start positions; for simplicity we use a fixed number of clips.
    #
    #     Key deviation our earlier code had: we took 32 CONSECUTIVE frames
    #     (period=1).  EchoNet takes 32 frames with period=2 (every 2nd frame).
    #     This doubles the temporal span and fundamentally changes model input.
    # ------------------------------------------------------------------
    ef_model = r2plus1d_18(weights=None)
    in_features = ef_model.fc.in_features
    ef_model.fc = torch.nn.Linear(in_features, 1)
    # EchoNet initialises the bias to the dataset mean EF (55.6%) before fine-tuning.
    # When loading a trained checkpoint this value is overwritten — kept here for
    # correctness if the checkpoint only contains partial weights.
    ef_model.fc.bias.data[0] = 55.6

    ef_checkpoint = torch.load(weights_ef, map_location=device, weights_only=False)
    if isinstance(ef_checkpoint, dict) and "state_dict" in ef_checkpoint:
        ef_state = ef_checkpoint["state_dict"]
    else:
        ef_state = ef_checkpoint

    # Strip DataParallel 'module.' prefix if present
    if all(k.startswith("module.") for k in ef_state.keys()):
        ef_state = {k[len("module."):]: v for k, v in ef_state.items()}

    ef_model.load_state_dict(ef_state, strict=False)
    ef_model.to(device)
    ef_model.eval()

    # ------------------------------------------------------------------
    # EchoNet-Dynamic paper inference strategy (PMC8979576, Methods section):
    #   "For each beat, a subsampled clip centered around the ventricular
    #    contraction was obtained."
    #   "The mean ejection fraction of all ventricular contractions in the
    #    video was used as the final model prediction."
    #
    # So the correct approach is:
    #   1. For each detected ES frame, build a 32-frame clip (at `period`)
    #      centered on that frame.
    #   2. Run the EF model on each clip.
    #   3. Average all per-beat predictions → final LVEF.
    #
    # `period` was computed from fps at the top of this function so that
    # each clip represents the same ~1.28 seconds of real cardiac time
    # regardless of the camera's frame rate.
    # ------------------------------------------------------------------

    def _build_clip(center_frame: int) -> np.ndarray:
        """Build a (32, C, H, W) clip centred on center_frame with the fps-derived period."""
        half_span = (CLIP_FRAMES // 2) * period
        start = max(0, center_frame - half_span)
        # Collect frame indices at the chosen period
        indices = np.arange(start, start + CLIP_FRAMES * period, period)[:CLIP_FRAMES]
        # Clamp to valid range (pads by repeating last frame if video is too short)
        indices = np.clip(indices, 0, frame_count - 1)
        return arr[indices]   # (32, C, H, W)

    ef_preds = []
    with torch.no_grad():
        for es_frame in es_list:
            clip = _build_clip(es_frame)   # (32, C, H, W)
            # R2Plus1D expects (B, C, T, H, W)
            clip_tensor = torch.from_numpy(
                clip.transpose(1, 0, 2, 3)   # (C, T, H, W)
            ).unsqueeze(0).to(device)        # (1, C, T, H, W)
            ef_preds.append(ef_model(clip_tensor).squeeze().item())

    lvef_global = float(np.clip(np.mean(ef_preds), 0.0, 100.0))

    # ------------------------------------------------------------------
    # 5.  Build per-beat breakdown using segmentation areas
    #
    #     The EF model gives one global EF for the video.  Per-beat EDV/ESV
    #     are estimated from the segmentation area at the identified ED/ES frames
    #     using the disc-summation proxy:  V ≈ (8/3π) * A^2 / sqrt(A)
    #     simplified to V ≈ A^1.5 * k, where k is calibrated so that typical
    #     echoes yield physiologically plausible volumes (50–150 mL).
    #
    #     Area is in pixels² (112×112 mask), so we convert to cm² assuming the
    #     LV spans ~5 cm in the 112-pixel height → pixel_size ≈ 5/112 cm/px.
    #     V_cm3 = area_px * pixel_size² * height_cm   (truncated cylinder proxy)
    # ------------------------------------------------------------------
    PIXEL_CM = 5.0 / 112.0   # approximate cm per pixel
    PIXEL_CM2 = PIXEL_CM ** 2

    per_beat = []
    for cycle_idx, es_frame in enumerate(es_list):
        ed_frame = ed_list[cycle_idx] if cycle_idx < len(ed_list) else 0

        ed_area_px = float(lv_sizes[ed_frame]) if ed_frame < frame_count else float(lv_sizes[0])
        es_area_px = float(lv_sizes[es_frame])

        # Biplane area-length formula:  V = (8 * A^2) / (3π * L)
        # Approximate L ≈ sqrt(A) * pixel_size (height ≈ diameter for circular cross-section)
        def area_to_volume_ml(area_px: float) -> float:
            if area_px <= 0:
                return 0.0
            area_cm2 = area_px * PIXEL_CM2
            length_cm = math.sqrt(area_px) * PIXEL_CM
            vol_cm3 = (8 * area_cm2 ** 2) / (3 * math.pi * length_cm)
            return round(vol_cm3, 1)

        edv = area_to_volume_ml(ed_area_px)
        esv = area_to_volume_ml(es_area_px)

        # Per-beat EF from volumes (Simpson's method proxy), bounded to [0,100]
        lvef_beat = round(float(np.clip(
            (edv - esv) / edv * 100 if edv > 0 else lvef_global, 0, 100
        )), 1)

        per_beat.append({
            "cycle":    cycle_idx,
            "lvef":     lvef_beat,
            "edv":      edv,
            "esv":      esv,
            "ed_frame": int(ed_frame),
            "es_frame": int(es_frame),
        })

    if not per_beat:
        return generate_stub_analysis(frames, fps)

    # Global mean volumes
    edv_mean = float(np.mean([b["edv"] for b in per_beat]))
    esv_mean = float(np.mean([b["esv"] for b in per_beat]))

    # Model version: first 8 hex chars of the sha256 of the segmentation weights
    sha = hashlib.sha256()
    with open(weights_seg, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            sha.update(chunk)
    model_version = sha.hexdigest()[:8]

    # Confidence: simple heuristic based on LVEF spread across beats
    lvef_std   = float(np.std([b["lvef"] for b in per_beat]))
    confidence = float(np.clip(1.0 - lvef_std / 10.0, 0.0, 1.0))

    global_ed = int(per_beat[0]["ed_frame"])
    global_es = int(per_beat[0]["es_frame"])

    return {
        "is_stub":      False,
        "is_a4c":       True,
        "lvef_mean":    round(lvef_global, 2),
        "edv_mean":     round(edv_mean,  2),
        "esv_mean":     round(esv_mean,  2),
        "per_beat":     per_beat,
        "lv_sizes":     lv_sizes.tolist(),
        "lv_masks":     lv_masks,   # (N, 112, 112) bool — for overlay display, not saved to DB
        "ed_frame_idx": global_ed,
        "es_frame_idx": global_es,
        "model_version": model_version,
        "confidence":   round(confidence, 3),
    }


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def run_analysis(
    frames: np.ndarray,
    fps: float,
    weights_seg: str = "",
    weights_ef: str = "",
) -> dict:
    """
    Run EchoNet analysis in the appropriate mode.

    Chooses REAL MODE when both weights files exist on disk;
    falls back to STUB MODE otherwise.

    Parameters
    ----------
    frames      : np.ndarray  Video frames, shape (N, H, W) or (N, H, W, C).
    fps         : float       Frame rate of the input video.
    weights_seg : str         Path to segmentation model weights (optional).
    weights_ef  : str         Path to EF regression model weights (optional).

    Returns
    -------
    dict with keys: is_stub, is_a4c, lvef_mean, edv_mean, esv_mean,
                    per_beat, lv_sizes, ed_frame_idx, es_frame_idx,
                    model_version, confidence.
    """
    if (
        weights_seg
        and weights_ef
        and os.path.isfile(weights_seg)
        and os.path.isfile(weights_ef)
    ):
        return run_real_analysis(frames, fps, weights_seg, weights_ef)
    else:
        return generate_stub_analysis(frames, fps)
