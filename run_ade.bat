@echo off
setlocal
cd /d %~dp0
if exist .venv\Scripts\python.exe (
  .venv\Scripts\python.exe -m app.ade web
) else (
  python -m app.ade web
)
endlocal
