#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════
# Factory OS — 远程服务器一键部署/更新脚本
# 在远程服务器 (43.142.255.191) 上执行
#
# 用法:
#   bash deploy.sh          # 更新代码 + 重启所有服务
#   bash deploy.sh pull     # 仅拉取最新代码
#   bash deploy.sh restart  # 仅重启服务（不拉取代码）
#   bash deploy.sh status   # 查看服务状态
#   bash deploy.sh seed     # 重新 seed Neo4j 本体数据
# ═══════════════════════════════════════════════════════════════════

set -euo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

header() { echo -e "\n${CYAN}═══ $1 ═══${NC}\n"; }
ok()     { echo -e "${GREEN}✅ $1${NC}"; }
warn()   { echo -e "${YELLOW}⚠️  $1${NC}"; }
fail()   { echo -e "${RED}❌ $1${NC}"; }

# ── Config ─────────────────────────────────────────────────────────
PROJECT_DIR="${PROJECT_DIR:-$(cd "$(dirname "$0")" && pwd)}"
BRANCH="${BRANCH:-cursor/mcp-127e}"
VENV_DIR="$PROJECT_DIR/.venv"

# Service PIDs
PID_MCP="$PROJECT_DIR/.pid_mcp"
PID_ONTOLOGY="$PROJECT_DIR/.pid_ontology"
PID_ORCHESTRATOR="$PROJECT_DIR/.pid_orchestrator"

cd "$PROJECT_DIR"

# ── Functions ──────────────────────────────────────────────────────

ensure_venv() {
    if [ ! -d "$VENV_DIR" ]; then
        header "创建 Python 虚拟环境"
        python3 -m venv "$VENV_DIR"
    fi
    source "$VENV_DIR/bin/activate"
    pip install -q -r requirements.txt neo4j openai fastapi uvicorn 2>/dev/null
}

pull_code() {
    header "拉取最新代码"
    git fetch origin "$BRANCH"
    git checkout "$BRANCH" 2>/dev/null || git checkout -b "$BRANCH" "origin/$BRANCH"
    git pull origin "$BRANCH"
    ok "代码已更新到最新"
    echo "  $(git log --oneline -1)"
}

stop_service() {
    local name=$1 pidfile=$2
    if [ -f "$pidfile" ]; then
        local pid=$(cat "$pidfile")
        if kill -0 "$pid" 2>/dev/null; then
            kill "$pid" 2>/dev/null
            sleep 1
            kill -9 "$pid" 2>/dev/null || true
            ok "已停止 $name (PID $pid)"
        fi
        rm -f "$pidfile"
    fi
}

stop_all() {
    header "停止所有服务"
    stop_service "MCP Server (8080)" "$PID_MCP"
    stop_service "Ontology API (8082)" "$PID_ONTOLOGY"
    stop_service "Orchestrator (8083)" "$PID_ORCHESTRATOR"

    # Also kill by port as fallback
    for port in 8080 8082 8083; do
        local pid=$(lsof -ti :$port 2>/dev/null || true)
        if [ -n "$pid" ]; then
            kill $pid 2>/dev/null || true
            warn "Kill 端口 $port 残留进程 (PID $pid)"
        fi
    done
}

start_all() {
    header "启动所有服务"
    source "$VENV_DIR/bin/activate"

    # 1. MCP Server (port 8080)
    echo "  启动 MCP Server (8080)..."
    nohup python server.py > /tmp/mcp_server.log 2>&1 &
    echo $! > "$PID_MCP"
    ok "MCP Server PID $(cat $PID_MCP)"

    # 2. Ontology API (port 8082)
    echo "  启动 Ontology API (8082)..."
    nohup python ontology/api.py > /tmp/ontology_api.log 2>&1 &
    echo $! > "$PID_ONTOLOGY"
    ok "Ontology API PID $(cat $PID_ONTOLOGY)"

    # 3. Orchestrator (port 8083)
    echo "  启动 Orchestrator (8083)..."
    nohup python orchestrator.py > /tmp/orchestrator.log 2>&1 &
    echo $! > "$PID_ORCHESTRATOR"
    ok "Orchestrator PID $(cat $PID_ORCHESTRATOR)"

    sleep 3
}

