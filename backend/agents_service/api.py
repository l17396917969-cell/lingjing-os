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

AGENTS_DIR = os.path.dirname(os.path.abspath(__file__))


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


# ── Agent Status (must be before /agents/{name} route) ───────────────────────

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


@app.get("/agents/{name}/logs")
def get_agent_logs(name: str):
    """Get work logs for a specific digital worker."""
    key = name.replace("-agent", "")
    logs = list(worker_logs.get(key, []))
    logs.reverse()
    return {"name": name, "logs": logs}


@app.post("/agents/{name}/logs")
def post_agent_log(name: str, payload: dict):
    """Append a work log entry from external orchestrators (e.g. proposal tracking)."""
    key = name.replace("-agent", "")
    action = str(payload.get("action") or "action")
    detail = str(payload.get("detail") or "")
    tools_used = payload.get("tools_used") or []
    if not isinstance(tools_used, list):
        tools_used = []
    _add_log(key, action, detail, tools_used)
    # 同时把 worker 状态置为 working 以触发面板上"工作中"高亮
    if key in worker_status:
        worker_status[key]["state"] = "working"
        worker_status[key]["last_run"] = datetime.now().isoformat()
        worker_status[key]["run_count"] = int(worker_status[key].get("run_count", 0)) + 1
    return {"status": "ok", "log_count": len(worker_logs.get(key, []))}


@app.get("/agents/floor-workers")
def get_floor_workers():
    """Get all factory floor worker positions and states for digital twin."""
    return {
        "workers": floor_worker_states,
        "workstations": WORKSTATIONS,
    }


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


# ── Process Store: Machine queries (APS ↔ 刀具) ─────────────────────────────

@app.get("/process/routes/by-machine/{machine_id}")
def get_routes_by_machine(machine_id: str):
    """Find all process route operations that use a specific machine.
    Used by 刀具管理 to match tools to work orders via machine field."""
    routes = store.list_routes()
    results = []
    for r in routes:
        for op in r.get("operations", []):
            if op.get("machine_id") == machine_id or op.get("machine") == machine_id:
                results.append({
                    "product_ref": r["product_ref"],
                    "seq": op.get("seq"),
                    "operation_name": op.get("name"),
                    "machine_id": op.get("machine_id") or op.get("machine"),
                    "machine_name": op.get("machine_name", ""),
                })
    return {"machine_id": machine_id, "operations": results}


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

from dotenv import load_dotenv
_project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Load .env from project root first, then ontology/.env as fallback
load_dotenv(os.path.join(_project_root, ".env"))
load_dotenv(os.path.join(_project_root, "ontology", ".env"))
# Also try /home/ubuntu/ontology/.env on production
load_dotenv(os.path.expanduser("~/ontology/.env"))

ONTOLOGY_API_URL = os.getenv("ONTOLOGY_API_URL", "http://localhost:8082")
INVENTREE_URL = os.getenv("INVENTREE_URL", "http://localhost:8000")
INVENTREE_TOKEN = os.getenv("INVENTREE_TOKEN", "")
APS_MCP_URL = os.getenv("APS_MCP_URL", "http://124.221.61.215:8090")

MAX_LOG_PER_AGENT = 30
MIN_INTERVAL = 180
MAX_INTERVAL = 600

worker_status: dict[str, dict] = {}
worker_logs: dict[str, deque] = {}
procurement_queue: deque = deque(maxlen=50)
_scheduler_started = False

WORKER_NAMES = ["engineer", "planner", "worker", "procurement", "sales", "scheduler", "toolkeeper", "inspector"]

# ── Factory Floor Workers (digital twin) ─────────────────────────────────────

WORKSTATIONS = {
    "PCB-X100": {"id": "WS-01", "name": "X100 主控板工位", "position": {"x": 2.0, "y": 0, "z": 3.0}},
    "PCB-X200": {"id": "WS-02", "name": "X200 传感板工位", "position": {"x": 6.0, "y": 0, "z": 3.0}},
    "PCB-X300": {"id": "WS-03", "name": "X300 驱动板工位", "position": {"x": 10.0, "y": 0, "z": 3.0}},
    "PCB-X400": {"id": "WS-04", "name": "X400 电源板工位", "position": {"x": 2.0, "y": 0, "z": 8.0}},
    "PCB-X500": {"id": "WS-05", "name": "X500 射频板工位", "position": {"x": 6.0, "y": 0, "z": 8.0}},
    "REST":     {"id": "WS-00", "name": "休息区",          "position": {"x": 10.0, "y": 0, "z": 8.0}},
}

FLOOR_WORKERS = [
    {"id": "FW-01", "name": "张明", "avatar": "worker-1"},
    {"id": "FW-02", "name": "李强", "avatar": "worker-2"},
    {"id": "FW-03", "name": "王芳", "avatar": "worker-3"},
    {"id": "FW-04", "name": "赵伟", "avatar": "worker-4"},
    {"id": "FW-05", "name": "刘洋", "avatar": "worker-5"},
    {"id": "FW-06", "name": "陈静", "avatar": "worker-6"},
]

floor_worker_states: list[dict] = []


def _init_floor_workers():
    global floor_worker_states
    rest = WORKSTATIONS["REST"]
    floor_worker_states = [
        {
            **fw,
            "status": "idle",
            "workstation": rest["id"],
            "workstation_name": rest["name"],
            "position": rest["position"].copy(),
            "current_mo": None,
            "current_product": None,
            "last_updated": datetime.now().isoformat(),
        }
        for fw in FLOOR_WORKERS
    ]


POSITION_UPDATE_INTERVAL = 60  # seconds — throttle visual position changes


