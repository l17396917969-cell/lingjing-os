"""
Orchestrator — Event Detection & Agent Coordination
Port: 8083

Responsibilities:
  1. POST /chat   — User defines monitoring events via natural language (Ark LLM)
  2. GET  /events/stream — SSE stream of live agent steps and event detections
  3. Background poller — Runs MES + WMS sub-agents on each registered event's schedule
"""

import asyncio
import json
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import AsyncGenerator

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from openai import OpenAI
from pydantic import BaseModel

load_dotenv()

# ── Config ─────────────────────────────────────────────────────────────────────

INVENTREE_URL  = os.getenv("INVENTREE_URL",  "http://43.142.255.191:8000")
INVENTREE_TOKEN = os.getenv("INVENTREE_TOKEN", "")
DOLIBARR_URL   = os.getenv("DOLIBARR_URL",   "http://43.142.255.191:8081")
DOLIBARR_API_KEY = os.getenv("DOLIBARR_API_KEY", "")

EVENTS_FILE = os.path.join(os.path.dirname(__file__), "events.json")

from proposal_store import (  # noqa: E402
    PROPOSALS_FILE,
    _proposal_store,
    _proposal_tracking_tasks,
    _approved_receipts,
    _TRACKING_STEPS,
    _SUBSTITUTION_STEPS,
    _EARLY_PURCHASE_STEPS,
    _PROCESS_REVISION_STEPS,
    _PO_EXPEDITE_STEPS,
    _PO_CONFIRM_STEPS,
    _PERMISSION_RENEWAL_STEPS,
    _WORKFLOW_REGISTRY,
    _workflow_for,
    _load_json_dict,
    _save_proposals,
    _make_tracking,
    _normalize_tracking,
    _append_receipt,
    _rebuild_receipts_from_proposals,
    router as _ps_router,
)

from proposal_action import (  # noqa: E402
    router as _pa_router,
    ProposalActionRequest,
    proposal_action,
)

from workflow_engine.routes import router as _wf_router  # noqa: E402

from orch_utils import (  # noqa: E402
    ark, ARK_MODEL,
    _now, _to_zulu, _parse_time,
    _local_get, _local_post,
)
from scan_engine import (  # noqa: E402
    _ensure_proposal,
    _recommend_resolution,
    _emit_scenario_knowledge,
    _consolidate_patterns,
    _load_patterns,
    _scan_low_completeness_proposals,
    _scan_process_revision_proposals,
    _scan_low_stock_replenish_proposals,
    _scan_po_overdue_proposals,
    _scan_po_at_risk_proposals,
    _scan_permission_expire_proposals,
    _scan_equipment_calibration_proposals,
    _scan_no_supplier_substitution_proposals,
    _cleanup_expired_notifications,
    _scan_generic_rules,
)
from chat_scene import (  # noqa: E402
    _classify_scene,
    _build_conclusion,
    _build_report,
    _fetch_shortage_top_items,
    _build_structured_result,
    _parse_shortage_qty,
    _fetch_ontology_po_id,
    _SHORTAGE_KEYWORDS,
    _SCHEDULE_KEYWORDS,
    _ROUTE_TO_SCENE,
)

def _push_agent_log(action: str, detail: str, agent_name: str = "procurement-agent", target_url: str | None = None) -> None:
    """Best-effort 写一条 worker_log 到 8084，让 AgentWorkPanel 反映 PO 推进。"""
    try:
        payload: dict = {"action": action, "detail": detail, "tools_used": ["orchestrator-tracking"]}
        if target_url:
            payload["target_url"] = target_url
        _local_post(
            f"http://127.0.0.1:8084/agents/{agent_name}/logs",
            json=payload,
            timeout=2,
        )
    except Exception:
        pass

# ── FastAPI app ────────────────────────────────────────────────────────────────

app = FastAPI(title="Factory OS Orchestrator")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok", "service": "orchestrator"}

app.include_router(_ps_router)
app.include_router(_pa_router)
app.include_router(_wf_router, prefix="/orchestrator")

# ── SSE subscriber registry ────────────────────────────────────────────────────

_subscribers: list[asyncio.Queue] = []


async def _broadcast(event_type: str, data: dict):
    payload = json.dumps({"type": event_type, "timestamp": _now(), **data})
    dead = []
    for q in _subscribers:
        try:
            q.put_nowait(payload)
        except asyncio.QueueFull:
            dead.append(q)
    for q in dead:
        _subscribers.remove(q)


def _complete_tracking_step(proposal_id: str, step_key: str, completed_at: str | None = None):
    entry = _proposal_store.get(proposal_id)
    if not entry or entry.get("status") != "mock_executed":
        return

    tracking = entry.get("tracking")
    if not isinstance(tracking, dict):
        return

    target_step = None
    for step in tracking.get("steps", []):
        if step.get("key") == step_key:
            target_step = step
            break
    if not target_step:
        return

    completed_value = completed_at or _to_zulu(datetime.now(timezone.utc))
    if not target_step.get("completed_at"):
        target_step["completed_at"] = completed_value
    tracking["current_step"] = step_key
    _save_proposals()

    if step_key == "mock_executed":
        _append_receipt({
            "proposal_id": proposal_id,
            "event_id": entry.get("eventId", ""),
            "category": entry.get("category", "purchase_order"),
            "status": "mock_executed",
            "part_name": entry.get("partName", "该物料"),
            "timestamp": target_step["completed_at"],
        })
    else:
        _append_receipt({
            "proposal_id": proposal_id,
            "event_id": entry.get("eventId", ""),
            "category": entry.get("category", "purchase_order"),
            "status": "tracking_progress",
            "tracking_step": step_key,
            "tracking_label": target_step.get("label", step_key),
            "part_name": entry.get("partName", "该物料"),
            "timestamp": target_step["completed_at"],
        })

    # 同步推一条 worker_log 到 agents_service (8084)，让 AgentWorkPanel 显示对应 agent 在干活
    # 接入真实业务后由各自的下游系统驱动事件来源（采购系统/PLM/WMS）
    category = entry.get("category") or "purchase_order"
    if category == "substitution_request":
        _STEP_LOG_ACTION = {
            "mock_executed":           ("action", "已提交工艺员审批申请"),
            "compatibility_check":     ("check",  "兼容性分析完成"),
            "engineering_approved":    ("approve","工艺员批准替代件"),
            "wms_substitution_active": ("action", "WMS 启用替代件 SKU 映射"),
            "event_resolved":          ("report", "缺口已通过替代件解决"),
        }
        agent_name = "engineer-agent"
    else:
        _STEP_LOG_ACTION = {
            "mock_executed":       ("action", "已下达采购订单"),
            "supplier_confirmed":  ("check",  "供应商确认订单"),
            "in_transit":          ("report", "物流在途中"),
            "delivered":           ("report", "物料已到货"),
        }
        agent_name = "procurement-agent"
    log_meta = _STEP_LOG_ACTION.get(step_key)
    if log_meta:
        log_action, log_label = log_meta
        part_name = entry.get("partName", "该物料")
        target_url = None
        if category == "substitution_request":
            target_url = f"/workbench/substitution-review?id={proposal_id}"
        _push_agent_log(log_action, f"{log_label}：{part_name}（{proposal_id}）", agent_name=agent_name, target_url=target_url)

    if step_key == "event_resolved" or step_key == "delivered":
        _emit_scenario_knowledge(proposal_id, entry)


def _sync_proposal_tracking(proposal_id: str, now: datetime | None = None) -> dict | None:
    entry = _proposal_store.get(proposal_id)
    if not entry or entry.get("status") != "mock_executed":
        return entry

    approved_at_raw = entry.get("approved_at")
    approved_at = _parse_time(approved_at_raw)
    if not approved_at:
        approved_at_raw = _to_zulu(datetime.now(timezone.utc))
        entry["approved_at"] = approved_at_raw
        approved_at = _parse_time(approved_at_raw)

    tracking = _normalize_tracking(entry.get("tracking"), approved_at_raw, entry.get("category"))
    entry["tracking"] = tracking
    now_value = now or datetime.now(timezone.utc)

    workflow = _workflow_for(entry.get("category"))
    latest_step = "mock_executed"
    changed = False
    newly_completed_terminal = False
    is_substitution = entry.get("category") == "substitution_request"
    engineering_approved_explicit = False
    if is_substitution:
        # 工艺员审批是真实人工动作，只有显式调过 /decision API 才算批准
        # decide_substitution 写入 entry["substitution"]["decision"]["outcome"]，以此判断
        sub = entry.get("substitution") or {}
        decision_obj = sub.get("decision") or {}
        engineering_approved_explicit = decision_obj.get("outcome") == "approve"

    for step_def in workflow:
        step_key = str(step_def["key"])
        # 工艺员审批等下游步骤：只有用户显式批准后才算完成，不按时钟自动推进
        if is_substitution and step_key in ("engineering_approved", "wms_substitution_active", "event_resolved") \
                and not engineering_approved_explicit:
            step = next((item for item in tracking["steps"] if item["key"] == step_key), None)
            if step and step.get("completed_at"):
                step["completed_at"] = None
                changed = True
            continue
        target_dt = approved_at + timedelta(seconds=int(step_def["offset_seconds"]))
        step = next((item for item in tracking["steps"] if item["key"] == step_key), None)
        if not step:
            continue
        if now_value >= target_dt:
            target_iso = _to_zulu(target_dt)
            if step.get("completed_at") != target_iso:
                step["completed_at"] = target_iso
                changed = True
                # 终态步骤新完成 → 标记需要触发飞轮
                if step_key in ("event_resolved", "delivered"):
                    newly_completed_terminal = True
            latest_step = step_key
        elif step_key != "mock_executed" and step.get("completed_at") is not None:
            step["completed_at"] = None
            changed = True

    if tracking.get("current_step") != latest_step:
        tracking["current_step"] = latest_step
        changed = True

    if changed:
        _save_proposals()
    if newly_completed_terminal:
        _emit_scenario_knowledge(proposal_id, entry)
    return entry


