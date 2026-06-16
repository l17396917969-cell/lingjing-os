@echo off
setlocal
cd /d "%~dp0"

where node >nul 2>&1
if errorlevel 1 (
  echo 错误：未找到 Node.js，请先安装 Node.js 18+
  pause
  exit /b 1
)

if not exist "%~dp0node_modules\.package-lock.json" (
  echo [setup] 未找到 node_modules，正在安装依赖...
  npm install
  if errorlevel 1 ( echo 依赖安装失败 & pause & exit /b 1 )
)

echo 启动前端开发服务器...
npm run dev
