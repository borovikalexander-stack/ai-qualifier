@echo off
setlocal

cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo .venv not found.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -m pytest -q

echo.
pause

endlocal