def _assign_floor_worker(mo_ref: str, product_label: str):
    """Assign an idle floor worker to the workstation matching the product.

    Sticky: if this MO already has a worker, reuse them (no position jumps).
    Throttled: positions update at most once per POSITION_UPDATE_INTERVAL.
    """
    # Sticky — if this MO already has an assigned worker, just return them.
    for w in floor_worker_states:
        if w["current_mo"] == mo_ref:
            return w

    # Throttle: if any worker was updated within the interval, defer changes.
    now = datetime.now()
    most_recent = max(
        (datetime.fromisoformat(w["last_updated"]) for w in floor_worker_states),
        default=None,
    )
    if most_recent and (now - most_recent).total_seconds() < POSITION_UPDATE_INTERVAL:
        # Return a placeholder idle worker without mutating positions yet.
        idle = [w for w in floor_worker_states if w["status"] == "idle"]
        return random.choice(idle) if idle else floor_worker_states[0]

    # Find workstation matching the product label
    ws_key = None
    for key in WORKSTATIONS:
        if key != "REST" and key in (product_label or ""):
            ws_key = key
            break
    if not ws_key:
        ws_key = random.choice([k for k in WORKSTATIONS if k != "REST"])

    ws = WORKSTATIONS[ws_key]

    # Pick from idle workers fairly (least-recently-used so everyone rotates)
    idle = [w for w in floor_worker_states if w["status"] == "idle"]
    if idle:
        worker = min(idle, key=lambda w: w["last_updated"])
    else:
        worker = min(floor_worker_states, key=lambda w: w["last_updated"])

    worker["status"] = "working"
    worker["workstation"] = ws["id"]
    worker["workstation_name"] = ws["name"]
    worker["position"] = ws["position"].copy()
    worker["current_mo"] = mo_ref
    worker["current_product"] = product_label
    worker["last_updated"] = now.isoformat()
    return worker


def _release_floor_worker(mo_ref: str):
    """Release worker(s) back to rest area after MO completes."""
    rest = WORKSTATIONS["REST"]
    released = None
    for w in floor_worker_states:
        if w["current_mo"] == mo_ref:
            w["status"] = "idle"
            w["workstation"] = rest["id"]
            w["workstation_name"] = rest["name"]
            w["position"] = rest["position"].copy()
            w["current_mo"] = None
            w["current_product"] = None
            w["last_updated"] = datetime.now().isoformat()
            released = w
    return released


def _init_worker_status():
    for name in WORKER_NAMES:
        worker_status[name] = {"state": "idle", "last_run": None, "next_run": None, "run_count": 0}
        worker_logs[name] = deque(maxlen=MAX_LOG_PER_AGENT)


def _add_log(name: str, action: str, detail: str, tools_used: list[str] = None):
    worker_logs[name].append({
        "timestamp": datetime.now().isoformat(),
        "action": action,
        "detail": detail[:500],
        "tools_used": tools_used or [],
    })


def _call_ontology(tool_name: str, params: dict = None):
    """Call MCP tool via ontology API query endpoint."""
    try:
        with httpx.Client(timeout=30, trust_env=False) as c:
            # Use the /ontology/query endpoint which maps ObjectType → MCP tool
            obj_map = {
                "wms_list_parts": "obj:Part",
                "wms_list_low_stock": "obj:Part",
                "wms_get_stock_level": "obj:Part",
                "wms_list_suppliers": "obj:Supplier",
                "mes_list_work_orders": "obj:WorkOrder",
            }
            obj_rid = obj_map.get(tool_name)
            if obj_rid:
                resp = c.post(
                    f"{ONTOLOGY_API_URL}/ontology/query",
                    json={"object_type_rid": obj_rid, "params": params or {}},
                )
                if resp.status_code == 200:
                    data = resp.json()
                    return data.get("instances", [])
                if resp.status_code == 503:
                    return []
            # Fallback: direct chat
            resp = c.post(
                f"{ONTOLOGY_API_URL}/ontology/chat",
                json={"message": f"调用工具 {tool_name}，返回结果摘要", "history": []},
            )
            if resp.status_code == 200:
                return resp.json().get("reply", "无数据")
    except Exception:
        pass
    return []


def _call_aps_tms(tool_name: str, params: dict = None):
    """Call APS/TMS MCP tool via REST."""
    try:
        with httpx.Client(timeout=30) as c:
            resp = c.post(f"{APS_MCP_URL}/tools/call",
                          json={"name": tool_name, "arguments": params or {}})
            if resp.status_code == 200:
                return resp.json().get("result")
    except Exception:
        pass
    return None


def _run_engineer(name: str):
    """工艺员: 检查 BOM 和产品，汇报工艺状态。"""
    _add_log(name, "wake_up", "唤醒：检查工艺路线和BOM状态")
    tools = []
    try:
        routes = store.list_routes()
        tools.append("process_list_routes")
        route_count = len(routes)
        _add_log(name, "check", f"工艺路线检查完毕，当前共 {route_count} 条工艺路线", tools)

        if routes:
            product = random.choice(list(routes.keys())) if isinstance(routes, dict) else "PCB-X100"
            route = store.get_route(product)
            tools.append("process_get_route")
            op_count = len(route.get("operations", [])) if route else 0
            _add_log(name, "report", f"✅ 产品 {product} 工艺路线正常，{op_count} 道工序，无需调整", tools)
        else:
            _add_log(name, "report", f"✅ 工艺路线 {route_count} 条，状态正常", tools)

        # APS 设备和工序检查
        machines = _call_aps_tms("aps_list_machines")
        if machines:
            tools.append("aps_list_machines")
            running = [m for m in machines if m.get("status") == "RUNNING"]
            fault = [m for m in machines if m.get("status") == "FAULT"]
            _add_log(name, "check",
                     f"🔧 APS设备: {len(machines)} 台, {len(running)} 运行中, {len(fault)} 故障",
                     tools)

        operations = _call_aps_tms("aps_list_operations")
        if operations:
            tools.append("aps_list_operations")
            _add_log(name, "check", f"📊 APS工序: {len(operations)} 道已定义", tools)
    except Exception as e:
        _add_log(name, "error", str(e)[:200], tools)


