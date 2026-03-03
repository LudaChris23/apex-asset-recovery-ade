@echo off
setlocal
cd /d %~dp0
python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m app.ade init
echo Setup complete. Double-click run_ade.bat
endlocal
