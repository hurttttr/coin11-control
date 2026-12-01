@echo off
rem Coin11 Control - start backend (uvicorn, port 8000) and open browser.
rem Thin shell (scripts/start.bat): all logic lives in scripts/start.ps1, which derives the repo root itself.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
