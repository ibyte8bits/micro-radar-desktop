@echo off
rem Launch Micro Radar. Double-click hides the console via pyw/pythonw.
rem Extra arguments are passed through, for example: micro-radar.bat --demo
setlocal EnableExtensions
cd /d "%~dp0"

where pyw >nul 2>&1
if not errorlevel 1 (
    pyw "%~dp0micro_radar.py" %*
    exit /b %ERRORLEVEL%
)

where pythonw >nul 2>&1
if not errorlevel 1 (
    pythonw "%~dp0micro_radar.py" %*
    exit /b %ERRORLEVEL%
)

where py >nul 2>&1
if not errorlevel 1 (
    py "%~dp0micro_radar.py" %*
    exit /b %ERRORLEVEL%
)

python "%~dp0micro_radar.py" %*
exit /b %ERRORLEVEL%
