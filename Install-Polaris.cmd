@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0Install-Polaris.ps1"
if errorlevel 1 (
  pause
  exit /b 1
)
call "%LOCALAPPDATA%\Programs\Nekko Polaris\Start-Polaris.cmd"