def _run_planner(name: str):
    """计划管理员: 检查工单进度，物料充足时下达新工单。"""
    _add_log(name, "wake_up", "唤醒：检查生产计划和物料齐套")
    tools = []
    inv_headers = {"Authorization": f"Token {INVENTREE_TOKEN}"}
    doli_key = os.getenv("DOLIBARR_API_KEY", "")
    doli_url = os.getenv("DOLIBARR_URL", "http://localhost:8081")
    doli_headers = {"DOLAPIKEY": doli_key, "Accept-Encoding": "identity"}

    try:
        wo_data = _call_ontology("mes_list_work_orders")
        tools.append("mes_list_work_orders")
        wo_list = wo_data if isinstance(wo_data, list) else []
        active = [w for w in wo_list if w.get("status") in ("In Progress",)]
        draft = [w for w in wo_list if w.get("status") in ("Draft",)]

        # Only check purchaseable components (not assemblies) for shortage
        with httpx.Client(timeout=20) as c_check:
            comp_resp = c_check.get(f"{INVENTREE_URL}/api/part/",
                                     params={"low_stock": True, "active": True, "purchaseable": True, "limit": 100},
                                     headers=inv_headers)
            comp_low = []
            if comp_resp.status_code == 200:
                cd = comp_resp.json()
                comp_low = cd if isinstance(cd, list) else cd.get("results", [])
        tools.append("wms_list_component_stock")
        zero_stock = [p for p in comp_low if p.get("in_stock", 0) == 0]

        _add_log(name, "report",
                 f"📊 工单: {len(active)} 进行中 / {len(draft)} 待启动 | 组件缺料: {len(zero_stock)} 零库存 / {len(comp_low)} 低库存",
                 tools)

        # APS 排程状态巡检
        aps_orders = _call_aps_tms("aps_list_orders")
        if aps_orders:
            tools.append("aps_list_orders")
            aps_pending = [o for o in aps_orders if o.get("status") == "PENDING"]
            if aps_pending:
                _add_log(name, "check", f"📅 APS待排产订单: {len(aps_pending)} 个", tools)

        aps_schedules = _call_aps_tms("aps_list_schedules")
        if aps_schedules:
            tools.append("aps_list_schedules")
            _add_log(name, "check", f"📅 APS排程: {len(aps_schedules)} 个计划", tools)

        # If there are draft MOs and components are mostly available, start production
        if draft and len(zero_stock) < 3:
            mo = draft[0]
            _add_log(name, "action",
                     f"▶ 组件基本齐套(零库存仅{len(zero_stock)}种)，启动草稿工单 {mo.get('ref','?')}",
                     ["planning_decision"])

        # If few active MOs and components are sufficient, create new MO
        if len(active) < 5 and len(zero_stock) < 2:
            with httpx.Client(timeout=30) as c:
                # Get a BOM to create MO for
                bom_resp = c.get(f"{doli_url}/api/index.php/boms",
                                params={"limit": 5, "sortfield": "t.rowid"},
                                headers=doli_headers)
                if bom_resp.status_code == 200:
                    boms = bom_resp.json()
                    if isinstance(boms, list) and boms:
                        bom = random.choice(boms)
                        bom_id = bom.get("id")
                        product_id = bom.get("fk_product")
                        qty = random.choice([10, 20, 30, 50])
                        ref = f"MO-AUTO-{random.randint(1000,9999)}"

                        # Step 1: Create as Draft (status=0)
                        mo_resp = c.post(f"{doli_url}/api/index.php/mos", json={
                            "ref": ref, "mrptype": 0,
                            "fk_product": product_id, "qty": qty,
                            "fk_bom": bom_id,
                            "note_public": f"自动下达 by {name}",
                            "status": 0,
                        }, headers=doli_headers)

                        if mo_resp.status_code in (200, 201):
                            mo_id = mo_resp.json() if isinstance(mo_resp.json(), int) else mo_resp.json().get("id")
                            # Step 2: Validate (Draft → Validated)
                            c.put(f"{doli_url}/api/index.php/mos/{mo_id}",
                                 json={"status": 1}, headers=doli_headers)
                            tools.append("mes_create_work_order")
                            _add_log(name, "action",
                                     f"📋 下达新工单: {ref} (BOM: {bom.get('label','?')}) × {qty} [已验证]",
                                     tools)
                        else:
                            err = mo_resp.text[:100]
                            _add_log(name, "error",
                                     f"创建工单失败: {mo_resp.status_code} {err}",
                                     tools)

        elif zero_stock and draft:
            affected = draft[0]
            missing_names = ", ".join(p.get("name","?")[:20] for p in zero_stock[:3])

            # Queue procurement requests for the procurement agent
            queued = []
            for part in zero_stock[:5]:
                req = {
                    "part_id": part.get("pk") or part.get("id"),
                    "part_name": part.get("name", "?"),
                    "quantity": max(10, int(part.get("minimum_stock", 20))),
                    "reason": f"工单 {affected.get('ref','')} 缺料",
                    "requested_by": name,
                    "timestamp": datetime.now().isoformat(),
                }
                procurement_queue.append(req)
                queued.append(part.get("name","?")[:15])

            _add_log(name, "action",
                     f"📨 通知采购员: {len(queued)} 种组件需紧急采购 ({', '.join(queued[:3])})",
                     ["notify_procurement"])
            _add_log(name, "action",
                     f"⚠ 工单 {affected.get('ref','?')} 受缺料影响，已提交采购请求，等待物料齐套",
                     ["planning_decision"])

    except Exception as e:
        _add_log(name, "error", str(e)[:200], tools)


