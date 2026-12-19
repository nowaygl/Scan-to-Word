# -*- coding: utf-8 -*-
"""
DocScan Pro 96 - Phần mềm Quét & Chuyển Đổi PDF / Ảnh Sang Word Chuẩn Tỷ Lệ
Tác giả: Phạm Tiến Đạt - Tiểu đoàn 1 - Lữ đoàn 96
100% Offline Windows Desktop Application (PyWebView + Python).
"""

import os
import subprocess
import sys
import threading
from typing import Dict, List

import webview

from core import __author__, __version__
from core.converter import convert_files_to_docx, get_system_capabilities, inspect_input_file


def _get_base_dir() -> str:
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
    return os.path.dirname(os.path.abspath(__file__))


BASE_DIR = _get_base_dir()
WEB_INDEX = os.path.join(BASE_DIR, "web", "index.html")
DEFAULT_OUTPUT_DIR = os.path.join(os.path.expanduser("~"), "Documents", "DocScanPro96_Output")

# Decoupled module-level window reference (prevents pywebview js_api serialization hang)
_WINDOW_REF = None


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
        caps = get_system_capabilities()
        return {
            "app_name": "DocScan Pro 96",
            "version": __version__,
            "author": __author__,
            "default_output_dir": DEFAULT_OUTPUT_DIR,
            "capabilities": caps,
        }

    def pick_files(self) -> List[Dict]:
        if _WINDOW_REF is None:
            return []
        file_types = (
            "Tài liệu PDF & Ảnh (*.pdf;*.png;*.jpg;*.jpeg;*.bmp;*.tif;*.tiff;*.webp)",
            "Tệp PDF (*.pdf)",
            "Tệp Ảnh (*.png;*.jpg;*.jpeg;*.bmp;*.tif;*.tiff;*.webp)",
            "Tất cả tệp (*.*)",
        )
        result = _WINDOW_REF.create_file_dialog(
            webview.OPEN_DIALOG,
            allow_multiple=True,
            file_types=file_types,
        )
        if not result:
            return []
        items = []
        for path in result:
            if os.path.isfile(path):
                items.append(inspect_input_file(path))
        return items

    def pick_output_folder(self) -> str:
        if _WINDOW_REF is None:
            return DEFAULT_OUTPUT_DIR
        result = _WINDOW_REF.create_file_dialog(webview.FOLDER_DIALOG)
        if result and len(result) > 0:
            return result[0]
        return ""

    def inspect_paths(self, paths: List[str]) -> List[Dict]:
        items = []
        for p in paths or []:
            if os.path.isfile(p):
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


def main():
    global _WINDOW_REF
    api = DesktopAPI()
    _WINDOW_REF = webview.create_window(
        title="DocScan Pro 96 — Quét PDF & Ảnh Sang Word Chuẩn Tỷ Lệ",
        url=WEB_INDEX,
        js_api=api,
        width=1260,
        height=820,
        min_size=(1020, 680),
        background_color="#0c1629",
    )
    webview.start(http_server=True, debug=False)


if __name__ == "__main__":
    main()
