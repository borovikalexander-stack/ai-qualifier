@echo off
setlocal

cd /d "%~dp0"

echo Starting AI Qualifier...

docker --version >nul 2>&1
if errorlevel 1 (
    echo.
    echo Docker is not available. Install and start Docker Desktop first.
    echo https://www.docker.com/products/docker-desktop/
    echo.
    pause
    exit /b 1
)

if not exist ".env" (
    echo Creating .env from .env.example...
    copy ".env.example" ".env" >nul
)

echo.
echo App will be available at:
echo   http://localhost:8000/admin/agents
echo.
echo Press Ctrl+C in this window to stop containers.
echo.

docker compose up --build

endlocal
