@echo off
setlocal

cd /d "%~dp0"

if not exist ".env" (
    echo Creating .env from .env.example...
    copy ".env.example" ".env" >nul
)

if not exist ".venv\Scripts\python.exe" (
    echo .venv not found. Create it and install dependencies first:
    echo   python -m venv .venv
    echo   .venv\Scripts\pip install -r requirements.txt
    echo.
    pause
    exit /b 1
)

echo Applying migrations...
".venv\Scripts\python.exe" -m alembic upgrade head
if errorlevel 1 (
    echo.
    echo Migration failed.
    pause
    exit /b 1
)

echo.
echo App will be available at:
echo   http://localhost:8000/admin/agents
echo.

".venv\Scripts\python.exe" -m uvicorn app.main:app --reload

endlocal
