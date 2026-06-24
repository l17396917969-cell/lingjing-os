@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul

rem ===================================================================
rem  verify.cmd - 角色回归 Harness 编排入口 (零侵入,只验不改)
rem
rem  默认跑前 4 道快闸(任一失败即停):
rem    1. tsc --noEmit          前端类型门
rem    2. pytest                后端契约门(巡检引擎/白名单/处置文案回归)
rem    3. vitest run            前端单元测试门
rem    4. netstat 8082/8083     后端就绪探针(只探不起,没起就报错退出)
rem  截图回归(慢,探索期视觉天天变易误报)默认不跑,要加 --full / --screenshots:
rem    5. playwright 角色截图    截图回归(比对基线,出 diff 图,人看)
rem
rem  数据契约: 本脚本不碰任何数据文件(改文件会和常驻后端的
rem            _proposal_store 抢写)。截图前要保证数据干净,见 README。
rem
rem  跑法:
rem    harness\verify.cmd              日常快闸(前4道,不含截图)
rem    harness\verify.cmd --full       收口/发布前全套(含截图回归)
rem    harness\verify.cmd --update     更新截图基线(改了 UI 后,含截图并写基线)
rem ===================================================================

set "ROOT=%~dp0.."
set "FRONTEND=%ROOT%\frontend"
set "UPDATE_FLAG="
set "RUN_SCREENSHOTS="
:parse_args
if "%~1"=="" goto end_parse
if /i "%~1"=="--update" set "UPDATE_FLAG=--update-snapshots" & set "RUN_SCREENSHOTS=1"
if /i "%~1"=="--full" set "RUN_SCREENSHOTS=1"
if /i "%~1"=="--screenshots" set "RUN_SCREENSHOTS=1"
shift
goto parse_args
:end_parse

echo.
echo ====== 角色回归 Harness ======
echo.

rem ---- 闸 1: 前端类型门 ----
echo [1/5] tsc --noEmit ...
cd /d "%FRONTEND%"
call npx tsc --noEmit
if errorlevel 1 (
  echo.
  echo [FAIL] 类型检查未过,先修类型再跑。
  exit /b 1
)
echo [OK] 类型检查通过。
echo.

rem ---- 闸 2: 后端契约门 (巡检引擎 / 白名单 / 处置文案) ----
echo [2/5] pytest 后端契约 ...
cd /d "%ROOT%\backend"
call python -m pip install -q -r requirements.txt
if errorlevel 1 (
  echo.
  echo [FAIL] 后端测试依赖安装失败。
  exit /b 1
)
call python -m pytest
if errorlevel 1 (
  echo.
  echo [FAIL] 后端契约测试未过,先修后端再跑。
  exit /b 1
)
echo [OK] 后端契约测试通过。
echo.

rem ---- 闸 3: 前端单元测试门 ----
echo [3/5] vitest run ...
cd /d "%FRONTEND%"
call npx vitest run
if errorlevel 1 (
  echo.
  echo [FAIL] 单元测试未过。
  exit /b 1
)
echo [OK] 单元测试通过。
echo.

rem ---- 闸 4: 后端就绪探针(只探不起) ----
echo [4/5] 后端就绪探针 (8082 / 8083) ...
set "OK_8082="
set "OK_8083="
for /f "tokens=*" %%L in ('netstat -ano ^| findstr ":8082" ^| findstr "LISTENING"') do set "OK_8082=1"
for /f "tokens=*" %%L in ('netstat -ano ^| findstr ":8083" ^| findstr "LISTENING"') do set "OK_8083=1"
if not defined OK_8082 (
  echo.
  echo [FAIL] 8082 未监听。请先起后端: backend\start-backend.cmd
  exit /b 1
)
if not defined OK_8083 (
  echo.
  echo [FAIL] 8083 未监听。请先起后端: backend\start-backend.cmd
  exit /b 1
)
echo [OK] 8082 / 8083 均在监听。
echo.

rem ---- 闸 5: 角色截图回归 (默认跳过,--full/--screenshots/--update 才跑) ----
if not defined RUN_SCREENSHOTS (
  echo [5/5] 截图回归已跳过 ^(日常快闸^)。收口/发布前用 harness\verify.cmd --full 跑全套。
  echo.
  echo ====== 前 4 道快闸全部通过 ======
  endlocal
  exit /b 0
)
if defined UPDATE_FLAG (
  echo [5/5] playwright 角色截图 ^(更新基线^) ...
) else (
  echo [5/5] playwright 角色截图 ^(比对基线^) ...
)
cd /d "%FRONTEND%"
call npx playwright test role-screenshots %UPDATE_FLAG%
if errorlevel 1 (
  echo.
  echo [DIFF] 截图与基线不一致。打开报告看 diff 图,人来判断对错:
  echo        cd frontend ^&^& npx playwright show-report
  echo        确认是有意改动后,用 harness\verify.cmd --update 更新基线。
  exit /b 1
)
echo [OK] 角色截图回归通过。
echo.

echo ====== 全部通过 (含截图回归) ======
endlocal
exit /b 0
