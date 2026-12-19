# -*- coding: utf-8 -*-
"""
Native OOXML Word (.docx) builder and post-processor using python-docx.
Supports exact paper sizes, margins, font standardization, TCVN3/VNI repair,
proportional OCR layout reconstruction, and exact visual scan insertion.
"""

import io
from typing import Dict, List, Optional

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Mm, Pt
from PIL import Image

from core.font_fixer import repair_run_text
from core.ocr_engine import TextBlock
from core.paper_presets import resolve_margins_mm, resolve_paper_dimensions_mm

_ALIGN_MAP = {
    "left": WD_ALIGN_PARAGRAPH.LEFT,
    "center": WD_ALIGN_PARAGRAPH.CENTER,
    "right": WD_ALIGN_PARAGRAPH.RIGHT,
    "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
}


def _set_run_font(run, font_name: str, font_pt: Optional[float] = None, bold: Optional[bool] = None):
    run.font.name = font_name
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), font_name)
    rFonts.set(qn("w:hAnsi"), font_name)
    rFonts.set(qn("w:cs"), font_name)
    rFonts.set(qn("w:eastAsia"), font_name)
    if font_pt is not None:
        run.font.size = Pt(font_pt)
    if bold is not None:
        run.bold = bold


def _apply_section_geometry(
    section,
    width_mm: float,
    height_mm: float,
    top_mm: float,
    bottom_mm: float,
    left_mm: float,
    right_mm: float,
):
    section.orientation = WD_ORIENT.LANDSCAPE if width_mm > height_mm else WD_ORIENT.PORTRAIT
    section.page_width = Mm(width_mm)
    section.page_height = Mm(height_mm)
    section.top_margin = Mm(top_mm)
    section.bottom_margin = Mm(bottom_mm)
    section.left_margin = Mm(left_mm)
    section.right_margin = Mm(right_mm)


def _set_table_borders(table, color: str = "444444", sz: str = "4"):
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:right w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideV w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def _set_cell_margins(cell, top_dxa: int = 80, bottom_dxa: int = 80, left_dxa: int = 110, right_dxa: int = 110):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        f'<w:top w:w="{top_dxa}" w:type="dxa"/>'
        f'<w:left w:w="{left_dxa}" w:type="dxa"/>'
        f'<w:bottom w:w="{bottom_dxa}" w:type="dxa"/>'
        f'<w:right w:w="{right_dxa}" w:type="dxa"/>'
        f"</w:tcMar>"
    )
    tcPr.append(tcMar)


