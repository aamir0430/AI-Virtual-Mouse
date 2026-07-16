@echo off
cd /d "%~dp0"
python -m gesture_mouse.main
if errorlevel 1 pause
