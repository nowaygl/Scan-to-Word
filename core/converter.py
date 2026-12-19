# -*- coding: utf-8 -*-
"""
Unified hybrid PDF & Image to Word (.docx) conversion pipeline.
Automatically routes text-based PDFs to exact-layout pdf2docx + post-processing,
and scanned PDFs / document photos to OpenCV preprocessing + offline Tesseract OCR
+ proportional Word layout reconstruction.
"""

import base64
import io
import os
from typing import Callable, Dict, List, Optional, Tuple

from PIL import Image

try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None

try:
    from pdf2docx import Converter as Pdf2DocxConverter
except ImportError:
    Pdf2DocxConverter = None

from core.docx_builder import (
    build_docx_from_ocr_pages,
    build_visual_exact_docx,
    postprocess_docx,
)
from core.image_preprocessor import enhance_for_ocr
from core.ocr_engine import analyze_page_ocr, configure_tesseract

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}
PDF_EXTS = {".pdf"}


def get_system_capabilities() -> Dict:
    ocr_ready, ocr_msg, _ = configure_tesseract()
    return {
        "has_pymupdf": fitz is not None,
        "has_pdf2docx": Pdf2DocxConverter is not None,
        "ocr_ready": ocr_ready,
        "ocr_message": ocr_msg,
    }


def inspect_input_file(file_path: str) -> Dict:
    """Inspect a PDF or image file and return metadata + first-page preview thumbnail."""
    ext = os.path.splitext(file_path)[1].lower()
    size_kb = round(os.path.getsize(file_path) / 1024.0, 1)
    name = os.path.basename(file_path)

    info = {
        "path": file_path,
        "name": name,
        "ext": ext,
        "size_kb": size_kb,
        "pages": 1,
        "kind": "image" if ext in IMAGE_EXTS else "pdf",
        "has_text_layer": False,
        "width_mm": 210.0,
        "height_mm": 297.0,
        "preview_b64": "",
    }

    try:
        if ext in PDF_EXTS:
            if fitz is None:
                return info
            doc = fitz.open(file_path)
            info["pages"] = len(doc)
            if len(doc) > 0:
                p0 = doc[0]
                rect = p0.rect
                info["width_mm"] = round(rect.width * 25.4 / 72.0, 1)
                info["height_mm"] = round(rect.height * 25.4 / 72.0, 1)
                sample_text = "".join(doc[i].get_text("text").strip() for i in range(min(3, len(doc))))
                info["has_text_layer"] = len(sample_text) >= 20
                pix = p0.get_pixmap(dpi=110)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                info["preview_b64"] = _pil_to_b64(img, max_side=520)
            doc.close()
        elif ext in IMAGE_EXTS:
            with Image.open(file_path) as img:
                w, h = img.size
                dpi = img.info.get("dpi", (150, 150))
                dpi_x = float(dpi[0]) if isinstance(dpi, tuple) and dpi[0] and dpi[0] > 30 else 150.0
                dpi_y = float(dpi[1]) if isinstance(dpi, tuple) and dpi[1] and dpi[1] > 30 else 150.0
                info["width_mm"] = round(w * 25.4 / dpi_x, 1)
                info["height_mm"] = round(h * 25.4 / dpi_y, 1)
                info["preview_b64"] = _pil_to_b64(img.convert("RGB"), max_side=520)
    except Exception:
        pass

    return info


