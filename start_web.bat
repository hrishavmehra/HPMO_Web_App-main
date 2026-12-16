@echo off
setlocal EnableExtensions EnableDelayedExpansion
title HPMO Web App Launcher

set "ROOT_DIR=%~dp0"
if "%ROOT_DIR:~-1%"=="\" set "ROOT_DIR=%ROOT_DIR:~0,-1%"
cd /d "%ROOT_DIR%"

echo ==================================================
echo   HPMO - HPC Memory Optimization Web Launcher
echo ==================================================
echo.

:: 1. Ensure .env exists (copy from .env.example on first run)
if not exist "%ROOT_DIR%\.env" (
    if exist "%ROOT_DIR%\.env.example" (
        echo [Setup] Creating .env from .env.example...
        copy /Y "%ROOT_DIR%\.env.example" "%ROOT_DIR%\.env" >nul
        echo [Note]  Update LLM_API_KEY in .env to enable AI recommendations.
        echo.
    )
)

:: 2. Locate Python (prefer local .venv, otherwise system python)
set "PYTHON_EXE="
set "NEED_VENV_SETUP=0"

if exist "%ROOT_DIR%\.venv\Scripts\python.exe" (
    set "PYTHON_EXE=%ROOT_DIR%\.venv\Scripts\python.exe"
) else (
    where python >nul 2>nul
    if errorlevel 1 (
        echo [Error] Python was not found in PATH. Please install Python 3.11+ and try again.
        pause
        exit /b 1
    )
    python -c "import fastapi, uvicorn, langchain_chroma, chromadb" >nul 2>nul
    if errorlevel 1 (
        set "NEED_VENV_SETUP=1"
    ) else (
        for /f "delims=" %%I in ('where python') do (
            if not defined PYTHON_EXE set "PYTHON_EXE=%%I"
        )
    )
)

if "%NEED_VENV_SETUP%"=="1" (
    echo [Setup] Creating Python virtual environment ^(.venv^)...
    python -m venv "%ROOT_DIR%\.venv"
    if errorlevel 1 (
        echo [Error] Failed to create .venv virtual environment.
        pause
        exit /b 1
    )
    set "PYTHON_EXE=%ROOT_DIR%\.venv\Scripts\python.exe"
    echo [Setup] Installing backend Python dependencies...
    "!PYTHON_EXE!" -m pip install -r "%ROOT_DIR%\backend\requirements.txt"
    if errorlevel 1 (
        echo [Error] Failed to install backend requirements.
        pause
        exit /b 1
    )
    echo.
) else (
    "!PYTHON_EXE!" -c "import fastapi, uvicorn" >nul 2>nul
    if errorlevel 1 (
        echo [Setup] Installing missing backend Python dependencies...
        "!PYTHON_EXE!" -m pip install -r "%ROOT_DIR%\backend\requirements.txt"
        if errorlevel 1 (
            echo [Error] Failed to install backend requirements.
            pause
            exit /b 1
        )
        echo.
    )
)

:: 3. Ensure ChromaDB knowledge base is restored
if not exist "%ROOT_DIR%\backend\data\chroma_db\chroma.sqlite3" (
    echo [Setup] Restoring packaged ChromaDB knowledge base...
    "!PYTHON_EXE!" "%ROOT_DIR%\backend\scripts\restore_kb.py"
    if errorlevel 1 (
        echo [Warn]  Knowledge base restore returned a warning. Continuing startup...
    )
    echo.
)

:: 4. Check Node.js & install frontend dependencies if missing
where node >nul 2>nul
if errorlevel 1 (
    echo [Error] Node.js was not found in PATH. Please install Node.js and try again.
    pause
    exit /b 1
)

if not exist "%ROOT_DIR%\frontend\node_modules" (
    echo [Setup] Installing frontend npm dependencies...
    pushd "%ROOT_DIR%\frontend"
    call npm.cmd install
    set "NPM_EXIT=!errorlevel!"
    popd
    if not "!NPM_EXIT!"=="0" (
        echo [Error] Failed to install frontend dependencies.
        pause
        exit /b 1
    )
    echo.
)

:: 5. Start Backend (FastAPI on port 8000) if not already listening
powershell -NoProfile -Command "try { $c = New-Object System.Net.Sockets.TcpClient('127.0.0.1', 8000); $c.Close(); exit 0 } catch { exit 1 }" >nul 2>nul
if errorlevel 1 (
    echo [Start] Launching HPMO Backend ^(http://127.0.0.1:8000^)...
    start "HPMO Backend (Port 8000)" /D "%ROOT_DIR%" cmd /k ""!PYTHON_EXE!" -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000 --reload"
) else (
    echo [Info]  Backend already running on port 8000.
)

:: 6. Start Frontend (Vite on port 5173) if not already listening
powershell -NoProfile -Command "try { $c = New-Object System.Net.Sockets.TcpClient('127.0.0.1', 5173); $c.Close(); exit 0 } catch { exit 1 }" >nul 2>nul
if errorlevel 1 (
    echo [Start] Launching HPMO Frontend ^(http://localhost:5173^)...
    start "HPMO Frontend (Port 5173)" /D "%ROOT_DIR%\frontend" cmd /k npm.cmd run dev
) else (
    echo [Info]  Frontend already running on port 5173.
)

:: 7. Wait until frontend responds, then open browser directly
echo.
echo [Wait]  Waiting for web app to become ready...
set "READY=0"
for /L %%I in (1,1,30) do (
    if "!READY!"=="0" (
        powershell -NoProfile -Command "try { $r = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:5173' -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>nul
        if not errorlevel 1 (
            set "READY=1"
        ) else (
            ping -n 2 127.0.0.1 >nul
        )
    )
)

echo [Open]  Opening http://localhost:5173 in your default browser...
start "" "http://localhost:5173"

echo.
echo HPMO Web App is running!
echo   Frontend : http://localhost:5173
echo   Backend  : http://127.0.0.1:8000/docs
echo.
echo Close the Backend and Frontend terminal windows to stop the servers.
ping -n 4 127.0.0.1 >nul
endlocal
