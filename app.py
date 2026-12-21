# -*- coding: utf-8 -*-
"""
DocScan Pro 96 - Phần mềm Quét & Chuyển Đổi PDF / Ảnh Sang Word Chuẩn Tỷ Lệ
Tác giả: Phạm Tiến Đạt - Tiểu đoàn 1 - Lữ đoàn 96
100% Offline Windows Desktop Application (PyWebView + Python).
"""

import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import uuid
from typing import Dict, List

import webview

from core import __author__, __version__
from core.converter import (
    IMAGE_EXTS,
    PDF_EXTS,
    convert_files_to_docx,
    get_system_capabilities,
    inspect_input_file,
)


def _get_base_dir() -> str:
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
    return os.path.dirname(os.path.abspath(__file__))


BASE_DIR = _get_base_dir()
WEB_INDEX = os.path.join(BASE_DIR, "web", "index.html")
DEFAULT_OUTPUT_DIR = os.path.join(os.path.expanduser("~"), "Documents", "DocScanPro96_Output")
DROP_TEMP_DIR = os.path.join(tempfile.gettempdir(), "DocScanPro96_Uploads")
ALLOWED_EXTS = IMAGE_EXTS | PDF_EXTS

# Decoupled module-level window reference (prevents pywebview js_api serialization hang)
_WINDOW_REF = None


def _get_dialog_type(kind: str):
    """Compatible with both pywebview 5.x (OPEN_DIALOG) and 6.x (FileDialog.OPEN)."""
    fd = getattr(webview, "FileDialog", None)
    if fd is not None and hasattr(fd, kind):
        return getattr(fd, kind)
    legacy = f"{kind}_DIALOG"
    if hasattr(webview, legacy):
        return getattr(webview, legacy)
    return 10 if kind == "OPEN" else 20


def _safe_filename(name: str) -> str:
    base = os.path.basename(name or "document.pdf")
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", base).strip()
    return cleaned or f"file_{uuid.uuid4().hex[:6]}.pdf"


