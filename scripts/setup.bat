@echo off
rem Coin11 Control - one-click environment setup (idempotent).
rem Thin shell (scripts/setup.bat): all logic lives in scripts/setup.ps1, which derives the repo root itself.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" %*
pause
