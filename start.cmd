@echo off
setlocal
cd /d "%~dp0"
powershell -NoProfile -Command "try { $s=Invoke-RestMethod 'http://127.0.0.1:8842/api/state' -TimeoutSec 2; if ($s.modules -and $s.settings) { exit 0 } } catch {}; exit 1"
if not errorlevel 1 (
  start "" "http://127.0.0.1:8842/"
  exit /b 0
)
where uv >nul 2>nul
if errorlevel 1 (
  echo uv is required. Install uv and reopen this launcher.
  pause
  exit /b 1
)
uv sync --locked
if errorlevel 1 (
  pause
  exit /b 1
)
echo.
echo Backend Studio: http://127.0.0.1:8842/
echo Press Ctrl+C in this window to stop.
".venv\Scripts\python.exe" -m uvicorn app:app --host 127.0.0.1 --port 8842
if errorlevel 1 pause
