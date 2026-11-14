@echo off
setlocal
title Morpheus Studio
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Ambiente non trovato: esegui prima install.bat
    pause & exit /b 1
)
if not exist "frontend\dist\index.html" (
    echo Build frontend mancante: esegui install.bat
    pause & exit /b 1
)
if "%MORPHEUS_PORT%"=="" set "MORPHEUS_PORT=8000"
set "PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True"
echo.
echo   MORPHEUS STUDIO  ^>  http://127.0.0.1:%MORPHEUS_PORT%
echo   (chiudi questa finestra per spegnere lo studio)
echo.
start "" /b cmd /c "timeout /t 3 /nobreak >nul & start http://127.0.0.1:%MORPHEUS_PORT%"
cd backend
"..\.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port %MORPHEUS_PORT%
pause
endlocal