def build_docx_from_ocr_pages(
    pages_blocks: List[List[TextBlock]],
    pages_source_mm: List[tuple],
    output_path: str,
    options: Dict,
):
    """
    Build a native .docx from OCR-analyzed pages with proportional font sizes,
    alignment, table reconstruction, and exact paper/margin settings.
    """
    doc = Document()
    font_name = options.get("font_family", "Times New Roman")
    force_font_pt = float(options.get("force_font_pt", 0) or 0)
    line_spacing = float(options.get("line_spacing", 1.15) or 1.15)
    paper_key = options.get("paper_size", "a4")
    orientation = options.get("orientation", "auto")
    custom_w = float(options.get("custom_w_mm", 210.0) or 210.0)
    custom_h = float(options.get("custom_h_mm", 297.0) or 297.0)
    margin_key = options.get("margin_preset", "nd30")
    top_m, bot_m, left_m, right_m = resolve_margins_mm(
        margin_key,
        options.get("margin_top", 20.0),
        options.get("margin_bottom", 20.0),
        options.get("margin_left", 30.0),
        options.get("margin_right", 15.0),
    )

    # Set default Normal style font
    normal_style = doc.styles["Normal"]
    normal_style.font.name = font_name
    normal_style.font.size = Pt(force_font_pt if force_font_pt > 0 else 13.0)

    for page_idx, blocks in enumerate(pages_blocks):
        src_w, src_h = pages_source_mm[page_idx] if page_idx < len(pages_source_mm) else (210.0, 297.0)
        w_mm, h_mm, _ = resolve_paper_dimensions_mm(paper_key, orientation, custom_w, custom_h, src_w, src_h)

        if page_idx == 0:
            section = doc.sections[0]
        else:
            section = doc.add_section()

        _apply_section_geometry(section, w_mm, h_mm, top_m, bot_m, left_m, right_m)
        usable_w_mm = max(40.0, w_mm - left_m - right_m)

        prev_y_bottom: Optional[int] = None
        for blk in blocks:
            if blk.kind == "table" and blk.rows:
                n_rows = len(blk.rows)
                n_cols = max(len(r) for r in blk.rows)
                tbl = doc.add_table(rows=n_rows, cols=n_cols)
                tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                tbl.autofit = False
                _set_table_borders(tbl)

                ratios = blk.col_widths_ratio
                if len(ratios) != n_cols or sum(ratios) <= 0:
                    ratios = [1.0 / n_cols] * n_cols
                total_r = sum(ratios)
                col_mms = [usable_w_mm * (r / total_r) for r in ratios]

                for r_i, row_vals in enumerate(blk.rows):
                    row = tbl.rows[r_i]
                    for c_i in range(n_cols):
                        cell = row.cells[c_i]
                        cell.width = Mm(col_mms[c_i])
                        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                        _set_cell_margins(cell)
                        txt = row_vals[c_i] if c_i < len(row_vals) else ""
                        p = cell.paragraphs[0]
                        p.paragraph_format.space_before = Pt(1)
                        p.paragraph_format.space_after = Pt(1)
                        run = p.add_run(txt)
                        cell_pt = force_font_pt if force_font_pt > 0 else max(10.0, min(13.0, blk.font_pt))
                        _set_run_font(run, font_name, font_pt=cell_pt, bold=(r_i == 0))

                # Small spacing after table
                spacer = doc.add_paragraph()
                spacer.paragraph_format.space_before = Pt(0)
                spacer.paragraph_format.space_after = Pt(4)
                prev_y_bottom = blk.y_bottom
                continue

            # Paragraph block
            text = " ".join(ln.text for ln in blk.lines).strip()
            if not text:
                continue

            p = doc.add_paragraph()
            p.alignment = _ALIGN_MAP.get(blk.alignment, WD_ALIGN_PARAGRAPH.LEFT)
            p.paragraph_format.line_spacing = line_spacing
            p.paragraph_format.space_after = Pt(4)

            if prev_y_bottom is not None and blk.y_top - prev_y_bottom > 45:
                p.paragraph_format.space_before = Pt(6)
            else:
                p.paragraph_format.space_before = Pt(0)

            if blk.indent_ratio > 0:
                p.paragraph_format.first_line_indent = Mm(min(25.0, usable_w_mm * blk.indent_ratio))

            pt_size = force_font_pt if force_font_pt > 0 else blk.font_pt
            if blk.is_heading and force_font_pt > 0:
                pt_size = force_font_pt + 1.0

            run = p.add_run(text)
            _set_run_font(run, font_name, font_pt=pt_size, bold=blk.is_bold)
            prev_y_bottom = blk.y_bottom

    doc.save(output_path)


