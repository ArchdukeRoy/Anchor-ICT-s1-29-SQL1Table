@echo off
cd /d "%~dp0"

echo Starting Anchor backend...
start "Anchor Backend" cmd /k "python -m uvicorn backend.api.main:app --host 0.0.0.0 --port 8000 --reload"

echo Starting Anchor frontend...
start "Anchor Frontend" cmd /k "npm run dev"

echo Both servers are starting.
echo   Backend:  http://localhost:8000
echo   Frontend: http://localhost:5173
