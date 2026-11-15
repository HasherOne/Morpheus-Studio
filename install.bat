@echo off
setlocal EnableExtensions EnableDelayedExpansion
title Morpheus Studio - Installer
cd /d "%~dp0"

echo.
echo  ==============================================================
echo    M O R P H E U S   S T U D I O   -   Installer (Windows)
echo    PyTorch CUDA 12.x  +  FastAPI backend  +  React frontend
echo  ==============================================================
echo.

rem ---- CUDA wheel channel (cu126 = CUDA 12.6, ottimo per RTX 40xx / Ada) ----
if "%MORPHEUS_CUDA%"=="" set "MORPHEUS_CUDA=cu126"
set "TORCH_INDEX=https://download.pytorch.org/whl/%MORPHEUS_CUDA%"

rem ---- 1. Python: preferisci 3.12 (miglior compatibilita' con PyTorch/AI libs) ----
set "PY="
for %%V in (3.12 3.11 3.13) do (
    if not defined PY (
        py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
    )
)
if not defined PY (
    python -c "import sys; assert (3,10)<=sys.version_info[:2]<=(3,13)" >nul 2>&1 && set "PY=python"
)
if not defined PY (
    echo [ERRORE] Serve Python 3.10 - 3.13 ^(consigliato 3.12^). Scaricalo da https://www.python.org/downloads/
    pause & exit /b 1
)
for /f "delims=" %%i in ('%PY% -c "import sys; print(sys.version.split()[0])"') do set "PYVER=%%i"
echo [1/6] Python %PYVER% trovato  ^(%PY%^)

rem ---- 2. Virtualenv ----
if not exist ".venv\Scripts\python.exe" (
    echo [2/6] Creo l'ambiente virtuale .venv ...
    %PY% -m venv .venv || (echo [ERRORE] creazione venv fallita & pause & exit /b 1)
) else (
    echo [2/6] Ambiente virtuale .venv gia' presente
)
set "VPY=%cd%\.venv\Scripts\python.exe"
"%VPY%" -m pip install --upgrade pip setuptools wheel --quiet || (echo [ERRORE] pip upgrade fallito & pause & exit /b 1)

rem ---- 3. GPU check ----
where nvidia-smi >nul 2>&1
if %errorlevel%==0 (
    for /f "delims=" %%g in ('nvidia-smi --query-gpu^=name^,memory.total^,driver_version --format^=csv^,noheader') do echo [3/6] GPU: %%g
) else (
    echo [3/6] ATTENZIONE: nvidia-smi non trovato. Installa il driver NVIDIA aggiornato.
)

rem ---- 4. PyTorch CUDA 12.x (prima di tutto il resto, dal canale ufficiale) ----
echo [4/6] Installo PyTorch + torchaudio ^(%MORPHEUS_CUDA%^) ... ^(~2.5 GB, puo' richiedere qualche minuto^)
"%VPY%" -c "import torch,sys; sys.exit(0 if torch.version.cuda and torch.version.cuda.startswith('12') else 1)" >nul 2>&1
if %errorlevel%==0 (
    echo       PyTorch CUDA 12.x gia' installato, salto.
) else (
    "%VPY%" -m pip uninstall -y torch torchaudio torchvision >nul 2>&1
    "%VPY%" -m pip install torch torchaudio --index-url %TORCH_INDEX% || (echo [ERRORE] installazione PyTorch fallita & pause & exit /b 1)
)

rem ---- 5. Dipendenze backend (con vincolo per non toccare torch) ----
echo [5/6] Installo le dipendenze backend ^(FastAPI, Transformers/MusicGen, Demucs^) ...
"%VPY%" -c "import torch; print('torch=='+torch.__version__)" > "%TEMP%\morpheus_constraints.txt" 2>nul
"%VPY%" -m pip install -r backend\requirements.txt -c "%TEMP%\morpheus_constraints.txt" || (echo [ERRORE] dipendenze backend fallite & pause & exit /b 1)

rem ---- 6. Frontend React (build di produzione servita da FastAPI) ----
where node >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERRORE] Node.js non trovato. Installa Node 20+ da https://nodejs.org/ e rilancia install.bat
    pause & exit /b 1
)
for /f "delims=" %%n in ('node -v') do echo [6/6] Node %%n - build del frontend ...
pushd frontend
call npm ci --no-audit --no-fund || call npm install --no-audit --no-fund || (popd & echo [ERRORE] npm install fallito & pause & exit /b 1)
call npm run build || (popd & echo [ERRORE] build frontend fallita & pause & exit /b 1)
popd

echo.
echo  ---------------------- Verifica CUDA ----------------------
"%VPY%" -c "import torch; ok=torch.cuda.is_available(); print('torch', torch.__version__, '| CUDA', torch.version.cuda, '| GPU:', torch.cuda.get_device_name(0) if ok else 'NON DISPONIBILE'); print('Compute capability:', torch.cuda.get_device_capability(0) if ok else '-'); print('FP8 Tensor Core (Ada sm_89):', ok and torch.cuda.get_device_capability(0)>=(8,9))"
echo  -----------------------------------------------------------
echo.
rem ---- Motori vocali Step 3 (ACE-Step 1.5, YuE2) in ambienti isolati ----
if /i "%~1"=="--engines" (call install_engines.bat || (echo [ERRORE] installazione motori vocali fallita & pause & exit /b 1))
echo  MusicGen-Large e Demucs sono pronti ^(pesi scaricati al primo uso^).
echo  Per ACE-Step e YuE2 ^(Beat + Voce^): install_engines.bat  oppure  install.bat --engines
echo  Installazione completata.  Avvia lo studio con:  start.bat
echo.
pause
endlocal
