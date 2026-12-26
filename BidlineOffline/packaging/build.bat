@echo off
setlocal EnableExtensions
title Build BidlineOffline.exe
cd /d "%~dp0"

echo.
echo   BUILD BIDLINE OFFLINE INTO A SINGLE .EXE
echo   =======================================
echo.

rem ---- 1. Python 3.10 or newer
where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")
%PY% -c "import sys; raise SystemExit(0 if sys.version_info>=(3,10) else 1)" 2>nul
if errorlevel 1 (
  echo   Python 3.10 or newer is required. Install it from https://www.python.org/downloads/
  echo   ^(tick "Add python.exe to PATH"^), then run build.bat again.
  pause & exit /b 1
)

rem ---- 2. a clean build environment, kept out of the app's own .venv
echo   [1/3] Preparing a build environment ^(.buildvenv^) ...
if not exist ".buildvenv\Scripts\python.exe" %PY% -m venv .buildvenv || (echo   Could not create .buildvenv & pause & exit /b 1)
set "VPY=.buildvenv\Scripts\python.exe"
"%VPY%" -m pip install --upgrade pip >nul

echo   [2/3] Installing the libraries and PyInstaller ^(needs internet^) ...
"%VPY%" -m pip install -r "..\requirements.txt" pywebview pyinstaller pywin32 "onnxruntime>=1.17" || (echo   Install failed. & pause & exit /b 1)

rem ---- 3. Bidline's own source as a zip for the source folder (GNU AGPL: it goes with the exe), then freeze into one exe
"%VPY%" "..\app\sourcezip.py" "..\source\bidline-source.zip" || (echo   Could not write the source zip. & pause & exit /b 1)
rem ---- 3. freeze into one exe
echo   [3/3] Building BidlineOffline.exe ^(a few minutes^) ...
"%VPY%" -m PyInstaller --noconfirm --clean bidline.spec || (echo   Build failed - see the messages above. & pause & exit /b 1)
if not exist "dist\BidlineOffline.exe" (echo   The build did not produce the exe. & pause & exit /b 1)
echo.
echo   Built:  %~dp0dist\BidlineOffline.exe   ^(this runs on its own - nothing else needed^)
echo.

rem ---- 4. optional: wrap it into one Setup.exe if Inno Setup is installed (its installer does not add it to PATH)
set "ISCC="
for /f "delims=" %%I in ('where ISCC 2^>nul') do if not defined ISCC set "ISCC=%%I"
if not defined ISCC if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if defined ISCC goto :have_iscc
echo   To also build a one-click installer (Setup.exe with Start-menu and Desktop shortcuts),
echo   install Inno Setup 6 from https://jrsoftware.org/isdl.php and run build.bat again.
goto :finish
:have_iscc
echo   Building the installer with Inno Setup ...
"%ISCC%" installer.iss || (echo   Inno Setup reported an error - see above. & pause & exit /b 1)
echo   Built:  %~dp0Output\BidlineOffline-Setup.exe
:finish
echo.
echo   Done.
pause
