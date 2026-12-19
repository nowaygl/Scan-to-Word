# -*- coding: utf-8 -*-
"""
Offline Vietnamese OCR & Layout Analyzer using Tesseract + OpenCV.
Detects tables, text blocks, lines, alignment, and proportional font sizes.
"""

import os
import shutil
import sys
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image

try:
    import pytesseract
except ImportError:
    pytesseract = None


@dataclass
class TextLine:
    text: str
    x: int
    y: int
    w: int
    h: int
    conf: float
    is_bold_hint: bool = False


@dataclass
class TextBlock:
    kind: str  # "paragraph" | "table"
    y_top: int
    y_bottom: int
    x_left: int
    x_right: int
    lines: List[TextLine] = field(default_factory=list)
    alignment: str = "left"  # left | center | right | justify
    font_pt: float = 13.0
    is_heading: bool = False
    is_bold: bool = False
    indent_ratio: float = 0.0
    # Table-specific fields
    rows: List[List[str]] = field(default_factory=list)
    col_widths_ratio: List[float] = field(default_factory=list)


def _candidate_tesseract_paths() -> List[str]:
    paths: List[str] = []
    # 1. PyInstaller bundled directory
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        paths.append(os.path.join(meipass, "tesseract", "tesseract.exe"))
        paths.append(os.path.join(meipass, "tesseract", "tesseract"))
    # 2. Next to executable / script
    exe_dir = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
    parent_dir = os.path.dirname(exe_dir)
    for base in (exe_dir, parent_dir):
        paths.append(os.path.join(base, "tesseract", "tesseract.exe"))
        paths.append(os.path.join(base, "tesseract", "tesseract"))
    # 3. Standard Windows install locations
    paths.extend([
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ])
    # 4. System PATH
    found_in_path = shutil.which("tesseract")
    if found_in_path:
        paths.append(found_in_path)
    return paths


def configure_tesseract() -> Tuple[bool, str, Optional[str]]:
    """
    Locate Tesseract binary & tessdata directory.
    Returns (is_ready, status_message, tessdata_dir).
    """
    if pytesseract is None:
        return False, "Thiếu thư viện pytesseract", None

    for exe in _candidate_tesseract_paths():
        if exe and os.path.isfile(exe):
            pytesseract.pytesseract.tesseract_cmd = exe
            tess_dir = os.path.join(os.path.dirname(exe), "tessdata")
            if os.path.isdir(tess_dir):
                os.environ["TESSDATA_PREFIX"] = tess_dir
                has_vie = os.path.isfile(os.path.join(tess_dir, "vie.traineddata"))
                if has_vie:
                    return True, "OCR Offline sẵn sàng (Tiếng Việt + Anh)", tess_dir
                return True, "OCR Offline sẵn sàng (Chưa có gói vie.traineddata)", tess_dir
            return True, "OCR Offline sẵn sàng (Hệ thống)", None

    return False, "Chưa tìm thấy Tesseract OCR (PDF có chữ vẫn hoạt động bình thường)", None


def _cluster_coords(values: List[int], tol: int = 12) -> List[int]:
    if not values:
        return []
    values = sorted(values)
    clusters = [[values[0]]]
    for v in values[1:]:
        if v - clusters[-1][-1] <= tol:
            clusters[-1].append(v)
        else:
            clusters.append([v])
    return [int(round(sum(c) / len(c))) for c in clusters]


