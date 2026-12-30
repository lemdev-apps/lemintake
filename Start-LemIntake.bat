@echo off
title LemIntake
rem LemIntake - double-click starter for Windows.
rem Starts the app and opens it in your browser.
cd /d "%~dp0"
echo Starting LemIntake...
where python >nul 2>nul
if %errorlevel%==0 (
  start "LemIntake - leave this open while you work" /min python app.py 8790
  goto opened
)
where py >nul 2>nul
if %errorlevel%==0 (
  start "LemIntake - leave this open while you work" /min py app.py 8790
  goto opened
)
echo.
echo Python is not on this computer yet, and LemIntake needs it.
echo It is a free download from python.org - install it, then
echo double-click this file again.
echo.
pause
exit /b 1
:opened
timeout /t 2 /nobreak >nul
start "" "http://127.0.0.1:8790/"
echo.
echo LemIntake is running - your browser should be showing it.
echo A small window named LemIntake is open in your taskbar.
echo That window IS LemIntake: leave it open while you work,
echo and close it when you are done to stop the app.
echo.
pause
