"""
test_real_echonet.py
--------------------
Quick boundary test: load a real AVI, run real EchoNet analysis, print results.
Run with: .venv\Scripts\python.exe test_real_echonet.py
"""

import sys
import os
import time

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Register torch DLLs before any torch import (Windows requirement)
_torch_lib = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          ".venv", "Lib", "site-packages", "torch", "lib")
if os.path.isdir(_torch_lib) and hasattr(os, "add_dll_directory"):
    os.add_dll_directory(_torch_lib)

import numpy as np
import cv2

WEIGHTS_SEG = r"C:\Users\zwang12\test\Echo\EchoNetDynamic\deeplabv3_resnet50_random.pt"
WEIGHTS_EF  = r"C:\Users\zwang12\test\Echo\EchoNetDynamic\r2plus1d_18_32_2_pretrained.pt"
TEST_VIDEO  = r"C:\Users\zwang12\test\Echo\EchoAI\Debug\TestData\Case_0027_0X1A05DFFFCAFB253B_20260623.avi"

def load_frames(path):
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    frames = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    cap.release()
    return np.stack(frames), fps

print("=" * 60)
print("EchoNet Real-Mode Pipeline Test")
print("=" * 60)

# --- Check weights exist ---
for label, path in [("Seg weights", WEIGHTS_SEG), ("EF weights", WEIGHTS_EF)]:
    size_mb = os.path.getsize(path) / 1e6
    print(f"  {label}: {os.path.basename(path)} ({size_mb:.1f} MB) — OK")

# --- Load video ---
print(f"\nLoading: {os.path.basename(TEST_VIDEO)}")
frames, fps = load_frames(TEST_VIDEO)
print(f"  Frames: {frames.shape[0]}  Size: {frames.shape[1]}x{frames.shape[2]}  FPS: {fps:.1f}")

# --- Run real analysis ---
print("\nRunning real EchoNet analysis (CPU)...")
from services.echonet_service import run_real_analysis

t0 = time.time()
result = run_real_analysis(frames, fps, WEIGHTS_SEG, WEIGHTS_EF)
elapsed = time.time() - t0

# --- Print results ---
print(f"\nCompleted in {elapsed:.1f}s")
print(f"  is_stub:       {result['is_stub']}")
print(f"  is_a4c:        {result['is_a4c']}")
print(f"  model_version: {result['model_version']}")
print(f"  confidence:    {result['confidence']}")
print(f"  lvef_mean:     {result['lvef_mean']:.1f}%")
print(f"  edv_mean:      {result['edv_mean']:.1f} mL")
print(f"  esv_mean:      {result['esv_mean']:.1f} mL")
print(f"  ed_frame_idx:  {result['ed_frame_idx']}")
print(f"  es_frame_idx:  {result['es_frame_idx']}")
print(f"  lv_masks:      shape {result['lv_masks'].shape}  dtype {result['lv_masks'].dtype}")
print(f"\nPer-beat breakdown ({len(result['per_beat'])} beats):")
print(f"  {'Cycle':>5}  {'LVEF%':>7}  {'EDV mL':>7}  {'ESV mL':>7}  {'ED':>5}  {'ES':>5}")
for b in result['per_beat']:
    print(f"  {b['cycle']+1:>5}  {b['lvef']:>7.1f}  {b['edv']:>7.1f}  {b['esv']:>7.1f}  {b['ed_frame']:>5}  {b['es_frame']:>5}")

print("\nPASS — real-mode pipeline completed without error.")
