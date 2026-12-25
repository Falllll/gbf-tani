@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\pythonw.exe (echo Double-click setup.bat dulu. & pause & exit /b 1)
where git >nul 2>nul && git pull
start "" .venv\Scripts\pythonw.exe gui.py
