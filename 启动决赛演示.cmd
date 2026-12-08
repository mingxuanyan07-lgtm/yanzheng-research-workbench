@echo off
setlocal
if not exist "%~dp0webapp\.venv\Scripts\python.exe" (
  echo Run webapp\Setup-Workbench.ps1 to install the local runtime.
  pause
  exit /b 1
)
"%~dp0webapp\.venv\Scripts\python.exe" -X utf8 -B "%~dp0scripts\start_competition_demo.py"
if errorlevel 1 pause
