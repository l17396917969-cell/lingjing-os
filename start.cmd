@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ============================================================
echo   灵云智 一键启动（后端 4 服务 + 前端）
echo ============================================================
echo.

:: ── 1. 后端：venv 自检 + seed + 4 服务 + 端口验证（脚本内部已做）──
echo [1/3] 启动后端服务...
call "%~dp0backend\start-backend.cmd"
echo.

:: ── 2. 前端：新窗口构建+预览（vite preview 是常驻前台进程，必须独立窗口）──
::      用 cmd /k 保留窗口，构建失败时现场能看到报错
echo [2/3] 启动前端（新窗口构建+预览，首次构建约需 30-60 秒）...

:: 先清理占用 5173 的旧 vite 残留（前端窗口异常退出会留僵尸进程占住端口，
:: 导致重复双击 start.cmd 时 preview 报 "Port 5173 is already in use"）。
:: 只杀确实是 node 的，再 /T 连进程树一起带走。
for /f "tokens=5" %%K in ('netstat -ano -p tcp ^| findstr ":5173 " ^| findstr LISTENING') do (
  tasklist /fi "PID eq %%K" /fi "IMAGENAME eq node.exe" 2>nul | findstr /c:"%%K" >nul
  if not errorlevel 1 (
    taskkill /PID %%K /T /F >nul 2>&1
    echo        已清理占用 5173 的旧前端进程 PID %%K
  )
)

start "灵云智前端" cmd /k "cd /d "%~dp0frontend" && call start-frontend.cmd"
echo.

:: ── 3. 轮询 5173 就绪后自动开浏览器（最多等 120 秒）──
echo [3/3] 等待前端就绪（轮询 5173）...
set "READY="
for /l %%I in (1,1,60) do (
  if not defined READY (
    netstat -ano -p tcp | findstr ":5173 " | findstr LISTENING >nul && set "READY=1"
    if not defined READY ping -n 3 127.0.0.1 >nul
  )
)
echo.
if defined READY (
  echo 前端已就绪，正在打开浏览器...
  start "" http://localhost:5173
  echo.
  echo ============================================================
  echo   启动完成。访问地址：http://localhost:5173
  echo   关闭后端：backend\stop-backend.cmd
  echo   关闭前端：直接关掉"灵云智前端"那个窗口
  echo ============================================================
) else (
  echo 前端 120 秒内未就绪，请查看"灵云智前端"窗口里的构建日志。
  echo 后端状态可用 netstat -ano ^| findstr ":808" 检查。
)
echo.
pause