check_status() {
    header "服务状态"
    for item in "MCP Server|8080|$PID_MCP" "Ontology API|8082|$PID_ONTOLOGY" "Orchestrator|8083|$PID_ORCHESTRATOR"; do
        IFS='|' read -r name port pidfile <<< "$item"
        local pid=""
        [ -f "$pidfile" ] && pid=$(cat "$pidfile")

        local running=false
        if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
            running=true
        fi

        local http_ok=false
        local code=$(curl -s -o /dev/null -w "%{http_code}" --connect-timeout 2 "http://localhost:$port/" 2>/dev/null || echo "000")
        [ "$code" != "000" ] && http_ok=true

        if $running && $http_ok; then
            ok "$name (端口 $port) — 运行中 (PID $pid, HTTP $code)"
        elif $running; then
            warn "$name (端口 $port) — 进程在运行 (PID $pid) 但 HTTP 无响应"
        elif $http_ok; then
            warn "$name (端口 $port) — HTTP $code (PID 文件缺失，可能由其他方式启动)"
        else
            fail "$name (端口 $port) — 未运行"
        fi
    done

    echo ""
    echo "  外部服务:"
    for item in "InvenTree (WMS)|8000" "Dolibarr (MES)|8081" "Neo4j|7687"; do
        IFS='|' read -r name port <<< "$item"
        local code=$(curl -s -o /dev/null -w "%{http_code}" --connect-timeout 2 "http://localhost:$port/" 2>/dev/null || echo "000")
        if [ "$code" != "000" ]; then
            ok "$name (端口 $port) — HTTP $code"
        else
            fail "$name (端口 $port) — 不可达"
        fi
    done
}

seed_neo4j() {
    header "重新 Seed Neo4j 本体数据"
    source "$VENV_DIR/bin/activate"
    python ontology/seed_neo4j.py
    ok "Neo4j Seed 完成"
}

verify_tools() {
    header "验证 MCP 工具"
    source "$VENV_DIR/bin/activate"
    python3 -c "
import sys, os
sys.path.insert(0, '.')
from ontology.api import _call_mcp_tool

tools = [
    'wms_list_parts', 'wms_get_stock_level', 'wms_list_low_stock',
    'wms_list_suppliers', 'wms_list_part_categories', 'wms_list_supplier_parts',
    'wms_list_purchase_orders', 'wms_list_stock_items',
    'mes_list_work_orders', 'mes_get_work_order_bom',
    'mes_list_products', 'mes_list_boms',
]
ok = 0
for tool in tools:
    try:
        params = {'work_order_id': 1} if tool == 'mes_get_work_order_bom' else {}
        result = _call_mcp_tool(tool, params)
        n = len(result) if isinstance(result, list) else 1
        print(f'  ✅ {tool}: {n} items')
        ok += 1
    except Exception as e:
        print(f'  ❌ {tool}: {e}')
print(f'\n  {ok}/{len(tools)} 工具正常')
"
}

# ── Main ───────────────────────────────────────────────────────────

CMD="${1:-deploy}"

case "$CMD" in
    pull)
        pull_code
        ;;
    restart)
        ensure_venv
        stop_all
        start_all
        check_status
        ;;
    status)
        check_status
        ;;
    seed)
        ensure_venv
        seed_neo4j
        ;;
    verify)
        ensure_venv
        verify_tools
        ;;
    deploy|update)
        pull_code
        ensure_venv
        stop_all
        seed_neo4j
        start_all
        sleep 2
        check_status
        verify_tools
        ok "部署完成！"
        ;;
    *)
        echo "用法: bash deploy.sh [deploy|pull|restart|status|seed|verify]"
        exit 1
        ;;
esac
