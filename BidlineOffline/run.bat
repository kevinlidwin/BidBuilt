@echo off
cd /d "%~dp0"
title Bidline Offline
if not exist ".venv\Scripts\python.exe" (
  echo Run setup.bat first.
  pause & exit /b 1
)
where ollama >nul 2>nul && (tasklist /fi "imagename eq ollama.exe" | find /i "ollama.exe" >nul || start "" /min ollama serve)
".venv\Scripts\python.exe" app\server.py
pause
