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

echo [build] 正在构建前端产物（npm run build）...
call npm run build
if errorlevel 1 ( echo 构建失败 & pause & exit /b 1 )

echo [serve] 启动前端静态服务 http://localhost:5173 ...
echo 这个窗口会一直开着（前端在里面跑），不要关闭它。
npx vite preview --port 5173 --strictPort
