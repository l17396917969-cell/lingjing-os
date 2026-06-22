@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ============================================================
echo   LINGJING DEV mode (4 backends + frontend npm run dev)
echo ============================================================
echo.

:: ── 1. backend: venv self-check + seed + 4 services + port verify ──
echo [1/3] starting backend services...
call "%~dp0backend\start-backend.cmd"
echo.

:: ── 2. frontend dev: new window runs npm run dev (HMR, reads source) ──
echo [2/3] starting frontend (npm run dev, hot reload, reads source)...

:: clean up any stale vite squatting on 5173 (only if it is node.exe)
for /f "tokens=5" %%K in ('netstat -ano -p tcp ^| findstr ":5173 " ^| findstr LISTENING') do (
  tasklist /fi "PID eq %%K" /fi "IMAGENAME eq node.exe" 2>nul | findstr /c:"%%K" >nul
  if not errorlevel 1 (
    taskkill /PID %%K /T /F >nul 2>&1
    echo        cleaned stale frontend PID %%K on 5173
  )
)

start "LINGJING frontend (dev)" cmd /k "cd /d "%~dp0frontend" && npm run dev -- --port 5173 --strictPort"
echo.

:: ── 3. poll 5173 then open browser (wait up to 120s) ──
echo [3/3] waiting for frontend (polling 5173)...
set "READY="
for /l %%I in (1,1,60) do (
  if not defined READY (
    netstat -ano -p tcp | findstr ":5173 " | findstr LISTENING >nul && set "READY=1"
    if not defined READY ping -n 3 127.0.0.1 >nul
  )
)
echo.
if defined READY (
  echo frontend ready, opening browser...
  start "" http://localhost:5173
  echo.
  echo ============================================================
  echo   DEV ready: http://localhost:5173  (source + HMR)
  echo   stop backend: backend\stop-backend.cmd
  echo   stop frontend: close the "LINGJING frontend (dev)" window
  echo ============================================================
) else (
  echo frontend not ready in 120s, check the "LINGJING frontend (dev)" window.
  echo backend status: netstat -ano ^| findstr ":808"
)
echo.
pause
