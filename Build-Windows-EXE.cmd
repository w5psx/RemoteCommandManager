@echo off
cd /d "%~dp0"
py -3 -m pip install pyinstaller pywinpty cryptography
if errorlevel 1 goto fail
py -3 -m PyInstaller --noconfirm --onefile --windowed --name RemoteCommandManager --collect-all winpty --add-data "terminal_assets;terminal_assets" remote_manager.py
if errorlevel 1 goto fail
echo EXE created in dist\RemoteCommandManager.exe
pause
exit /b 0
:fail
echo Build failed. Review the messages above.
pause
exit /b 1
