@echo off
setlocal
cd /d "%~dp0"
title Bidline Offline - setup
echo.
echo  BIDLINE OFFLINE - one-time setup
echo  ================================
echo.
call :find_python
if not defined PY (
  echo  A 64-bit Python 3.10 or newer is required.
  echo  Install it from https://www.python.org/downloads/  ^(tick "Add python.exe to PATH"^), then run setup.bat again.
  call :hold & exit /b 1
)
echo  [1/5] Preparing a private Python environment in .venv ...
if not exist ".venv\" goto :venv_new
".venv\Scripts\python.exe" -c "import sys, sysconfig, pip; sys.exit(0 if sys.version_info >= (3, 10) and sysconfig.get_platform() == 'win-amd64' else 1)" >nul 2>nul
if "%errorlevel%"=="0" goto :venv_ok
echo     The earlier environment no longer works ^(its Python was removed or changed^), so it is made again.
rmdir /s /q ".venv" 2>nul
if exist ".venv\" (echo  The folder .venv is in use. Close Bidline, then run setup.bat again. & call :hold & exit /b 1)
:venv_new
%PY% -m venv .venv
if not "%errorlevel%"=="0" (echo  Could not create the environment. & call :hold & exit /b 1)
:venv_ok
echo  [2/5] Installing libraries (needs internet this one time) ...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if not "%errorlevel%"=="0" (echo  Library install failed. Close Bidline if it is open, then run setup.bat again. & call :hold & exit /b 1)
".venv\Scripts\python.exe" app\checksetup.py
if not "%errorlevel%"=="0" (call :hold & exit /b 1)
echo     Desktop window library (pywebview) ...
".venv\Scripts\python.exe" -m pip install "pywebview>=5.3"
if not "%errorlevel%"=="0" echo     pywebview did not install: Bidline will open in an Edge app window instead.
echo     Second look at floor plans (onnxruntime, optional) ...
".venv\Scripts\python.exe" -m pip install --only-binary :all: "onnxruntime>=1.17" >nul 2>nul
if not "%errorlevel%"=="0" echo     onnxruntime did not install: Fix the walls works without the second look for missed walls.
echo     Revit file reader (rvt, optional) ...
".venv\Scripts\python.exe" -m pip install --only-binary :all: "rvt==0.30.0" >nul 2>nul
if not "%errorlevel%"=="0" echo     The .rvt reader did not install: the building modeler offers to set it up when you open a Revit file.
echo  [3/5] Training the starter ML models ...
".venv\Scripts\python.exe" -c "import sys; sys.path.insert(0,'app'); import ml; print('   ', ml.train())"
".venv\Scripts\python.exe" app\checksetup.py --program
if not "%errorlevel%"=="0" (call :hold & exit /b 1)

rem ---- 4. the local AI model: optional, only for scanned drawings and photos, so ask first
echo  [4/5] Local AI model for scanned drawings (optional) ...
if not exist "userdata\" mkdir "userdata" 2>nul
set "MODELS=%USERPROFILE%\.ollama\models"
if defined OLLAMA_MODELS set "MODELS=%OLLAMA_MODELS%"
if not exist "%MODELS%\manifests\registry.ollama.ai\library\qwen2.5vl\7b" goto :ai_ask
echo     Already installed: the qwen2.5vl:7b vision model.
goto :ai_done
:ai_ask
echo     Bidline can read scanned drawings and photos with a vision model that runs on this PC
echo     (Ollama plus the qwen2.5vl:7b model, about 6 GB). Digital PDF plans do not need it.
choice /c YN /t 120 /d N /n /m "     Download and set it up now? [Y/N] (No after 2 minutes) "
if errorlevel 2 goto :ai_skip
rem no answer at all (the question could not be asked, or it was interrupted) is a No as well
if not errorlevel 1 goto :ai_skip
call :find_ollama
if defined OLLAMA goto :ai_pull
where winget >nul 2>nul
if errorlevel 1 goto :ai_manual
echo     Installing Ollama with winget ...
winget install -e --id Ollama.Ollama --accept-package-agreements --accept-source-agreements
call :find_ollama
if not defined OLLAMA goto :ai_manual
:ai_pull
tasklist /fi "imagename eq ollama.exe" | find /i "ollama.exe" >nul || start "" /min "%OLLAMA%" serve
timeout /t 5 /nobreak >nul
echo     Downloading the vision model qwen2.5vl:7b (about 6 GB) ...
"%OLLAMA%" pull qwen2.5vl:7b
goto :ai_done
:ai_manual
echo     Ollama could not be installed automatically. Get it from https://ollama.com/download,
echo     then run setup.bat again to download the model.
goto :ai_done
:ai_skip
echo     Skipped. To add it later, run setup.bat again.
:ai_done
type nul > "userdata\ai_offer_done"

rem ---- 5. the Takeoff Workbench's agent server: optional, for AI agents that measure on a project. Needs Node.js.
echo  [5/5] Takeoff Workbench agent server (optional) ...
if not exist "workbench-agent\agent\package.json" goto :agent_done
if exist "workbench-agent\agent\node_modules\@modelcontextprotocol\sdk" if exist "workbench-agent\agent\node_modules\pdfjs-dist" if exist "workbench-agent\agent\node_modules\pdf-lib" (
  echo     Already set up.
  goto :agent_done
)
where node >nul 2>nul
if errorlevel 1 (
  echo     Skipped: Node.js is not on this PC. The Takeoff Workbench itself does not need it.
  echo     To use the agent server, install Node.js from https://nodejs.org ^(the LTS version^), then run setup.bat
  echo     again or press Set up under Agent server on a project's Takeoff tab.
  goto :agent_done
)
echo     Installing its libraries (needs internet this one time) ...
pushd "workbench-agent\agent"
call npm ci --omit=dev --no-audit --no-fund --ignore-scripts >nul 2>nul
if errorlevel 1 (echo     Its libraries did not install. Bidline works without it; press Set up on a project's Takeoff tab to try again.) else (echo     Agent server ready.)
popd
:agent_done
echo.
echo  Setup finished. Start Bidline with Bidline.bat (its own window) or run.bat (with a console window).
echo.
call :hold
exit /b 0

rem ---- finds ollama.exe, also right after winget installed it (this window's PATH is not refreshed yet)
:find_ollama
set "OLLAMA="
for /f "delims=" %%O in ('where ollama 2^>nul') do if not defined OLLAMA set "OLLAMA=%%O"
if defined OLLAMA goto :eof
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
goto :eof

rem ---- finds a 64-bit Python 3.10 or newer: the libraries come ready-made only for that kind
:find_python
set "PY="
call :py_try py -3
call :py_try python
call :py_try py -3.12
call :py_try py -3.13
call :py_try py -3.11
call :py_try py -3.14
call :py_try "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
goto :eof

:py_try
if defined PY goto :eof
%* -c "import sys, sysconfig; sys.exit(0 if sys.version_info >= (3, 10) and sysconfig.get_platform() == 'win-amd64' else 1)" >nul 2>nul
if "%errorlevel%"=="0" set PY=%*
goto :eof

rem ---- waits for a key when setup.bat is run on its own; under the one-click installer (RW_INSTALLER set) it carries on
:hold
if not defined RW_INSTALLER pause
goto :eof
