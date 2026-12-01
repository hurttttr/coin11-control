@echo off
rem Coin11 Control - dev mode: backend (uvicorn --reload) + frontend (vite dev, port 6173).
rem Thin shell (scripts/dev.bat): all logic lives in scripts/dev.ps1, which derives the repo root itself.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0dev.ps1" %*
