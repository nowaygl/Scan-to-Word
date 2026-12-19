# -*- coding: utf-8 -*-
"""
OpenCV-based document image preprocessing:
- Auto-deskew (straighten tilted scans/photos)
- Denoise & CLAHE adaptive contrast enhancement
- Auto-crop dark scanner borders
- High-DPI upscaling for crisp Vietnamese diacritics OCR
"""

from typing import Tuple
import cv2
import numpy as np
from PIL import Image


def pil_to_cv2(pil_img: Image.Image) -> np.ndarray:
    rgb = pil_img.convert("RGB")
    return cv2.cvtColor(np.array(rgb), cv2.COLOR_RGB2BGR)


def cv2_to_pil(cv_img: np.ndarray) -> Image.Image:
    if len(cv_img.shape) == 2:
        return Image.fromarray(cv_img)
    return Image.fromarray(cv2.cvtColor(cv_img, cv2.COLOR_BGR2RGB))


def estimate_skew_angle(gray: np.ndarray) -> float:
    """Estimate small skew angle (-15 to +15 deg) using text contour orientation."""
    inv = cv2.bitwise_not(gray)
    thresh = cv2.threshold(inv, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)[1]
    coords = np.column_stack(np.where(thresh > 0))
    if coords.shape[0] < 50:
        return 0.0
    rect = cv2.minAreaRect(coords)
    angle = rect[-1]
    if angle < -45:
        angle = -(90 + angle)
    else:
        angle = -angle
    # Guard against 90-degree false flips on sparse pages
    if abs(angle) > 15.0 or abs(angle) < 0.25:
        return 0.0
    return float(angle)


def rotate_image(img: np.ndarray, angle: float) -> np.ndarray:
    if abs(angle) < 0.25:
        return img
    h, w = img.shape[:2]
    center = (w / 2.0, h / 2.0)
    mat = cv2.getRotationMatrix2D(center, angle, 1.0)
    return cv2.warpAffine(
        img,
        mat,
        (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(255, 255, 255),
    )


def auto_crop_borders(img: np.ndarray, margin_px: int = 12) -> np.ndarray:
    """Trim dark outer scanner borders while preserving white page margins."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if len(img.shape) == 3 else img
    h, w = gray.shape[:2]
    # Detect bright page interior
    _, mask = cv2.threshold(gray, 40, 255, cv2.THRESH_BINARY)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return img
    largest = max(contours, key=cv2.contourArea)
    x, y, bw, bh = cv2.boundingRect(largest)
    # Only crop if it removes genuine border without cutting off content
    if bw > w * 0.65 and bh > h * 0.65 and (bw < w - 16 or bh < h - 16):
        x1 = max(0, x - margin_px)
        y1 = max(0, y - margin_px)
        x2 = min(w, x + bw + margin_px)
        y2 = min(h, y + bh + margin_px)
        return img[y1:y2, x1:x2]
    return img


def enhance_for_ocr(
    pil_img: Image.Image,
    deskew: bool = True,
    denoise: bool = True,
    autocrop: bool = False,
    min_width: int = 1800,
) -> Tuple[Image.Image, Image.Image]:
    """
    Returns (cleaned_color_pil, ocr_ready_pil).
    cleaned_color_pil keeps natural look for preview/visual mode;
    ocr_ready_pil is sharpened & contrast-normalized for Vietnamese OCR.
    """
    cv_img = pil_to_cv2(pil_img)

    # Upscale low-res images so Vietnamese diacritics remain crisp
    h, w = cv_img.shape[:2]
    if w < min_width and w > 0:
        scale = min(2.5, min_width / float(w))
        cv_img = cv2.resize(cv_img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC)

    if autocrop:
        cv_img = auto_crop_borders(cv_img)

    gray = cv2.cvtColor(cv_img, cv2.COLOR_BGR2GRAY)

    if deskew:
        angle = estimate_skew_angle(gray)
        if abs(angle) >= 0.25:
            cv_img = rotate_image(cv_img, angle)
            gray = cv2.cvtColor(cv_img, cv2.COLOR_BGR2GRAY)

    if denoise:
        gray = cv2.fastNlMeansDenoising(gray, None, h=9, templateWindowSize=7, searchWindowSize=21)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        gray = clahe.apply(gray)
        # Gentle unsharp mask to sharpen Vietnamese tone marks
        blur = cv2.GaussianBlur(gray, (0, 0), 1.5)
        gray = cv2.addWeighted(gray, 1.35, blur, -0.35, 0)

    return cv2_to_pil(cv_img), cv2_to_pil(gray)
