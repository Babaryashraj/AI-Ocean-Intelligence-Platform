@echo off
title AI Ocean Intelligence - React Frontend
cd /d "%~dp0frontend"
if not exist "node_modules" (
    echo [INFO] Installing frontend dependencies...
    call npm install
)
echo Starting Vite dev server on http://localhost:5173 ...
call npm run dev
