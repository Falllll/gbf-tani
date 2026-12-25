@echo off
cd /d "%~dp0"
where python >nul 2>nul || (echo Python belum ada. Install Python 3.12 dulu, centang "Add python.exe to PATH". & pause & exit /b 1)
if not exist .venv\Scripts\python.exe python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
echo.
echo Setup selesai. Mulai sekarang tinggal double-click start.bat
pause
