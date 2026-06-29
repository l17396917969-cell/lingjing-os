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

:: .env 首次自动生成（已存在则不覆盖，保留用户自定义值）
if not exist "%~dp0.env" (
  echo [setup] 未找到 .env，从 .env.example 自动生成...
  copy /Y "%~dp0.env.example" "%~dp0.env" >nul
)

:: 飞轮运行时状态文件:首次启动从 seed/ 拷贝干净基线(已存在则保留现场累积态,不覆盖)
for %%F in (proposals.json patterns.json scenario_knowledge.json prediction_traces.json) do (
  if not exist "%~dp0%%F" (
    echo [seed] 初始化运行时状态 %%F
    copy /Y "%~dp0seed\%%F" "%~dp0%%F" >nul
  )
)
:: 意图日志在 .data/ 子目录,先建目录再拷贝(intent_signals.json 为派生产物,不 seed)
if not exist "%~dp0.data\intent_logs.jsonl" (
  echo [seed] 初始化运行时状态 .data\intent_logs.jsonl
  if not exist "%~dp0.data" mkdir "%~dp0.data"
  copy /Y "%~dp0seed\intent_logs.jsonl" "%~dp0.data\intent_logs.jsonl" >nul
)

call "%~dp0start-8080.cmd"
ping -n 2 127.0.0.1 >nul
call "%~dp0start-8082.cmd"
ping -n 2 127.0.0.1 >nul
call "%~dp0start-8084.cmd"
ping -n 2 127.0.0.1 >nul
call "%~dp0start-8083.cmd"
echo 后端启动命令已全部发送，日志目录：.run-logs

:: 端口验证:轮询每个端口直到 LISTENING(各 15 次 x 1s 超时),给现场一个明确的就绪/失败信号
echo === 端口验证(netstat) ===
for %%P in (8080 8082 8083 8084) do (
  set "READY="
  for /l %%I in (1,1,15) do (
    if not defined READY (
      netstat -ano -p tcp | findstr ":%%P " | findstr LISTENING >nul && set "READY=1"
      if not defined READY ping -n 2 127.0.0.1 >nul
    )
  )
  if defined READY ( echo   %%P  LISTENING ) else ( echo   %%P  未就绪^(超时^),看 .run-logs\server-%%P.err.log )
)
