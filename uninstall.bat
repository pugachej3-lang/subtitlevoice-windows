@echo off
title Uninstall: Subtitle Voice
set "APP=%LOCALAPPDATA%\Programs\SubtitleVoice"

echo Close the Subtitle Voice program if it is running.
echo.
pause

if exist "%APP%\venv\Scripts\python.exe" "%APP%\venv\Scripts\python.exe" "%APP%\install_helper.py" remove-all

echo.
set /p DELDATA=Delete settings and downloaded voices too? Type y or n: 
if /i "%DELDATA%"=="y" rmdir /s /q "%APPDATA%\SubtitleVoice"

> "%TEMP%\sv_del.bat" echo @echo off
>> "%TEMP%\sv_del.bat" echo ping -n 3 127.0.0.1 ^>nul
>> "%TEMP%\sv_del.bat" echo rmdir /s /q "%APP%"
>> "%TEMP%\sv_del.bat" echo del "%%~f0"
start "" /min "%TEMP%\sv_del.bat"

echo.
echo Program removed.
timeout /t 3 >nul
