@echo off
setlocal
cd /d "%~dp0"
if not exist ".run-logs" mkdir ".run-logs"
set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$p = Start-Process -FilePath '%PYTHON_EXE%' -ArgumentList 'agents_service\api.py' -WorkingDirectory '%~dp0' -RedirectStandardOutput '%~dp0.run-logs\server-8084.out.log' -RedirectStandardError '%~dp0.run-logs\server-8084.err.log' -WindowStyle Hidden -PassThru; $p.Id | Out-File -Encoding ascii -NoNewline '%~dp0.pid_8084'"
if errorlevel 1 exit /b %errorlevel%
echo 8084 启动命令已发送，日志见 .run-logs\server-8084.out.log
