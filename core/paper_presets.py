# -*- coding: utf-8 -*-
"""
Paper size and margin presets for Vietnamese administrative & technical documents.
Supports Auto, A4, A5, A3, B5, Letter, and Custom (mm).
"""

from dataclasses import dataclass
from typing import Dict, Tuple


@dataclass(frozen=True)
class PaperSize:
    key: str
    label: str
    width_mm: float
    height_mm: float


@dataclass(frozen=True)
class MarginPreset:
    key: str
    label: str
    top_mm: float
    bottom_mm: float
    left_mm: float
    right_mm: float


PAPER_SIZES: Dict[str, PaperSize] = {
    "auto": PaperSize("auto", "Tự động theo bản gốc", 210.0, 297.0),
    "a4": PaperSize("a4", "A4 (210 × 297 mm)", 210.0, 297.0),
    "a5": PaperSize("a5", "A5 (148 × 210 mm)", 148.0, 210.0),
    "a3": PaperSize("a3", "A3 (297 × 420 mm)", 297.0, 420.0),
    "b5": PaperSize("b5", "B5 (176 × 250 mm)", 176.0, 250.0),
    "letter": PaperSize("letter", "Letter (215.9 × 279.4 mm)", 215.9, 279.4),
    "legal": PaperSize("legal", "Legal (215.9 × 355.6 mm)", 215.9, 355.6),
    "custom": PaperSize("custom", "Tùy chỉnh (mm)", 210.0, 297.0),
}

MARGIN_PRESETS: Dict[str, MarginPreset] = {
    "original": MarginPreset("original", "Giữ theo bản gốc", 20.0, 20.0, 25.0, 15.0),
    "nd30": MarginPreset("nd30", "Chuẩn Nghị định 30 (20-20-30-15 mm)", 20.0, 20.0, 30.0, 15.0),
    "quandoi": MarginPreset("quandoi", "Chuẩn Văn bản Đơn vị (25-20-35-15 mm)", 25.0, 20.0, 35.0, 15.0),
    "narrow": MarginPreset("narrow", "Lề hẹp (12.7-12.7-12.7-12.7 mm)", 12.7, 12.7, 12.7, 12.7),
    "custom": MarginPreset("custom", "Tùy chỉnh (mm)", 20.0, 20.0, 30.0, 15.0),
}


def resolve_paper_dimensions_mm(
    paper_key: str,
    orientation: str,
    custom_w_mm: float = 210.0,
    custom_h_mm: float = 297.0,
    source_w_mm: float = 210.0,
    source_h_mm: float = 297.0,
) -> Tuple[float, float, str]:
    """
    Resolve final (width_mm, height_mm, effective_orientation).
    orientation: 'auto' | 'portrait' | 'landscape'
    """
    if paper_key == "auto":
        w, h = float(source_w_mm), float(source_h_mm)
    elif paper_key == "custom":
        w = max(50.0, min(1000.0, float(custom_w_mm or 210.0)))
        h = max(50.0, min(1000.0, float(custom_h_mm or 297.0)))
    else:
        preset = PAPER_SIZES.get(paper_key, PAPER_SIZES["a4"])
        w, h = preset.width_mm, preset.height_mm

    if orientation == "landscape":
        if w < h:
            w, h = h, w
        eff_orient = "landscape"
    elif orientation == "portrait":
        if w > h:
            w, h = h, w
        eff_orient = "portrait"
    else:
        # Auto orientation follows source aspect ratio when paper_key != 'auto'
        if paper_key != "auto":
            source_is_landscape = source_w_mm > source_h_mm * 1.05
            if source_is_landscape and w < h:
                w, h = h, w
            elif not source_is_landscape and w > h:
                w, h = h, w
        eff_orient = "landscape" if w > h else "portrait"

    return round(w, 2), round(h, 2), eff_orient


def resolve_margins_mm(
    margin_key: str,
    top_mm: float = 20.0,
    bottom_mm: float = 20.0,
    left_mm: float = 30.0,
    right_mm: float = 15.0,
) -> Tuple[float, float, float, float]:
    """Return (top_mm, bottom_mm, left_mm, right_mm)."""
    if margin_key == "custom":
        return (
            max(5.0, min(80.0, float(top_mm))),
            max(5.0, min(80.0, float(bottom_mm))),
            max(5.0, min(80.0, float(left_mm))),
            max(5.0, min(80.0, float(right_mm))),
        )
    preset = MARGIN_PRESETS.get(margin_key, MARGIN_PRESETS["nd30"])
    return preset.top_mm, preset.bottom_mm, preset.left_mm, preset.right_mm
