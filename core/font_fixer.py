# -*- coding: utf-8 -*-
"""
Automatic TCVN3 (ABC) and VNI-Windows to Unicode converter for legacy Vietnamese PDFs.
Also cleans up common OCR/PDF extraction artifacts.
"""

import re
from typing import Optional

# TCVN3 (ABC) single-byte character map to Unicode
_TCVN3_MAP = {
    "µ": "à", "¸": "á", "¶": "ả", "·": "ã", "¹": "ạ",
    "¨": "ă", "»": "ằ", "¾": "ắ", "¼": "ẳ", "½": "ẵ", "Æ": "ặ",
    "©": "â", "Ç": "ầ", "Ê": "ấ", "È": "ẩ", "É": "ẫ", "Ë": "ậ",
    "®": "đ", "§": "Đ",
    "Ì": "è", "Ð": "é", "Î": "ẻ", "Ï": "ẽ", "Ñ": "ẹ",
    "ª": "ê", "Ò": "ề", "Õ": "ế", "Ó": "ể", "Ô": "ễ", "Ö": "ệ",
    "×": "ì", "Ý": "í", "Ø": "ỉ", "Ü": "ĩ", "Þ": "ị",
    "ß": "ò", "ã": "ó", "á": "ỏ", "â": "õ", "ä": "ọ",
    "«": "ô", "å": "ồ", "è": "ố", "æ": "ổ", "ç": "ỗ", "é": "ộ",
    "¬": "ơ", "ê": "ờ", "í": "ớ", "ë": "ở", "ì": "ỡ", "î": "ợ",
    "ï": "ù", "ó": "ú", "ñ": "ủ", "ò": "ũ", "ô": "ụ",
    "­": "ư", "õ": "ừ", "ø": "ứ", "ö": "ử", "÷": "ữ", "ù": "ự",
    "ú": "ỳ", "ý": "ý", "û": "ỷ", "ü": "ỹ", "þ": "ỵ",
    "¡": "Ă", "¢": "Â", "£": "Ê", "¤": "Ô", "¥": "Ơ", "¦": "Ư",
}

_TCVN3_FONT_HINTS = (".vn", "vntime", "vnarial", "vnhelvet", "tcvn", "abc")
_VNI_FONT_HINTS = ("vni-", "vni ")

