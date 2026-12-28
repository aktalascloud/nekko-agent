@echo off
setlocal
cd /d "%~dp0"
set "NEKKO_DATA_DIR=%~dp0profile"
if not defined NEKKO_MODELS set "NEKKO_MODELS=C:\AI\MODELS"
if not exist "%~dp0runtime\NekkoAgent.exe" (
  echo Build the runtime first. See scripts\polaris\README.md
  exit /b 1
)
start "" "%~dp0runtime\NekkoAgent.exe"
