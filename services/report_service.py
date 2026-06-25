"""
report_service.py
-----------------
Generates a PDF clinical report for the EchoAI Review Workstation.

Uses reportlab for PDF generation and PIL for frame image encoding.
"""

import io
from datetime import datetime

import numpy as np
from PIL import Image as PILImage

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
pt = 1.0  # 1 point = 1 reportlab unit
from reportlab.platypus import (
    SimpleDocTemplate,
    Table,
    TableStyle,
    Paragraph,
    Spacer,
    Image,
    HRFlowable,
    PageBreak,
    Frame,
    PageTemplate,
)
from reportlab.platypus.flowables import Flowable
from reportlab.lib.enums import TA_CENTER, TA_LEFT

from i18n import tr


# ---------------------------------------------------------------------------
# CJK font detection and registration (cached across calls in the same session)
# ---------------------------------------------------------------------------
_CJK_FONT_CACHE: "tuple[str, str] | None | bool" = None  # None=not tried, False=failed


def _get_pdf_font_names() -> "tuple[str, str, str]":
    """Return (normal, bold, italic) reportlab font names for the current language.

    If the language produces CJK characters, tries to register a Windows
    system CJK font (Microsoft YaHei, then SimSun/SimHei as fallback).
    Falls back to Helvetica when no CJK font is found or the language is Latin.

    Returns a 3-tuple: (normal_font_name, bold_font_name, italic_font_name).
    """
    global _CJK_FONT_CACHE

    # Detect whether the current language needs CJK glyphs by sampling a
    # translated string that is definitely Chinese when language = 中文.
    sample = tr("EchoAI Review Workstation")
    needs_cjk = any(ord(c) > 0x2E7F for c in sample)

    if not needs_cjk:
        return "Helvetica", "Helvetica-Bold", "Helvetica-Oblique"

    # Already successfully registered — return cached names.
    if isinstance(_CJK_FONT_CACHE, tuple):
        norm, bold = _CJK_FONT_CACHE
        return norm, bold, norm  # no italic variant for CJK; reuse normal

    # Already tried and failed — fall back.
    if _CJK_FONT_CACHE is False:
        return "Helvetica", "Helvetica-Bold", "Helvetica-Oblique"

    # First attempt: try Windows system fonts in preference order.
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    candidates = [
        # (regular_path, bold_path, regular_name, bold_name)
        (
            r"C:\Windows\Fonts\msyh.ttc",
            r"C:\Windows\Fonts\msyhbd.ttc",
            "EchoAI_YaHei",
            "EchoAI_YaHei_Bold",
        ),
        (
            r"C:\Windows\Fonts\simsun.ttc",
            r"C:\Windows\Fonts\simhei.ttf",
            "EchoAI_SimSun",
            "EchoAI_SimHei",
        ),
        (
            r"C:\Windows\Fonts\simhei.ttf",
            r"C:\Windows\Fonts\simhei.ttf",
            "EchoAI_SimHei",
            "EchoAI_SimHei",
        ),
    ]

    for norm_path, bold_path, norm_name, bold_name in candidates:
        try:
            pdfmetrics.registerFont(TTFont(norm_name, norm_path))
            pdfmetrics.registerFont(TTFont(bold_name, bold_path))
            _CJK_FONT_CACHE = (norm_name, bold_name)
            return norm_name, bold_name, norm_name
        except Exception:
            continue

    _CJK_FONT_CACHE = False
    return "Helvetica", "Helvetica-Bold", "Helvetica-Oblique"