# VNI-Windows multi-char & single-char sequences (ordered longest first)
_VNI_PAIRS = [
    ("aø", "à"), ("aù", "á"), ("aû", "ả"), ("aõ", "ã"), ("aï", "ạ"),
    ("aê", "ă"), ("aè", "ằ"), ("aé", "ắ"), ("aú", "ẳ"), ("aü", "ẵ"), ("aë", "ặ"),
    ("aâ", "â"), ("aà", "ầ"), ("aá", "ấ"), ("aå", "ẩ"), ("aã", "ẫ"), ("aä", "ậ"),
    ("AØ", "À"), ("AÙ", "Á"), ("AÛ", "Ả"), ("AÕ", "Ã"), ("AÏ", "Ạ"),
    ("AÊ", "Ă"), ("AÈ", "Ằ"), ("AÉ", "Ắ"), ("AÚ", "Ẳ"), ("AÜ", "Ẵ"), ("AË", "Ặ"),
    ("AÂ", "Â"), ("AÀ", "Ầ"), ("AÁ", "Ấ"), ("AÅ", "Ẩ"), ("AÃ", "Ẫ"), ("AÄ", "Ậ"),
    ("eø", "è"), ("eù", "é"), ("eû", "ẻ"), ("eõ", "ẽ"), ("eï", "ẹ"),
    ("eâ", "ê"), ("eà", "ề"), ("eá", "ế"), ("eå", "ể"), ("eã", "ễ"), ("eä", "ệ"),
    ("EØ", "È"), ("EÙ", "É"), ("EÛ", "Ẻ"), ("EÕ", "Ẽ"), ("EÏ", "Ẹ"),
    ("EÂ", "Ê"), ("EÀ", "Ề"), ("EÁ", "Ế"), ("EÅ", "Ể"), ("EÃ", "Ễ"), ("EÄ", "Ệ"),
    ("oø", "ò"), ("où", "ó"), ("oû", "ỏ"), ("oõ", "õ"), ("oï", "ọ"),
    ("oâ", "ô"), ("oà", "ồ"), ("oá", "ố"), ("oå", "ổ"), ("oã", "ỗ"), ("oä", "ộ"),
    ("ôø", "ờ"), ("ôù", "ớ"), ("ôû", "ở"), ("ôõ", "ỡ"), ("ôï", "ợ"),
    ("OØ", "Ò"), ("OÙ", "Ó"), ("OÛ", "Ỏ"), ("OÕ", "Õ"), ("OÏ", "Ọ"),
    ("OÂ", "Ô"), ("OÀ", "Ồ"), ("OÁ", "Ố"), ("OÅ", "Ổ"), ("OÃ", "Ỗ"), ("OÄ", "Ộ"),
    ("ÔØ", "Ờ"), ("ÔÙ", "Ớ"), ("ÔÛ", "Ở"), ("ÔÕ", "Ỡ"), ("ÔÏ", "Ợ"),
    ("uø", "ù"), ("uù", "ú"), ("uû", "ủ"), ("uõ", "ũ"), ("uï", "ụ"),
    ("öø", "ừ"), ("öù", "ứ"), ("öû", "ử"), ("öõ", "ữ"), ("öï", "ự"),
    ("UØ", "Ù"), ("UÙ", "Ú"), ("UÛ", "Ủ"), ("UÕ", "Ũ"), ("UÏ", "Ụ"),
    ("ÖØ", "Ừ"), ("ÖÙ", "Ứ"), ("ÖÛ", "Ử"), ("ÖÕ", "Ữ"), ("ÖÏ", "Ự"),
    ("yø", "ỳ"), ("yù", "ý"), ("yû", "ỷ"), ("yõ", "ỹ"), ("î", "ỵ"),
    ("YØ", "Ỳ"), ("YÙ", "Ý"), ("YÛ", "Ỷ"), ("YÕ", "Ỹ"), ("Î", "Ỵ"),
    ("ì", "ì"), ("í", "í"), ("æ", "ỉ"), ("ó", "ĩ"), ("ò", "ị"),
    ("Ì", "Ì"), ("Í", "Í"), ("Æ", "Ỉ"), ("Ó", "Ĩ"), ("Ò", "Ị"),
    ("ñ", "đ"), ("Ñ", "Đ"), ("ö", "ư"), ("Ö", "Ư"),
]


def is_tcvn3_font(font_name: Optional[str]) -> bool:
    if not font_name:
        return False
    low = font_name.lower()
    return any(h in low for h in _TCVN3_FONT_HINTS)


def is_vni_font(font_name: Optional[str]) -> bool:
    if not font_name:
        return False
    low = font_name.lower()
    return any(h in low for h in _VNI_FONT_HINTS)


def convert_tcvn3_to_unicode(text: str) -> str:
    if not text:
        return text
    return "".join(_TCVN3_MAP.get(ch, ch) for ch in text)


def convert_vni_to_unicode(text: str) -> str:
    if not text:
        return text
    out = text
    for src, dst in _VNI_PAIRS:
        if src in out:
            out = out.replace(src, dst)
    return out


def clean_extracted_text(text: str) -> str:
    """Clean stray null bytes, soft hyphens, and broken bullet glyphs."""
    if not text:
        return ""
    text = text.replace("\x00", "").replace("\ufeff", "")
    # Fix legacy Word/PDF bullet corruption
    text = re.sub(r"•€+", "• ", text)
    # Normalize multiple spaces (keep single spaces)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text


def repair_run_text(text: str, font_name: Optional[str] = None) -> str:
    """Repair text encoding based on font name if TCVN3 or VNI is detected."""
    if not text:
        return text
    if is_tcvn3_font(font_name):
        text = convert_tcvn3_to_unicode(text)
    elif is_vni_font(font_name):
        text = convert_vni_to_unicode(text)
    return clean_extracted_text(text)
