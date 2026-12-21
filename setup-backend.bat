@echo off
cd /d "%~dp0backend"
if not exist .venv (
  python -m venv .venv
)
call .venv\Scripts\activate.bat
pip install -r requirements.txt
echo.
echo Backend setup done. Now run setup-frontend.bat (first time only), then start-backend.bat and start-frontend.bat.
pause