def detect_table_regions(gray: np.ndarray) -> List[Dict]:
    """
    Detect bordered tables using OpenCV morphological horizontal & vertical line masks.
    Returns list of dicts: {bbox: (x, y, w, h), x_lines: [...], y_lines: [...]}
    """
    h, w = gray.shape[:2]
    if h < 100 or w < 100:
        return []

    inv = cv2.bitwise_not(gray)
    binary = cv2.adaptiveThreshold(inv, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 15, -2)

    horiz_len = max(35, w // 22)
    vert_len = max(35, h // 28)

    horiz_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (horiz_len, 1))
    vert_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, vert_len))

    horiz_lines = cv2.morphologyEx(binary, cv2.MORPH_OPEN, horiz_kernel, iterations=1)
    vert_lines = cv2.morphologyEx(binary, cv2.MORPH_OPEN, vert_kernel, iterations=1)

    grid = cv2.add(horiz_lines, vert_lines)
    grid = cv2.dilate(grid, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)), iterations=1)

    contours, _ = cv2.findContours(grid, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    tables: List[Dict] = []

    for cnt in contours:
        x, y, bw, bh = cv2.boundingRect(cnt)
        # Filter out tiny noise or single lines
        if bw < w * 0.25 or bh < 60:
            continue
        roi_h = horiz_lines[y : y + bh, x : x + bw]
        roi_v = vert_lines[y : y + bh, x : x + bw]

        # Extract line positions via projection profiles
        h_proj = np.sum(roi_h > 0, axis=1)
        v_proj = np.sum(roi_v > 0, axis=0)

        raw_ys = [int(i) for i in np.where(h_proj > bw * 0.30)[0]]
        raw_xs = [int(i) for i in np.where(v_proj > bh * 0.30)[0]]

        y_lines = _cluster_coords(raw_ys, tol=10)
        x_lines = _cluster_coords(raw_xs, tol=10)

        # Ensure outer borders are included
        if len(y_lines) >= 2 and len(x_lines) >= 2:
            if y_lines[0] > 12:
                y_lines.insert(0, 0)
            if bh - y_lines[-1] > 12:
                y_lines.append(bh)
            if x_lines[0] > 12:
                x_lines.insert(0, 0)
            if bw - x_lines[-1] > 12:
                x_lines.append(bw)

            if len(y_lines) >= 3 and len(x_lines) >= 3:
                tables.append({
                    "bbox": (x, y, bw, bh),
                    "x_lines": [x + lx for lx in x_lines],
                    "y_lines": [y + ly for ly in y_lines],
                })

    tables.sort(key=lambda t: t["bbox"][1])
    return tables


def _estimate_font_pt(median_line_h_px: float, img_h_px: int, page_h_mm: float) -> float:
    """Convert observed line pixel height into proportional Word font size (pt)."""
    if img_h_px <= 0 or median_line_h_px <= 0:
        return 13.0
    page_h_pt = page_h_mm * 2.83464567
    # Typical cap+descender height is ~0.78–0.85 of nominal Word font pt size
    raw_pt = (median_line_h_px / float(img_h_px)) * page_h_pt * 0.92
    clamped = max(8.5, min(26.0, raw_pt))
    return round(clamped * 2.0) / 2.0


def _detect_alignment(
    block_x1: int,
    block_x2: int,
    content_x1: int,
    content_x2: int,
    line_count: int,
    line_widths: List[int],
) -> str:
    content_w = max(1, content_x2 - content_x1)
    left_gap = max(0, block_x1 - content_x1)
    right_gap = max(0, content_x2 - block_x2)
    block_w = max(1, block_x2 - block_x1)

    # Full-width multi-line paragraph -> justify
    if line_count >= 2 and block_w > content_w * 0.82:
        non_last = line_widths[:-1]
        if non_last and (sum(non_last) / len(non_last)) > content_w * 0.80:
            return "justify"

    # Centered block
    if block_w < content_w * 0.85 and abs(left_gap - right_gap) < content_w * 0.08 and left_gap > content_w * 0.06:
        return "center"

    # Right-aligned block (e.g. date line, signature block)
    if left_gap > content_w * 0.35 and right_gap < content_w * 0.14:
        return "right"

    return "left"


def _inside_any_table(x: int, y: int, w: int, h: int, tables: List[Dict]) -> bool:
    cx = x + w / 2.0
    cy = y + h / 2.0
    for t in tables:
        tx, ty, tw, th = t["bbox"]
        if tx - 4 <= cx <= tx + tw + 4 and ty - 4 <= cy <= ty + th + 4:
            return True
    return False


def analyze_page_ocr(
    pil_ocr_img: Image.Image,
    page_h_mm: float = 297.0,
    lang: str = "vie+eng",
    detect_tables: bool = True,
) -> List[TextBlock]:
    """
    Run offline Tesseract OCR + OpenCV table detection on a single preprocessed page image.
    Returns ordered list of TextBlock objects (paragraphs and tables).
    """
    ready, msg, tess_dir = configure_tesseract()
    if not ready or pytesseract is None:
        raise RuntimeError(msg)

    # Fallback to eng if vie.traineddata is not present
    if tess_dir and not os.path.isfile(os.path.join(tess_dir, "vie.traineddata")):
        lang = "eng"

    img_w, img_h = pil_ocr_img.size
    gray = np.array(pil_ocr_img.convert("L"))

    tables = detect_table_regions(gray) if detect_tables else []
    blocks: List[TextBlock] = []

    # 1. OCR each detected table cell-by-cell
    for t in tables:
        tx, ty, tw, th = t["bbox"]
        xs = t["x_lines"]
        ys = t["y_lines"]
        table_rows: List[List[str]] = []
        for r_idx in range(len(ys) - 1):
            row_cells: List[str] = []
            y1, y2 = ys[r_idx], ys[r_idx + 1]
            for c_idx in range(len(xs) - 1):
                x1, x2 = xs[c_idx], xs[c_idx + 1]
                pad = 3
                crop = pil_ocr_img.crop((
                    min(img_w - 1, x1 + pad),
                    min(img_h - 1, y1 + pad),
                    max(x1 + pad + 1, x2 - pad),
                    max(y1 + pad + 1, y2 - pad),
                ))
                cell_txt = pytesseract.image_to_string(crop, lang=lang, config="--psm 6").strip()
                cell_txt = " ".join(line.strip() for line in cell_txt.splitlines() if line.strip())
                row_cells.append(cell_txt)
            table_rows.append(row_cells)

        total_tw = max(1, xs[-1] - xs[0])
        col_ratios = [(xs[i + 1] - xs[i]) / float(total_tw) for i in range(len(xs) - 1)]

        blocks.append(
            TextBlock(
                kind="table",
                y_top=ty,
                y_bottom=ty + th,
                x_left=tx,
                x_right=tx + tw,
                rows=table_rows,
                col_widths_ratio=col_ratios,
                font_pt=12.0,
            )
        )

    # 2. OCR full page for non-table paragraphs & headings
    data = pytesseract.image_to_data(
        pil_ocr_img,
        lang=lang,
        config="--psm 3",
        output_type=pytesseract.Output.DICT,
    )

    # Group words by (block_num, par_num, line_num)
    grouped_lines: Dict[Tuple[int, int, int], List[Dict]] = {}
    n = len(data["text"])
    for i in range(n):
        word = (data["text"][i] or "").strip()
        if not word:
            continue
        conf = float(data["conf"][i]) if str(data["conf"][i]).lstrip("-").isdigit() else 0.0
        if conf < 20:
            continue
        wx, wy, ww, wh = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
        if tables and _inside_any_table(wx, wy, ww, wh, tables):
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        grouped_lines.setdefault(key, []).append({
            "text": word, "x": wx, "y": wy, "w": ww, "h": wh, "conf": conf
        })

    # Re-group lines into paragraphs (block_num, par_num)
    paragraphs: Dict[Tuple[int, int], List[TextLine]] = {}
    all_x1: List[int] = []
    all_x2: List[int] = []

    for (bnum, pnum, _lnum), words in sorted(grouped_lines.items()):
        words.sort(key=lambda d: d["x"])
        line_text = " ".join(w["text"] for w in words)
        lx1 = min(w["x"] for w in words)
        ly1 = min(w["y"] for w in words)
        lx2 = max(w["x"] + w["w"] for w in words)
        ly2 = max(w["y"] + w["h"] for w in words)
        avg_conf = sum(w["conf"] for w in words) / len(words)

        all_x1.append(lx1)
        all_x2.append(lx2)
        paragraphs.setdefault((bnum, pnum), []).append(
            TextLine(text=line_text, x=lx1, y=ly1, w=lx2 - lx1, h=ly2 - ly1, conf=avg_conf)
        )

    content_x1 = min(all_x1) if all_x1 else int(img_w * 0.1)
    content_x2 = max(all_x2) if all_x2 else int(img_w * 0.9)
    content_w = max(1, content_x2 - content_x1)

    for (_bnum, _pnum), lines in paragraphs.items():
        lines.sort(key=lambda ln: ln.y)
        px1 = min(ln.x for ln in lines)
        py1 = min(ln.y for ln in lines)
        px2 = max(ln.x + ln.w for ln in lines)
        py2 = max(ln.y + ln.h for ln in lines)

        heights = sorted(ln.h for ln in lines)
        median_h = heights[len(heights) // 2]
        font_pt = _estimate_font_pt(median_h, img_h, page_h_mm)

        full_text = " ".join(ln.text for ln in lines).strip()
        upper_chars = [c for c in full_text if c.isalpha()]
        is_all_upper = bool(upper_chars) and (sum(1 for c in upper_chars if c.isupper()) / len(upper_chars) > 0.85)
        is_heading = (font_pt >= 14.5 and len(lines) <= 2) or (is_all_upper and len(full_text) <= 90)

        align = _detect_alignment(px1, px2, content_x1, content_x2, len(lines), [ln.w for ln in lines])
        first_indent = max(0.0, (lines[0].x - content_x1) / float(content_w)) if align in ("left", "justify") else 0.0

        blocks.append(
            TextBlock(
                kind="paragraph",
                y_top=py1,
                y_bottom=py2,
                x_left=px1,
                x_right=px2,
                lines=lines,
                alignment=align,
                font_pt=font_pt,
                is_heading=is_heading,
                is_bold=is_heading,
                indent_ratio=first_indent if 0.03 < first_indent < 0.25 else 0.0,
            )
        )

    blocks.sort(key=lambda b: (b.y_top, b.x_left))
    return blocks