async def _run_proposal_tracking(proposal_id: str):
    try:
        while True:
            entry = _proposal_store.get(proposal_id)
            if not entry or entry.get("status") != "mock_executed":
                return

            entry = _sync_proposal_tracking(proposal_id)
            tracking = entry.get("tracking") if entry else None
            approved_at = _parse_time(entry.get("approved_at") if entry else None)
            if not isinstance(tracking, dict) or not approved_at:
                return

            next_step_def = None
            workflow = _workflow_for(entry.get("category") if entry else None)
            for step_def in workflow:
                step_key = str(step_def["key"])
                step = next((item for item in tracking["steps"] if item["key"] == step_key), None)
                if step and not step.get("completed_at"):
                    next_step_def = step_def
                    break

            if next_step_def is None:
                return

            # 工艺员审批是真实人工动作，不能 mock 自动推进
            # 等用户在前端 inline 批准/驳回时调用 /decision API 显式触发 engineering_approved
            if str(next_step_def.get("key")) == "engineering_approved" and entry.get("category") == "substitution_request":
                return

            target_dt = approved_at + timedelta(seconds=int(next_step_def["offset_seconds"]))
            delay = (target_dt - datetime.now(timezone.utc)).total_seconds()
            if delay > 0:
                await asyncio.sleep(delay)

            entry = _proposal_store.get(proposal_id)
            if not entry or entry.get("status") != "mock_executed":
                return

            _complete_tracking_step(proposal_id, str(next_step_def["key"]), _to_zulu(target_dt))
    finally:
        _proposal_tracking_tasks.pop(proposal_id, None)


def _schedule_proposal_tracking(proposal_id: str):
    entry = _proposal_store.get(proposal_id)
    if not entry or entry.get("status") != "mock_executed":
        return
    tracking = entry.get("tracking")
    if isinstance(tracking, dict) and tracking.get("current_step") == "delivered":
        return
    task = _proposal_tracking_tasks.get(proposal_id)
    if task and not task.done():
        return
    _proposal_tracking_tasks[proposal_id] = asyncio.create_task(_run_proposal_tracking(proposal_id))


# ── Event Registry ─────────────────────────────────────────────────────────────

_event_registry: list[dict] = []
_poller_tasks: dict[str, asyncio.Task] = {}
_shortage_state: dict[str, set] = {}  # event_id → set of active shortage IDs


def _load_events():
    if os.path.exists(EVENTS_FILE):
        with open(EVENTS_FILE) as f:
            return json.load(f)
    return []


def _save_events():
    with open(EVENTS_FILE, "w") as f:
        json.dump(_event_registry, f, indent=2)


def _register_event(event_def: dict) -> dict:
    event_def["id"] = str(uuid.uuid4())[:8]
    event_def.setdefault("poll_interval_seconds", 300)
    event_def["created_at"] = _now()
    event_def["status"] = "active"
    _event_registry.append(event_def)
    _save_events()
    return event_def


# ── HTTP clients ────────────────────────────────────────────────────────────────

def _inv():
    return httpx.AsyncClient(
        base_url=INVENTREE_URL,
        headers={"Authorization": f"Token {INVENTREE_TOKEN}"},
        timeout=15,
    )


def _doli():
    return httpx.AsyncClient(
        base_url=DOLIBARR_URL,
        headers={"DOLAPIKEY": DOLIBARR_API_KEY, "Accept-Encoding": "identity"},
        timeout=15,
    )


# ── Direct shortage analysis (no LLM) ─────────────────────────────────────────

async def _compute_shortages(
    part_name_filter: str | None = None,
    order_ref_filter: str | None = None,
) -> list[dict]:
    """Cross-reference active Dolibarr MO BOMs with InvenTree stock. No LLM needed."""
    result = []
    try:
        async with _doli() as doli:
            mos_resp = await doli.get("/api/index.php/mos", params={"limit": 50, "sortfield": "t.rowid", "sortorder": "DESC"})
            mos_resp.raise_for_status()
            mos = mos_resp.json()
            if not isinstance(mos, list):
                return []

            active_mos = [mo for mo in mos if int(mo.get("status") or 0) == 1]
            if order_ref_filter:
                active_mos = [mo for mo in active_mos if mo.get("ref") == order_ref_filter]

            async with _inv() as inv:
                for mo in active_mos[:10]:
                    bom_id = mo.get("fk_bom")
                    if not bom_id:
                        continue

                    bom_resp = await doli.get(f"/api/index.php/boms/{bom_id}")
                    if bom_resp.status_code != 200:
                        continue
                    bom = bom_resp.json()

                    qty_to_produce = float(mo.get("qty") or 1)
                    bom_base_qty = float(bom.get("qty") or 1)

                    product_label = mo.get("ref")
                    prod_id = mo.get("fk_product")
                    if prod_id:
                        pr = await doli.get(f"/api/index.php/products/{prod_id}")
                        if pr.status_code == 200:
                            d = pr.json()
                            product_label = d.get("label") or d.get("ref") or mo.get("ref")

                    for line in (bom.get("lines") or []):
                        comp_name = None
                        comp_ref = None
                        fk_prod = line.get("fk_product")
                        if fk_prod:
                            pr = await doli.get(f"/api/index.php/products/{fk_prod}")
                            if pr.status_code == 200:
                                d = pr.json()
                                comp_name = d.get("label") or d.get("ref")
                                comp_ref = d.get("ref") or comp_name

                        if not comp_name:
                            continue
                        if part_name_filter and part_name_filter.lower() not in comp_name.lower():
                            continue

                        qty_needed = float(line.get("qty") or 0) * qty_to_produce / max(1, bom_base_qty)

                        parts_resp = await inv.get("/api/part/", params={"search": comp_name, "limit": 3, "active": True})
                        if parts_resp.status_code != 200:
                            continue
                        parts_data = parts_resp.json()
                        parts = parts_data if isinstance(parts_data, list) else parts_data.get("results", [])
                        if not parts:
                            continue

                        part = parts[0]
                        in_stock = float(part.get("in_stock") or 0)
                        min_stock = float(part.get("minimum_stock") or 0)
                        shortage_amt = max(0.0, qty_needed - in_stock)

                        if shortage_amt > 0 or in_stock < min_stock:
                            result.append({
                                "id": f"{mo.get('ref', mo.get('id'))}-{comp_ref or comp_name}",
                                "mo_ref": mo.get("ref"),
                                "mo_id": mo.get("id"),
                                "product_label": product_label,
                                "qty_to_produce": qty_to_produce,
                                "component_name": comp_name,
                                "component_ref": comp_ref or comp_name,
                                "wms_part_id": part["pk"],
                                "qty_required": round(qty_needed, 1),
                                "in_stock": in_stock,
                                "shortage": round(shortage_amt, 1),
                                "min_stock": min_stock,
                                "severity": "CRITICAL" if in_stock == 0 else "LOW",
                            })
    except Exception as e:
        print(f"_compute_shortages error: {e}")
    return result


# ── MES sub-agent ──────────────────────────────────────────────────────────────

MES_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "mes_list_products",
            "description": (
                "List all products (finished goods and raw materials) from the Dolibarr MES product catalog. "
                "Use this when the user asks about products, product list, items, or what is manufactured. "
                "Returns id, ref, label, type, description, and price for each product."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mes_list_work_orders",
            "description": (
                "List all manufacturing orders (MOs) from Dolibarr MES. "
                "Each MO references a product to be produced, a quantity, and a status. "
                "Use this when the user asks about production orders, manufacturing status, or work orders."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mes_get_work_order_bom",
            "description": (
                "Get the Bill of Materials (BOM) for a specific manufacturing order. "
                "Returns all component lines with component name and quantity required."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "work_order_id": {"type": "integer", "description": "MO id from mes_list_work_orders"}
                },
                "required": ["work_order_id"],
            },
        },
    },
]


