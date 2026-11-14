@echo off
rem Avvio sviluppo: backend con autoreload + Vite dev server (hot reload) su :5173
cd /d "%~dp0"
start "Morpheus backend" cmd /k "cd backend && ..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000"
start "Morpheus frontend" cmd /k "cd frontend && npm run dev"
timeout /t 4 /nobreak >nul
start http://localhost:5173