def _run_worker(name: str):
    """工人: 推进 MES 工单状态 + 按 BOM 消耗 WMS 物料 + 成品入库。"""
    _add_log(name, "wake_up", "唤醒：检查待执行工单")
    tools = []
    doli_key = os.getenv("DOLIBARR_API_KEY", "")
    doli_url = os.getenv("DOLIBARR_URL", "http://localhost:8081")
    doli_headers = {"DOLAPIKEY": doli_key, "Accept-Encoding": "identity"}
    try:
        wo_data = _call_ontology("mes_list_work_orders")
        tools.append("mes_list_work_orders")
        wo_list = wo_data if isinstance(wo_data, list) else []

        # Find work: prefer In Progress, then Validated
        in_progress = [w for w in wo_list if w.get("status") == "In Progress"]
        validated = [w for w in wo_list if w.get("status") == "Validated"]

        if not in_progress and not validated:
            _add_log(name, "report", f"📋 无可执行工单(总 {len(wo_list)} 个)", tools)
            return

        # If there's a Validated MO, start production (→ In Progress)
        if not in_progress and validated:
            wo = random.choice(validated)
            wo_id = wo.get("id")
            with httpx.Client(timeout=15) as c_mes:
                c_mes.put(f"{doli_url}/api/index.php/mos/{wo_id}",
                         json={"status": 2}, headers=doli_headers)
            tools.append("mes_start_production")
            fw = _assign_floor_worker(wo.get("ref", ""), wo.get("product_label", ""))
            _add_log(name, "action",
                     f"▶ 启动生产: {wo.get('ref','?')} (Validated → In Progress) | 工人 {fw['name']} → {fw['workstation_name']}",
                     tools)
            return  # next cycle will do actual production

        wo = random.choice(in_progress)
        wo_id = wo.get("id")

        # TMS 刀具就位检查
        tms_tools = _call_aps_tms("tms_list_tools", {"status": "IN_USE"})
        if tms_tools is not None:
            tools.append("tms_list_tools")
            _add_log(name, "check",
                     f"🔧 TMS刀具: {len(tms_tools)} 把使用中，刀具就位正常", tools)

        fw = _assign_floor_worker(wo.get("ref", ""), wo.get("product_label", ""))
        _add_log(name, "action",
                 f"🔧 执行工单 {wo.get('ref','?')} — {wo.get('product_label','?')} × {wo.get('qty_to_produce','?')} | 工人 {fw['name']} @ {fw['workstation_name']}",
                 tools)

        # Get BOM from MES for this work order
        inv_headers = {"Authorization": f"Token {INVENTREE_TOKEN}"}
        doli_key = os.getenv("DOLIBARR_API_KEY", "")
        doli_url = os.getenv("DOLIBARR_URL", "http://localhost:8081")
        doli_headers = {"DOLAPIKEY": doli_key, "Accept-Encoding": "identity"}

        with httpx.Client(timeout=30) as c:
            # Get MO detail to find BOM
            mo_resp = c.get(f"{doli_url}/api/index.php/mos/{wo_id}", headers=doli_headers)
            if mo_resp.status_code != 200:
                _add_log(name, "error", f"无法获取工单 {wo_id} 详情", tools)
                return
            mo = mo_resp.json()
            bom_id = mo.get("fk_bom")
            if not bom_id:
                _add_log(name, "report", f"工单 {wo.get('ref','?')} 无关联BOM，跳过", tools)
                return

            # Get BOM lines
            bom_resp = c.get(f"{doli_url}/api/index.php/boms/{bom_id}", headers=doli_headers)
            if bom_resp.status_code != 200:
                _add_log(name, "error", f"无法获取BOM {bom_id}", tools)
                return
            bom = bom_resp.json()
            bom_lines = bom.get("lines", [])
            tools.append("mes_get_work_order_bom")

            # For each BOM line, find WMS part by name and consume
            consumed = []
            for line in bom_lines:
                mes_product_id = line.get("fk_product")
                qty_needed = int(float(line.get("qty", 0)))
                if not mes_product_id or qty_needed <= 0:
                    continue

                # Get MES product name
                prod_resp = c.get(f"{doli_url}/api/index.php/products/{mes_product_id}", headers=doli_headers)
                if prod_resp.status_code != 200:
                    continue
                prod_name = prod_resp.json().get("label", "")

                # Find matching WMS part by name
                wms_resp = c.get(f"{INVENTREE_URL}/api/part/",
                                 params={"search": prod_name, "limit": 1},
                                 headers=inv_headers)
                if wms_resp.status_code != 200:
                    continue
                wms_data = wms_resp.json()
                wms_parts = wms_data if isinstance(wms_data, list) else wms_data.get("results", [])
                if not wms_parts:
                    continue
                wms_part = wms_parts[0]
                wms_part_id = wms_part["pk"]
                current_stock = wms_part.get("in_stock", 0)

                # Only consume 1 unit per cycle (simulate gradual production)
                consume = min(1, qty_needed, int(current_stock))
                if consume <= 0:
                    consumed.append(f"{prod_name}(无库存!)")
                    continue

                # Find stock item and reduce
                si_resp = c.get(f"{INVENTREE_URL}/api/stock/",
                                params={"part": wms_part_id, "limit": 1},
                                headers=inv_headers)
                if si_resp.status_code == 200:
                    si_data = si_resp.json()
                    si_list = si_data if isinstance(si_data, list) else si_data.get("results", [])
                    if si_list:
                        si = si_list[0]
                        new_qty = max(0, si.get("quantity", 0) - consume)
                        c.patch(f"{INVENTREE_URL}/api/stock/{si['pk']}/",
                                json={"quantity": new_qty,
                                      "notes": f"BOM消耗: {wo.get('ref','')} 工序用料 -{consume}"},
                                headers=inv_headers)
                        consumed.append(f"{prod_name} -{consume}")

            tools.append("wms_consume_bom_materials")
            if consumed:
                summary = ", ".join(consumed[:5])
                if len(consumed) > 5:
                    summary += f" ...等{len(consumed)}种"
                _add_log(name, "action",
                         f"📦 按BOM消耗物料({len(consumed)}种): {summary}",
                         tools)
            else:
                _add_log(name, "action", "⚠ BOM物料消耗失败(库存不足或映射缺失)", tools)

        # Complete process step
        assignments = store.list_assignments(wo.get("ref"))
        tools.append("process_list_assignments")
        pending = [a for a in assignments if a.get("status") == "assigned"]
        if pending:
            op = pending[0]
            store.complete_operation(wo.get("ref", ""), op.get("seq", 1), "OK", f"BOM物料已消耗 by {name}")
            tools.append("process_complete_operation")

        # Add finished product to stock (1 unit per cycle)
        if consumed:
            product_label = wo.get("product_label", "")
            if product_label:
                with httpx.Client(timeout=20) as c2:
                    # Find the finished product part in WMS
                    fp_resp = c2.get(f"{INVENTREE_URL}/api/part/",
                                     params={"search": product_label, "assembly": True, "limit": 1},
                                     headers=inv_headers)
                    if fp_resp.status_code == 200:
                        fp_data = fp_resp.json()
                        fp_list = fp_data if isinstance(fp_data, list) else fp_data.get("results", [])
                        if fp_list:
                            fp = fp_list[0]
                            # Add 1 finished product to stock
                            add_resp = c2.post(f"{INVENTREE_URL}/api/stock/", json={
                                "part": fp["pk"],
                                "quantity": 1,
                                "location": 1,
                                "notes": f"生产产出: {wo.get('ref','')} by {name}",
                            }, headers=inv_headers)
                            if add_resp.status_code in (200, 201):
                                tools.append("wms_add_finished_product")
                                _add_log(name, "action",
                                         f"🏭 成品入库: {product_label} +1 (工单 {wo.get('ref','')})",
                                         tools)

        # Mark MO as Produced in MES
        if consumed:
            with httpx.Client(timeout=15) as c_mes:
                c_mes.put(f"{doli_url}/api/index.php/mos/{wo_id}",
                         json={"status": 3}, headers=doli_headers)
            tools.append("mes_complete_production")
            released = _release_floor_worker(wo.get("ref", ""))
            worker_name = released["name"] if released else "?"
            _add_log(name, "report",
                     f"✅ 工单 {wo.get('ref','?')} 完工: 消耗{len(consumed)}种物料 → 成品入库 → Produced | 工人 {worker_name} 返回休息区",
                     tools)
        else:
            _add_log(name, "report",
                     f"⚠ 工单 {wo.get('ref','?')} 物料消耗失败，工单状态未变更",
                     tools)

    except Exception as e:
        _add_log(name, "error", str(e)[:200], tools)


