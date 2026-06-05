@echo off
cd /d %~dp0
if not exist .venv (
    py -3 -m venv .venv
)
call .venv\Scripts\activate
pip install -r requirements.txt
set PLATFORM_HOST=0.0.0.0
python app.py
pause
