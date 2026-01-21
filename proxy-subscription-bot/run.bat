@echo off
cd /d "%~dp0"
chcp 65001 >nul 2>&1
title Lynx VPN Bot

echo.
echo ========================================
echo        Lynx VPN Bot + Ngrok
echo ========================================
echo.

:: Kill old processes
echo [1/2] Stopping old processes...
taskkill /F /IM ngrok.exe >nul 2>&1
taskkill /F /IM python.exe >nul 2>&1
timeout /t 2 /nobreak >nul

:: Start Python script
echo [2/2] Launching manager...
call venv\Scripts\activate
python start_with_ngrok.py

pause