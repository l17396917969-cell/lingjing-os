@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

:: 结束策略：先按 .pid_<port> 杀（venv 启动器是父进程，taskkill /T 连真正监听端口的
:: 子进程一起带走），再用 netstat 按端口兜底——清掉孤儿子进程或非本脚本启动的残留。
:: 绝不用 taskkill /im python.exe（会误杀机器上其它无关 python）。
echo === 结束后端进程 ===
for %%P in (8080 8082 8083 8084) do (
  :: 第一步：按 .pid 文件杀进程树
  if exist "%~dp0.pid_%%P" (
    set /p PID=<"%~dp0.pid_%%P"
    echo [stop] 端口 %%P -^> .pid PID !PID!
    tasklist /fi "PID eq !PID!" /fi "IMAGENAME eq python.exe" 2>nul | findstr /c:"!PID!" >nul
    if not errorlevel 1 (
      taskkill /PID !PID! /T /F >nul 2>&1
      echo        已结束 PID !PID! ^(含子进程^)
    ) else (
      echo        .pid PID !PID! 已不是运行中的 python^(已退出或仅剩子进程^)，转 netstat 兜底
    )
    del "%~dp0.pid_%%P" >nul 2>&1
  ) else (
    echo [stop] 端口 %%P 无 .pid 文件，转 netstat 兜底
  )
  :: 第二步：netstat 兜底——按端口查实际 LISTENING 的 PID，仍是 python 才杀
  for /f "tokens=5" %%K in ('netstat -ano -p tcp ^| findstr ":%%P " ^| findstr LISTENING') do (
    tasklist /fi "PID eq %%K" /fi "IMAGENAME eq python.exe" 2>nul | findstr /c:"%%K" >nul
    if not errorlevel 1 (
      taskkill /PID %%K /T /F >nul 2>&1
      echo        [netstat 兜底] 端口 %%P 残留 PID %%K 已结束
    )
  )
)

:: 端口验证：确认 4 个端口都已释放
echo === 端口验证(netstat) ===
for %%P in (8080 8082 8083 8084) do (
  netstat -ano -p tcp | findstr ":%%P " | findstr LISTENING >nul
  if errorlevel 1 ( echo   %%P  已释放 ) else ( echo   %%P  仍被占用^(可能有非本脚本启动的残留，netstat -ano 查 PID^) )
)
echo 后端已停止。
