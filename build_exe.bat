@echo off
title Build: Subtitle Voice exe
rem Builds SubtitleVoice.exe that does not need Python. Run on Windows with internet.

cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 goto nopython

echo [1/4] Creating build environment
if not exist build_env\Scripts\python.exe python -m venv build_env
if not exist build_env\Scripts\python.exe goto fail

echo [2/4] Installing libraries and PyInstaller
build_env\Scripts\python.exe -m pip install --upgrade pip
build_env\Scripts\python.exe -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto fail

echo [3/4] Creating icon
build_env\Scripts\python.exe install_helper.py make-icon

echo [4/4] Building the program, several minutes
set TESS=
if exist tesseract\tesseract.exe set TESS=--add-data "tesseract;tesseract"
build_env\Scripts\python.exe -m PyInstaller --noconfirm --clean --windowed --name SubtitleVoice --icon icon.ico --add-data "icon.ico;." --add-data "logo.png;." --add-data "banner.png;." %TESS% --collect-all piper --collect-all onnxruntime --collect-all pygame --collect-submodules winrt --hidden-import winrt.windows.globalization --hidden-import winrt.windows.graphics.imaging --hidden-import winrt.windows.media.ocr --hidden-import winrt.windows.storage.streams --hidden-import win32com.client --hidden-import pythoncom --hidden-import i18n_ar --hidden-import i18n_az --hidden-import i18n_bg --hidden-import i18n_ca --hidden-import i18n_cs --hidden-import i18n_da --hidden-import i18n_de --hidden-import i18n_el --hidden-import i18n_et --hidden-import i18n_fa --hidden-import i18n_fi --hidden-import i18n_fr --hidden-import i18n_ga --hidden-import i18n_he --hidden-import i18n_hi --hidden-import i18n_hr --hidden-import i18n_hu --hidden-import i18n_id --hidden-import i18n_it --hidden-import i18n_ja --hidden-import i18n_ko --hidden-import i18n_lt --hidden-import i18n_lv --hidden-import i18n_ms --hidden-import i18n_nb --hidden-import i18n_nl --hidden-import i18n_pl --hidden-import i18n_pt --hidden-import i18n_ro --hidden-import i18n_sk --hidden-import i18n_sl --hidden-import i18n_sq --hidden-import i18n_sr --hidden-import i18n_sv --hidden-import i18n_th --hidden-import i18n_tl --hidden-import i18n_tr --hidden-import i18n_uk --hidden-import i18n_ur --hidden-import i18n_vi --hidden-import i18n_zh --collect-all langdetect --hidden-import pypdf --hidden-import openpyxl --collect-all docx --collect-all pptx --hidden-import docreader --collect-all argostranslate --collect-all ctranslate2 --collect-all sentencepiece --collect-all minisbd --collect-submodules argostranslate --hidden-import pystray._win32 --hidden-import tray --hidden-import theme app.py
if errorlevel 1 goto fail

echo.
echo ============================================
echo   DONE. The program is in:
echo   %~dp0dist\SubtitleVoice\SubtitleVoice.exe
echo ============================================
if "%CI%"=="" pause
exit /b 0

:nopython
echo [ERROR] Python not found. Download: https://www.python.org/downloads/
if "%CI%"=="" pause
exit /b 1

:fail
echo [ERROR] Build failed. Send a screenshot of this window.
if "%CI%"=="" pause
exit /b 1
