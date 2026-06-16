@echo off
setlocal
cd /d "%~dp0"

set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"

:: 检测 venv 是否可用（换机器后路径失效则重建）
"%PYTHON_EXE%" --version >nul 2>&1
if errorlevel 1 (
  echo [setup] .venv 不可用，正在重建虚拟环境...
  if exist "%~dp0.venv" rmdir /s /q "%~dp0.venv"
  where python >nul 2>&1
  if errorlevel 1 (
    echo 错误：未找到系统 Python，请先安装 Python 3.11+
    pause
    exit /b 1
  )
  python -m venv "%~dp0.venv"
  if errorlevel 1 ( echo 创建 venv 失败 & pause & exit /b 1 )
  echo [setup] 正在安装依赖，请稍候...
  "%PYTHON_EXE%" -m pip install -r "%~dp0requirements.txt" -q
  if errorlevel 1 ( echo 依赖安装失败 & pause & exit /b 1 )
  echo [setup] 虚拟环境初始化完成
)

call "%~dp0start-8080.cmd"
ping -n 2 127.0.0.1 >nul
call "%~dp0start-8082.cmd"
ping -n 2 127.0.0.1 >nul
call "%~dp0start-8084.cmd"
ping -n 2 127.0.0.1 >nul
call "%~dp0start-8083.cmd"
echo 后端启动命令已全部发送，日志目录：.run-logs
