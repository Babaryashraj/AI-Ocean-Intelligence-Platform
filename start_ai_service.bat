@echo off
title AI Ocean Intelligence - FastAPI AI Service
cd /d "%~dp0ai_service"
if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Python 3.11 virtual environment not found at ai_service\.venv\Scripts\python.exe
    pause
    exit /b 1
)
echo Starting AI Ocean Intelligence FastAPI service on http://127.0.0.1:8000 ...
echo (Press Ctrl+C to stop)
".venv\Scripts\python.exe" -m uvicorn main:app --host 127.0.0.1 --port 8000
