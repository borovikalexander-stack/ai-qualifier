@echo off
setlocal

cd /d "%~dp0"

echo Running tests inside backend container...
echo.

docker compose exec backend pytest -q

echo.
pause

endlocal
