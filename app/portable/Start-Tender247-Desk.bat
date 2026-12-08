@echo off
rem Double-click to start Tender247 Desk on Windows. The first start installs what it needs (about 5 minutes).
cd /d "%~dp0"
where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")
%PY% --version >nul 2>nul || (
  echo Python is not installed.
  echo Install it from https://www.python.org/downloads/  and tick "Add python.exe to PATH". Then double-click this file again.
  start https://www.python.org/downloads/
  pause & exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo First start: installing, please wait about 5 minutes...
  %PY% -m venv .venv || (echo Could not set up Python. & pause & exit /b 1)
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements-app.txt || (echo Install failed: check the internet and try again. & rmdir /s /q .venv & pause & exit /b 1)
)
if not exist data mkdir data
start "Tender247 Desk (keep this open)" /min ".venv\Scripts\python.exe" -m streamlit run dashboard/app.py --server.port 8517 --server.address localhost --server.headless true --browser.gatherUsageStats false
echo Starting... the app opens in Chrome in a few seconds.
timeout /t 8 >nul
set "CHROME=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME%" set "CHROME=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME%" set "CHROME=%LocalAppData%\Google\Chrome\Application\chrome.exe"
if exist "%CHROME%" (start "" "%CHROME%" --app=http://localhost:8517) else (start http://localhost:8517)