def build_visual_exact_docx(
    cleaned_images: List[Image.Image],
    pages_source_mm: List[tuple],
    output_path: str,
    options: Dict,
):
    """
    Build a 100% visually identical Word document where each cleaned page image
    is placed cleanly scaled inside the requested paper size & margins.
    """
    doc = Document()
    paper_key = options.get("paper_size", "auto")
    orientation = options.get("orientation", "auto")
    custom_w = float(options.get("custom_w_mm", 210.0) or 210.0)
    custom_h = float(options.get("custom_h_mm", 297.0) or 297.0)
    margin_key = options.get("margin_preset", "narrow")
    top_m, bot_m, left_m, right_m = resolve_margins_mm(
        margin_key,
        options.get("margin_top", 10.0),
        options.get("margin_bottom", 10.0),
        options.get("margin_left", 10.0),
        options.get("margin_right", 10.0),
    )

    for idx, img in enumerate(cleaned_images):
        src_w, src_h = pages_source_mm[idx] if idx < len(pages_source_mm) else (210.0, 297.0)
        w_mm, h_mm, _ = resolve_paper_dimensions_mm(paper_key, orientation, custom_w, custom_h, src_w, src_h)

        section = doc.sections[0] if idx == 0 else doc.add_section()
        _apply_section_geometry(section, w_mm, h_mm, top_m, bot_m, left_m, right_m)

        usable_w = max(30.0, w_mm - left_m - right_m)
        usable_h = max(30.0, h_mm - top_m - bot_m - 2.0)

        img_w, img_h = img.size
        aspect = img_w / float(max(1, img_h))
        if usable_w / usable_h > aspect:
            target_h = usable_h
            target_w = target_h * aspect
        else:
            target_w = usable_w
            target_h = target_w / aspect

        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="PNG", optimize=True)
        buf.seek(0)

        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        run = p.add_run()
        run.add_picture(buf, width=Mm(target_w), height=Mm(target_h))

    doc.save(output_path)


def postprocess_docx(docx_path: str, options: Dict):
    """
    Post-process a pdf2docx-generated Word file:
    - Apply user-selected paper size / margins (if not 'auto'/'original')
    - Repair legacy TCVN3 / VNI-Windows encodings
    - Optionally normalize font family to Times New Roman (or chosen font)
    """
    doc = Document(docx_path)

    paper_key = options.get("paper_size", "auto")
    orientation = options.get("orientation", "auto")
    margin_key = options.get("margin_preset", "original")
    fix_vn_fonts = bool(options.get("fix_vn_fonts", True))
    normalize_font = bool(options.get("normalize_font", False))
    target_font = options.get("font_family", "Times New Roman")
    force_font_pt = float(options.get("force_font_pt", 0) or 0)

    if paper_key != "auto" or orientation != "auto" or margin_key != "original":
        custom_w = float(options.get("custom_w_mm", 210.0) or 210.0)
        custom_h = float(options.get("custom_h_mm", 297.0) or 297.0)
        top_m, bot_m, left_m, right_m = resolve_margins_mm(
            margin_key,
            options.get("margin_top", 20.0),
            options.get("margin_bottom", 20.0),
            options.get("margin_left", 30.0),
            options.get("margin_right", 15.0),
        )
        for sec in doc.sections:
            src_w_mm = sec.page_width.mm if sec.page_width else 210.0
            src_h_mm = sec.page_height.mm if sec.page_height else 297.0
            w_mm, h_mm, _ = resolve_paper_dimensions_mm(
                paper_key, orientation, custom_w, custom_h, src_w_mm, src_h_mm
            )
            if paper_key != "auto" or orientation != "auto":
                sec.orientation = WD_ORIENT.LANDSCAPE if w_mm > h_mm else WD_ORIENT.PORTRAIT
                sec.page_width = Mm(w_mm)
                sec.page_height = Mm(h_mm)
            if margin_key != "original":
                sec.top_margin = Mm(top_m)
                sec.bottom_margin = Mm(bot_m)
                sec.left_margin = Mm(left_m)
                sec.right_margin = Mm(right_m)

    def _clean_paragraphs(paragraphs):
        for p in paragraphs:
            for run in p.runs:
                if fix_vn_fonts and run.text:
                    repaired = repair_run_text(run.text, run.font.name)
                    if repaired != run.text:
                        run.text = repaired
                        _set_run_font(run, target_font)
                if normalize_font:
                    _set_run_font(run, target_font, font_pt=(force_font_pt if force_font_pt > 0 else None))

    _clean_paragraphs(doc.paragraphs)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                _clean_paragraphs(cell.paragraphs)

    doc.save(docx_path)