# ---------------------------------------------------------------------------
# Helper: convert an ndarray (H, W, 3) RGB uint8 to PNG bytes
# ---------------------------------------------------------------------------
def _ndarray_to_png_bytes(arr: np.ndarray) -> bytes:
    """Convert a NumPy RGB uint8 array to PNG bytes via PIL."""
    img = PILImage.fromarray(arr.astype(np.uint8), mode="RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Helper: wrap PNG bytes in a reportlab Image flowable
# ---------------------------------------------------------------------------
def _png_bytes_to_rl_image(png_bytes: bytes, max_width: float, max_height: float = None) -> Image:
    """
    Create a reportlab Image from raw PNG bytes.
    Scales the image to fit within max_width (and optionally max_height)
    while preserving aspect ratio.
    """
    buf = io.BytesIO(png_bytes)
    pil_img = PILImage.open(buf)
    orig_w, orig_h = pil_img.size

    scale = max_width / orig_w
    new_w = max_width
    new_h = orig_h * scale

    if max_height is not None and new_h > max_height:
        scale = max_height / orig_h
        new_h = max_height
        new_w = orig_w * scale

    buf.seek(0)
    return Image(buf, width=new_w, height=new_h)


# ---------------------------------------------------------------------------
# Footer canvas callback — drawn on every page
# ---------------------------------------------------------------------------
def _make_footer_callback(model_version: str, generated_at: str, font_normal: str):
    """
    Returns a function that reportlab calls for each page to draw the footer.
    font_normal is passed in so it matches the language-selected font.
    """
    def draw_footer(canvas, doc):
        canvas.saveState()
        footer_y = 0.5 * inch
        page_width = letter[0]

        canvas.setFont(font_normal, 7)
        canvas.setFillColor(colors.grey)

        line1 = tr("RESEARCH USE ONLY — Not approved for clinical decision-making")
        line2 = (
            tr("Generated by EchoAI Review Workstation | {generated_at}")
            .replace("{generated_at}", generated_at)
        )
        line3 = (
            tr("Model version: {model_version}")
            .replace("{model_version}", model_version)
        )

        canvas.drawCentredString(page_width / 2, footer_y + 14, line1)
        canvas.drawCentredString(page_width / 2, footer_y + 6, line2)
        canvas.drawCentredString(page_width / 2, footer_y - 2, line3)

        canvas.setStrokeColor(colors.lightgrey)
        canvas.line(0.75 * inch, footer_y + 20, page_width - 0.75 * inch, footer_y + 20)

        canvas.restoreState()

    return draw_footer


# ---------------------------------------------------------------------------
# Main public function
# ---------------------------------------------------------------------------
def generate_pdf(
    case_dict: dict,
    analysis_dict: dict,
    typical_frame: "np.ndarray | None",
    ed_frame: "np.ndarray | None",
    es_frame: "np.ndarray | None",
    chart_png: "bytes | None",
) -> bytes:
    """
    Generate a PDF clinical report for EchoAI Review Workstation.

    Parameters
    ----------
    case_dict : dict
        Keys: case_name, patient_first, patient_last, dob, physician,
              study_date, file_path
    analysis_dict : dict
        Keys: lvef_mean, edv_mean, esv_mean, per_beat (list of dicts with
              keys lvef, edv, esv, ed_frame_idx, es_frame_idx),
              is_stub (bool), is_a4c (bool), model_version (str)
    typical_frame : np.ndarray or None
        (H, W, 3) RGB uint8 representative echo frame
    ed_frame : np.ndarray or None
        End-diastole frame with overlay (H, W, 3) RGB uint8
    es_frame : np.ndarray or None
        End-systole frame with overlay (H, W, 3) RGB uint8
    chart_png : bytes or None
        PNG bytes of the beat-to-beat LVEF chart

    Returns
    -------
    bytes
        PDF file contents as bytes
    """

    # -----------------------------------------------------------------------
    # Resolve font names for the current language
    # -----------------------------------------------------------------------
    font_normal, font_bold, font_italic = _get_pdf_font_names()

    # -----------------------------------------------------------------------
    # Extract values with safe defaults
    # -----------------------------------------------------------------------
    case_name      = case_dict.get("case_name", "N/A")
    patient_first  = case_dict.get("patient_first", "")
    patient_last   = case_dict.get("patient_last", "")
    dob            = case_dict.get("dob", "N/A")
    physician      = case_dict.get("physician", "N/A")
    study_date     = case_dict.get("study_date", "N/A")
    file_path      = case_dict.get("file_path", "N/A")

    lvef_mean      = analysis_dict.get("lvef_mean", float("nan"))
    edv_mean       = analysis_dict.get("edv_mean", float("nan"))
    esv_mean       = analysis_dict.get("esv_mean", float("nan"))
    per_beat       = analysis_dict.get("per_beat", [])
    is_stub        = analysis_dict.get("is_stub", False)
    is_a4c         = analysis_dict.get("is_a4c", True)
    model_version  = analysis_dict.get("model_version", "unknown")

    patient_name   = f"{patient_first} {patient_last}".strip() or "N/A"
    generated_at   = datetime.now().isoformat(timespec="seconds")

    # -----------------------------------------------------------------------
    # Set up the PDF buffer and document
    # -----------------------------------------------------------------------
    buffer = io.BytesIO()

    footer_cb = _make_footer_callback(model_version, generated_at, font_normal)

    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=1.0 * inch,
        title=tr("EchoAI Clinical Analysis Report"),
        author="EchoAI Review Workstation",
    )

    # -----------------------------------------------------------------------
    # Define styles (font names adapt to current language)
    # -----------------------------------------------------------------------
    base_styles = getSampleStyleSheet()

    style_title = ParagraphStyle(
        "ReportTitle",
        parent=base_styles["Normal"],
        fontSize=16,
        fontName=font_bold,
        spaceAfter=4,
        alignment=TA_CENTER,
    )
    style_section_heading = ParagraphStyle(
        "SectionHeading",
        parent=base_styles["Normal"],
        fontSize=13,
        fontName=font_bold,
        spaceBefore=12,
        spaceAfter=6,
    )
    style_body = ParagraphStyle(
        "Body",
        parent=base_styles["Normal"],
        fontSize=9,
        fontName=font_normal,
        leading=13,
    )
    style_body_bold = ParagraphStyle(
        "BodyBold",
        parent=base_styles["Normal"],
        fontSize=9,
        fontName=font_bold,
        leading=13,
    )
    style_italic = ParagraphStyle(
        "Italic",
        parent=base_styles["Normal"],
        fontSize=9,
        fontName=font_italic,
        leading=13,
    )
    style_label = ParagraphStyle(
        "Label",
        parent=base_styles["Normal"],
        fontSize=8,
        fontName=font_bold,
        alignment=TA_CENTER,
        spaceAfter=2,
    )
    style_caption = ParagraphStyle(
        "Caption",
        parent=base_styles["Normal"],
        fontSize=8,
        fontName=font_italic,
        alignment=TA_CENTER,
        spaceAfter=4,
    )
    style_summary = ParagraphStyle(
        "Summary",
        parent=base_styles["Normal"],
        fontSize=11,
        fontName=font_bold,
        spaceBefore=4,
        spaceAfter=4,
    )

    page_width = letter[0] - 1.5 * inch  # 6.5 inches

    # -----------------------------------------------------------------------
    # Build the story (list of flowables)
    # -----------------------------------------------------------------------
    story = []

    # -------------------------------------------------------------------
    # SECTION 1: HEADER
    # -------------------------------------------------------------------
    story.append(
        Paragraph(tr("EchoAI Review Workstation — Clinical Analysis Report"), style_title)
    )
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.darkblue, spaceAfter=8))

    # Two-column info table: left = patient info, right = study info
    # Using style_body_bold for labels avoids <b> inline HTML (which requires
    # font-family registration for CJK fonts to work correctly).
    left_col_data = [
        [Paragraph(tr("Patient Name:"), style_body_bold), Paragraph(patient_name, style_body)],
        [Paragraph(tr("Date of Birth:"), style_body_bold), Paragraph(str(dob), style_body)],
        [Paragraph(tr("Physician:"), style_body_bold), Paragraph(str(physician), style_body)],
    ]
    right_col_data = [
        [Paragraph(tr("Study Date:"), style_body_bold), Paragraph(str(study_date), style_body)],
        [Paragraph(tr("Case ID:"), style_body_bold), Paragraph(str(case_name), style_body)],
        [Paragraph(tr("File:"), style_body_bold), Paragraph(str(file_path), style_body)],
    ]

    col_half = page_width / 2 - 6
    left_table = Table(left_col_data, colWidths=[1.2 * inch, col_half - 1.2 * inch])
    left_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    right_table = Table(right_col_data, colWidths=[1.0 * inch, col_half - 1.0 * inch])
    right_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))

    info_table = Table(
        [[left_table, right_table]],
        colWidths=[page_width / 2, page_width / 2],
    )
    info_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ("BACKGROUND", (0, 0), (-1, -1), colors.Color(0.97, 0.97, 1.0)),
    ]))
    story.append(info_table)
    story.append(Spacer(1, 12))

    # -------------------------------------------------------------------
    # SECTION 2: AI ANALYSIS RESULTS
    # -------------------------------------------------------------------
    story.append(Paragraph(tr("Left Ventricular Analysis"), style_section_heading))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.grey, spaceAfter=6))

    def _fmt(val, decimals=1):
        try:
            return f"{float(val):.{decimals}f}"
        except (TypeError, ValueError):
            return "N/A"

    summary_text = (
        f"LVEF = {_fmt(lvef_mean)}%  |  "
        f"EDV = {_fmt(edv_mean)} mL  |  "
        f"ESV = {_fmt(esv_mean)} mL"
    )
    story.append(Paragraph(summary_text, style_summary))
    story.append(Spacer(1, 6))

    # Per-beat table — use style_body_bold for headers instead of <b> tags
    beat_header = [
        Paragraph(tr("Cycle"), style_body_bold),
        Paragraph(tr("LVEF (%)"), style_body_bold),
        Paragraph(tr("EDV (mL)"), style_body_bold),
        Paragraph(tr("ESV (mL)"), style_body_bold),
        Paragraph(tr("ED Frame"), style_body_bold),
        Paragraph(tr("ES Frame"), style_body_bold),
    ]
    beat_rows = [beat_header]

    if per_beat:
        for i, beat in enumerate(per_beat):
            row = [
                Paragraph(str(i + 1), style_body),
                Paragraph(_fmt(beat.get("lvef")), style_body),
                Paragraph(_fmt(beat.get("edv")), style_body),
                Paragraph(_fmt(beat.get("esv")), style_body),
                Paragraph(str(beat.get("ed_frame_idx", "N/A")), style_body),
                Paragraph(str(beat.get("es_frame_idx", "N/A")), style_body),
            ]
            beat_rows.append(row)
    else:
        beat_rows.append([
            Paragraph("—", style_italic),
            Paragraph("N/A", style_body),
            Paragraph("N/A", style_body),
            Paragraph("N/A", style_body),
            Paragraph("N/A", style_body),
            Paragraph("N/A", style_body),
        ])

    beat_col_widths = [0.55 * inch, 1.0 * inch, 1.0 * inch, 1.0 * inch, 1.0 * inch, 1.0 * inch]
    beat_table = Table(beat_rows, colWidths=beat_col_widths, repeatRows=1)
    beat_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.2, 0.3, 0.6)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.Color(0.95, 0.95, 1.0)]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(beat_table)
    story.append(Spacer(1, 6))

    if is_stub:
        story.append(
            Paragraph(
                tr("Results generated by stub AI (no model weights configured)"),
                style_italic,
            )
        )
    if not is_a4c:
        story.append(
            Paragraph(
                tr("⚠ View classification: Non-A4C view detected"),
                style_italic,
            )
        )

    story.append(Spacer(1, 10))

    # -------------------------------------------------------------------
    # SECTION 3: BEAT-TO-BEAT CHART
    # -------------------------------------------------------------------
    story.append(Paragraph(tr("Beat-to-Beat LVEF Chart"), style_section_heading))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.grey, spaceAfter=6))

    if chart_png is not None:
        chart_img = _png_bytes_to_rl_image(chart_png, max_width=400)
        story.append(chart_img)
    else:
        story.append(Paragraph(tr("Chart not available"), style_italic))

    story.append(Spacer(1, 10))

    # -------------------------------------------------------------------
    # SECTION 4: FRAME SNAPSHOTS
    # -------------------------------------------------------------------
    story.append(Paragraph(tr("Representative Frames"), style_section_heading))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.grey, spaceAfter=6))

    frame_half_width = page_width / 2 - 12

    def _make_frame_cell(arr: "np.ndarray | None", label: str):
        items = [Paragraph(label, style_label)]
        if arr is not None:
            try:
                png_bytes = _ndarray_to_png_bytes(arr)
                img = _png_bytes_to_rl_image(png_bytes, max_width=frame_half_width, max_height=2.5 * inch)
                items.append(img)
            except Exception:
                items.append(Paragraph(tr("Frame not available"), style_italic))
        else:
            items.append(Paragraph(tr("Frame not available"), style_italic))
        return items

    ed_cell = _make_frame_cell(ed_frame, tr("End-Diastole Frame"))
    es_cell = _make_frame_cell(es_frame, tr("End-Systole Frame"))

    side_by_side_table = Table(
        [[ed_cell, es_cell]],
        colWidths=[page_width / 2, page_width / 2],
    )
    side_by_side_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("BOX", (0, 0), (-1, -1), 0.4, colors.lightgrey),
    ]))
    story.append(side_by_side_table)
    story.append(Spacer(1, 10))

    story.append(Paragraph(tr("Representative Echo Frame"), style_label))
    if typical_frame is not None:
        try:
            typical_png = _ndarray_to_png_bytes(typical_frame)
            typical_img = _png_bytes_to_rl_image(
                typical_png, max_width=page_width, max_height=3.0 * inch
            )
            story.append(typical_img)
        except Exception:
            story.append(Paragraph(tr("Frame not available"), style_italic))
    else:
        story.append(Paragraph(tr("Frame not available"), style_italic))

    story.append(Spacer(1, 12))

    # -------------------------------------------------------------------
    # Build the PDF
    # -------------------------------------------------------------------
    doc.build(
        story,
        onFirstPage=footer_cb,
        onLaterPages=footer_cb,
    )

    return buffer.getvalue()
