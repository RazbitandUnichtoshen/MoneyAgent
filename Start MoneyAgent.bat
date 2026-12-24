@echo off
setlocal
cd /d "%~dp0"
if exist "MoneyAgent.exe" (
  start "" "%~dp0MoneyAgent.exe"
  exit /b 0
)
where py >nul 2>nul
if %errorlevel%==0 (
  start "" pyw -3 "%~dp0app.py"
  exit /b 0
)
where python >nul 2>nul
if %errorlevel%==0 (
  start "" pythonw "%~dp0app.py"
  exit /b 0
)
echo Python 3.10+ is not installed.
echo Download: https://www.python.org/downloads/windows/
pause
