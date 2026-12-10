@echo off
setlocal
cd /d "%~dp0" || goto :failure

py -3 -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>&1
if not errorlevel 1 (
    py -3 -B -X utf8 -m app.windows_launcher start
    if errorlevel 1 goto :failure
    exit /b 0
)
python -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>&1
if errorlevel 1 goto :no_python
python -B -X utf8 -m app.windows_launcher start
if errorlevel 1 goto :failure
exit /b 0

:no_python
echo Python 3.12 or newer is required. Install it and enable the Windows launcher or add Python to PATH.
:failure
pause
exit /b 1
