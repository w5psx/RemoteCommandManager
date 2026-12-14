@echo off
cd /d "%~dp0"
py -3.14 -m pip install pyinstaller==6.22.3 pywinpty==3.1.2 cryptography==51.0.1
if errorlevel 1 exit /b 1
py -3.14 build_release.py
if errorlevel 1 exit /b 1
echo Tested release EXE created in output. Keep your existing dist folder and publisher key.