async def _mes_tool_call(name: str, args: dict) -> str:
    async with _doli() as c:
        if name == "mes_list_products":
            resp = await c.get("/api/index.php/products", params={"limit": 100, "sortfield": "t.rowid", "sortorder": "ASC"})
            resp.raise_for_status()
            data = resp.json()
            products = data if isinstance(data, list) else []
            result = []
            for p in products:
                result.append({
                    "id": p.get("id"),
                    "ref": p.get("ref"),
                    "label": p.get("label"),
                    "type": {0: "Product", 1: "Service"}.get(int(p.get("type") or 0), str(p.get("type"))),
                    "description": (p.get("description") or "")[:120],
                    "price": p.get("price"),
                    "price_currency": p.get("price_currency", ""),
                })
            return json.dumps(result)

        elif name == "mes_list_work_orders":
            resp = await c.get("/api/index.php/mos", params={"limit": 50, "sortfield": "t.rowid", "sortorder": "DESC"})
            resp.raise_for_status()
            orders = resp.json()
            if not isinstance(orders, list):
                return json.dumps([])
            result = []
            for mo in orders:
                prod_label = None
                prod_id = mo.get("fk_product")
                if prod_id:
                    pr = await c.get(f"/api/index.php/products/{prod_id}")
                    if pr.status_code == 200:
                        p_data = pr.json()
                        prod_label = p_data.get("label") or p_data.get("ref")
                result.append({
                    "id": mo.get("id"),
                    "ref": mo.get("ref"),
                    "product_label": prod_label,
                    "qty_to_produce": mo.get("qty"),
                    "status": {0: "Draft", 1: "In Progress", 2: "Produced", 9: "Cancelled"}.get(
                        int(mo.get("status") or 0), str(mo.get("status"))
                    ),
                })
            return json.dumps(result)

        elif name == "mes_get_work_order_bom":
            wo_id = args["work_order_id"]
            mo_resp = await c.get(f"/api/index.php/mos/{wo_id}")
            mo_resp.raise_for_status()
            mo = mo_resp.json()
            bom_id = mo.get("fk_bom")
            if not bom_id:
                return json.dumps({"work_order": mo.get("ref"), "bom_lines": []})
            bom_resp = await c.get(f"/api/index.php/boms/{bom_id}")
            bom_resp.raise_for_status()
            bom = bom_resp.json()
            lines = []
            for line in (bom.get("lines") or []):
                prod_id = line.get("fk_product")
                label = None
                if prod_id:
                    pr = await c.get(f"/api/index.php/products/{prod_id}")
                    if pr.status_code == 200:
                        label = pr.json().get("label") or pr.json().get("ref")
                lines.append({"component_name": label, "qty_required": line.get("qty")})
            return json.dumps({
                "work_order": mo.get("ref"),
                "qty_to_produce": mo.get("qty"),
                "bom_lines": lines,
            })

    return json.dumps({"error": "unknown tool"})


def _preview(result_str: str, limit: int = 150) -> str:
    """Return a truncated preview of a JSON result string."""
    try:
        data = json.loads(result_str)
        text = json.dumps(data, ensure_ascii=False)
    except Exception:
        text = result_str
    return text[:limit] + ("…" if len(text) > limit else "")


async def run_mes_agent(task: str, event_id: str, session_id: str = "") -> dict:
    """Run MES sub-agent with Ark LLM + tool_use to complete a MES task."""
    messages = [{"role": "user", "content": task}]
    system = (
        "You are the MES Agent connected to Dolibarr. "
        "You have three tools:\n"
        "- mes_list_products: list the product catalog (finished goods and materials defined in Dolibarr)\n"
        "- mes_list_work_orders: list active manufacturing orders (what is being produced, quantities, status)\n"
        "- mes_get_work_order_bom: get the Bill of Materials for a specific manufacturing order\n"
        "Use the appropriate tool(s) to answer the task. Be concise. Return a clear summary of findings."
    )
    ref = {"event_id": event_id, "session_id": session_id}
    for _ in range(6):
        resp = ark.chat.completions.create(
            model=ARK_MODEL,
            messages=[{"role": "system", "content": system}] + messages,
            tools=MES_TOOLS,
            tool_choice="auto",
        )
        msg = resp.choices[0].message
        if msg.tool_calls:
            messages.append({"role": "assistant", "content": msg.content, "tool_calls": [
                {"id": tc.id, "type": "function", "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                for tc in msg.tool_calls
            ]})
            for tc in msg.tool_calls:
                args = json.loads(tc.function.arguments or "{}")
                await _broadcast("agent_step", {
                    **ref,
                    "agent": "MES",
                    "step_type": "tool_call",
                    "label": tc.function.name,
                    "detail": json.dumps(args, ensure_ascii=False)[:100] if args else "",
                    "tool": tc.function.name,
                    "args": args,
                })
                result = await _mes_tool_call(tc.function.name, args)
                result_data = json.loads(result)
                await _broadcast("agent_step", {
                    **ref,
                    "agent": "MES",
                    "step_type": "tool_result",
                    "label": f"{tc.function.name} 返回",
                    "detail": "",
                    "tool": tc.function.name,
                    "result": result_data,
                    "result_preview": _preview(result),
                })
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})
        else:
            return {"summary": msg.content, "messages": messages}
    return {"summary": "MES agent reached max turns", "messages": messages}


# ── WMS sub-agent ──────────────────────────────────────────────────────────────