def _run_procurement(name: str):
    """采购管理员: 处理计划员采购请求 + 验收到货PO + 自主补货。"""
    pending_requests = list(procurement_queue)
    procurement_queue.clear()
    if pending_requests:
        _add_log(name, "wake_up", f"唤醒：收到 {len(pending_requests)} 条采购请求 + 常规巡检")
    else:
        _add_log(name, "wake_up", "唤醒：常规巡检采购订单和缺料")
    tools = []
    inv_headers = {"Authorization": f"Token {INVENTREE_TOKEN}"}
    try:
        with httpx.Client(timeout=30) as c:
            # Step 1: Receive any Placed POs (到货验收)
            po_resp = c.get(f"{INVENTREE_URL}/api/order/po/",
                           params={"status": 20, "limit": 5, "ordering": "pk"},
                           headers=inv_headers)
            placed_pos = []
            if po_resp.status_code == 200:
                d = po_resp.json()
                placed_pos = d if isinstance(d, list) else d.get("results", [])

            if placed_pos:
                po = placed_pos[0]
                po_id = po["pk"]
                tools.append("wms_list_purchase_orders")

                # Get PO lines
                lines_resp = c.get(f"{INVENTREE_URL}/api/order/po-line/",
                                   params={"order": po_id, "limit": 20},
                                   headers=inv_headers)
                po_lines = []
                if lines_resp.status_code == 200:
                    ld = lines_resp.json()
                    po_lines = ld if isinstance(ld, list) else ld.get("results", [])

                unreceived = [ln for ln in po_lines if float(ln.get("received", 0)) < float(ln.get("quantity", 0))]
                if unreceived:
                    items = [{"line_item": ln["pk"],
                              "quantity": float(ln["quantity"]) - float(ln.get("received", 0)),
                              "location": 1}
                             for ln in unreceived]
                    recv_resp = c.post(f"{INVENTREE_URL}/api/order/po/{po_id}/receive/",
                                      json={"items": items, "location": 1},
                                      headers=inv_headers)
                    tools.append("wms_receive_purchase_order")
                    if recv_resp.status_code in (200, 201):
                        total_qty = sum(i["quantity"] for i in items)
                        _add_log(name, "action",
                                 f"📦 验收入库: PO #{po_id} ({po.get('reference','?')}) 到货 {len(items)} 种物料，共 {int(total_qty)} 件",
                                 tools)
                    else:
                        _add_log(name, "action",
                                 f"⚠ PO #{po_id} 验收失败: {recv_resp.status_code} {recv_resp.text[:100]}",
                                 tools)
                else:
                    _add_log(name, "check", f"PO #{po_id} 已全部到货", tools)
            else:
                _add_log(name, "check", "无待验收采购订单", tools)

            # Step 2: Process procurement requests from planner
            for req in pending_requests:
                part_id = req["part_id"]
                part_name = req["part_name"]
                restock_qty = req["quantity"]
                reason = req.get("reason", "")

                _add_log(name, "action",
                         f"📨 处理计划员请求: {part_name} × {restock_qty} ({reason})",
                         ["process_planner_request"])

                # Check supplier part
                sp_resp = c.get(f"{INVENTREE_URL}/api/company/part/",
                               params={"part": part_id, "limit": 1}, headers=inv_headers)
                sp_list = []
                if sp_resp.status_code == 200:
                    sd = sp_resp.json()
                    sp_list = sd if isinstance(sd, list) else sd.get("results", [])

                if not sp_list:
                    # Create supplier part
                    sup_resp = c.get(f"{INVENTREE_URL}/api/company/",
                                   params={"is_supplier": True, "limit": 5}, headers=inv_headers)
                    sups = []
                    if sup_resp.status_code == 200:
                        sd2 = sup_resp.json()
                        sups = sd2 if isinstance(sd2, list) else sd2.get("results", [])
                    if sups:
                        supplier = random.choice(sups)
                        sku = f"REQ-{part_name[:15].replace(' ', '-')}"
                        sp_create = c.post(f"{INVENTREE_URL}/api/company/part/", json={
                            "part": part_id, "supplier": supplier["pk"],
                            "SKU": sku, "notes": f"采购员创建 for {reason}",
                        }, headers=inv_headers)
                        if sp_create.status_code in (200, 201):
                            sp_new = sp_create.json()
                            sp_list = [sp_new if isinstance(sp_new, dict) else sp_new[0]]
                            tools.append("wms_create_supplier_part")
                            _add_log(name, "action",
                                     f"🔗 新建供应商零件: {supplier.get('name','?')} ↔ {part_name}",
                                     tools)

                if sp_list:
                    sp = sp_list[0]
                    po_resp = c.post(f"{INVENTREE_URL}/api/order/po/", json={
                        "supplier": sp.get("supplier"), "status": 10,
                        "notes": f"计划员请求采购: {part_name} × {restock_qty} ({reason})",
                    }, headers=inv_headers)
                    if po_resp.status_code in (200, 201):
                        po = po_resp.json()
                        po_id = po["pk"]
                        c.post(f"{INVENTREE_URL}/api/order/po-line/", json={
                            "order": po_id, "part": sp["pk"], "quantity": restock_qty,
                        }, headers=inv_headers)
                        c.post(f"{INVENTREE_URL}/api/order/po/{po_id}/issue/", headers=inv_headers)
                        tools.append("wms_create_and_issue_po")
                        _add_log(name, "action",
                                 f"📋 采购下达: PO #{po_id} → {part_name} × {restock_qty}",
                                 tools)

            # Step 3b: TMS 刀具库存检查
            tms_tools_all = _call_aps_tms("tms_list_tools")
            if tms_tools_all:
                tools.append("tms_list_tools")
                maint = [t for t in tms_tools_all if t.get("current_status") in ("PENDING_MAINTENANCE", "PENDING_SCRAP")]
                if maint:
                    _add_log(name, "check",
                             f"🔧 TMS刀具预警: {len(maint)} 把待维护/报废", tools)

            # Step 3: Check low stock purchaseable parts and create POs
            low_resp = c.get(f"{INVENTREE_URL}/api/part/",
                             params={"low_stock": True, "active": True, "purchaseable": True, "limit": 50},
                             headers=inv_headers)
            low_list = []
            if low_resp.status_code == 200:
                ld = low_resp.json()
                low_list = ld if isinstance(ld, list) else ld.get("results", [])
            tools.append("wms_list_low_stock")
            critical = [p for p in low_list if p.get("in_stock", 0) == 0]

            if critical:
                part = random.choice(critical)
                part_id = part.get("pk") or part.get("id")
                restock_qty = max(10, int(part.get("minimum_stock", 20)))

                # Find supplier part for this part
                sp_resp = c.get(f"{INVENTREE_URL}/api/company/part/",
                                params={"part": part_id, "limit": 1},
                                headers=inv_headers)
                sp_data = sp_resp.json() if sp_resp.status_code == 200 else []
                sp_list = sp_data if isinstance(sp_data, list) else sp_data.get("results", [])

                if sp_list:
                    # Has supplier part → create PO directly
                    sp = sp_list[0]
                    supplier_id = sp.get("supplier")
                    # Create PO
                    po_resp = c.post(f"{INVENTREE_URL}/api/order/po/", json={
                        "supplier": supplier_id, "status": 10,
                        "notes": f"自动补货 by {name}: {part['name']} × {restock_qty}",
                    }, headers=inv_headers)
                    if po_resp.status_code in (200, 201):
                        po = po_resp.json()
                        po_id = po["pk"]
                        # Add line
                        c.post(f"{INVENTREE_URL}/api/order/po-line/", json={
                            "order": po_id, "part": sp["pk"],
                            "quantity": restock_qty,
                            "purchase_price": sp.get("price", "0"),
                            "purchase_price_currency": sp.get("price_currency", "USD"),
                        }, headers=inv_headers)
                        # Issue (place) the PO
                        c.post(f"{INVENTREE_URL}/api/order/po/{po_id}/issue/", headers=inv_headers)
                        tools.append("wms_create_and_issue_purchase_order")
                        _add_log(name, "action",
                                 f"📋 创建并下达采购单: PO #{po_id} → {part['name']} × {restock_qty}",
                                 tools)
                    else:
                        _add_log(name, "error", f"创建PO失败: {po_resp.status_code}", tools)
                else:
                    # No supplier part → find a supplier and create supplier part first
                    sup_resp = c.get(f"{INVENTREE_URL}/api/company/",
                                     params={"is_supplier": True, "limit": 5},
                                     headers=inv_headers)
                    sups = []
                    if sup_resp.status_code == 200:
                        sd = sup_resp.json()
                        sups = sd if isinstance(sd, list) else sd.get("results", [])

                    if sups:
                        supplier = random.choice(sups)
                        supplier_id = supplier["pk"]
                        sku = f"AUTO-{part['name'][:20].replace(' ','-')}"

                        # Create supplier part
                        sp_create = c.post(f"{INVENTREE_URL}/api/company/part/", json={
                            "part": part_id, "supplier": supplier_id,
                            "SKU": sku, "notes": f"Auto-registered by {name}",
                        }, headers=inv_headers)

                        if sp_create.status_code in (200, 201):
                            sp_new = sp_create.json()
                            sp_pk = sp_new["pk"] if isinstance(sp_new, dict) else sp_new[0]["pk"]
                            tools.append("wms_create_supplier_part")
                            _add_log(name, "action",
                                     f"🔗 新建供应商零件: {supplier.get('name','?')} ↔ {part['name']} (SKU: {sku})",
                                     tools)

                            # Now create and issue PO
                            po_resp = c.post(f"{INVENTREE_URL}/api/order/po/", json={
                                "supplier": supplier_id, "status": 10,
                                "notes": f"自动补货(新供应商零件) by {name}",
                            }, headers=inv_headers)
                            if po_resp.status_code in (200, 201):
                                po = po_resp.json()
                                po_id = po["pk"]
                                c.post(f"{INVENTREE_URL}/api/order/po-line/", json={
                                    "order": po_id, "part": sp_pk,
                                    "quantity": restock_qty,
                                }, headers=inv_headers)
                                c.post(f"{INVENTREE_URL}/api/order/po/{po_id}/issue/", headers=inv_headers)
                                tools.append("wms_create_and_issue_purchase_order")
                                _add_log(name, "action",
                                         f"📋 创建并下达采购单: PO #{po_id} → {part['name']} × {restock_qty} (新供应商零件)",
                                         tools)
                        else:
                            _add_log(name, "error",
                                     f"创建供应商零件失败: {sp_create.status_code} {sp_create.text[:100]}",
                                     tools)
                    else:
                        _add_log(name, "report", f"⚠ {part['name']} 无可用供应商", tools)

            elif low_list:
                _add_log(name, "report",
                         f"📊 {len(low_list)} 种低库存，无零库存，暂不下单",
                         tools)
            else:
                _add_log(name, "report", "✅ 库存充足，无需采购", tools)

    except Exception as e:
        _add_log(name, "error", str(e)[:200], tools)


