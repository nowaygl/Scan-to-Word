@echo off
chcp 65001 >nul
echo ============================================================
echo   DOCSCAN PRO 96 - DONG GOI PHAN MEM WINDOWS (.EXE)
echo   Tac gia: Pham Tien Dat - Tieu doan 1 - Lu doan 96
echo ============================================================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo [LOI] Khong tim thay Python. Hay cai dat Python 3.10+ va tich "Add Python to PATH".
    pause
    exit /b 1
)

echo [1/3] Cai dat thu vien phu thuoc...
pip install --upgrade pip
pip install -r requirements.txt

echo.
echo [2/3] Kiem tra Tesseract OCR (neu co thu muc tesseract canh ma nguon se tu dong dong goi)...
set ADD_TESS=
if exist "tesseract\tesseract.exe" (
    set ADD_TESS=--add-data "tesseract;tesseract"
    echo     -> Da tim thay tesseract\tesseract.exe, se dong goi kem!
) else (
    echo     -> Khong thay thu muc tesseract cuc bo (phan mem se dung Tesseract cai san tren may neu co).
)

echo.
echo [3/3] Dang bien dich DocScanPro96.exe...
pyinstaller --noconfirm --clean --windowed --onefile --name "DocScanPro96" --icon "assets\app_icon.ico" --add-data "web;web" --add-data "assets;assets" %ADD_TESS% --hidden-import "fitz" --hidden-import "pdf2docx" --hidden-import "docx" --hidden-import "cv2" --hidden-import "pytesseract" app.py

if errorlevel 1 (
    echo [LOI] Qua trinh dong goi bi loi!
    pause
    exit /b 1
)

echo.
echo ============================================================
echo   THANH CONG! File EXE nam tai: dist\DocScanPro96.exe
echo ============================================================
pause
