@echo off
cd /d "%~dp0"
where pyw >nul 2>&1
if not errorlevel 1 (start "" pyw -3 remote_manager.py & exit /b)
where pythonw >nul 2>&1
if not errorlevel 1 (start "" pythonw remote_manager.py & exit /b)
echo Install Python 3 with Tcl/Tk from python.org, then try again.
pause
