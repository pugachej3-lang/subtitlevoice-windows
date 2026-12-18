@echo off
title Install: Subtitle Voice
set "APP=%LOCALAPPDATA%\Programs\SubtitleVoice"
set "SRC=%~dp0"

echo ============================================
echo   Installing Subtitle Voice
echo ============================================
echo.

where python >nul 2>nul
if errorlevel 1 goto nopython

python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 goto nopython

echo [1/4] Copying files to %APP%
if not exist "%APP%" mkdir "%APP%"
copy /y "%SRC%*.py" "%APP%\" >nul
copy /y "%SRC%requirements.txt" "%APP%\" >nul
copy /y "%SRC%logo.png" "%APP%\" >nul
copy /y "%SRC%banner.png" "%APP%\" >nul
copy /y "%SRC%icon.ico" "%APP%\" >nul
copy /y "%SRC%uninstall.bat" "%APP%\" >nul
if not exist "%APP%\app.py" goto copyfail

echo [2/4] Creating Python environment
if not exist "%APP%\venv\Scripts\python.exe" python -m venv "%APP%\venv"
if not exist "%APP%\venv\Scripts\python.exe" goto venvfail

echo [3/4] Installing libraries. Internet is required, 2-5 minutes.
"%APP%\venv\Scripts\python.exe" -m pip install --upgrade pip
"%APP%\venv\Scripts\python.exe" -m pip install -r "%APP%\requirements.txt"
if errorlevel 1 goto pipfail

echo [4/4] Creating shortcuts on Desktop and Start menu
"%APP%\venv\Scripts\python.exe" "%APP%\install_helper.py" create-shortcuts
if errorlevel 1 goto linkfail

echo.
echo ============================================
echo   DONE. Run the "Subtitle Voice" shortcut
echo   from the Desktop or the Start menu.
echo ============================================
echo.
pause
exit /b 0

:nopython
echo.
echo [ERROR] Python 3.10 or newer was not found.
echo Download: https://www.python.org/downloads/
echo During setup tick "Add python.exe to PATH", then run install.bat again.
echo.
pause
exit /b 1

:copyfail
echo.
echo [ERROR] Could not copy files. Unpack the whole zip archive first
echo and run install.bat from the unpacked folder, not from inside the zip.
echo.
pause
exit /b 1

:venvfail
echo.
echo [ERROR] Could not create the Python environment.
echo.
pause
exit /b 1

:pipfail
echo.
echo [ERROR] Could not install libraries. Check internet and run install.bat again.
echo.
pause
exit /b 1

:linkfail
echo.
echo [ERROR] Shortcuts were not created. The program itself is installed in:
echo %APP%
echo You can start it with start.bat from that folder.
echo.
pause
exit /b 1