def _pil_to_b64(img: Image.Image, max_side: int = 560) -> str:
    copy = img.copy()
    copy.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    copy.save(buf, format="JPEG", quality=82)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _extract_images_and_sizes(
    file_paths: List[str],
    dpi: int = 260,
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> Tuple[List[Image.Image], List[Tuple[float, float]]]:
    images: List[Image.Image] = []
    sizes_mm: List[Tuple[float, float]] = []

    for f_idx, fp in enumerate(file_paths):
        ext = os.path.splitext(fp)[1].lower()
        if ext in PDF_EXTS:
            if fitz is None:
                raise RuntimeError("Thiếu thư viện PyMuPDF (fitz) để đọc tệp PDF.")
            doc = fitz.open(fp)
            for p_i, page in enumerate(doc):
                if progress_cb:
                    progress_cb(10, f"Đang dựng ảnh trang {p_i + 1}/{len(doc)} ({os.path.basename(fp)})...")
                rect = page.rect
                w_mm = rect.width * 25.4 / 72.0
                h_mm = rect.height * 25.4 / 72.0
                pix = page.get_pixmap(dpi=dpi)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                images.append(img)
                sizes_mm.append((w_mm, h_mm))
            doc.close()
        elif ext in IMAGE_EXTS:
            with Image.open(fp) as im:
                rgb = im.convert("RGB")
                w, h = rgb.size
                aspect = w / float(max(1, h))
                # Map typical photo aspect to A4-proportional mm
                if aspect > 1.05:
                    sizes_mm.append((297.0, round(297.0 / aspect, 1)))
                else:
                    sizes_mm.append((210.0, round(210.0 / aspect, 1)))
                images.append(rgb)
    return images, sizes_mm


def convert_files_to_docx(
    file_paths: List[str],
    output_dir: str,
    options: Dict,
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> List[str]:
    """
    Main conversion entry point.
    options:
      - mode: 'auto' | 'ocr' | 'visual'
      - merge_output: bool (merge multiple images/scans into one .docx)
      - output_name: optional custom filename stem
      - paper_size, orientation, custom_w_mm, custom_h_mm
      - margin_preset, margin_top, margin_bottom, margin_left, margin_right
      - font_family, normalize_font, force_font_pt, fix_vn_fonts, line_spacing
      - deskew, denoise, autocrop, detect_tables, ocr_lang
    Returns list of created .docx paths.
    """
    os.makedirs(output_dir, exist_ok=True)
    mode = options.get("mode", "auto")
    merge_output = bool(options.get("merge_output", True))
    custom_stem = (options.get("output_name") or "").strip()

    def _emit(pct: int, msg: str):
        if progress_cb:
            progress_cb(pct, msg)

    created_files: List[str] = []

    # Case A: Single text-based PDF in 'auto' mode -> pdf2docx exact layout + postprocess
    if len(file_paths) == 1 and os.path.splitext(file_paths[0])[1].lower() in PDF_EXTS and mode == "auto":
        info = inspect_input_file(file_paths[0])
        if info["has_text_layer"] and Pdf2DocxConverter is not None:
            stem = custom_stem or os.path.splitext(os.path.basename(file_paths[0]))[0]
            out_path = os.path.join(output_dir, f"{stem}_DocScan96.docx")
            _emit(20, "Phát hiện PDF có lớp chữ gốc — đang tái tạo bố cục tuyệt đối...")
            cv = Pdf2DocxConverter(file_paths[0])
            try:
                cv.convert(out_path, start=0, end=None)
            finally:
                cv.close()
            _emit(80, "Đang chuẩn hóa khổ giấy, căn lề và sửa lỗi font tiếng Việt...")
            postprocess_docx(out_path, options)
            _emit(100, "Hoàn tất chuyển đổi chuẩn bố cục!")
            return [out_path]

    # Case B: Multiple PDFs processed individually if merge_output is False
    if not merge_output and len(file_paths) > 1:
        total = len(file_paths)
        for idx, fp in enumerate(file_paths):
            base_pct = int((idx / total) * 100)
            _emit(base_pct, f"Đang xử lý tệp {idx + 1}/{total}: {os.path.basename(fp)}...")
            sub_out = convert_files_to_docx([fp], output_dir, {**options, "merge_output": True, "output_name": ""}, None)
            created_files.extend(sub_out)
        _emit(100, f"Hoàn tất chuyển đổi {len(created_files)} tệp Word!")
        return created_files

    # Case C: Scanned PDF / Images (or forced OCR / Visual exact mode)
    _emit(8, "Đang nạp trang tài liệu ở độ phân giải cao...")
    raw_images, sizes_mm = _extract_images_and_sizes(file_paths, dpi=260, progress_cb=progress_cb)
    if not raw_images:
        raise RuntimeError("Không tìm thấy trang hợp lệ để chuyển đổi.")

    deskew = bool(options.get("deskew", True))
    denoise = bool(options.get("denoise", True))
    autocrop = bool(options.get("autocrop", False))
    detect_tables = bool(options.get("detect_tables", True))
    ocr_lang = options.get("ocr_lang", "vie+eng")

    cleaned_imgs: List[Image.Image] = []
    ocr_imgs: List[Image.Image] = []

    total_pages = len(raw_images)
    for i, img in enumerate(raw_images):
        pct = 15 + int(((i + 1) / total_pages) * 25)
        _emit(pct, f"Đang làm sạch & cân thẳng trang {i + 1}/{total_pages}...")
        clean_c, ocr_g = enhance_for_ocr(img, deskew=deskew, denoise=denoise, autocrop=autocrop)
        cleaned_imgs.append(clean_c)
        ocr_imgs.append(ocr_g)

    stem = custom_stem or os.path.splitext(os.path.basename(file_paths[0]))[0]
    suffix = "_AnhChuanTyLe" if mode == "visual" else "_DocScan96"
    out_path = os.path.join(output_dir, f"{stem}{suffix}.docx")

    if mode == "visual":
        _emit(75, "Đang đóng gói ảnh chuẩn tỷ lệ vào tệp Word...")
        build_visual_exact_docx(cleaned_imgs, sizes_mm, out_path, options)
        _emit(100, "Hoàn tất xuất Word giữ nguyên tỷ lệ ảnh gốc!")
        return [out_path]

    # OCR + layout reconstruction
    pages_blocks = []
    for i, ocr_img in enumerate(ocr_imgs):
        pct = 42 + int(((i + 1) / total_pages) * 45)
        _emit(pct, f"Đang quét OCR & phân tích bố cục trang {i + 1}/{total_pages}...")
        page_h_mm = sizes_mm[i][1] if i < len(sizes_mm) else 297.0
        blocks = analyze_page_ocr(ocr_img, page_h_mm=page_h_mm, lang=ocr_lang, detect_tables=detect_tables)
        pages_blocks.append(blocks)

    _emit(90, "Đang dựng tệp Word (.docx) theo đúng khổ giấy và căn lề...")
    build_docx_from_ocr_pages(pages_blocks, sizes_mm, out_path, options)
    _emit(100, "Hoàn tất quét & xuất tệp Word!")
    return [out_path]
