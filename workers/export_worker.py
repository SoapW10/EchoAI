from PyQt6.QtCore import QThread, pyqtSignal
from services import export_service
import time


class ExportWorker(QThread):
    progress = pyqtSignal(int)
    finished = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, export_params: dict, parent=None):
        super().__init__(parent)
        self.export_params = export_params

    def run(self):
        try:
            mode = self.export_params.get("mode")
            case_dict = self.export_params.get("case_dict")
            analysis_dict = self.export_params.get("analysis_dict")
            frames = self.export_params.get("frames")
            fps = self.export_params.get("fps")
            lv_masks = self.export_params.get("lv_masks")
            video_output_path = self.export_params.get("video_output_path")
            pdf_output_path = self.export_params.get("pdf_output_path")
            fmt = self.export_params.get("fmt")
            compression = self.export_params.get("compression")
            ed_frame_idx = self.export_params.get("ed_frame_idx")
            es_frame_idx = self.export_params.get("es_frame_idx")
            typical_frame_idx = self.export_params.get("typical_frame_idx")
            include_seg_overlay = self.export_params.get("include_seg_overlay", True)
            chart_png = self.export_params.get("chart_png")

            if mode == "video":
                if self.isInterruptionRequested():
                    return

                self.progress.emit(10)

                if self.isInterruptionRequested():
                    return

                export_service.export_video(
                    frames=frames,
                    fps=fps,
                    output_path=video_output_path,
                    fmt=fmt,
                    compression=compression,
                    lv_masks=lv_masks,
                    include_seg_overlay=include_seg_overlay,
                )

                if self.isInterruptionRequested():
                    return

                self.progress.emit(50)

                if self.isInterruptionRequested():
                    return

                self.progress.emit(100)
                self.finished.emit(video_output_path)

            elif mode == "pdf":
                if self.isInterruptionRequested():
                    return

                export_service.export_pdf(
                    case_dict=case_dict,
                    analysis_dict=analysis_dict,
                    frames=frames,
                    output_path=pdf_output_path,
                    ed_frame_idx=ed_frame_idx,
                    es_frame_idx=es_frame_idx,
                    typical_frame_idx=typical_frame_idx,
                    lv_masks=lv_masks,
                    include_seg_overlay=include_seg_overlay,
                    chart_png=chart_png,
                )

                if self.isInterruptionRequested():
                    return

                self.finished.emit(pdf_output_path)

            elif mode == "both":
                if self.isInterruptionRequested():
                    return

                self.progress.emit(10)

                export_service.export_both(
                    case_dict=case_dict,
                    analysis_dict=analysis_dict,
                    frames=frames,
                    fps=fps,
                    video_output_path=video_output_path,
                    pdf_output_path=pdf_output_path,
                    fmt=fmt,
                    compression=compression,
                    ed_frame_idx=ed_frame_idx,
                    es_frame_idx=es_frame_idx,
                    typical_frame_idx=typical_frame_idx,
                    lv_masks=lv_masks,
                    include_seg_overlay=include_seg_overlay,
                    chart_png=chart_png,
                )

                if self.isInterruptionRequested():
                    return

                self.progress.emit(50)

                if self.isInterruptionRequested():
                    return

                self.progress.emit(100)
                self.finished.emit(pdf_output_path)

        except Exception as e:
            self.error.emit(str(e))

    def cancel(self):
        self.requestInterruption()
