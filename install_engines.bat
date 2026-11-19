@echo off
setlocal EnableExtensions
rem ===========================================================================
rem  Morpheus Studio - Step 3 vocal engines (ACE-Step 1.5, YuE2)
rem  Each engine gets its own isolated virtualenv under engines\<name>\.venv
rem  because their pinned torch/transformers versions conflict with each other
rem  and with the studio venv. MusicGen and Demucs live in the main .venv
rem  (installed by install.bat).
rem    install_engines.bat            -> tutti i motori
rem    install_engines.bat acestep    -> ACE-Step 1.5 only
rem    install_engines.bat yue        -> YuE2 only
rem    install_engines.bat minimax    -> MiniMax Music 3 only
rem  Model weights are downloaded on first use (ACE-Step ~10 GB, YuE2 ~8 GB).
rem ===========================================================================
cd /d "%~dp0"
set "ROOT=%~dp0"
set "TARGET=%~1"
if "%TARGET%"=="" set "TARGET=all"
set "ACE_SHA=ca1e85fe9430179831e6bc6be790c332190a3866"
set "YUE_SHA=1116bea76032bee5668e5f097294d082fa0b84f0"

where git >nul 2>nul || (echo [ERRORE] Git non trovato: installa Git for Windows. & exit /b 1)
where uv >nul 2>nul
if errorlevel 1 (
  echo [*] Installo uv ^(gestore pacchetti Python di Astral^)...
  powershell -NoProfile -ExecutionPolicy ByPass -Command "irm https://astral.sh/uv/install.ps1 | iex" || exit /b 1
  set "PATH=%USERPROFILE%\.local\bin;%PATH%"
)

if /i "%TARGET%"=="all" (call :acestep || exit /b 1 & call :yue || exit /b 1 & call :minimax || exit /b 1)
if /i "%TARGET%"=="acestep" call :acestep || exit /b 1
if /i "%TARGET%"=="yue" call :yue || exit /b 1
if /i "%TARGET%"=="minimax" call :minimax || exit /b 1
echo.
echo [OK] Motori vocali installati. Riavvia start.bat.
exit /b 0

:clone
rem %1 = url, %2 = dir, %3 = commit
if not exist "%~2\.git" (
  git init -q "%~2" || exit /b 1
  git -C "%~2" remote add origin %~1
)
git -C "%~2" fetch -q --depth 1 origin %~3 || exit /b 1
git -C "%~2" checkout -q --force FETCH_HEAD || exit /b 1
exit /b 0

:acestep
echo.
echo === ACE-Step 1.5 ^(torch 2.7.1 + CUDA 12.8, Python 3.12^) ===
set "ACE=%ROOT%engines\acestep"
call :clone https://github.com/ace-step/ACE-Step-1.5 "%ACE%\ACE-Step-1.5" %ACE_SHA% || exit /b 1
pushd "%ACE%\ACE-Step-1.5"
set "UV_PROJECT_ENVIRONMENT=%ACE%\.venv"
uv sync --frozen --python 3.12
set "RC=%ERRORLEVEL%"
set "UV_PROJECT_ENVIRONMENT="
popd
if not "%RC%"=="0" (echo [ERRORE] uv sync ACE-Step fallito. & exit /b 1)
"%ACE%\.venv\Scripts\python.exe" -c "import torch, acestep; print('ACE-Step OK, torch', torch.__version__, 'cuda', torch.cuda.is_available())" || exit /b 1
echo ok>"%ACE%\.venv\morpheus_ready"
exit /b 0

:yue
echo.
echo === YuE2 ^(torch 2.10.0 + CUDA 12.8, Python 3.12^) ===
set "YUE=%ROOT%engines\yue"
call :clone https://github.com/multimodal-art-projection/YuE "%YUE%\YuE" %YUE_SHA% || exit /b 1
if not exist "%YUE%\.venv\Scripts\python.exe" uv venv -q --python 3.12 "%YUE%\.venv" || exit /b 1
uv pip install -q --python "%YUE%\.venv\Scripts\python.exe" torch==2.10.0 --index-url https://download.pytorch.org/whl/cu128 || exit /b 1
uv pip install -q --python "%YUE%\.venv\Scripts\python.exe" "%YUE%\YuE" || exit /b 1
"%YUE%\.venv\Scripts\python.exe" -c "import torch, yue2; print('YuE2 OK, torch', torch.__version__, 'cuda', torch.cuda.is_available())" || exit /b 1
echo ok>"%YUE%\.venv\morpheus_ready"
exit /b 0

:minimax
echo.
echo === MiniMax Music 3 ^(diffusers ModularPipeline, FP8 locale, Python 3.12^) ===
set "MM=%ROOT%engines\minimax"
if not exist "%MM%\.venv\Scripts\python.exe" uv venv -q --python 3.12 "%MM%\.venv" || exit /b 1
uv pip install -q --python "%MM%\.venv\Scripts\python.exe" torch==2.7.1 --index-url https://download.pytorch.org/whl/cu128 || exit /b 1
uv pip install -q --python "%MM%\.venv\Scripts\python.exe" "diffusers>=0.40" transformers accelerate soundfile || exit /b 1
"%MM%\.venv\Scripts\python.exe" -c "import torch, diffusers; print('MiniMax OK, diffusers', diffusers.__version__, 'cuda', torch.cuda.is_available())" || exit /b 1
if not exist "%MM%\model_fp8\config.json" (echo [AVVISO] Pes i MiniMax non trovati in engines\minimax\model_fp8 - scaricali prima di generare. & exit /b 0)
echo ok>"%MM%\.venv\morpheus_ready"
exit /b 0
