import logging
import time

import numpy as np
from PyQt6.QtCore import QThread, pyqtSignal

from services import echonet_service, case_service

logger = logging.getLogger(__name__)


class EchoNetWorker(QThread):
    """Background worker that runs EchoNet analysis on a set of echo frames.

    Emits progress updates so the UI can show a progress bar, then emits
    the final result dict (or an error string) when finished.
    """

    progress = pyqtSignal(int)
    result = pyqtSignal(dict)
    error = pyqtSignal(str)

    def __init__(
        self,
        case_id: str,
        frames: np.ndarray,
        fps: float,
        weights_seg: str = "",
        weights_ef: str = "",
        parent=None,
    ):
        super().__init__(parent)
        self.case_id = case_id
        self.frames = frames
        self.fps = fps
        self.weights_seg = weights_seg
        self.weights_ef = weights_ef

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------

    def is_stub(self) -> bool:
        """Return True when echonet_service is running in stub (demo) mode."""
        return echonet_service.is_stub(self.weights_seg, self.weights_ef)

    # ------------------------------------------------------------------
    # QThread entry point
    # ------------------------------------------------------------------

    def run(self) -> None:
        """Execute the analysis pipeline on the worker thread."""
        mode = "stub" if self.is_stub() else "real"
        logger.info(f"EchoNet analysis started (mode={mode}, frames={len(self.frames)}, fps={self.fps})")
        try:
            if self.is_stub():
                self._run_stub()
            else:
                self._run_real()
        except Exception as exc:
            logger.error(f"EchoNet analysis failed: {exc}", exc_info=True)
            self.error.emit(str(exc))

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _run_real(self) -> None:
        """Run the real EchoNet model and save the result."""
        self.progress.emit(10)

        result_dict = echonet_service.run_analysis(
            self.frames, self.fps, self.weights_seg, self.weights_ef
        )

        self.progress.emit(80)

        case_service.save_analysis(self.case_id, result_dict)

        self.progress.emit(100)
        logger.info(
            f"EchoNet real analysis complete — "
            f"lvef={result_dict.get('lvef_mean')}% "
            f"edv={result_dict.get('edv_mean')}mL "
            f"esv={result_dict.get('esv_mean')}mL "
            f"beats={len(result_dict.get('per_beat', []))} "
            f"model={result_dict.get('model_version')} "
            f"confidence={result_dict.get('confidence')}"
        )
        self.result.emit(result_dict)

    def _run_stub(self) -> None:
        """Simulate analysis progress so the UI progress bar is visible."""
        stub_steps = [10, 30, 50, 70, 90]
        for step in stub_steps:
            self.progress.emit(step)
            time.sleep(0.3)

        # Actually call the stub service so we get a real result dict back.
        result_dict = echonet_service.run_analysis(
            self.frames, self.fps, self.weights_seg, self.weights_ef
        )

        case_service.save_analysis(self.case_id, result_dict)

        self.progress.emit(100)
        self.result.emit(result_dict)
