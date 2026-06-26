# EchoAI Review Workstation — Project Review
**Date:** 2026-06-25  
**Project:** EchoAI Review Workstation  
**Stack:** Python · PyQt6 · PyTorch · EchoNet-Dynamic · SQLAlchemy · reportlab · PyInstaller

---

## 1. What We Built — Process Summary

The project went through four distinct phases:

### Phase 1 — Architecture & Design
Started from an Enterprise Medical Device PRD. Designed a full system architecture before writing code: defined the module structure (services, workers, GUI, ORM models), tech stack choices (PyQt6, SQLAlchemy, OpenCV, PyQtGraph, reportlab, EchoNet-Dynamic), and a 25-task production coding plan across 7 phases. This upfront design paid off — the overall structure held up through the entire project.

### Phase 2 — Core App Build
Built the full GUI app iteratively: case browser, import panel, video viewer with zoom/pan, tuning panel, beat chart, EchoNet panel, settings dialog, export/report. The dark-theme QSS stylesheet and signal/slot architecture were established early and stayed stable.

### Phase 3 — Integration & Debugging
The most difficult phase. Key integrations:
- EchoNet real-mode pipeline (DeepLabV3-ResNet50 segmentation + R2Plus1D-18 EF regression)
- Chinese (CJK) i18n with dictionary-based `tr()` and reportlab font registration
- PDF report generation with full translation
- PyInstaller frozen-exe packaging

### Phase 4 — Polish & Distribution
- SVG toolbar icons (inline, no external assets)
- Default browse directory memory
- Bundled model weights for zero-setup distribution
- Missing-weights warning dialog with direct Settings navigation

---

## 2. Errors We Made

### Category A — Environment / Packaging

| Error | What happened | Fix |
|---|---|---|
| PyQt6 + PyTorch DLL crash on Windows | `torch` DLLs not on PATH at import time | `os.add_dll_directory(torch_lib_path)` before any import in `main.py` |
| Frozen exe: `No module named 'unittest'` | `scipy → numpy.testing → unittest` chain not obvious | Never exclude `unittest`; only exclude truly external GUIs (tkinter, wx) |
| Frozen exe: `No module named 'torch.cuda'` | Torch imports cuda internally even on CPU-only builds | Never exclude any `torch.*` submodule |
| `pkg_resources.py2_warn` false error | Stale hidden import from old setuptools | Removed from spec |
| `dist\EchoAI` not empty error | Previous build left folder behind | Always clear `dist\` before rebuilding |
| Hardcoded dev paths in frozen exe | `sys.path.insert` for `.venv` paths baked into source | Made all paths frozen-aware via `sys._MEIPASS` and `getattr(sys, 'frozen', False)` |

### Category B — ML Model Integration

| Error | What happened | Fix |
|---|---|---|
| Wrong tensor input shape | Guessed EchoNet input format instead of reading source | Read EchoNet dataset loader first; shape is `(B, C, T, H, W)` |
| Wrong normalization | Used `/255` instead of ImageNet mean/std | Read EchoNet inference scripts before writing integration code |
| Wrong segmentation threshold | Used `>0.5` instead of `>0` | Read the original EchoNet mask generation code |
| EchoNetDynamic package not needed | Built integration assuming the `echonet` Python package must be imported | `echonet_service.py` reimplements the pipeline directly via torch/torchvision |

### Category C — Data Contract / Signal Bugs

| Error | What happened | Fix |
|---|---|---|
| `per_beat` vs `per_beat_json` mismatch | Service wrote to ORM field `per_beat_json`, GUI read key `per_beat` | Test the handoff immediately after writing; don't wait for the full pipeline |
| Worker results not in log | Worker emitted Qt signals only, nothing to log | Added explicit `logging` calls to `EchoNetWorker` |
| `import_panel.py` docstring corruption | PowerShell BOM/encoding operation stripped one `"` from `"""` | Always use the Edit tool for file edits, not PowerShell string operations |

### Category D — UI / i18n

| Error | What happened | Fix |
|---|---|---|
| PDF report stayed in English | `report_service.py` used hardcoded strings, not `tr()` | Wrapped all strings with `tr()`, added CJK font registration |
| CJK font bold didn't render | reportlab inline `<b>` HTML doesn't work with TTF CJK fonts | Replaced with bold `ParagraphStyle` objects |

---

## 3. Recommendations for Future Projects

### Process

1. **Start with a written architecture doc before any code.** The PRD → architecture → coding plan sequence worked well. A one-page module diagram and data flow description prevents structural rework later.

2. **Use the three-boundary test rule:**
   - Validate the environment before writing code (`check_env.py`)
   - Read 3rd-party source before integrating (never guess input shapes or normalization)
   - Test every inter-module handoff immediately after writing it

3. **Build the frozen exe early, not at the end.** Catching packaging bugs during development is far easier than debugging them just before release.

4. **Separate "what the user configured" from "what the app actually uses."** The `resolve_weights()` pattern — check user config first, fall back to bundled defaults — is a clean model to reuse for any distributable app with optional assets.

### Tools

5. **Use PyInstaller onedir mode** (not onefile) for large apps with model weights. Onefile is convenient but slower to start and harder to debug.

6. **Never put ML submodules in PyInstaller `excludes`.** Only exclude fully external GUI frameworks (tkinter, wx, gi). When in doubt, leave it in.

7. **Use `QSvgRenderer` + inline SVG strings** for toolbar icons — no external asset files, no packaging complexity, scales cleanly on HiDPI.

8. **For CJK PDF output with reportlab:** register the system TTF font (`msyh.ttc`) and use `ParagraphStyle` objects for bold/italic — never inline HTML bold tags with CJK fonts.

### Coding Style

9. **Frozen-exe path pattern** — always write path resolution as:
   ```python
   base = Path(sys._MEIPASS) if getattr(sys, 'frozen', False) else Path(__file__).parent
   ```
   Apply this to any file the app needs to find at runtime (weights, fonts, assets).

10. **Pin all ML package versions explicitly** — e.g. `torch==2.5.1`, `torchvision==0.20.1`. Never let pip pick "latest" for PyTorch; minor versions can break the DLL chain on Windows.

11. **Log at every worker boundary.** Qt signals are invisible to the log file. Add `logger.info()` at the start and end of every background worker, not just on error.

12. **Keep config resolution in one place.** One function that knows about both user-set paths and bundled defaults, callable from anywhere.
