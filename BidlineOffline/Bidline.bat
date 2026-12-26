@echo off
rem Opens Bidline Offline in its own window. Closing the window closes Bidline.
rem (run.bat starts it with a console window instead, which is handy for troubleshooting.)
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" goto :go
echo Bidline is not set up yet: double-click setup.bat first.
pause
exit /b 1
:go
start "" ".venv\Scripts\pythonw.exe" "%~dp0app\desktop.py"