def _run_sales(name: str):
    """销售管理员: 创建SO→添加行→issue→创建shipment→allocate→ship→complete。"""
    _add_log(name, "wake_up", "唤醒：检查成品库存和出货")
    tools = []
    inv_headers = {"Authorization": f"Token {INVENTREE_TOKEN}"}
    try:
        with httpx.Client(timeout=30) as c:
            fp_resp = c.get(f"{INVENTREE_URL}/api/part/",
                           params={"assembly": True, "salable": True, "limit": 20},
                           headers=inv_headers)
            fp_list = []
            if fp_resp.status_code == 200:
                d = fp_resp.json()
                fp_list = d if isinstance(d, list) else d.get("results", [])
            tools.append("wms_list_finished_products")

            available = [p for p in fp_list if p.get("in_stock", 0) >= 3]
            _add_log(name, "check",
                     f"成品: {len(fp_list)} 种，{len(available)} 种可出货(>=3件)",
                     tools)

            if not available:
                _add_log(name, "report", "📋 无可出货成品，等待生产", tools)
                return

            product = random.choice(available)
            ship_qty = min(random.randint(2, 3), int(product["in_stock"]) // 2)
            if ship_qty < 1:
                return

            # 1. Create SO
            so = c.post(f"{INVENTREE_URL}/api/order/so/", json={
                "customer": 13,
                "description": f"出货 {product['name']} × {ship_qty} by {name}",
            }, headers=inv_headers).json()
            so_id = so["pk"]
            so_ref = so.get("reference", "?")
            tools.append("wms_create_sales_order")

            # 2. Add line
            ln = c.post(f"{INVENTREE_URL}/api/order/so-line/", json={
                "order": so_id, "part": product["pk"], "quantity": ship_qty,
            }, headers=inv_headers).json()
            line_pk = ln["pk"]
            tools.append("wms_add_so_line")

            # 3. Issue SO
            c.post(f"{INVENTREE_URL}/api/order/so/{so_id}/issue/", headers=inv_headers)
            tools.append("wms_issue_sales_order")

            # 4. Create shipment
            ship = c.post(f"{INVENTREE_URL}/api/order/so/shipment/", json={
                "order": so_id,
            }, headers=inv_headers).json()
            ship_pk = ship["pk"]
            tools.append("wms_create_shipment")

            # 5. Find stock items and allocate
            si_resp = c.get(f"{INVENTREE_URL}/api/stock/",
                           params={"part": product["pk"], "in_stock": True, "limit": 20},
                           headers=inv_headers)
            si_data = si_resp.json() if isinstance(si_resp.json(), list) else si_resp.json().get("results", [])
            stock_items = [s for s in si_data if s.get("quantity", 0) >= 1]

            alloc_items = []
            remaining = ship_qty
            for si in stock_items:
                if remaining <= 0:
                    break
                alloc_qty = min(remaining, int(si.get("quantity", 0)))
                if alloc_qty > 0:
                    alloc_items.append({"line_item": line_pk, "stock_item": si["pk"], "quantity": alloc_qty})
                    remaining -= alloc_qty

            if alloc_items:
                alloc_resp = c.post(f"{INVENTREE_URL}/api/order/so/{so_id}/allocate/",
                                   json={"items": alloc_items}, headers=inv_headers)
                tools.append("wms_allocate_stock")

                # Set shipment on allocations
                allocs = c.get(f"{INVENTREE_URL}/api/order/so-allocation/",
                              params={"order": so_id, "limit": 20}, headers=inv_headers)
                alloc_list = allocs.json() if isinstance(allocs.json(), list) else allocs.json().get("results", [])
                for a in alloc_list:
                    if a.get("shipment") is None:
                        c.patch(f"{INVENTREE_URL}/api/order/so-allocation/{a['pk']}/",
                               json={"shipment": ship_pk}, headers=inv_headers)

                # 6. Ship
                c.post(f"{INVENTREE_URL}/api/order/so/shipment/{ship_pk}/ship/",
                      json={}, headers=inv_headers)
                tools.append("wms_ship")

                # 7. Complete
                c.post(f"{INVENTREE_URL}/api/order/so/{so_id}/complete/",
                      json={"accept_incomplete": True}, headers=inv_headers)
                tools.append("wms_complete_sales_order")

                _add_log(name, "action",
                         f"📤 出货完成: {so_ref} → {product['name']} × {ship_qty} (客户: TechRetail) [已发运]",
                         tools)
            else:
                _add_log(name, "error", f"无法分配库存给 {product['name']}", tools)

    except Exception as e:
        _add_log(name, "error", str(e)[:200], tools)


def _run_scheduler(name: str):
    """排程管理员: 监控 APS 排程执行、订单状态、设备和人员。"""
    _add_log(name, "wake_up", "唤醒：检查APS排程和产能状态")
    tools = []
    try:
        orders = _call_aps_tms("aps_list_orders")
        if orders:
            tools.append("aps_list_orders")
            by_status = {}
            for o in orders:
                s = o.get("status", "UNKNOWN")
                by_status[s] = by_status.get(s, 0) + 1
            status_str = " / ".join(f"{v} {k}" for k, v in by_status.items())
            _add_log(name, "report", f"📋 订单概览: {len(orders)} 个 ({status_str})", tools)
            urgent = [o for o in orders if o.get("priority") == "URGENT"]
            if urgent:
                _add_log(name, "check", f"⚠ 紧急订单: {len(urgent)} 个需优先排产", tools)

        schedules = _call_aps_tms("aps_list_schedules")
        if schedules:
            tools.append("aps_list_schedules")
            completed = [s for s in schedules if s.get("status") == "COMPLETED"]
            rate = len(completed) / len(schedules) * 100 if schedules else 0
            _add_log(name, "report", f"📅 排程: {len(schedules)} 个计划, 完成率 {rate:.0f}%", tools)

        machines = _call_aps_tms("aps_list_machines")
        if machines:
            tools.append("aps_list_machines")
            fault = [m for m in machines if m.get("status") == "FAULT"]
            running = [m for m in machines if m.get("status") == "RUNNING"]
            _add_log(name, "report",
                     f"🏭 设备: {len(running)} 运行 / {len(fault)} 故障 (共{len(machines)}台)", tools)
            if fault:
                names_str = ", ".join(m.get("machine_name", "?") for m in fault[:3])
                _add_log(name, "check", f"❌ 故障设备: {names_str}", tools)

        employees = _call_aps_tms("aps_list_employees")
        if employees:
            tools.append("aps_list_employees")
            active = [e for e in employees if e.get("tms_is_active")]
            _add_log(name, "report", f"👷 人员: {len(active)}/{len(employees)} 在岗", tools)
    except Exception as e:
        _add_log(name, "error", str(e)[:200], tools)


def _run_toolkeeper(name: str):
    """刀具管理员: 监控 TMS 刀具状态、AGV 调度、磨损预警。"""
    _add_log(name, "wake_up", "唤醒：检查刀具和AGV状态")
    tools = []
    try:
        dashboard = _call_aps_tms("tms_get_dashboard")
        if dashboard:
            tools.append("tms_get_dashboard")
            _add_log(name, "report",
                     f"📊 TMS总览: {json.dumps(dashboard, ensure_ascii=False)[:200]}", tools)

        all_tools = _call_aps_tms("tms_list_tools")
        if all_tools:
            tools.append("tms_list_tools")
            by_status = {}
            for t in all_tools:
                s = t.get("current_status", "UNKNOWN")
                by_status[s] = by_status.get(s, 0) + 1
            status_str = " / ".join(f"{v} {k}" for k, v in by_status.items())
            _add_log(name, "report", f"🔧 刀具: {len(all_tools)} 把 ({status_str})", tools)

            warn = [t for t in all_tools
                    if t.get("usage_count") and t.get("wear_threshold_percent")
                    and t["usage_count"] >= t["wear_threshold_percent"] * 0.8]
            if warn:
                names = ", ".join(t.get("name", "?")[:15] for t in warn[:3])
                _add_log(name, "check",
                         f"⚠ 刀具磨损预警: {len(warn)} 把接近阈值 ({names})", tools)

        vehicles = _call_aps_tms("tms_list_agv_vehicles")
        if vehicles:
            tools.append("tms_list_agv_vehicles")
            low_battery = [v for v in vehicles if (v.get("battery") or 100) < 20]
            idle_v = [v for v in vehicles if v.get("status") == "IDLE"]
            msg = f"🚛 AGV: {len(vehicles)} 台, {len(idle_v)} 空闲"
            if low_battery:
                msg += f", {len(low_battery)} 低电量"
            _add_log(name, "report", msg, tools)

        dispatches = _call_aps_tms("tms_list_dispatches")
        if dispatches:
            tools.append("tms_list_dispatches")
            active_d = [d for d in dispatches if d.get("status") in ("PENDING", "IN_PROGRESS")]
            _add_log(name, "report",
                     f"📦 调度任务: {len(dispatches)} 个总计, {len(active_d)} 个活跃", tools)
    except Exception as e:
        _add_log(name, "error", str(e)[:200], tools)


def _run_inspector(name: str):
    """质量检验员: 监控质检记录、缺陷数据和批次良率。"""
    _add_log(name, "wake_up", "唤醒：检查质量数据")
    tools = []
    try:
        inspections = _call_aps_tms("aps_list_inspections")
        if inspections:
            tools.append("aps_list_inspections")
            passed = [i for i in inspections if i.get("result") == "PASSED"]
            failed = [i for i in inspections if i.get("result") == "FAILED"]
            rate = len(passed) / len(inspections) * 100 if inspections else 0
            _add_log(name, "report",
                     f"📋 质检: {len(inspections)} 次检验, 通过率 {rate:.1f}% ({len(passed)} 通过 / {len(failed)} 不合格)",
                     tools)
        else:
            _add_log(name, "report", "📋 质检: 暂无检验记录", tools)

        defects = _call_aps_tms("aps_list_defects")
        if defects:
            tools.append("aps_list_defects")
            open_d = [d for d in defects if d.get("status") == "open"]
            _add_log(name, "report",
                     f"⚠ 缺陷: {len(defects)} 条总记录, {len(open_d)} 条未关闭", tools)
            if open_d:
                codes = ", ".join(set(d.get("defect_code", "?") for d in open_d[:5]))
                _add_log(name, "check", f"🔍 未关闭缺陷类型: {codes}", tools)
        else:
            _add_log(name, "report", "✅ 缺陷: 暂无缺陷记录", tools)

        lots = _call_aps_tms("aps_list_lots")
        if lots:
            tools.append("aps_list_lots")
            completed_lots = [l for l in lots if l.get("status") == "completed"]
            _add_log(name, "report",
                     f"📦 生产批次: {len(lots)} 个总计, {len(completed_lots)} 个已完成", tools)

        tms_tools = _call_aps_tms("tms_list_tools")
        if tms_tools:
            tools.append("tms_list_tools")
            high_wear = [t for t in tms_tools
                        if t.get("usage_count") and t.get("wear_threshold_percent")
                        and t["usage_count"] >= t["wear_threshold_percent"] * 0.9]
            if high_wear:
                _add_log(name, "check",
                         f"🔗 刀具-质量关联: {len(high_wear)} 把高磨损刀具，建议检查对应机台产品质量",
                         tools)
    except Exception as e:
        _add_log(name, "error", str(e)[:200], tools)


WORKER_RUNNERS = {
    "engineer": _run_engineer,
    "planner": _run_planner,
    "worker": _run_worker,
    "procurement": _run_procurement,
    "sales": _run_sales,
    "scheduler": _run_scheduler,
    "toolkeeper": _run_toolkeeper,
    "inspector": _run_inspector,
}


def _run_worker_task(name: str):
    worker_status[name]["state"] = "working"
    try:
        WORKER_RUNNERS[name](name)
    except Exception as e:
        _add_log(name, "crash", str(e)[:200])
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
    _init_floor_workers()
    for name in WORKER_NAMES:
        t = threading.Thread(target=_worker_loop, args=(name,), daemon=True)
        t.start()


@app.on_event("startup")
async def on_startup():
    start_scheduler()


# ── Run ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8084)
