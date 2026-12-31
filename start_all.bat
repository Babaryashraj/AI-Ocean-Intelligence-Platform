@echo off
echo Launching AI Ocean Intelligence Platform (FastAPI + React)...
start "AI Ocean Intelligence - FastAPI" "%~dp0start_ai_service.bat"
timeout /t 2 /nobreak >nul
start "AI Ocean Intelligence - Frontend" "%~dp0start_frontend.bat"
echo Both services launched in separate windows:
echo   FastAPI Docs: http://127.0.0.1:8000/docs
echo   Frontend UI:  http://localhost:5173
