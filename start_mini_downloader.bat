@echo off
title All-in-One Downloader Mini App
echo ========================================================
echo       All-in-One Media Downloader - Mobile Mini App
echo ========================================================
echo.
echo Starting Unified Backend & Telegram Bot (Port 8001)...
start "Downloader Backend & Bot" cmd /k "cd /d %~dp0backend && ..\..\backend\venv\Scripts\python.exe -m uvicorn main:app --host 0.0.0.0 --port 8001 --reload"

timeout /t 2 >nul

echo Starting Frontend Dev Server (Port 5174)...
start "Downloader Frontend" cmd /k "cd /d %~dp0frontend && npm run dev"

echo.
echo ========================================================
echo  Local API & Static: http://localhost:8001
echo  Local UI Dev:       http://localhost:5174
echo  To connect with Telegram from anywhere, run:
echo    python start_cloudflare_tunnel.py
echo ========================================================
echo.