class DesktopAPI:
    """Clean JS-to-Python bridge without holding a direct reference to webview.Window."""

    def __init__(self):
        self._lock = threading.Lock()
        self._state: Dict = {
            "running": False,
            "percent": 0,
            "message": "Sẵn sàng",
            "done": False,
            "error": "",
            "outputs": [],
        }

    def get_init_info(self) -> Dict:
        os.makedirs(DEFAULT_OUTPUT_DIR, exist_ok=True)
        os.makedirs(DROP_TEMP_DIR, exist_ok=True)
        caps = get_system_capabilities()
        return {
            "app_name": "DocScan Pro 96",
            "version": __version__,
            "author": __author__,
            "default_output_dir": DEFAULT_OUTPUT_DIR,
            "capabilities": caps,
        }

    def pick_files(self) -> Dict:
        if _WINDOW_REF is None:
            return {"ok": False, "items": [], "error": "Cửa sổ chưa sẵn sàng"}
        file_types = (
            "Tài liệu PDF & Ảnh (*.pdf;*.png;*.jpg;*.jpeg;*.bmp;*.tif;*.tiff;*.webp)",
            "Tệp PDF (*.pdf)",
            "Tệp Ảnh (*.png;*.jpg;*.jpeg;*.bmp;*.tif;*.tiff;*.webp)",
            "Tất cả tệp (*.*)",
        )
        try:
            dialog_type = _get_dialog_type("OPEN")
            result = _WINDOW_REF.create_file_dialog(
                dialog_type,
                allow_multiple=True,
                file_types=file_types,
            )
            if not result:
                return {"ok": True, "items": [], "error": ""}
            items = []
            for path in result:
                if os.path.isfile(path):
                    ext = os.path.splitext(path)[1].lower()
                    if ext in ALLOWED_EXTS:
                        items.append(inspect_input_file(path))
            return {"ok": True, "items": items, "error": ""}
        except Exception as exc:
            return {"ok": False, "items": [], "error": str(exc)}

    def pick_output_folder(self) -> Dict:
        if _WINDOW_REF is None:
            return {"ok": False, "folder": "", "error": "Cửa sổ chưa sẵn sàng"}
        try:
            dialog_type = _get_dialog_type("FOLDER")
            result = _WINDOW_REF.create_file_dialog(dialog_type)
            if result and len(result) > 0:
                return {"ok": True, "folder": result[0], "error": ""}
            return {"ok": True, "folder": "", "error": ""}
        except Exception as exc:
            return {"ok": False, "folder": "", "error": str(exc)}

    def save_uploaded_files(self, file_objs: List[Dict]) -> Dict:
        """
        Save files received from HTML5 drag-and-drop or <input type=file> fallback
        into a local temp directory, then inspect and return metadata + previews.
        """
        os.makedirs(DROP_TEMP_DIR, exist_ok=True)
        items = []
        skipped = []
        for obj in file_objs or []:
            raw_name = obj.get("name") or "document.pdf"
            data_url = obj.get("data_b64") or ""
            ext = os.path.splitext(raw_name)[1].lower()
            if ext not in ALLOWED_EXTS:
                skipped.append(raw_name)
                continue
            try:
                if "," in data_url:
                    b64_part = data_url.split(",", 1)[1]
                else:
                    b64_part = data_url
                raw_bytes = base64.b64decode(b64_part)
                safe_name = _safe_filename(raw_name)
                stem, fext = os.path.splitext(safe_name)
                target = os.path.join(DROP_TEMP_DIR, f"{stem}_{uuid.uuid4().hex[:6]}{fext}")
                with open(target, "wb") as fp:
                    fp.write(raw_bytes)
                info = inspect_input_file(target)
                info["name"] = raw_name
                items.append(info)
            except Exception:
                skipped.append(raw_name)
        return {"ok": True, "items": items, "skipped": skipped}

    def inspect_paths(self, paths: List[str]) -> List[Dict]:
        items = []
        for p in paths or []:
            if os.path.isfile(p) and os.path.splitext(p)[1].lower() in ALLOWED_EXTS:
                items.append(inspect_input_file(p))
        return items

    def start_conversion(self, file_paths: List[str], output_dir: str, options: Dict) -> Dict:
        with self._lock:
            if self._state["running"]:
                return {"started": False, "error": "Đang có tiến trình chuyển đổi đang chạy."}
            if not file_paths:
                return {"started": False, "error": "Vui lòng chọn ít nhất một tệp PDF hoặc ảnh."}
            self._state = {
                "running": True,
                "percent": 3,
                "message": "Đang khởi tạo tiến trình quét tài liệu...",
                "done": False,
                "error": "",
                "outputs": [],
            }

        target_dir = (output_dir or "").strip() or DEFAULT_OUTPUT_DIR

        def _worker():
            def _on_progress(pct: int, msg: str):
                with self._lock:
                    self._state["percent"] = max(0, min(100, int(pct)))
                    self._state["message"] = msg

            try:
                outputs = convert_files_to_docx(file_paths, target_dir, options or {}, progress_cb=_on_progress)
                with self._lock:
                    self._state["running"] = False
                    self._state["percent"] = 100
                    self._state["done"] = True
                    self._state["outputs"] = outputs
                    self._state["message"] = f"Đã xuất thành công {len(outputs)} tệp Word!"
            except Exception as exc:
                with self._lock:
                    self._state["running"] = False
                    self._state["done"] = True
                    self._state["error"] = str(exc)
                    self._state["message"] = "Có lỗi xảy ra trong quá trình chuyển đổi."

        threading.Thread(target=_worker, daemon=True).start()
        return {"started": True}

    def get_progress(self) -> Dict:
        with self._lock:
            return dict(self._state)

    def open_path(self, path: str) -> bool:
        if not path or not os.path.exists(path):
            return False
        try:
            if sys.platform.startswith("win"):
                os.startfile(path)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
            return True
        except Exception:
            return False


def _bind_native_drag_drop(window):
    """Attach PyWebView native full-path drag-and-drop handler so large files drop instantaneously."""
    try:
        from webview.dom import DOMEventHandler

        def _noop(e):
            pass

        def _on_drop(e):
            dt = e.get("dataTransfer") or {}
            files = dt.get("files") or []
            valid_paths = []
            for f in files:
                fp = f.get("pywebviewFullPath")
                if fp and os.path.isfile(fp) and os.path.splitext(fp)[1].lower() in ALLOWED_EXTS:
                    valid_paths.append(fp)
            if valid_paths:
                items = [inspect_input_file(p) for p in valid_paths]
                payload = json.dumps(items, ensure_ascii=False)
                window.evaluate_js(
                    f"window.__onNativeFilesDropped && window.__onNativeFilesDropped({payload});"
                )

        window.dom.document.events.dragenter += DOMEventHandler(_noop, True, True)
        window.dom.document.events.dragover += DOMEventHandler(_noop, True, True)
        window.dom.document.events.drop += DOMEventHandler(_on_drop, True, True)
    except Exception:
        # HTML5 FileReader fallback in web/app.js will handle drag-and-drop seamlessly
        pass


def main():
    global _WINDOW_REF
    api = DesktopAPI()
    _WINDOW_REF = webview.create_window(
        title="DocScan Pro 96 — Quét PDF & Ảnh Sang Word Chuẩn Tỷ Lệ",
        url=WEB_INDEX,
        js_api=api,
        width=1280,
        height=830,
        min_size=(1040, 680),
        background_color="#0c1629",
    )
    webview.start(_bind_native_drag_drop, _WINDOW_REF, http_server=True, debug=False)


if __name__ == "__main__":
    main()