WMS_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "wms_list_parts",
            "description": (
                "List all inventory parts (components/raw materials) tracked in InvenTree WMS. "
                "These are physical stock items with quantities, NOT the same as Dolibarr products. "
                "Use when the user asks about inventory, components, raw materials, or parts in stock."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "wms_get_stock_level",
            "description": "Get current stock level, shortage, and status for a specific inventory part by its InvenTree part_id.",
            "parameters": {
                "type": "object",
                "properties": {"part_id": {"type": "integer", "description": "InvenTree part pk from wms_list_parts"}},
                "required": ["part_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "wms_list_low_stock",
            "description": "Find all inventory parts currently below their minimum stock threshold. Returns shortage amounts and status (CRITICAL or LOW).",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "wms_add_stock_note",
            "description": "Attach an alert or informational note to an inventory part record.",
            "parameters": {
                "type": "object",
                "properties": {
                    "part_id": {"type": "integer"},
                    "note": {"type": "string"},
                },
                "required": ["part_id", "note"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "wms_list_suppliers",
            "description": "List all supplier companies registered in InvenTree. Use before creating a purchase order to get supplier IDs.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "wms_create_purchase_order",
            "description": "Create a purchase order to restock a part.",
            "parameters": {
                "type": "object",
                "properties": {
                    "supplier_id": {"type": "integer"},
                    "part_id": {"type": "integer"},
                    "quantity": {"type": "integer"},
                    "notes": {"type": "string"},
                },
                "required": ["supplier_id", "part_id", "quantity"],
            },
        },
    },
]


async def _wms_tool_call(name: str, args: dict) -> str:
    async with _inv() as c:
        if name == "wms_list_parts":
            resp = await c.get("/api/part/", params={"limit": 100, "active": True})
            resp.raise_for_status()
            data = resp.json()
            parts = data if isinstance(data, list) else data.get("results", [])
            return json.dumps([{"id": p["pk"], "name": p["name"], "in_stock": p.get("in_stock", 0), "minimum_stock": p.get("minimum_stock", 0)} for p in parts])

        elif name == "wms_get_stock_level":
            resp = await c.get(f"/api/part/{args['part_id']}/")
            resp.raise_for_status()
            p = resp.json()
            return json.dumps({
                "id": p["pk"], "name": p["name"],
                "in_stock": p.get("in_stock", 0),
                "minimum_stock": p.get("minimum_stock", 0),
                "shortage": max(0, p.get("minimum_stock", 0) - p.get("in_stock", 0)),
                "status": "CRITICAL" if p.get("in_stock", 0) == 0
                          else "LOW" if p.get("in_stock", 0) < p.get("minimum_stock", 0)
                          else "OK",
            })

        elif name == "wms_list_low_stock":
            resp = await c.get("/api/part/", params={"limit": 100, "active": True, "low_stock": True})
            resp.raise_for_status()
            data = resp.json()
            parts = data if isinstance(data, list) else data.get("results", [])
            result = []
            for p in parts:
                in_stock = p.get("in_stock", 0)
                minimum = p.get("minimum_stock", 0)
                if in_stock < minimum:
                    result.append({
                        "id": p["pk"], "name": p["name"],
                        "in_stock": in_stock, "minimum_stock": minimum,
                        "shortage": minimum - in_stock,
                        "status": "CRITICAL" if in_stock == 0 else "LOW",
                    })
            return json.dumps(result)

        elif name == "wms_add_stock_note":
            resp = await c.patch(f"/api/part/{args['part_id']}/", json={"notes": args["note"]})
            resp.raise_for_status()
            p = resp.json()
            return json.dumps({"id": p["pk"], "name": p["name"], "status": "Note updated"})

        elif name == "wms_list_suppliers":
            resp = await c.get("/api/company/", params={"limit": 50, "is_supplier": True})
            resp.raise_for_status()
            data = resp.json()
            companies = data if isinstance(data, list) else data.get("results", [])
            return json.dumps([{"id": c_["pk"], "name": c_["name"]} for c_ in companies])

        elif name == "wms_create_purchase_order":
            po_resp = await c.post("/api/order/po/", json={
                "supplier": args["supplier_id"],
                "status": 10,
                "notes": args.get("notes", ""),
            })
            po_resp.raise_for_status()
            po = po_resp.json()
            po_id = po["pk"]

            sp_resp = await c.get("/api/company/part/", params={"part": args["part_id"], "supplier": args["supplier_id"]})
            sp_resp.raise_for_status()
            sp_data = sp_resp.json()
            sp_list = sp_data if isinstance(sp_data, list) else sp_data.get("results", [])
            if not sp_list:
                return json.dumps({"error": "No supplier part found"})

            sp = sp_list[0]
            line_resp = await c.post("/api/order/po-line/", json={
                "order": po_id,
                "part": sp["pk"],
                "quantity": args["quantity"],
                "purchase_price": sp.get("price", "0"),
                "purchase_price_currency": sp.get("price_currency", "USD"),
            })
            line_resp.raise_for_status()
            return json.dumps({"purchase_order_id": po_id, "quantity": args["quantity"], "status": "PO created"})

    return json.dumps({"error": "unknown tool"})


async def run_wms_agent(task: str, event_id: str, session_id: str = "") -> dict:
    """Run WMS sub-agent with Ark LLM + tool_use to complete a WMS task."""
    messages = [{"role": "user", "content": task}]
    system = (
        "You are the WMS Agent. You have access to InvenTree inventory, stock levels, suppliers, and purchase orders. "
        "Use the tools to answer the task. Be concise. Never invent IDs — always query live tools first. "
        "Return a JSON summary of findings and actions taken."
    )
    ref = {"event_id": event_id, "session_id": session_id}
    for _ in range(10):
        resp = ark.chat.completions.create(
            model=ARK_MODEL,
            messages=[{"role": "system", "content": system}] + messages,
            tools=WMS_TOOLS,
            tool_choice="auto",
        )
        msg = resp.choices[0].message
        if msg.tool_calls:
            messages.append({"role": "assistant", "content": msg.content, "tool_calls": [
                {"id": tc.id, "type": "function", "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                for tc in msg.tool_calls
            ]})
            for tc in msg.tool_calls:
                args = json.loads(tc.function.arguments or "{}")
                await _broadcast("agent_step", {
                    **ref,
                    "agent": "WMS",
                    "step_type": "tool_call",
                    "label": tc.function.name,
                    "detail": json.dumps(args, ensure_ascii=False)[:100] if args else "",
                    "tool": tc.function.name,
                    "args": args,
                })
                result = await _wms_tool_call(tc.function.name, args)
                result_data = json.loads(result)
                await _broadcast("agent_step", {
                    **ref,
                    "agent": "WMS",
                    "step_type": "tool_result",
                    "label": f"{tc.function.name} 返回",
                    "detail": "",
                    "tool": tc.function.name,
                    "result": result_data,
                    "result_preview": _preview(result),
                })
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})
        else:
            return {"summary": msg.content, "messages": messages}
    return {"summary": "WMS agent reached max turns", "messages": messages}


# ── Polling cycle ──────────────────────────────────────────────────────────────

async def _poll_event(event_def: dict):
    """Poll for shortages using direct API calls — no LLM, no max-turns issue."""
    event_id = event_def["id"]
    part_filter = event_def.get("part_name")
    order_filter = event_def.get("order_ref")

    await _broadcast("agent_step", {
        "event_id": event_id,
        "agent": "Orchestrator",
        "step_type": "tool_call",
        "label": "扫描 MES 工单与 WMS 库存",
        "detail": f"物料过滤: {part_filter or '全部'} | 工单过滤: {order_filter or '全部在制工单'}",
    })

    shortages = await _compute_shortages(
        part_name_filter=part_filter,
        order_ref_filter=order_filter,
    )

    await _broadcast("agent_step", {
        "event_id": event_id,
        "agent": "Orchestrator",
        "step_type": "tool_result",
        "label": f"发现 {len(shortages)} 个短缺项",
        "result_preview": ", ".join(
            f"{s['mo_ref']}/{s['component_name']}" for s in shortages[:4]
        ) or "暂无短缺",
    })

    prev_ids = _shortage_state.get(event_id, set())
    current_ids = {s["id"] for s in shortages}

    # Emit event_detected only for NEW shortages
    for s in shortages:
        if s["id"] not in prev_ids:
            await _broadcast("event_detected", {
                "event_id": event_id,
                "event_name": f"{s['mo_ref']} {s['component_name']} 短缺",
                "severity": s["severity"],
                "summary": f"工单 {s['mo_ref']} 需 {s['component_name']} ×{s['qty_required']}，库存 {s['in_stock']}，短缺 {s['shortage']}",
                "shortage": s,
            })

    # Emit event_resolved for shortages that disappeared
    for sid in (prev_ids - current_ids):
        await _broadcast("event_resolved", {
            "event_id": event_id,
            "event_name": f"短缺已解决",
            "severity": "OK",
            "summary": f"{sid} 已补货",
        })

    _shortage_state[event_id] = current_ids


async def _poller_loop(event_def: dict):
    interval = event_def.get("poll_interval_seconds", 300)
    while True:
        try:
            await _poll_event(event_def)
        except Exception as e:
            await _broadcast("agent_step", {
                "event_id": event_def["id"],
                "agent": "Orchestrator",
                "tool": "poll_error",
                "result": {"error": str(e)},
            })
        await asyncio.sleep(interval)


def _start_poller(event_def: dict):
    eid = event_def["id"]
    if eid not in _poller_tasks or _poller_tasks[eid].done():
        task = asyncio.create_task(_poller_loop(event_def))
        _poller_tasks[eid] = task


# ── Chat endpoint ──────────────────────────────────────────────────────────────

CHAT_SYSTEM = """You are the Factory OS AI assistant.
You help users define monitoring events for their manufacturing operations.

When a user describes something they want to monitor (e.g. "alert me when ATmega stock is below 50"),
extract a structured event definition with these fields:
- name: short event name
- description: what to monitor and when to alert
- condition_type: one of: stock_below_threshold | order_missing_parts | low_stock_any
- part_name: (optional) specific part to monitor
- order_ref: (optional) specific manufacturing order ref
- threshold: (optional) numeric threshold
- poll_interval_seconds: how often to check (default 300, minimum 60)

When you have enough information, respond with BOTH:
1. A friendly confirmation message to the user
2. A JSON block wrapped in ```event_def ... ``` with the structured definition

If the user is just chatting or asking questions (not defining an event), answer helpfully without the JSON block.
Keep responses concise and in the same language as the user."""

_chat_sessions: dict[str, list] = {}


class ChatRequest(BaseModel):
    message: str
    session_id: str = "default"


_QMS_DATA_PATH = os.path.join(os.path.dirname(__file__), "mock_data", "objects", "equipment.json")


def _qms_query(message: str) -> str:
    """读取设备台账 JSON，按问题内容筛选并返回自然语言摘要。"""
    try:
        with open(_QMS_DATA_PATH, encoding="utf-8") as f:
            equipment = json.load(f)
    except Exception as e:
        return f"设备台账读取失败：{e}"

    from datetime import date as _date
    today = _date.today()

    # 超期设备
    overdue = [
        eq for eq in equipment
        if eq.get("calibration_due") and _date.fromisoformat(eq["calibration_due"]) < today
        and eq.get("status") != "maintenance"
    ]
    # 1 个月内到期
    soon = [
        eq for eq in equipment
        if eq.get("calibration_due")
        and today <= _date.fromisoformat(eq["calibration_due"]) <= today.replace(day=min(today.day + 30, 28))
        and eq.get("status") != "maintenance"
    ]

    # 若问题提到具体设备名，优先精确匹配
    msg_lower = message.lower()
    matched = [eq for eq in equipment if eq.get("name", "").lower() in msg_lower or
               any(word in msg_lower for word in eq.get("name", "").split() if len(word) > 1)]

    lines = []

    if matched:
        lines.append(f"【精确匹配设备】共 {len(matched)} 台：")
        for eq in matched[:5]:
            due = eq.get("calibration_due", "未知")
            try:
                due_d = _date.fromisoformat(due)
                delta = (today - due_d).days
                status_str = f"校准已超期 {delta} 天" if delta > 0 else f"距校准到期还有 {-delta} 天"
            except Exception:
                status_str = f"校准到期：{due}"
            lines.append(
                f"  - {eq['name']}（{eq.get('equipment_id','')}）"
                f"  状态：{eq.get('status','unknown')}  {status_str}"
                f"  位置：{eq.get('location','')}  描述：{eq.get('description','')}"
            )

    lines.append(f"\n【校准超期设备】共 {len(overdue)} 台：")
    for eq in overdue[:10]:
        due = eq.get("calibration_due", "")
        try:
            days = (today - _date.fromisoformat(due)).days
        except Exception:
            days = 0
        lines.append(
            f"  - {eq['name']}（{eq.get('equipment_id','')}）"
            f"  超期 {days} 天  位置：{eq.get('location','')}  状态：{eq.get('status','')}"
        )

    if soon:
        lines.append(f"\n【1 个月内即将到期】共 {len(soon)} 台：")
        for eq in soon[:5]:
            lines.append(f"  - {eq['name']}  到期日：{eq.get('calibration_due','')}")

    if not matched and not overdue and not soon:
        lines.append("当前设备台账中未检测到校准超期或即将到期设备。")

    return "\n".join(lines)


_ROUTE_SYSTEM = (
    "You are a routing classifier for a factory AI system. "
    "Classify the user message into exactly one category. Reply with ONLY the category name, nothing else.\n\n"
    "System boundary rules (critical — follow strictly):\n"
    "  MES = Dolibarr: products (product catalog, product list, finished goods, items to manufacture), "
    "manufacturing orders (MO, work orders, production runs), Bills of Materials (BOM, components per product).\n"
    "  WMS = InvenTree: parts (inventory components, raw materials with stock levels), "
    "stock levels (in_stock, shortage, minimum stock), suppliers, purchase orders (PO, restocking).\n"
    "  QMS = Quality/Calibration: equipment calibration records, calibration due dates, overdue calibration, "
    "measurement instruments, torque testers, AOI, calibration compliance, 校准, 设备台账, 计量器具.\n\n"
    "Categories:\n"
    "  event_definition — user wants to set up a monitoring rule, alert, or recurring check\n"
    "  mes_query — user asks about products, product catalog, manufacturing orders, production status, or BOMs\n"
    "  wms_query — user asks about parts inventory, stock levels, low stock, suppliers, or purchase orders\n"
    "  mes_wms_query — user asks something that requires data from BOTH systems (e.g. shortage analysis across MO+BOM+stock)\n"
    "  qms_query — user asks about equipment calibration, calibration due dates, overdue devices, measurement instruments, 校准, 设备台账\n"
    "  general_chat — greetings, explanations, or anything not requiring live data\n\n"
    "Key disambiguation: 'product list' or 'what products do we make' → mes_query. "
    "'parts list' or 'inventory' or 'what is in stock' → wms_query. "
    "'calibration' or '校准' or 'equipment overdue' or '超期' or '计量' → qms_query."
)


@app.post("/chat")
@app.post("/orchestrator/chat")
async def chat(req: ChatRequest):
    sid = req.session_id
    history = _chat_sessions.setdefault(sid, [])
    history.append({"role": "user", "content": req.message})

    # ── Step 1: intent_parse ──────────────────────────────────────────────────
    await _broadcast("agent_step", {
        "session_id": sid,
        "agent": "Orchestrator",
        "step_type": "intent_parse",
        "label": "意图理解",
        "detail": req.message[:100],
    })

    # ── Step 2: ontology_route ────────────────────────────────────────────────
    route_resp = ark.chat.completions.create(
        model=ARK_MODEL,
        messages=[
            {"role": "system", "content": _ROUTE_SYSTEM},
            {"role": "user", "content": req.message},
        ],
        max_tokens=20,
    )
    route = route_resp.choices[0].message.content.strip().lower()
    route_label = {
        "event_definition": "事件定义 → 注册监控",
        "mes_query": "MES 查询 → Dolibarr",
        "wms_query": "WMS 查询 → InvenTree",
        "mes_wms_query": "MES + WMS 联合查询",
        "qms_query": "QMS 查询 → 设备台账",
        "general_chat": "通用对话",
    }.get(route, route)
    await _broadcast("agent_step", {
        "session_id": sid,
        "agent": "Orchestrator",
        "step_type": "ontology_route",
        "label": "路由决策",
        "detail": route_label,
    })

    # ── Step 3: tool calls (if data query) ────────────────────────────────────
    context_summary = ""
    # 关键词命中缺料/库存场景时，直接从 ontology API 拿数据，跳过 MES/WMS sub-agent
    # 避免 Dolibarr/InvenTree 远程服务不稳定导致超时
    early_scene = _classify_scene(req.message, route)
    if early_scene == "material-shortage":
        try:
            _r = _local_get("http://127.0.0.1:8082/ontology/events/overview", timeout=4)
            if _r.status_code == 200:
                _ov = _r.json()
                context_summary = (
                    f"\n缺料数据：今日共 {_ov.get('totalEvents', 0)} 个事件，"
                    f"高优先级 {_ov.get('highPriorityCount', 0)} 件，"
                    f"待处理 {_ov.get('pendingCount', 0)} 件。"
                )
        except Exception:
            pass
    else:
        if route in ("mes_query", "mes_wms_query"):
            try:
                mes_result = await run_mes_agent(req.message, "", sid)
                context_summary += f"\nMES数据: {mes_result['summary']}"
            except Exception:
                pass
        if route in ("wms_query", "mes_wms_query"):
            try:
                wms_result = await run_wms_agent(req.message, "", sid)
                context_summary += f"\nWMS数据: {wms_result['summary']}"
            except Exception:
                pass
        if route == "qms_query":
            try:
                await _broadcast("agent_step", {
                    "session_id": sid,
                    "agent": "设备助手",
                    "step_type": "tool_call",
                    "label": "查询设备台账",
                    "detail": "读取校准到期记录",
                })
                qms_result = _qms_query(req.message)
                context_summary += f"\n设备台账数据：\n{qms_result}"
            except Exception:
                pass

    # ── Step 4: synthesis ─────────────────────────────────────────────────────
    await _broadcast("agent_step", {
        "session_id": sid,
        "agent": "Orchestrator",
        "step_type": "synthesis",
        "label": "生成结论",
        "detail": "整合数据，生成最终回复",
    })

    synth_messages = [{"role": "system", "content": CHAT_SYSTEM}] + history[-20:]
    if context_summary:
        synth_messages.insert(1, {"role": "system", "content": f"实时数据查询结果：{context_summary}"})

    if early_scene == "material-shortage":
        reply = f"已识别为缺料风险场景。{context_summary.strip()}"
    else:
        resp = ark.chat.completions.create(model=ARK_MODEL, messages=synth_messages, max_tokens=400)
        reply = resp.choices[0].message.content
    history.append({"role": "assistant", "content": reply})

    # ── Parse event_def block if present ─────────────────────────────────────
    event_registered = None
    if "```event_def" in reply:
        try:
            start = reply.index("```event_def") + len("```event_def")
            end = reply.index("```", start)
            event_json = reply[start:end].strip()
            event_def = json.loads(event_json)
            event_registered = _register_event(event_def)
            _start_poller(event_registered)
            await _broadcast("event_registered", {
                "event_id": event_registered["id"],
                "event_name": event_registered.get("name"),
                "description": event_registered.get("description"),
                "poll_interval_seconds": event_registered.get("poll_interval_seconds"),
            })
        except Exception:
            pass

    # ── 路由 + 结构化结论（供前端工作台跳转） ────────────────────────────────
    scene = _classify_scene(req.message, route)
    conclusion = _build_conclusion(scene, context_summary)

    await _broadcast("agent_step", {
        "session_id": sid,
        "agent": "Orchestrator",
        "step_type": "synthesis_done",
        "label": "分析完成",
        "detail": scene,
    })

    return {
        "reply": reply,
        "event_registered": event_registered,
        "route": scene,
        "workbench_url": f"/workbench/{scene}" if scene != "general-query" else None,
        "conclusion": conclusion,
        "session_id": sid,
        **_build_structured_result(scene),
    }


# ── 替代件审批接入口 ─────────────────────────────────────────────────────────
# 这组端点按真实 PLM/工艺管理系统对接设计：
#   - 申请创建：来自缺料事件的自动产出（采购助手判定无供应商时）
#   - 兼容性分析：接入后由 EDA/CAD/工艺规程库提供（当前 mock）
#   - 工艺员决策：接入 SSO 后由 user/role 上下文记录（当前 mock decided_by）
#   - WMS 激活：调 InvenTree alternate parts 接口（当前 mock）

_BaseModel = BaseModel

class SubstitutionDecisionRequest(_BaseModel):
    decision: str  # "approve" | "reject"
    decided_by: dict | None = None  # { role, user_id }；接入 SSO 后从 token 提取
    rationale: str | None = None    # 工艺员审批意见
    to_part: dict | None = None     # 替代件目标信息：{ name, spec, sku }
    rejection_code: str | None = None  # 驳回原因代码（结构化分类，飞轮可学习）


class ProcessRevisionDecisionRequest(_BaseModel):
    """工艺规程升级决策(飞轮第二层闭环)。

    decision=approve 时,工艺员同意将 patterns 归纳的 lesson 固化进对应工艺路线 v2。
    decision=reject 时,工艺员认为该 lesson 不适合规程化(如个案/客户特殊要求等)。
    """
    decision: str  # "approve" | "reject"
    decided_by: dict | None = None
    rationale: str | None = None
    target_route_id: str | None = None  # APS process_routes/{id},接通真接口后写入对应路线


@app.get("/orchestrator/rule-hit-log")
def get_rule_hit_log(rule_id: str = None, limit: int = 100):
    """读取规则命中日志（log_only 档位）。支持 ?rule_id=X&limit=N。"""
    from rule_hit_log import load_rule_hits
    hits = load_rule_hits()
    if rule_id:
        hits = [h for h in hits if h.get("rule_id") == rule_id]
    return {"hits": hits[-limit:], "total": len(hits)}


@app.get("/orchestrator/substitution/applications")
def list_substitution_applications(status: str | None = None):
    """工艺员视角：列出替代件申请（默认全部，可按 status 过滤）。
    接入真实 PLM 后此端点变为转发：调用 PLM 系统的 substitution-applications 列表 API。
    """
    apps = []
    for pid, entry in _proposal_store.items():
        if entry.get("category") != "substitution_request":
            continue
        # 状态过滤：pending_engineering_approval 即 mock_executed 但 tracking 未到 engineering_approved
        # 简化：根据 entry.status 直接过滤
        if status and entry.get("status") != status:
            continue
        apps.append({"application_id": pid, **entry})
    apps.sort(key=lambda a: str(a.get("approved_at") or ""), reverse=True)
    return {"applications": apps, "total": len(apps)}


def _create_redecision_proposal(original_id: str, original_entry: dict, rejection_reason: str, rejected_at: str, rejection_code: str | None = None):
    """工艺员驳回替代件后，生成新的 pending_approval proposal 推回给采购员。
    新 proposal 带驳回原因和重新推荐路径，让采购员首页出现"重新决策"卡。
    接入真实业务后此逻辑由 PLM 驳回事件触发。
    """
    event_id = original_entry.get("eventId", "")
    part_name = original_entry.get("partName", "该物料")
    new_id = f"redecision_{original_id}_{rejected_at[:10]}"
    # 替代件被驳回后，推荐路径改为直采（避免循环推荐已被驳回的方案）
    new_entry = {
        "status": "pending_approval",
        "eventId": event_id,
        "partName": part_name,
        "category": "purchase_order",
        "approved_at": None,
        "tracking": None,
        "rejection_context": {
            "original_proposal_id": original_id,
            "rejected_at": rejected_at,
            "rejection_reason": rejection_reason,
            "rejection_code": rejection_code,
        },
        "recommendation": {
            "path": "direct_purchase",
            "path_label": "改走直采",
            "confidence": "中",
            "reason": f"工艺员驳回替代件申请（{rejection_reason}），建议改走直采或换替代件方案",
        },
    }
    _proposal_store[new_id] = new_entry
    _save_proposals()
    _append_receipt({
        "proposal_id": new_id,
        "event_id": event_id,
        "category": "purchase_order",
        "status": "needs_redecision",
        "part_name": part_name,
        "timestamp": rejected_at,
        "rejection_reason": rejection_reason,
    })



def _build_decision_context(entry: dict) -> dict:
    """构造决策上下文：传给下游决策者的"前因后果"包。
    包含：缺料原始事实 / 上游决策者判断依据 / 替代件候选信息。
    接入真实业务后由各上游系统的审计日志拼接（采购系统 / WMS supplier_parts 查询日志 / PLM 工艺规程库）。
    """
    event_id = entry.get("eventId", "")
    part_name = entry.get("partName", "该物料")

    # 缺料事实：接入真实业务后由 ontology 实时查询
    facts = []
    try:
        r = _local_get(f"http://127.0.0.1:8082/ontology/events/{event_id}", timeout=3)
        if r.status_code == 200:
            evt = r.json()
            facts.append({"label": "缺料零件", "value": part_name})
            facts.append({"label": "影响范围", "value": evt.get("affectedScope", "")})
            facts.append({"label": "业务摘要", "value": evt.get("businessSummary") or evt.get("impactSummary", "")})
            facts.append({"label": "事件优先级", "value": evt.get("priority", "P?")})
    except Exception:
        pass

    # 上游决策依据：当前 mock，接入后由真实审计日志组装
    # 关键字段：决策者角色 / 决策时间 / 决策时观察的数据 / 决策依据 / 后续动作
    upstream_decisions = [
        {
            "decided_by_role": "procurement_agent",
            "decided_by_label": "采购助手",
            "decided_at": entry.get("approved_at") or "",
            "observed_data": [
                "WMS supplier_parts 查询：无在册供应商",
                "ontology recommendedAction：优先核查替代料与在途记录",
            ],
            "rationale": "对照供应商在册表后，该零件无现货供应商；按业务规则触发替代件审批流程",
            "next_action": "提交工艺员审批",
        },
    ]

    # 替代件候选：接入 PLM 工艺规程库 / EDA 兼容性数据库后由真实数据替换
    # 当前 mock 一份候选清单
    substitution_candidates = [
        {
            "to_part_name": f"{part_name.split()[0] if part_name else 'Part'} 1.2A 1812",
            "compatibility": {
                "electrical": "电气特性兼容（额定电流余量 +20%）",
                "mechanical": "外形尺寸完全相同（1812 封装）",
                "process":    "工艺路线一致，无需调整 SMT 参数",
            },
            "source_note": "工艺规程库匹配（接入 PLM 后由真实兼容性分析驱动）",
        },
    ]

    return {
        "facts": facts,
        "upstream_decisions": upstream_decisions,
        "substitution_candidates": substitution_candidates,
    }


@app.get("/orchestrator/substitution/applications/{application_id}")
def get_substitution_application(application_id: str):
    entry = _proposal_store.get(application_id)
    if not entry:
        raise HTTPException(404, "substitution application not found")
    if entry.get("category") != "substitution_request":
        raise HTTPException(400, "proposal is not a substitution application")
    decision_context = _build_decision_context(entry)
    return {
        "application_id": application_id,
        **entry,
        "decision_context": decision_context,
    }


@app.post("/orchestrator/substitution/applications/{application_id}/decision")
async def decide_substitution(application_id: str, req: SubstitutionDecisionRequest):
    entry = _proposal_store.get(application_id)
    if not entry:
        raise HTTPException(404, "substitution application not found")
    if entry.get("category") != "substitution_request":
        raise HTTPException(400, "proposal is not a substitution application")
    decision = req.decision.lower()
    if decision not in ("approve", "reject"):
        raise HTTPException(400, "decision must be approve or reject")

    decided_at = _to_zulu(datetime.now(timezone.utc))
    decided_by = req.decided_by or {"role": "engineer", "user_id": "mock-engineer-01"}
    entry.setdefault("substitution", {})["decision"] = {
        "outcome": decision,
        "decided_at": decided_at,
        "decided_by": decided_by,
        "rationale": req.rationale or "",
        "rejection_code": req.rejection_code if decision == "reject" else None,
    }
    if decision == "approve":
        if req.to_part:
            entry["substitution"]["to_part"] = req.to_part
        # 审批通过时把工艺员判断依据写入 approval_context，让下游（采购员追溯/tracking）能看到
        # decision_context 是 _build_decision_context() 动态派生，不在 entry 上，需要主动调一次
        decision_ctx = _build_decision_context(entry)
        candidates = decision_ctx.get("substitution_candidates") or []
        approved_candidate = None
        if req.to_part and candidates:
            target_name = req.to_part.get("name") if isinstance(req.to_part, dict) else None
            approved_candidate = next(
                (c for c in candidates if c.get("to_part_name") == target_name),
                candidates[0] if candidates else None,
            )
        elif candidates:
            approved_candidate = candidates[0]
        entry["approval_context"] = {
            "approved_at": decided_at,
            "approved_by_role": decided_by.get("role", "engineer"),
            "approved_by_label": decided_by.get("label") or "工艺员",
            "rationale": req.rationale or "兼容性分析通过，批准启用替代件",
            "compatibility_verified": approved_candidate.get("compatibility") if approved_candidate else None,
            "to_part_name": approved_candidate.get("to_part_name") if approved_candidate else None,
            "source_note": approved_candidate.get("source_note") if approved_candidate else None,
        }
        _complete_tracking_step(application_id, "engineering_approved", decided_at)
        _schedule_proposal_tracking(application_id)
    else:
        entry["status"] = "rejected"
        entry["tracking"] = None
        _save_proposals()
        _append_receipt({
            "proposal_id": application_id,
            "event_id": entry.get("eventId", ""),
            "category": entry.get("category", "substitution_request"),
            "status": "engineering_rejected",
            "part_name": entry.get("partName", "该物料"),
            "timestamp": decided_at,
            "rejection_reason": req.rationale or "",
            "rejection_code": req.rejection_code or "",
        })
        # 驳回闭环：生成新的待采购员重新决策的 proposal，带驳回原因和新推荐
        _create_redecision_proposal(application_id, entry, req.rationale or "工艺员驳回，请重新决策", decided_at, req.rejection_code)

    return {
        "application_id": application_id,
        "decision": decision,
        "decided_at": decided_at,
        "decided_by": decided_by,
        "status": entry.get("status"),
    }


@app.post("/wms/substitutions/{application_id}/activate")
def activate_substitution_in_wms(application_id: str):
    """
    模拟 InvenTree alternate parts 激活动作。
    接入真实 WMS 后此端点变为转发：调用 InvenTree /api/part/{id}/alternate/ 接口建立 SKU 映射。
    """
    entry = _proposal_store.get(application_id)
    if not entry or entry.get("category") != "substitution_request":
        raise HTTPException(404, "substitution application not found")
    activated_at = _to_zulu(datetime.now(timezone.utc))
    entry.setdefault("substitution", {})["wms_activated_at"] = activated_at
    _complete_tracking_step(application_id, "wms_substitution_active", activated_at)
    _save_proposals()
    return {
        "application_id": application_id,
        "wms_activated_at": activated_at,
        "status": entry.get("status"),
    }


def _apply_lesson_to_route(category: str, primary_code: str, route_id: str | None, lesson_text: str, decided_at: str) -> dict:
    """飞轮第二层闭环:把 lesson 固化进真实工艺路线。

    本期实现:
    - 写本地 patterns.json metadata.applied_lessons(防重复推荐 + 审计追溯)
    - 标记 scenario_knowledge 对应记录 lesson_status="applied_to_route_X"
    - APS 写回:**预留 try/except**,APS 提供 PUT/PATCH 接口后改一行接通

    设计参考 [[lingjing-roadmap-real-interface-driven]] P0 第 8 项:
    APS 接通后业务代码 0 改动,只需替换本函数内的 _aps_write_lesson 实现。
    """
    result = {"local_applied": False, "scenario_marked": 0, "aps_write_status": "deferred"}

    # 1. patterns.json metadata.applied_lessons
    try:
        patterns_file = os.path.join(os.path.dirname(__file__), "patterns.json")
        if os.path.exists(patterns_file):
            with open(patterns_file, encoding="utf-8") as f:
                patterns = json.load(f) or {}
            metadata = patterns.setdefault("metadata", {})
            applied = metadata.setdefault("applied_lessons", [])
            applied.append({
                "category": category,
                "code": primary_code,
                "route_id": route_id or "",
                "lesson_text": lesson_text,
                "applied_at": decided_at,
                "applied_by_role": "engineer",
            })
            with open(patterns_file, "w", encoding="utf-8") as f:
                json.dump(patterns, f, indent=2, ensure_ascii=False)
            result["local_applied"] = True
    except Exception:
        pass

    # 2. scenario_knowledge 对应记录加 lesson_status
    try:
        if os.path.exists(SCENARIO_KNOWLEDGE_FILE):
            with open(SCENARIO_KNOWLEDGE_FILE, encoding="utf-8") as f:
                records = json.load(f) or []
            tag = f"applied_to_route_{route_id}" if route_id else "applied_to_route_pending"
            for r in records:
                # 同 category 同 primary_code 的驳回记录都标记
                if not r.get("had_rejection"):
                    continue
                chain = r.get("decision_chain") or []
                if any(s.get("rejection_code") == primary_code for s in chain):
                    r["lesson_status"] = tag
                    result["scenario_marked"] += 1
            with open(SCENARIO_KNOWLEDGE_FILE, "w", encoding="utf-8") as f:
                json.dump(records, f, indent=2, ensure_ascii=False)
    except Exception:
        pass

    # 3. APS 写回(预留)
    # 真实 APS 接口路径未知 — 待业主提供 PUT/PATCH /api/process-routes/{id}/operations/{op_id}
    # 接通后:在对应 operation.notes 末尾追加 "[规程经验 {decided_at}] {lesson_text}"
    # 当前阶段不做网络调用,业务代码 0 改动等真接口
    return result


@app.post("/orchestrator/process-revision/applications/{application_id}/decision")
async def decide_process_revision(application_id: str, req: ProcessRevisionDecisionRequest):
    """工艺员对系统归纳的 lesson 拍板:固化进规程 v2 / 暂不固化。

    设计参考 [[lingjing-roadmap-real-interface-driven]] P0 飞轮第二层闭环。
    幂等保护:已拍板/已驳回/已 dismiss 的 proposal 不允许再次决策。
    """
    entry = _proposal_store.get(application_id)
    if not entry:
        raise HTTPException(404, "process revision proposal not found")
    if entry.get("category") != "process_revision":
        raise HTTPException(400, "proposal is not a process revision")
    decision = req.decision.lower()
    if decision not in ("approve", "reject"):
        raise HTTPException(400, "decision must be approve or reject")

    # 幂等保护:已经拍板的 proposal 不允许再改(防 8s 轮询期内并发误点)
    current_status = entry.get("status", "")
    if current_status not in ("pending_approval",):
        raise HTTPException(
            409,
            f"proposal already in '{current_status}' state, cannot accept new decision"
        )

    decided_at = _to_zulu(datetime.now(timezone.utc))
    decided_by = req.decided_by or {"role": "engineer", "user_id": "mock-engineer-01"}

    ctx = entry.get("process_revision_context") or {}
    cat = ctx.get("category", "")
    primary_code = ctx.get("primary_rejection_code", "")
    lesson_text = ctx.get("lesson_text", "")
    route_id = req.target_route_id or ctx.get("applicable_route_hint", "")

    entry.setdefault("process_revision", {})["decision"] = {
        "outcome": decision,
        "decided_at": decided_at,
        "decided_by": decided_by,
        "rationale": req.rationale or "",
        "target_route_id": route_id,
    }

    if decision == "approve":
        # 飞轮闭环:写回 patterns + scenario_knowledge + APS 预留
        apply_result = _apply_lesson_to_route(cat, primary_code, route_id, lesson_text, decided_at)
        entry["process_revision"]["apply_result"] = apply_result
        # 初始化 tracking + 切 status,然后推进步骤
        entry["status"] = "mock_executed"
        entry["approved_at"] = decided_at
        entry["tracking"] = {
            "current_step": "mock_executed",
            "steps": [
                {**step, "completed_at": None}
                for step in _PROCESS_REVISION_STEPS
            ],
        }
        _complete_tracking_step(application_id, "mock_executed", decided_at)
        # route_v2_published 步骤等 APS 真实写回成功后标记;当前 mock 直接推进
        _complete_tracking_step(application_id, "route_v2_published", decided_at)
        # recommend_updated 步骤随下一次 _consolidate_patterns 完成,此处暂不推进
        _save_proposals()
        _append_receipt({
            "proposal_id": application_id,
            "event_id": entry.get("eventId", ""),
            "category": "process_revision",
            "status": "lesson_applied",
            "part_name": entry.get("partName", ""),
            "timestamp": decided_at,
            "rationale": req.rationale or "经验已固化进规程",
            "category_pattern": cat,
            "rejection_code_addressed": primary_code,
            "target_route_id": route_id,
        })
    else:
        entry["status"] = "rejected"
        entry["tracking"] = None
        _save_proposals()
        _append_receipt({
            "proposal_id": application_id,
            "event_id": entry.get("eventId", ""),
            "category": "process_revision",
            "status": "lesson_dismissed",
            "part_name": entry.get("partName", ""),
            "timestamp": decided_at,
            "rationale": req.rationale or "工艺员判断该经验不适合规程化",
        })

    return {
        "application_id": application_id,
        "decision": decision,
        "decided_at": decided_at,
        "decided_by": decided_by,
        "status": entry.get("status"),
    }


# ── 实体生命周期看板（通用形态，901 厂房权限是首个实例）─────────────────────────
# TODO(P1): 迁出到 backend/facility/board.py，与 proposal_store 一起拆。
# 形态契约：一组同类实体，每个带生命周期状态 + 指标 + 进度 + 可执行动作。
# 字段名通用（title/statusLevel/metrics/actions），业务名是"值"不是"字段名"——
# 前端只遍历 metrics[].label/value、按 actions[].type 调 POST，零 category 判断。
# N=2 才抽 <StatusBoard>，现在在 facility 页内聚渲染即可。
_BOARD_STATUS_ORDER = {"urgent": 0, "warning": 1, "expired": 2, "normal": 3, "renewed": 4}
_BOARD_URGENT_DAYS = 3  # ≤3 天=紧急（红），窗口内非紧急=预警（橙），与交互规范配色一致


def _board_parse_date(s) -> "date | None":
    try:
        return datetime.strptime(str(s).strip(), "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


@app.get("/orchestrator/facility/access-board")
def facility_access_board(building_code: str = "901"):
    """厂房通行权限生命周期看板。

    状态派生与巡检引擎同源：到期阈值读 warning_threshold.threshold_value（同一对象
    同一字段），不在此另设 DEFAULT_THRESHOLD。处置态读 _proposal_store
    （已确认续期 / 已暂缓），与决策卡/时间轴共用一份 proposal 真相。
    """
    from data_helpers import _load_all_objects, reset_cache
    from inspection_rules import _permission_expire_recommend
    reset_cache()
    all_objects = _load_all_objects()
    today = datetime.now(timezone.utc).date()

    # warning_detail 按 permission_id 索引（叙事 cause 数据源）
    detail_by_perm: dict[str, dict] = {}
    warning_rec: dict = {}
    for oid, node in all_objects.items():
        data = node.get("data") or {}
        if oid.startswith("warning_detail:"):
            pid = data.get("permission_id")
            if pid:
                detail_by_perm[pid] = data
        elif oid.startswith("warning_record:") and str(data.get("building_code") or "901") == building_code:
            warning_rec = data

    # 阈值：与巡检引擎读同一对象同一字段，不另设常量
    window_days = None
    for oid, node in all_objects.items():
        if oid.startswith("warning_threshold:"):
            data = node.get("data") or {}
            if str(data.get("building_code")) == building_code:
                try:
                    window_days = int(data.get("threshold_value"))
                except (TypeError, ValueError):
                    window_days = None
                break

    entities: list[dict] = []
    total = urgent = expired = renewed = 0

    for oid, node in all_objects.items():
        if not oid.startswith("access_permission:"):
            continue
        data = node.get("data") or {}
        if str(data.get("building_code")) != building_code:
            continue
        if str(data.get("delete_flag")) == "1":
            continue
        total += 1

        proposal_id = f"PROP-{building_code}-EXPIRE-{oid}"
        prop = _proposal_store.get(proposal_id) or {}
        prop_status = prop.get("status")

        end = _board_parse_date(data.get("end_date"))
        start = _board_parse_date(data.get("start_date"))
        remaining = (end - today).days if end else None

        # statusLevel：处置态优先 → 已过期 → 窗口内紧急/预警 → 正常
        if prop_status in ("mock_executed", "approved"):
            level = "renewed"
            renewed += 1
        elif str(data.get("del_authorize_state")) == "1" or (remaining is not None and remaining < 0):
            level = "expired"
            expired += 1
        elif window_days is not None and remaining is not None and remaining <= window_days:
            level = "urgent" if remaining <= _BOARD_URGENT_DAYS else "warning"
            urgent += 1  # 即将到期 = 窗口内（含紧急 + 预警）
        else:
            level = "normal"

        # progress：有效期已用百分比（需 start_date）
        progress = None
        if start and end and end > start:
            progress = max(0, min(100, round((today - start).days / (end - start).days * 100)))

        metrics = [
            {"label": "授权类型", "value": str(data.get("type") or "—")},
            {"label": "到期日", "value": str(data.get("end_date") or "—")},
        ]
        if remaining is not None:
            metrics.append({
                "label": "剩余",
                "value": f"{remaining} 天" if remaining >= 0 else f"已过期 {-remaining} 天",
            })

        # actions 声明式：仅"有待处置 proposal"才给动作，前端按 type 调 POST
        actions: list[dict] = []
        if prop_status == "pending_approval":
            actions = [
                {"type": "approve", "label": "确认续期"},
                {"type": "reject", "label": "暂不续期"},
            ]

        # ── detail：叙事区块 sections[] + timeline（数据契约通用，业务名是值）──
        wd = detail_by_perm.get(oid, {})
        person = str(data.get("name") or oid.replace("access_permission:", "", 1))

        # cause：前因（部门/到期日/剩余/授权类型，取自 warning_detail）
        cause_fields = [
            {"label": "部门", "value": str(wd.get("dept_name") or "—")},
            {"label": "到期日", "value": str(wd.get("auth_expire_date") or data.get("end_date") or "—")},
            {"label": "授权类型", "value": str(wd.get("auth_type") or data.get("type") or "—")},
        ]
        if remaining is not None:
            cause_fields.append({
                "label": "剩余",
                "value": f"{remaining} 天" if remaining >= 0 else f"已过期 {-remaining} 天",
            })

        # impact：影响（忠实本体——事件3 无工单实体，workOrderLink 标缺不编造）
        impact_body = {
            "text": f"权限到期后，{person}将无法进入 {building_code} 厂房。",
            "workOrderLink": None,
        }

        # advice：系统建议（复用巡检引擎 reason，文案用「系统」不写「AI」）
        advice_body: dict = {}
        if remaining is not None and level in ("urgent", "warning", "expired"):
            rec = _permission_expire_recommend(
                node,
                {"person_name": person, "remaining_days": remaining,
                 "expire_date": str(data.get("end_date") or "—"), "building_code": building_code},
                all_objects,
            )
            advice_body = {"text": rec.get("reason", ""), "confidence": rec.get("confidence", "")}
        else:
            advice_body = {"text": "暂无需处置。", "confidence": ""}

        sections = [
            {"kind": "cause", "title": "前因", "body": {"fields": cause_fields}},
            {"kind": "impact", "title": "影响", "body": impact_body},
            {"kind": "advice", "title": "系统建议", "body": advice_body},
        ]

        # timeline：触发←warning_record / 通知←warning_record / 处置←proposal 处置态
        timeline: list[dict] = []
        if warning_rec.get("trigger_time"):
            timeline.append({"step": "触发", "action": "系统巡检触发到期预警", "at": warning_rec["trigger_time"]})
        if warning_rec.get("notify_status") == "sent" and warning_rec.get("notify_time"):
            timeline.append({"step": "通知", "action": "已通知车间主管", "at": warning_rec["notify_time"]})
        if prop_status in ("approved", "mock_executed"):
            timeline.append({"step": "处置", "action": "已确认续期", "at": prop.get("approved_at") or ""})

        entities.append({
            "id": proposal_id,  # = proposal_id，前端 action POST 直接用
            "title": person,
            "subtitle": " · ".join(p for p in [str(data.get("eid") or ""), f"{building_code} 厂房"] if p.strip()),
            "statusLevel": level,
            "metrics": metrics,
            "progress": progress,
            "actions": actions,
            "detail": {"sections": sections, "timeline": timeline},
        })

    entities.sort(key=lambda e: (_BOARD_STATUS_ORDER.get(e["statusLevel"], 9), e["title"]))

    return {
        "layout": {"mode": "list-detail"},
        "buildingCode": building_code,
        "buildingName": f"{building_code} 厂房",
        "summary": {
            "total": total,
            "urgent": urgent,
            "expired": expired,
            "renewed": renewed,
            "windowDays": window_days,
        },
        "entities": entities,
    }


@app.get("/shortages")
async def get_shortages():
    """Returns current shortage list by cross-referencing MES BOMs with WMS stock."""
    shortages = await _compute_shortages()
    return {"shortages": shortages, "timestamp": _now()}


# ── SSE stream ─────────────────────────────────────────────────────────────────

@app.get("/events/stream")
@app.get("/orchestrator/events/stream")
async def events_stream():
    q: asyncio.Queue = asyncio.Queue(maxsize=100)
    _subscribers.append(q)

    async def generate() -> AsyncGenerator[str, None]:
        # Send all registered events on connect
        for ev in _event_registry:
            payload = json.dumps({"type": "event_registered", "timestamp": _now(), **{
                "event_id": ev["id"],
                "event_name": ev.get("name"),
                "description": ev.get("description"),
                "poll_interval_seconds": ev.get("poll_interval_seconds"),
            }})
            yield f"data: {payload}\n\n"

        try:
            while True:
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=30)
                    yield f"data: {msg}\n\n"
                except asyncio.TimeoutError:
                    yield f"data: {json.dumps({'type': 'heartbeat', 'timestamp': _now()})}\n\n"
        except asyncio.CancelledError:
            _subscribers.remove(q)

    return StreamingResponse(generate(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",
    })


@app.get("/events")
async def list_events():
    return {"events": _event_registry}


@app.delete("/events/{event_id}")
async def delete_event(event_id: str):
    global _event_registry
    _event_registry = [e for e in _event_registry if e["id"] != event_id]
    _save_events()
    if event_id in _poller_tasks:
        _poller_tasks[event_id].cancel()
        del _poller_tasks[event_id]
    return {"status": "deleted", "event_id": event_id}


# ── Startup ────────────────────────────────────────────────────────────────────

@app.on_event("startup")
async def startup():
    _event_registry.extend(_load_events())
    _proposal_store.update(_load_json_dict(PROPOSALS_FILE))
    # 秘书巡检:扫齐套率低工单生成 PROP-EARLY proposal(决策卡严格准入)
    try:
        _scan_low_completeness_proposals()
    except Exception:
        pass
    # 飞轮第二层巡检:扫 patterns 元规律生成 PROP-PROCESS proposal(工艺规程升级)
    try:
        _scan_process_revision_proposals()
    except Exception:
        pass
    # 秘书巡检:无在册供应商的缺料件 → 自动生成 substitution_request proposal(架构师视角真路径)
    try:
        _scan_no_supplier_substitution_proposals()
    except Exception:
        pass
    # P1a:库存逼近安全线 + 7 天 MO 需求 → PROP-EARLY-WARN-{partId} 提前补货 proposal
    try:
        _scan_low_stock_replenish_proposals()
    except Exception:
        pass
    # 卡 3:已下达但延期未到货的 PO → PROP-PO-EXPEDITE-{po_id} 催单 proposal
    try:
        _scan_po_overdue_proposals()
    except Exception:
        pass
    # 预测卡(雷达):未逾期但有逾期风险的在途 PO → PROP-PO-ATRISK-{po_id} 预警 proposal
    try:
        _scan_po_at_risk_proposals()
    except Exception:
        pass
    # 901 厂房权限到期预警 → PROP-901-EXPIRE-{perm_id} proposal
    try:
        _scan_permission_expire_proposals()
    except Exception:
        pass
    # 设备校准超期 → PROP-EQUIP-CALIB-{equipment_id} 送检 proposal
    try:
        _scan_equipment_calibration_proposals()
    except Exception:
        pass
    # 通用扫描：遍历 event_rules.json 中未被既有函数覆盖的新规则
    try:
        _scan_generic_rules()
    except Exception:
        pass
    for proposal_id in list(_proposal_store.keys()):
        _ensure_proposal(proposal_id)
        _sync_proposal_tracking(proposal_id)
    _rebuild_receipts_from_proposals()
    # 清理超过留存期的知会通知
    try:
        _cleanup_expired_notifications()
    except Exception:
        pass
    _save_proposals()
    for ev in _event_registry:
        _start_poller(ev)
    for proposal_id, entry in _proposal_store.items():
        if entry.get("status") == "mock_executed":
            _schedule_proposal_tracking(proposal_id)
    print(f"Orchestrator started. {len(_event_registry)} events loaded.")


# ── 热重扫：规则保存后前端调用，无需重启 orchestrator ──

# 内置 category（由既有 scan 函数驱动，不归 event_rules.json 通用规则管理，清理时跳过）
_BUILTIN_CATEGORIES = {
    "equipment_calibration",
    "po_expedite", "po_at_risk", "permission_expire",
    "process_revision", "early_purchase", "substitution_request",
}

@app.post("/orchestrator/rescan")
def rescan():
    """重新扫描 event_rules.json 中的通用规则，增量产出 proposal。
    同时清理 rule_id 已从规则文件中删除的孤儿提案。"""
    import rule_store
    # 先跑所有内置 scan（受 _is_rule_disabled 控制）
    try: _scan_po_overdue_proposals()
    except Exception: pass
    try: _scan_po_at_risk_proposals()
    except Exception: pass
    try: _scan_low_stock_replenish_proposals()
    except Exception: pass
    try: _scan_permission_expire_proposals()
    except Exception: pass
    try: _scan_equipment_calibration_proposals()
    except Exception: pass
    try: _scan_low_completeness_proposals()
    except Exception: pass
    try: _scan_process_revision_proposals()
    except Exception: pass
    try: _scan_no_supplier_substitution_proposals()
    except Exception: pass
    # 再跑通用规则扫描
    count = _scan_generic_rules()
    # 清理孤儿提案：rule_id 不在当前 event_rules.json 中的提案
    # 内置 scan 函数产出的提案没有 rule_id（如 equipment_calibration, po_expedite 等），不碰。
    try:
        current_rules = rule_store.load_rule_dicts()
        valid_rule_ids = {r.get("rule_id") for r in current_rules if r.get("rule_id") and r.get("enabled") is not False}
        valid_categories = {r.get("emit", {}).get("category") for r in current_rules if r.get("emit", {}).get("category") and r.get("enabled") is not False}
        removed = 0
        for pid in list(_proposal_store.keys()):
            entry = _proposal_store.get(pid, {})
            rid = entry.get("rule_id")
            cat = entry.get("category", "")
            # 只清理通用规则产出的提案：有 rule_id 但不匹配，或无 rule_id 但 category 能匹配到已删除的规则
            if rid and rid not in valid_rule_ids:
                del _proposal_store[pid]
                removed += 1
            # 兜底：rule_id 为 None/nil 的提案，若 category 既不匹配任何规则也不在内置白名单中，视为孤儿
            elif not rid and cat and cat not in valid_categories:
                # 内置 category 白名单（不由 event_rules.json 驱动，不受清理影响）
                if cat not in _BUILTIN_CATEGORIES:
                    del _proposal_store[pid]
                    removed += 1
        if removed:
            _save_proposals()
    except Exception:
        import traceback
        print("[rescan cleanup error]", traceback.format_exc())
        removed = 0
    _rebuild_receipts_from_proposals()
    return {"code": 0, "message": f"rescanned, {count} new, {removed} removed"}


if __name__ == "__main__":
    import uvicorn
    # 启动时算一次 patterns,确保飞轮第二层有兜底数据
    try:
        _consolidate_patterns()
    except Exception:
        pass
    uvicorn.run(app, host="0.0.0.0", port=8083)

