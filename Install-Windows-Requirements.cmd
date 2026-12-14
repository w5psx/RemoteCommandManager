@echo off
cd /d "%~dp0"
py -3 -m pip install pywinpty
if errorlevel 1 echo Installation failed. Check Python and network access.
pause
