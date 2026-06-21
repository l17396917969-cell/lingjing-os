"""
Agent Registry API — 为前端提供 Agent 实例信息和 Process Store MCP 工具。

Runs on port 8084. Endpoints:
  GET  /agents                     → 所有 Agent 定义列表
  GET  /agents/:name               → 单个 Agent 详情
  GET  /agents/:name/capabilities  → Agent 能力和可用工具
  
  # Process Store MCP 工具 (所有 Agent 共享)
  GET  /process/routes             → 工艺路线列表
  GET  /process/routes/:product    → 单个产品工艺路线
  POST /process/routes             → 创建/更新工艺路线
  POST /process/routes/operation   → 添加工序
  DELETE /process/routes/operation → 删除工序
  
  GET  /process/alternatives       → 替代零件列表
  POST /process/alternatives       → 设置替代零件
  
  GET  /process/assignments        → 工序分配列表
  POST /process/assignments        → 分配工序给工人
  POST /process/assignments/complete → 完成工序

Usage:
    python agents/api.py
"""

import os
import yaml
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
load_dotenv()
from pydantic import BaseModel
from typing import Optional
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from process_store import ProcessStore

app = FastAPI(title="Agent Registry & Process Store API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.get("/health")
def health():
    return {"status": "ok", "service": "agents"}

store = ProcessStore()

AGENTS_DIR = "/home/ubuntu/agents"


def _load_agent(name: str) -> dict:
    agent_dir = os.path.join(AGENTS_DIR, name)
    yaml_path = os.path.join(agent_dir, "agent.yaml")
    soul_path = os.path.join(agent_dir, "SOUL.md")
    if not os.path.exists(yaml_path):
        return None
    with open(yaml_path) as f:
        data = yaml.safe_load(f)
    if os.path.exists(soul_path):
        with open(soul_path) as f:
            data["soul"] = f.read()
    return data


def _list_agents() -> list[dict]:
    agents = []
    for name in sorted(os.listdir(AGENTS_DIR)):
        agent_dir = os.path.join(AGENTS_DIR, name)
        if os.path.isdir(agent_dir) and os.path.exists(os.path.join(agent_dir, "agent.yaml")):
            data = _load_agent(name)
            if data:
                agents.append(data)
    return agents


# ── Agent Registry ────────────────────────────────────────────────────────────

@app.get("/agents")
def list_agents():
    agents = _list_agents()
    return {
        "agents": [
            {
                "name": a["name"],
                "display_name": a.get("display_name", a["name"]),
                "description": a.get("description", ""),
                "icon": a.get("icon", "bot"),
                "color": a.get("color", "gray"),
                "version": a.get("version", "1.0.0"),
                "capabilities": a.get("capabilities", []),
                "tags": a.get("tags", []),
                "collaborates_with": a.get("collaborates_with", {}),
                "mcp_tools": a.get("mcp_tools", {}),
            }
            for a in agents
        ]
    }


@app.get("/agents/status")
def get_all_status():
    """All digital workers' current status."""
    agents = _list_agents()
    result = []
    for a in agents:
        name = a["name"].replace("-agent", "")
        st = worker_status.get(name, {"state": "unknown", "last_run": None, "run_count": 0})
        result.append({
            "name": a["name"],
            "display_name": a.get("display_name", name),
            "icon": a.get("icon", "bot"),
            "color": a.get("color", "gray"),
            "description": a.get("description", ""),
            **st,
            "log_count": len(worker_logs.get(name, [])),
        })
    return {"workers": result}


@app.get("/agents/{name}")
def get_agent(name: str):
    data = _load_agent(name)
    if not data:
        raise HTTPException(404, f"Agent '{name}' not found")
    return data


@app.get("/agents/{name}/capabilities")
def get_agent_capabilities(name: str):
    data = _load_agent(name)
    if not data:
        raise HTTPException(404, f"Agent '{name}' not found")
    return {
        "name": data["name"],
        "display_name": data.get("display_name"),
        "capabilities": data.get("capabilities", []),
        "mcp_tools": data.get("mcp_tools", {}),
        "collaborates_with": data.get("collaborates_with", {}),
    }


# ── Process Store: Routes ─────────────────────────────────────────────────────

@app.get("/process/routes")
def list_routes():
    return {"routes": store.list_routes()}


@app.get("/process/routes/{product_ref}")
def get_route(product_ref: str):
    route = store.get_route(product_ref)
    if not route:
        raise HTTPException(404, f"No route for '{product_ref}'")
    return route


class SetRouteRequest(BaseModel):
    product_ref: str
    operations: list[dict]

@app.post("/process/routes")
def set_route(req: SetRouteRequest):
    return store.set_route(req.product_ref, req.operations)


class AddOperationRequest(BaseModel):
    product_ref: str
    operation: dict

@app.post("/process/routes/operation")
def add_operation(req: AddOperationRequest):
    return store.add_operation(req.product_ref, req.operation)


class RemoveOperationRequest(BaseModel):
    product_ref: str
    seq: int

@app.post("/process/routes/operation/remove")
def remove_operation(req: RemoveOperationRequest):
    return store.remove_operation(req.product_ref, req.seq)


# ── Process Store: Alternatives ───────────────────────────────────────────────

@app.get("/process/alternatives")
def list_alternatives():
    return {"alternatives": store.list_alternatives()}


class SetAlternativeRequest(BaseModel):
    original_part: str
    alternative_part: str
    ratio: float = 1.0
    notes: str = ""

@app.post("/process/alternatives")
def set_alternative(req: SetAlternativeRequest):
    return store.set_alternative(req.original_part, req.alternative_part, req.ratio, req.notes)


class RemoveAlternativeRequest(BaseModel):
    original_part: str
    alternative_part: str

@app.post("/process/alternatives/remove")
def remove_alternative(req: RemoveAlternativeRequest):
    return store.remove_alternative(req.original_part, req.alternative_part)


# ── Process Store: Assignments ────────────────────────────────────────────────

@app.get("/process/assignments")
def list_assignments(mo_ref: Optional[str] = None):
    return {"assignments": store.list_assignments(mo_ref)}


class AssignRequest(BaseModel):
    mo_ref: str
    seq: int
    worker_name: str
    notes: str = ""

@app.post("/process/assignments")
def assign_operation(req: AssignRequest):
    return store.assign_operation(req.mo_ref, req.seq, req.worker_name, req.notes)


class CompleteRequest(BaseModel):
    mo_ref: str
    seq: int
    result: str = "OK"
    notes: str = ""

@app.post("/process/assignments/complete")
def complete_operation(req: CompleteRequest):
    return store.complete_operation(req.mo_ref, req.seq, req.result, req.notes)


# ── Process Store: History ────────────────────────────────────────────────────

@app.get("/process/history")
def get_history(limit: int = 20):
    """Git commit history of all process store changes."""
    return {"history": store.get_history(limit=limit)}


@app.get("/process/history/{commit_hash}")
def get_commit_detail(commit_hash: str):
    return {"commit": commit_hash, "diff": store.get_diff(commit_hash)}


# ── Digital Worker Scheduler & Status ─────────────────────────────────────────

import threading
import time
import random
import json
import httpx
from datetime import datetime
from collections import deque

ONTOLOGY_API_URL = os.getenv("ONTOLOGY_API_URL", "http://localhost:8082")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://ark.cn-beijing.volces.com/api/coding/v3")
LLM_MODEL = os.getenv("LLM_MODEL", "ark-code-latest")

WORKER_TASKS = {
    "engineer": {
        "prompt": "你是工艺员。检查当前工艺路线状态，查看是否有BOM需要更新。简要汇报工作。",
        "tools": ["mes_list_boms", "mes_list_products"],
    },
    "planner": {
        "prompt": "你是计划管理员。检查当前生产工单进度和物料齐套情况，简要汇报工作。",
        "tools": ["mes_list_work_orders", "wms_list_low_stock"],
    },
    "worker": {
        "prompt": "你是生产工人。检查当前待执行的工单和库存状态，简要汇报工作。",
        "tools": ["mes_list_work_orders", "wms_list_parts"],
    },
    "procurement": {
        "prompt": "你是采购管理员。检查缺料情况和供应商，判断是否需要下单，简要汇报工作。",
        "tools": ["wms_list_low_stock", "wms_list_suppliers"],
    },
    "sales": {
        "prompt": "你是销售管理员。查看销售订单和客户情况，简要汇报工作。",
        "tools": ["wms_list_parts", "mes_list_work_orders"],
    },
    "inspector": {
        "prompt": "You are a quality inspector. Monitor APS inspection records and defect data, analyze quality trends. Report briefly.",
        "tools": ["aps_list_inspections", "aps_list_defects", "aps_list_lots"],
    },
    "scheduler": {
        "prompt": "You are a scheduler. Monitor APS schedule execution, track production order status, identify bottlenecks. Report briefly.",
        "tools": ["aps_list_machines", "aps_list_schedules", "aps_list_orders"],
    },
    "toolkeeper": {
        "prompt": "You are a tool keeper. Monitor tool lifecycle, track AGV dispatch tasks, alert on high-wear tools. Report briefly.",
        "tools": ["tms_list_tools", "tms_list_agv_vehicles", "tms_list_dispatches"],
    },
}

MAX_LOG_PER_AGENT = 20
MIN_INTERVAL = 180   # 3 minutes
MAX_INTERVAL = 600   # 10 minutes

worker_status: dict[str, dict] = {}
worker_logs: dict[str, deque] = {}
_scheduler_started = False


def _init_worker_status():
    for name in WORKER_TASKS:
        worker_status[name] = {"state": "idle", "last_run": None, "next_run": None, "run_count": 0}
        worker_logs[name] = deque(maxlen=MAX_LOG_PER_AGENT)


def _add_log(name: str, action: str, detail: str, tools_used: list[str] = None):
    worker_logs[name].append({
        "timestamp": datetime.now().isoformat(),
        "action": action,
        "detail": detail[:500],
        "tools_used": tools_used or [],
    })


def _mcp_tool_to_action_rid(tool_name: str):
    NO_ACTION = {
        "process_list_routes", "process_get_route", "process_set_route",
        "wms_list_sales_orders", "wms_list_customers",
    }
    if tool_name in NO_ACTION:
        return None
    parts = tool_name.split("_")
    if len(parts) >= 2:
        pascal = "".join(p.title() for p in parts[1:]).replace("Bom", "BOM")
    else:
        pascal = tool_name.title()
    return f"action:{pascal}"


def _run_worker_task(name: str):
    """Execute one work cycle for a digital worker via LLM + MCP tools."""
    task = WORKER_TASKS[name]
    worker_status[name]["state"] = "working"
    _add_log(name, "wake_up", "数字员工唤醒，开始执行工作")

    if not LLM_API_KEY:
        _add_log(name, "skip", "LLM_API_KEY 未配置，跳过")
        worker_status[name]["state"] = "idle"
        return

    tools_used = []
    try:
        tool_defs = [
            {"type": "function", "function": {"name": t, "description": t, "parameters": {"type": "object", "properties": {}}}}
            for t in task["tools"]
        ]
        messages = [
            {"role": "system", "content": f"你是工厂的{name}数字员工。用30字以内简要汇报工作结果。"},
            {"role": "user", "content": task["prompt"]},
        ]

        headers = {"Authorization": f"Bearer {LLM_API_KEY}", "Content-Type": "application/json"}

        with httpx.Client(timeout=45) as client:
            for _ in range(3):
                resp = client.post(f"{LLM_BASE_URL}/chat/completions", json={
                    "model": LLM_MODEL, "messages": messages,
                    "tools": tool_defs, "tool_choice": "auto", "max_tokens": 200,
                }, headers=headers)

                if resp.status_code != 200:
                    _add_log(name, "error", f"LLM 返回 {resp.status_code}")
                    break

                choice = resp.json()["choices"][0]["message"]

                if choice.get("tool_calls"):
                    messages.append(choice)
                    for tc in choice["tool_calls"]:
                        tool_name = tc["function"]["name"]
                        tools_used.append(tool_name)
                        try:
                            tool_resp = client.post(f"{ONTOLOGY_API_URL}/ontology/execute", json={
                                "action_rid": _mcp_tool_to_action_rid(tool_name) or tool_name, "params": {}
                            }, timeout=30)
                            tool_result = tool_resp.text[:500] if tool_resp.status_code == 200 else f"error: {tool_resp.status_code}"
                        except Exception as e:
                            tool_result = f"tool error: {str(e)[:100]}"

                        messages.append({"role": "tool", "tool_call_id": tc["id"], "content": tool_result})
                else:
                    reply = choice.get("content", "")
                    _add_log(name, "report", reply, tools_used)
                    break

    except Exception as e:
        _add_log(name, "error", str(e)[:200])

    worker_status[name]["state"] = "idle"
    worker_status[name]["last_run"] = datetime.now().isoformat()
    worker_status[name]["run_count"] += 1


def _worker_loop(name: str):
    """Background thread: run worker at random intervals."""
    time.sleep(random.uniform(10, 60))
    while True:
        interval = random.uniform(MIN_INTERVAL, MAX_INTERVAL)
        worker_status[name]["next_run"] = (
            datetime.now().replace(microsecond=0).__add__(
                __import__('datetime').timedelta(seconds=int(interval))
            )
        ).isoformat()

        try:
            _run_worker_task(name)
        except Exception as e:
            _add_log(name, "crash", str(e)[:200])
            worker_status[name]["state"] = "idle"

        time.sleep(interval)


def start_scheduler():
    global _scheduler_started
    if _scheduler_started:
        return
    _scheduler_started = True
    _init_worker_status()
    for name in WORKER_TASKS:
        t = threading.Thread(target=_worker_loop, args=(name,), daemon=True)
        t.start()


@app.on_event("startup")
async def on_startup():
    start_scheduler()


@app.get("/agents/{name}/logs")
def get_agent_logs(name: str):
    """Get work logs for a specific digital worker."""
    key = name.replace("-agent", "")
    logs = list(worker_logs.get(key, []))
    logs.reverse()
    return {"name": name, "logs": logs}


# ── Run ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8084)
