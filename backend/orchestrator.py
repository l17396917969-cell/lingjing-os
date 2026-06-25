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

ARK_BASE_URL = "https://api.deepseek.com"
ARK_API_KEY  = os.getenv("DEEPSEEK_API_KEY", "")
ARK_MODEL    = "deepseek-chat"

EVENTS_FILE  = os.path.join(os.path.dirname(__file__), "events.json")
PROPOSALS_FILE = os.path.join(os.path.dirname(__file__), "proposals.json")
SCENARIO_KNOWLEDGE_FILE = os.path.join(os.path.dirname(__file__), "scenario_knowledge.json")

ark = OpenAI(api_key=ARK_API_KEY, base_url=ARK_BASE_URL)

# ── 内存 proposal 状态存储（轻量，进程重启清空） ───────────────────────────────
# key: proposal_id, value: dict with status field
_proposal_store: dict[str, dict] = {}
_proposal_tracking_tasks: dict[str, asyncio.Task] = {}

# 已确认回执列表，供首页时间轴增量轮询
_approved_receipts: list[dict] = []

_TRACKING_STEPS: list[dict[str, object]] = [
    {"key": "mock_executed", "label": "已下单", "offset_seconds": 0},
    {"key": "supplier_confirmed", "label": "供应商确认", "offset_seconds": 8},
    {"key": "in_transit", "label": "在途", "offset_seconds": 23},
    {"key": "delivered", "label": "到货", "offset_seconds": 45},
]

# 替代件审批流程（工艺员路径）
# offset_seconds 为 mock 演进节奏；实际接入 PLM 后由外部系统驱动状态
_SUBSTITUTION_STEPS: list[dict[str, object]] = [
    {"key": "mock_executed", "label": "申请已提交工艺员", "offset_seconds": 0},
    {"key": "compatibility_check", "label": "兼容性分析完成", "offset_seconds": 6},
    {"key": "engineering_approved", "label": "工艺员批准", "offset_seconds": 18},
    {"key": "wms_substitution_active", "label": "WMS 替代件已启用", "offset_seconds": 30},
    {"key": "event_resolved", "label": "缺口已通过替代件解决", "offset_seconds": 40},
]

# 提前采购流程（齐套率预警 → 用户拍板提前下单 → 走加急采购）
# 与普通直采的差别:语义是"未到缺料即主动补",tracking 节奏更快
_EARLY_PURCHASE_STEPS: list[dict[str, object]] = [
    {"key": "mock_executed", "label": "提前采购单已发", "offset_seconds": 0},
    {"key": "supplier_confirmed", "label": "供应商加急确认", "offset_seconds": 6},
    {"key": "in_transit", "label": "在途", "offset_seconds": 18},
    {"key": "delivered", "label": "到货,工单齐套率已恢复", "offset_seconds": 36},
]

# 工艺规程升级流程(飞轮第二层经验固化 → 工艺员拍板 → 写回 APS 工艺规程)
# tracking 不走时钟自动推进,等用户操作 + APS 写回完成才推进
_PROCESS_REVISION_STEPS: list[dict[str, object]] = [
    {"key": "mock_executed", "label": "工艺员已批准,经验进入规程审定流程"},
    {"key": "route_v2_published", "label": "工艺规程 v2 已发布(APS 写回)"},
    {"key": "recommend_updated", "label": "系统推荐已基于新规程更新"},
]

# PO 催单流程(已下单延期未到货 → 采购员拍板催单 → 供应商加急确认 → 到货)
# 与 _TRACKING_STEPS 区别:不重新下单,只是推进现有 PO 的供应商沟通和到货确认
_PO_EXPEDITE_STEPS: list[dict[str, object]] = [
    {"key": "mock_executed", "label": "已发催单函给供应商", "offset_seconds": 0},
    {"key": "supplier_acknowledged", "label": "供应商已确认加急", "offset_seconds": 10},
    {"key": "in_transit", "label": "在途加急运输", "offset_seconds": 25},
    {"key": "delivered", "label": "到货,逾期已闭环", "offset_seconds": 45},
]

# PO 逾期风险确认流程(雷达预警 → 采购员拍板提前确认 → 供应商回复发货状态)
# 与 _PO_EXPEDITE_STEPS 区别:还没逾期,动作是"确认发货状态"而非"催单";到货只是确认风险已排除
_PO_CONFIRM_STEPS: list[dict[str, object]] = [
    {"key": "mock_executed", "label": "已向供应商发确认函", "offset_seconds": 0},
    {"key": "supplier_acknowledged", "label": "供应商已回复发货状态", "offset_seconds": 10},
    {"key": "in_transit", "label": "确认在途、按期推进", "offset_seconds": 25},
    {"key": "delivered", "label": "到货,风险已排除", "offset_seconds": 45},
]

# 工作流注册表 — 按 proposal.category 索引
# 接入真实业务后，每个 category 对应一套外部系统对接和状态机
# 901 厂房权限到期续期流程(车间主任主责,权限快到期 → 确认续期需求 → 园区系统续期 → 闭环)
_PERMISSION_RENEWAL_STEPS: list[dict[str, object]] = [
    {"key": "mock_executed",           "label": "权限续期提醒已发送",    "offset_seconds": 0},
    {"key": "supervisor_acknowledged", "label": "监督员已确认续期需求",  "offset_seconds": 10},
    {"key": "in_transit",              "label": "园区系统续期中",         "offset_seconds": 25},
    {"key": "delivered",               "label": "权限已续期,提醒已闭环", "offset_seconds": 45},
]

_WORKFLOW_REGISTRY: dict[str, list[dict[str, object]]] = {
    "purchase_order":         _TRACKING_STEPS,
    "substitution_request":   _SUBSTITUTION_STEPS,
    "early_purchase":         _EARLY_PURCHASE_STEPS,
    "process_revision":       _PROCESS_REVISION_STEPS,
    "po_expedite":            _PO_EXPEDITE_STEPS,
    "po_at_risk":             _PO_CONFIRM_STEPS,
    "permission_expire":      _PERMISSION_RENEWAL_STEPS,
}

def _workflow_for(category: str | None) -> list[dict[str, object]]:
    return _WORKFLOW_REGISTRY.get(category or "", _TRACKING_STEPS)


def _local_get(url: str, **kwargs):
    return httpx.get(url, trust_env=False, **kwargs)

def _local_post(url: str, **kwargs):
    return httpx.post(url, trust_env=False, **kwargs)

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


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_zulu(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except Exception:
        return None


def _load_json_dict(path: str) -> dict:
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
    return {}


def _save_proposals():
    with open(PROPOSALS_FILE, "w", encoding="utf-8") as f:
        json.dump(_proposal_store, f, indent=2, ensure_ascii=False)


def _make_tracking(approved_at: str, category: str | None = None) -> dict:
    workflow = _workflow_for(category)
    steps = [
        {
            "key": str(step["key"]),
            "label": str(step["label"]),
            "completed_at": approved_at if step["key"] == "mock_executed" else None,
        }
        for step in workflow
    ]
    return {
        "current_step": "mock_executed",
        "steps": steps,
    }


def _normalize_tracking(tracking: dict | None, approved_at: str | None, category: str | None = None) -> dict | None:
    if not approved_at:
        return None
    workflow = _workflow_for(category)
    base = tracking if isinstance(tracking, dict) else {}
    existing_steps = {
        str(step.get("key")): step
        for step in base.get("steps", [])
        if isinstance(step, dict) and step.get("key")
    }
    steps = []
    for step in workflow:
        key = str(step["key"])
        prev = existing_steps.get(key, {})
        completed_at = prev.get("completed_at")
        if key == "mock_executed" and not completed_at:
            completed_at = approved_at
        steps.append({
            "key": key,
            "label": str(step["label"]),
            "completed_at": completed_at,
        })

    current_step = str(base.get("current_step") or "mock_executed")
    if current_step not in {str(step["key"]) for step in workflow}:
        current_step = "mock_executed"

    return {
        "current_step": current_step,
        "steps": steps,
    }


def _ensure_proposal(
    proposal_id: str,
    *,
    event_id: str = "",
    part_name: str = "该物料",
    category: str | None = None,
) -> dict:
    inferred_event_id = event_id
    inferred_part_name = part_name
    # 优先从已存储的 entry 拿 eventId/partName，避免 startup 时调用 8082 阻塞
    existing = _proposal_store.get(proposal_id, {})
    if not inferred_event_id and existing.get("eventId"):
        inferred_event_id = str(existing["eventId"])
    if inferred_part_name == "该物料" and existing.get("partName"):
        inferred_part_name = str(existing["partName"])
    if not inferred_event_id or inferred_part_name == "该物料":
        resolved_event_id, resolved_part_name = _resolve_proposal_meta(proposal_id)
        inferred_event_id = inferred_event_id or resolved_event_id
        if inferred_part_name == "该物料" and resolved_part_name:
            inferred_part_name = resolved_part_name

    entry = _proposal_store.get(proposal_id, {})
    resolved_category = entry.get("category") or category or "purchase_order"
    normalized = {
        "status": str(entry.get("status") or "pending_approval"),
        "eventId": str(entry.get("eventId") or inferred_event_id),
        "partName": str(entry.get("partName") or inferred_part_name),
        "category": resolved_category,
        "approved_at": entry.get("approved_at") if entry.get("approved_at") else None,
        "tracking": None,
    }
    normalized["tracking"] = _normalize_tracking(entry.get("tracking"), normalized["approved_at"], resolved_category)
    # 首次创建时生成 AI 推荐，已有推荐则保留（接入真实业务后由 event 触发时调用）
    if not entry.get("recommendation"):
        normalized["recommendation"] = _recommend_resolution(
            normalized["eventId"], normalized["partName"]
        )
    else:
        normalized["recommendation"] = entry["recommendation"]
    # 保留驳回上下文（redecision proposal 才有），飞轮回溯需要这个字段
    if entry.get("rejection_context"):
        normalized["rejection_context"] = entry["rejection_context"]
    # 保留齐套率上下文（PROP-EARLY 提前采购 proposal 才有）
    if entry.get("completeness_context"):
        normalized["completeness_context"] = entry["completeness_context"]
    # 保留工艺规程升级上下文（PROP-PROCESS 飞轮第二层 proposal 才有）
    if entry.get("process_revision_context"):
        normalized["process_revision_context"] = entry["process_revision_context"]
    # 保留库存逼近上下文(PROP-EARLY-WARN P1a 才有)
    if entry.get("warn_context"):
        normalized["warn_context"] = entry["warn_context"]
    # 保留采购订单逾期上下文(PROP-PO-EXPEDITE 卡 3 才有)
    if entry.get("po_overdue_context"):
        normalized["po_overdue_context"] = entry["po_overdue_context"]
    # 保留采购订单逾期风险上下文(PROP-PO-ATRISK 预测卡才有)
    if entry.get("po_at_risk_context"):
        normalized["po_at_risk_context"] = entry["po_at_risk_context"]
    # 保留 901 厂房权限到期上下文(PROP-901-EXPIRE 才有)
    if entry.get("permission_expire_context"):
        normalized["permission_expire_context"] = entry["permission_expire_context"]
    # 保留 agentRole 标记（PROP-PROCESS 显式标 engineer）
    if entry.get("agentRole"):
        normalized["agentRole"] = entry["agentRole"]
    # 保留 substitution 子对象（驳回 / 决策记录）
    if entry.get("substitution"):
        normalized["substitution"] = entry["substitution"]
    # 保留审批上下文（工艺员审批通过时的判断依据，让下游能看到工艺员"看了什么"）
    if entry.get("approval_context"):
        normalized["approval_context"] = entry["approval_context"]
    _proposal_store[proposal_id] = normalized
    return normalized


def _resolve_proposal_meta(proposal_id: str) -> tuple[str, str]:
    try:
        resp = _local_get("http://127.0.0.1:8082/ontology/events", params={"limit": 50}, timeout=4)
        if resp.status_code != 200:
            return "", ""
        for item in resp.json().get("items", []):
            event_id = str(item.get("eventId") or item.get("id") or "")
            if not event_id:
                continue
            po_resp = _local_get(f"http://127.0.0.1:8082/ontology/events/{event_id}/draft-po", timeout=4)
            if po_resp.status_code != 200:
                continue
            for po in po_resp.json().get("draft_pos", []):
                if str(po.get("id")) == proposal_id:
                    return event_id, str(po.get("part_name") or item.get("affectedEntity") or "")
    except Exception:
        return "", ""
    return "", ""


def _append_receipt(receipt: dict):
    for existing in _approved_receipts:
        if (
            existing.get("proposal_id") == receipt.get("proposal_id")
            and existing.get("status") == receipt.get("status")
            and existing.get("tracking_step") == receipt.get("tracking_step")
        ):
            return
    _approved_receipts.append(receipt)
    _approved_receipts.sort(key=lambda x: str(x.get("timestamp", "")))
    if len(_approved_receipts) > 100:
        del _approved_receipts[:-100]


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


def _rebuild_receipts_from_proposals():
    _approved_receipts.clear()
    for proposal_id, entry in _proposal_store.items():
        if entry.get("status") == "rejected":
            continue
        tracking = entry.get("tracking")
        if not isinstance(tracking, dict):
            continue
        for step in tracking.get("steps", []):
            completed_at = step.get("completed_at")
            if not completed_at:
                continue
            if step.get("key") == "mock_executed":
                _append_receipt({
                    "proposal_id": proposal_id,
                    "event_id": entry.get("eventId", ""),
                    "category": entry.get("category", "purchase_order"),
                    "status": "mock_executed",
                    "part_name": entry.get("partName", "该物料"),
                    "timestamp": completed_at,
                })
            else:
                _append_receipt({
                    "proposal_id": proposal_id,
                    "event_id": entry.get("eventId", ""),
                    "category": entry.get("category", "purchase_order"),
                    "status": "tracking_progress",
                    "tracking_step": step.get("key"),
                    "tracking_label": step.get("label"),
                    "part_name": entry.get("partName", "该物料"),
                    "timestamp": completed_at,
                })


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


_ROUTE_SYSTEM = (
    "You are a routing classifier for a factory AI system. "
    "Classify the user message into exactly one category. Reply with ONLY the category name, nothing else.\n\n"
    "System boundary rules (critical — follow strictly):\n"
    "  MES = Dolibarr: products (product catalog, product list, finished goods, items to manufacture), "
    "manufacturing orders (MO, work orders, production runs), Bills of Materials (BOM, components per product).\n"
    "  WMS = InvenTree: parts (inventory components, raw materials with stock levels), "
    "stock levels (in_stock, shortage, minimum stock), suppliers, purchase orders (PO, restocking).\n\n"
    "Categories:\n"
    "  event_definition — user wants to set up a monitoring rule, alert, or recurring check\n"
    "  mes_query — user asks about products, product catalog, manufacturing orders, production status, or BOMs\n"
    "  wms_query — user asks about parts inventory, stock levels, low stock, suppliers, or purchase orders\n"
    "  mes_wms_query — user asks something that requires data from BOTH systems (e.g. shortage analysis across MO+BOM+stock)\n"
    "  general_chat — greetings, explanations, or anything not requiring live data\n\n"
    "Key disambiguation: 'product list' or 'what products do we make' → mes_query. "
    "'parts list' or 'inventory' or 'what is in stock' → wms_query."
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


# ── proposal 确认 / 否决接口 ─────────────────────────────────────────────────

from pydantic import BaseModel as _BaseModel

class ProposalActionRequest(_BaseModel):
    proposal_id: str
    action: str  # "approve" | "reject"


@app.post("/orchestrator/proposals/action")
async def proposal_action(req: ProposalActionRequest):
    pid = req.proposal_id
    action = req.action.lower()
    if action not in ("approve", "reject"):
        raise HTTPException(400, "action must be approve or reject")

    # proposal 不在 store 时自动注册（工作台直接下达，可能未经首页分析）
    entry = _ensure_proposal(pid)

    if action == "approve":
        approved_at = entry.get("approved_at") or _to_zulu(datetime.now(timezone.utc))
        entry["status"] = "mock_executed"
        entry["approved_at"] = approved_at
        category = entry.get("category")
        entry["tracking"] = _normalize_tracking(entry.get("tracking"), approved_at, category) or _make_tracking(approved_at, category)
        _complete_tracking_step(pid, "mock_executed", approved_at)
        _schedule_proposal_tracking(pid)
        _save_proposals()
        new_status = "mock_executed"
    else:
        task = _proposal_tracking_tasks.get(pid)
        if task and not task.done():
            task.cancel()
        entry["status"] = "rejected"
        entry["approved_at"] = None
        entry["tracking"] = None
        _save_proposals()
        _append_receipt({
            "proposal_id": pid,
            "event_id": entry.get("eventId", ""),
            "category": entry.get("category", "purchase_order"),
            "status": "rejected",
            "part_name": entry.get("partName", "该物料"),
            "timestamp": _to_zulu(datetime.now(timezone.utc)),
        })
        new_status = "rejected"

    from category_meta import CATEGORY_META
    cat_now = _proposal_store[pid].get("category")
    entry_now = _proposal_store[pid]

    # 纯文案类 category 走注册表，新场景线只加 category_meta.py 条目，此处零改动
    _meta = CATEGORY_META.get(cat_now)
    if _meta:
        _ctx = entry_now.get(_meta["ctx_key"]) or {} if _meta["ctx_key"] else {}
        agent_label = _meta["agent_label"]
        if action == "approve":
            message = _meta["approve_message"](_ctx, entry_now)
            receipt_action = _meta["approve_receipt"](_ctx, entry_now)
        else:
            message = _meta["reject_message"](_ctx, entry_now)
            receipt_action = _meta["reject_receipt"](_ctx, entry_now)
    elif cat_now == "po_expedite":
        agent_label = "采购助手"
        ctx = _proposal_store[pid].get("po_overdue_context") or {}
        po_ref = ctx.get("po_reference") or ctx.get("po_id") or ""
        sup_name = ctx.get("supplier_name", "供应商")
        if action == "approve":
            receipt_action = f"已发催单函给 {sup_name},跟进 {po_ref} 加急到货"
            message = f"催单函已发出,{sup_name} 已收到加急要求"
            # 对象态写回：把该 PO 标成加急中，让 cosmos/工作面跨视图显示已处理态。
            # 走 overlay（不改 mock_data 真相源）。接真 InvenTree 时改为调催单 API。
            po_id = ctx.get("po_id")
            if po_id:
                try:
                    import data_helpers
                    data_helpers.set_object_overlay(f"po:{po_id}", {
                        "expedite_status": "expedited",
                        "expedited_at": approved_at,
                    })
                except Exception:
                    pass
        else:
            receipt_action = f"已暂缓催单 {po_ref}"
            message = "已暂缓催单"
    elif cat_now == "po_at_risk":
        agent_label = "采购助手"
        ctx = _proposal_store[pid].get("po_at_risk_context") or {}
        po_ref = ctx.get("po_reference") or ctx.get("po_id") or ""
        sup_name = ctx.get("supplier_name", "供应商")
        if action == "approve":
            receipt_action = f"已向 {sup_name} 发确认函,跟进 {po_ref} 发货状态"
            message = f"已向 {sup_name} 确认 {po_ref} 发货状态"
            # 对象态写回:把该 PO 标成已确认,让雷达 scan 下轮 auto_dismiss 不再重复预警。
            # 走 overlay(不改 mock_data 真相源)。接真 InvenTrue 时改为调发货状态查询 API。
            po_id = ctx.get("po_id")
            if po_id:
                try:
                    import data_helpers
                    data_helpers.set_object_overlay(f"po:{po_id}", {
                        "expedite_status": "expedited",
                        "expedited_at": approved_at,
                    })
                except Exception:
                    pass
        else:
            receipt_action = f"已暂缓确认 {po_ref}"
            message = "已暂缓确认"
    else:
        agent_label = "采购助手"
        if action == "approve":
            receipt_action = f"正在跟进 {_proposal_store[pid].get('partName', '物料')} 补货"
        else:
            receipt_action = "方案已否决"

    return {
        "proposal_id": pid,
        "status": new_status,
        "message": message,
        "receipt": {
            "agentLabel": agent_label,
            "action": receipt_action,
            "trigger": f"你确认了处理建议 {pid}" if action == "approve" else f"你否决了处理建议 {pid}",
            "timestamp": _now(),
        },
    }


# ── 替代件审批接入口 ─────────────────────────────────────────────────────────
# 这组端点按真实 PLM/工艺管理系统对接设计：
#   - 申请创建：来自缺料事件的自动产出（采购助手判定无供应商时）
#   - 兼容性分析：接入后由 EDA/CAD/工艺规程库提供（当前 mock）
#   - 工艺员决策：接入 SSO 后由 user/role 上下文记录（当前 mock decided_by）
#   - WMS 激活：调 InvenTree alternate parts 接口（当前 mock）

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


def _recommend_resolution(event_id: str, part_name: str) -> dict:
    """规则引擎 + 飞轮第二层 patterns:根据物料特征推荐解决路径。
    输出 {path, confidence, reason}。reason 按样本量分级(充足/中等/稀薄)显式告知用户。
    接入真实业务后 path/confidence 保持规则,reason 由飞轮归纳替换。
    """
    # 判断是否有在册供应商（接入 WMS supplier_parts 后由实时查询替换）
    _PARTS_WITHOUT_SUPPLIER = _derive_parts_without_supplier()
    has_supplier = part_name not in _PARTS_WITHOUT_SUPPLIER

    # 飞轮第二层:读 patterns,有则按 patterns 派生 reason,无则退回规则模板
    patterns = _load_patterns()
    part_pattern = (patterns.get("by_part") or {}).get(part_name) or {}
    history_count = part_pattern.get("total", 0)
    sample_level = part_pattern.get("sample_level", "sparse")
    rejection_rate = part_pattern.get("rejection_rate_pct", 0)
    primary_path = part_pattern.get("primary_path")
    primary_path_pct = part_pattern.get("primary_path_pct", 0)
    avg_dur_normal = part_pattern.get("avg_duration_minutes_normal")
    rejection_codes = part_pattern.get("rejection_codes") or {}

    def _format_duration(minutes):
        if not minutes:
            return ""
        if minutes < 60:
            return f"{minutes} 分钟"
        return f"{minutes // 60} 小时"

    # ── L3 同类经验回退 ──────────────────────────────────────────────────────
    # 该物料自己没有历史(part_pattern 空)时,回退查同类件(by_category)的经验规律,
    # 让新物料也能拿到"基于同类历史"的推荐(而非干巴巴规则)。诚实标注"同类"+样本量,
    # 不假装是该物料自身历史。规则版相似性=类别匹配;将来真数据到了换向量检索,此函数签名不变。
    if not part_pattern:
        cat = _load_part_categories().get(part_name)
        cat_pattern = ((patterns.get("by_category") or {}).get(cat) or {}) if cat else {}
        cat_total = cat_pattern.get("total", 0)
        if cat_total > 0:
            cat_level = cat_pattern.get("sample_level", "sparse")
            cat_primary = cat_pattern.get("primary_path")
            cat_rej_rate = cat_pattern.get("rejection_rate_pct", 0)
            cat_rej_code = cat_pattern.get("primary_rejection_code")
            conf = "中" if cat_level == "rich" else "低"
            # 同类驳回率高 → 推直采避坑;否则跟随同类主路径
            if cat_rej_rate >= 50 and cat_rej_code:
                reason = f"该物料无自身历史;同类({cat})共 {cat_total} 次处置、替代件驳回率 {cat_rej_rate}%(主因 {cat_rej_code}),建议直采避开驳回"
                path, label = "direct_purchase", "直采补货"
            elif cat_primary == "substitution_request" and has_supplier:
                reason = f"该物料无自身历史;同类({cat}){cat_total} 次处置参考,本件有在册供应商,建议直采"
                path, label = "direct_purchase", "直采补货"
            elif not has_supplier:
                reason = f"该物料无自身历史且无在册供应商;同类({cat}){cat_total} 次处置经验,需触发替代件审批"
                path, label = "substitution_request", "申请替代件"
            else:
                reason = f"该物料无自身历史;参考同类({cat}){cat_total} 次处置(样本{'充足' if cat_level=='rich' else '有限'}),建议直采"
                path, label = "direct_purchase", "直采补货"
            return {"path": path, "path_label": label, "confidence": conf, "reason": reason}

    # 有过驳回历史 → 这类件直接推荐直采(避免再走替代件被驳回)
    had_rejection_history = rejection_rate > 0 if part_pattern else False

    if had_rejection_history:
        # 飞轮归纳的 reason
        primary_code = max(rejection_codes.items(), key=lambda x: x[1])[0] if rejection_codes else None
        rate_text = f"{rejection_rate}%" if rejection_rate else ""
        if sample_level == "rich":
            reason = f"基于 {history_count} 条历史:替代件驳回率 {rate_text}(主因 {primary_code}),推荐直采避开驳回成本"
        elif sample_level == "moderate":
            reason = f"历史 {history_count} 条:替代件曾被驳回({primary_code}),本次推荐直采"
        else:
            reason = f"历史样本少({history_count} 条),曾出现替代件驳回,稳妥起见走直采"
        return {
            "path": "direct_purchase",
            "path_label": "直采补货",
            "confidence": "高" if sample_level == "rich" else "中",
            "reason": reason,
        }

    if not has_supplier:
        # 无在册供应商必走替代件
        if sample_level == "rich":
            reason = f"该件无在册供应商;过去 {history_count} 次替代件均成功(平均 {_format_duration(avg_dur_normal)}),工艺规程认可"
        elif sample_level == "moderate":
            reason = f"该件无在册供应商;历史 {history_count} 次替代件均成功"
        else:
            reason = "该件无在册供应商,需触发替代件审批"
        return {
            "path": "substitution_request",
            "path_label": "申请替代件",
            "confidence": "高" if sample_level == "rich" else "中",
            "reason": reason,
        }

    # 有供应商:默认直采。优先用飞轮归纳,补充供应商交期事实
    supplier_lead_time_text = ""
    try:
        import sys as _sys
        _sys.path.insert(0, os.path.dirname(__file__))
        from data_helpers import get_neighbors_by_link
        sups = get_neighbors_by_link(f"part:{part_name}", "SUPPLIES", direction="in")
        if sups:
            best = min(sups, key=lambda s: (s.get("link") or {}).get("lead_time_days", 999))
            best_sup = best.get("node", {}).get("data", {}) or {}
            sup_name = best_sup.get("name") or best_sup.get("ref") or "在册供应商"
            lead = (best.get("link") or {}).get("lead_time_days")
            if lead:
                supplier_lead_time_text = f"{sup_name} 标准 {lead} 天到"
            else:
                supplier_lead_time_text = f"{sup_name} 可供"
    except Exception:
        pass

    # 飞轮归纳 + 供应商事实组合
    if sample_level == "rich":
        history_note = f";过去 {history_count} 次同类直采均按时到货(平均 {_format_duration(avg_dur_normal)})"
    elif sample_level == "moderate":
        history_note = f";历史 {history_count} 次直采按时到货"
    else:
        history_note = ""
    reason = (supplier_lead_time_text or "备选供应商可用") + history_note

    return {
        "path": "direct_purchase",
        "path_label": "直采补货",
        "confidence": "高" if sample_level == "rich" else "中",
        "reason": reason,
    }


def _emit_scenario_knowledge(proposal_id: str, entry: dict):
    """场景完成时提炼结构化知识记录，写入 scenario_knowledge.json。
    这是系统学习飞轮的起点：每跑一条场景，知识库增长一条记录。
    LLM 接入后用作 few-shot context，支撑"基于历史场景推荐方案"能力。
    接入真实业务后，shortage_pattern 由 ontology 实时数据填充，decision_chain 由审计日志组装。
    """
    try:
        tracking = entry.get("tracking") or {}
        steps = tracking.get("steps") or []
        category = entry.get("category", "")

        decision_chain = []
        rejection_ctx = entry.get("rejection_context")
        # 如果是 redecision proposal（前置有过驳回），先回溯驳回前的链路
        if rejection_ctx:
            original_id = rejection_ctx.get("original_proposal_id")
            original = _proposal_store.get(original_id, {}) if original_id else {}
            original_tracking = original.get("tracking") or {}
            original_submitted = next((s for s in (original_tracking.get("steps") or []) if s["key"] == "mock_executed"), None)
            if original_submitted:
                decision_chain.append({
                    "role": "procurement",
                    "action": "request_substitution",
                    "timestamp": original_submitted.get("completed_at"),
                    "rationale": "无在册供应商，触发替代件审批",
                })
            decision_chain.append({
                "role": "engineer",
                "action": "reject",
                "timestamp": rejection_ctx.get("rejected_at"),
                "rationale": rejection_ctx.get("rejection_reason"),
                "rejection_code": rejection_ctx.get("rejection_code"),
            })

        # 当前 proposal 的提交（若是 redecision，这是改路径的提交）
        submitted_step = next((s for s in steps if s["key"] == "mock_executed"), None)
        if submitted_step:
            action = "switch_to_direct_purchase" if rejection_ctx else "submit"
            rationale = "工艺员驳回替代件后改走直采" if rejection_ctx else (
                "无在册供应商，触发替代件审批" if category == "substitution_request" else "AI 推荐直采"
            )
            decision_chain.append({
                "role": "procurement",
                "action": action,
                "timestamp": submitted_step.get("completed_at"),
                "rationale": rationale,
            })

        # 工艺员批准（仅 substitution_request 路径）
        eng_step = next((s for s in steps if s["key"] == "engineering_approved"), None)
        if eng_step and eng_step.get("completed_at"):
            sub = entry.get("substitution", {})
            decision = sub.get("decision", {})
            decision_chain.append({
                "role": "engineer",
                "action": "approve",
                "timestamp": eng_step.get("completed_at"),
                "rationale": decision.get("rationale") or "兼容性分析通过",
                "to_part": (sub.get("to_part") or {}).get("name"),
            })

        start_ts = (submitted_step or {}).get("completed_at")
        end_ts = next((s.get("completed_at") for s in steps if s["key"] in ("event_resolved", "delivered")), None)

        # 推出 lesson：是否经过驳回，最终路径
        if rejection_ctx:
            lesson = f"该件首选替代件被驳回（{rejection_ctx.get('rejection_code') or 'unknown'}），最终通过{category}解决"
        else:
            lesson = f"通过{category}路径解决，无驳回"

        record = {
            "scenario_id": f"{proposal_id}-{_to_zulu(datetime.now(timezone.utc))[:10]}",
            "proposal_id": proposal_id,
            "event_id": entry.get("eventId", ""),
            "part_name": entry.get("partName", ""),
            "shortage_pattern": {
                "category": category,
                "supplier_count": None,
                "lead_time_days": None,
            },
            "resolution_path": category,
            "had_rejection": bool(rejection_ctx),
            "decision_chain": decision_chain,
            "outcome": "event_resolved",
            "lesson": lesson,
            "started_at": start_ts,
            "resolved_at": end_ts,
        }

        existing: list = []
        if os.path.exists(SCENARIO_KNOWLEDGE_FILE):
            with open(SCENARIO_KNOWLEDGE_FILE, encoding="utf-8") as f:
                existing = json.load(f)
        existing.append(record)
        with open(SCENARIO_KNOWLEDGE_FILE, "w", encoding="utf-8") as f:
            json.dump(existing, f, indent=2, ensure_ascii=False)
    except Exception:
        pass

    # 飞轮第二层:emit 后异步重算 patterns,失败不影响主流程
    try:
        _consolidate_patterns()
    except Exception:
        pass


PATTERNS_FILE = os.path.join(os.path.dirname(__file__), "patterns.json")


def _load_part_categories() -> dict:
    """从 mock_data/objects/materials.json 读 part → category 映射。
    接真实 PLM 后,category 由物料主数据填,本函数零改动。
    """
    try:
        materials_path = os.path.join(os.path.dirname(__file__), "mock_data", "objects", "materials.json")
        if not os.path.exists(materials_path):
            return {}
        with open(materials_path, encoding="utf-8") as f:
            items = json.load(f) or []
        return {it.get("part_name"): it.get("category", "") for it in items if it.get("part_name")}
    except Exception:
        return {}


# ── 派生:无在册供应商物料集合 ────────────────────────────────────────────────
# 数据真相源:mock_data/links/part_supplier_links.json (SUPPLIES 边)
# 派生规则:materials.json 中所有 part_name - SUPPLIES 边的 target 集合 = 无供应商
# 接入 WMS supplier_parts 真接口后,只需把扫 mock_data 换成扫 WMS API,本函数签名不变。
# 见 [[lingjing-truth-source-inconsistency]]
_PARTS_WITHOUT_SUPPLIER_CACHE: set | None = None


def _derive_parts_without_supplier() -> set:
    """从 mock_data 派生"无在册供应商"物料集合,替代历史硬编码 {"Polyfuse 1A 1812"}。

    1539/2299 两处共用,一处派生避免漂移。进程内缓存(mock 文件不变热不刷)。
    """
    global _PARTS_WITHOUT_SUPPLIER_CACHE
    if _PARTS_WITHOUT_SUPPLIER_CACHE is not None:
        return _PARTS_WITHOUT_SUPPLIER_CACHE

    base = os.path.dirname(os.path.abspath(__file__))
    materials_path = os.path.join(base, "mock_data", "objects", "materials.json")
    links_path = os.path.join(base, "mock_data", "links", "part_supplier_links.json")
    try:
        with open(materials_path, encoding="utf-8") as f:
            materials = json.load(f) or []
        with open(links_path, encoding="utf-8") as f:
            links = json.load(f) or []
    except Exception:
        _PARTS_WITHOUT_SUPPLIER_CACHE = set()
        return _PARTS_WITHOUT_SUPPLIER_CACHE

    # SUPPLIES 边 target 是 part:<part_name>,提取到 part_name 集合
    supplied_part_ids = {lk.get("target", "") for lk in links if lk.get("link_type") == "SUPPLIES"}
    # part_name 反查:从 id "part:Polyfuse 1A 1812" 还原 "Polyfuse 1A 1812"
    supplied_names = {pid[len("part:"):] for pid in supplied_part_ids if pid.startswith("part:")}

    all_names = {m.get("part_name", "") for m in materials if m.get("part_name")}
    _PARTS_WITHOUT_SUPPLIER_CACHE = all_names - supplied_names
    return _PARTS_WITHOUT_SUPPLIER_CACHE


def _consolidate_patterns() -> dict:
    """飞轮第二层:把 scenario_knowledge 第一层 records 归纳成元规律。

    输出 patterns.json,供 _recommend_resolution / _build_engineer_decision_items 等读取。
    Schema 设计支持渐进扩展(by_part / by_category / by_rejection_code / 未来 by_supplier 等)。
    数据稀薄时显式标 sample_threshold=low,让消费方决定文案分级。

    设计参考 [[lingjing-rules-as-stepping-stones]]:规则是脚手架,飞轮第二层让位给学习。
    """
    try:
        if not os.path.exists(SCENARIO_KNOWLEDGE_FILE):
            return {}
        with open(SCENARIO_KNOWLEDGE_FILE, encoding="utf-8") as f:
            records = json.load(f) or []
    except Exception:
        return {}

    if not records:
        return {}

    part_categories = _load_part_categories()

    by_part: dict = {}
    by_category: dict = {}
    by_rejection_code: dict = {}

    from datetime import datetime as _dt

    def _parse_iso(s: str):
        if not s:
            return None
        try:
            return _dt.fromisoformat(s.replace("Z", "+00:00"))
        except Exception:
            return None

    def _duration_minutes(rec: dict):
        t1 = _parse_iso(rec.get("started_at", ""))
        t2 = _parse_iso(rec.get("resolved_at", ""))
        if t1 and t2:
            return int((t2 - t1).total_seconds() / 60)
        return None

    # ── by_part 聚合 ─────────────────────────────────────────────────────────
    for rec in records:
        part = rec.get("part_name", "")
        if not part:
            continue
        bucket = by_part.setdefault(part, {
            "total": 0,
            "path_distribution": {},
            "rejection_count": 0,
            "rejection_codes": {},
            "duration_normal": [],
            "duration_rejected": [],
            "category": part_categories.get(part, "Unknown"),
        })
        bucket["total"] += 1
        path = rec.get("resolution_path") or "unknown"
        bucket["path_distribution"][path] = bucket["path_distribution"].get(path, 0) + 1

        had_rej = bool(rec.get("had_rejection"))
        dur = _duration_minutes(rec)
        if had_rej:
            bucket["rejection_count"] += 1
            for step in (rec.get("decision_chain") or []):
                if step.get("action") == "reject" and step.get("rejection_code"):
                    code = step["rejection_code"]
                    bucket["rejection_codes"][code] = bucket["rejection_codes"].get(code, 0) + 1
            if dur is not None:
                bucket["duration_rejected"].append(dur)
        else:
            if dur is not None:
                bucket["duration_normal"].append(dur)

    # 派生统计字段
    for part, bucket in by_part.items():
        total = bucket["total"]
        path_dist = bucket["path_distribution"]
        bucket["primary_path"] = max(path_dist.items(), key=lambda x: x[1])[0] if path_dist else None
        bucket["primary_path_pct"] = round(path_dist.get(bucket["primary_path"], 0) / total * 100) if total else 0
        bucket["rejection_rate_pct"] = round(bucket["rejection_count"] / total * 100, 1) if total else 0

        norm = bucket.pop("duration_normal", [])
        rej = bucket.pop("duration_rejected", [])
        bucket["avg_duration_minutes_normal"] = round(sum(norm) / len(norm)) if norm else None
        bucket["avg_duration_minutes_rejected"] = round(sum(rej) / len(rej)) if rej else None
        if bucket["avg_duration_minutes_normal"] and bucket["avg_duration_minutes_rejected"]:
            bucket["rejection_time_cost_pct"] = round(
                (bucket["avg_duration_minutes_rejected"] - bucket["avg_duration_minutes_normal"])
                / bucket["avg_duration_minutes_normal"] * 100
            )
        else:
            bucket["rejection_time_cost_pct"] = None

        # 样本量分级:充足 / 中等 / 稀薄
        if total >= 5:
            bucket["sample_level"] = "rich"
        elif total >= 2:
            bucket["sample_level"] = "moderate"
        else:
            bucket["sample_level"] = "sparse"

    # ── by_category 聚合(同类件元规律) ──────────────────────────────────────
    cat_buckets: dict = {}
    for part, bucket in by_part.items():
        cat = bucket.get("category") or "Unknown"
        cb = cat_buckets.setdefault(cat, {
            "total": 0,
            "rejection_count": 0,
            "rejection_codes": {},
            "path_distribution": {},
            "parts": [],
        })
        cb["total"] += bucket["total"]
        cb["rejection_count"] += bucket["rejection_count"]
        for code, cnt in bucket["rejection_codes"].items():
            cb["rejection_codes"][code] = cb["rejection_codes"].get(code, 0) + cnt
        # 同类件路径分布聚合(L3 同类经验回退用):累加各 part 的 path_distribution
        for path, cnt in (bucket.get("path_distribution") or {}).items():
            cb["path_distribution"][path] = cb["path_distribution"].get(path, 0) + cnt
        cb["parts"].append(part)

    for cat, cb in cat_buckets.items():
        total = cb["total"]
        cb["rejection_rate_pct"] = round(cb["rejection_count"] / total * 100, 1) if total else 0
        # 同类件主路径(L3 同类经验回退推荐用) + 样本量分级(诚实标注置信度)
        pd = cb["path_distribution"]
        cb["primary_path"] = max(pd.items(), key=lambda x: x[1])[0] if pd else None
        cb["primary_path_pct"] = round(pd.get(cb["primary_path"], 0) / total * 100) if (total and cb["primary_path"]) else 0
        cb["sample_level"] = "rich" if total >= 5 else "moderate" if total >= 2 else "sparse"
        codes = cb["rejection_codes"]
        if codes:
            primary_code = max(codes.items(), key=lambda x: x[1])[0]
            cb["primary_rejection_code"] = primary_code
            cb["primary_rejection_pct"] = round(codes[primary_code] / cb["rejection_count"] * 100) if cb["rejection_count"] else 0
        else:
            cb["primary_rejection_code"] = None
            cb["primary_rejection_pct"] = 0

        # 自动生成 lesson
        if cb["rejection_rate_pct"] >= 50 and cb.get("primary_rejection_code"):
            cb["lesson"] = (
                f"{cat} 类件历史 {cb['rejection_rate_pct']}% 提案被驳回,"
                f"主因 {cb['primary_rejection_code']},建议提案前置该维度评估"
            )
        else:
            cb["lesson"] = None

    by_category = cat_buckets

    # ── by_rejection_code 聚合(同因驳回归纳) ────────────────────────────────
    for part, bucket in by_part.items():
        for code, cnt in bucket["rejection_codes"].items():
            cb = by_rejection_code.setdefault(code, {"occurrences": 0, "parts_affected": [], "categories_affected": set()})
            cb["occurrences"] += cnt
            cb["parts_affected"].append(part)
            cat = bucket.get("category")
            if cat:
                cb["categories_affected"].add(cat)
    for code, cb in by_rejection_code.items():
        cb["categories_affected"] = sorted(cb["categories_affected"])

    patterns = {
        "by_part": by_part,
        "by_category": by_category,
        "by_rejection_code": by_rejection_code,
        "metadata": {
            "consolidated_at": _dt.utcnow().isoformat() + "Z",
            "source_count": len(records),
        },
    }

    try:
        with open(PATTERNS_FILE, "w", encoding="utf-8") as f:
            json.dump(patterns, f, indent=2, ensure_ascii=False)
    except Exception:
        pass

    return patterns


def _load_patterns() -> dict:
    """读 patterns.json,失败时空字典(消费方应做容错)。"""
    try:
        if not os.path.exists(PATTERNS_FILE):
            return {}
        with open(PATTERNS_FILE, encoding="utf-8") as f:
            return json.load(f) or {}
    except Exception:
        return {}


def _scan_low_completeness_proposals() -> int:
    """秘书巡检:扫所有活跃 MO,齐套率 ≤60% 且 ≥2 件物料缺料 → 生成 PROP-EARLY-{ref} 决策卡。

    设计参考 [[lingjing-decision-card-anatomy]] 严格准入:走 _ensure_proposal 真实生成 proposal。
    去重策略:仅 1 件缺料的工单跳过(用户已在 EVT-MISS 看到该件)。
    动态校验:已存在的 PROP-EARLY-{ref} 若工单齐套率回升 → 标记 status=auto_dismissed,不再进决策区。

    返回:本次扫描后活跃的 PROP-EARLY proposal 数量。
    """
    try:
        import sys as _sys
        _sys.path.insert(0, os.path.dirname(__file__))
        import data_helpers as _dh
    except Exception:
        return 0

    objects = _dh._load_all_objects()
    all_mos = [v for k, v in objects.items() if k.startswith("mo:")]

    active_refs: set = set()  # 本次扫描需要保留 / 生成 proposal 的 MO

    for mo_node in all_mos:
        mo_data = mo_node.get("data", {}) or {}
        ref = mo_data.get("ref")
        if not ref:
            continue
        status = (mo_data.get("status") or "").lower()
        if status in ("completed", "cancelled", "closed"):
            continue

        try:
            parts = _dh.get_critical_parts(ref)
        except Exception:
            continue
        if not parts:
            continue

        total_req = sum(p.get("qty_required", 0) or 0 for p in parts)
        total_short = sum(p.get("shortage", 0) or 0 for p in parts)
        if total_req == 0:
            continue
        completeness_pct = round((1 - total_short / total_req) * 100)
        if completeness_pct > 60:
            continue

        risky_parts = [p for p in parts if (p.get("shortage", 0) or 0) > 0]
        if len(risky_parts) <= 1:
            continue

        # 通过去重 + 阈值,本 MO 应该有 PROP-EARLY proposal
        active_refs.add(ref)

        proposal_id = f"PROP-EARLY-{ref}"
        existing = _proposal_store.get(proposal_id)
        # 已 mock_executed 的不重生成(用户已拍板,等 tracking 推进)
        if existing and existing.get("status") in ("mock_executed", "rejected"):
            continue

        risky_parts.sort(key=lambda p: (p.get("shortage", 0) or 0) / max(p.get("qty_required", 1), 1), reverse=True)
        top_parts = risky_parts[:3]
        top_names = "、".join(p["part_name"] for p in top_parts)

        customer = ""
        try:
            so_node = next(iter(_dh.get_neighbors_by_link(mo_node["id"], "FULFILLED_BY", direction="in")), None)
            if so_node:
                customer = (so_node.get("node", {}).get("data", {}) or {}).get("customer_name", "")
        except Exception:
            pass

        # 主缺料件作 partName(决策卡渲染需)
        primary_part = top_parts[0]["part_name"] if top_parts else ""
        # event_id 用 EVT-EARLY-{ref} (ontology/api 生成的事件 id 对齐)
        event_id = f"EVT-EARLY-{ref}"

        # 写入 proposal_store(_ensure_proposal 后续会补全 recommendation)
        _proposal_store[proposal_id] = {
            "status": "pending_approval",
            "eventId": event_id,
            "partName": primary_part,
            "category": "early_purchase",
            "approved_at": None,
            "tracking": None,
            "recommendation": {
                "path": "early_purchase",
                "path_label": "提前采购",
                "confidence": "高" if completeness_pct <= 40 else "中",
                "reason": f"工单 {ref}{'(' + customer + ')' if customer else ''} 齐套率 {completeness_pct}%,{len(risky_parts)} 件物料未达交付量,提前采购可避免缺料",
            },
            "completeness_context": {
                "mo_ref": ref,
                "customer": customer,
                "completeness_pct": completeness_pct,
                "risky_parts_count": len(risky_parts),
                "top_part_names": top_names,
                "scanned_at": _to_zulu(datetime.now(timezone.utc)),
            },
        }

    # 校验现有 PROP-EARLY proposal:不在 active_refs 里 → auto_dismiss
    for pid, entry in list(_proposal_store.items()):
        if not pid.startswith("PROP-EARLY-"):
            continue
        ref = pid.replace("PROP-EARLY-", "", 1)
        if ref in active_refs:
            continue
        # 已被用户拍板/驳回的不动,只 dismiss pending_approval 的
        if entry.get("status") == "pending_approval":
            entry["status"] = "auto_dismissed"
            entry["dismissed_at"] = _to_zulu(datetime.now(timezone.utc))
            entry["dismiss_reason"] = "齐套率已回升,提醒自动消除"

    _save_proposals()
    return len([p for p in _proposal_store.values()
                if (p.get("status") == "pending_approval"
                    and p.get("category") == "early_purchase")])


def _scan_process_revision_proposals() -> int:
    """飞轮第二层 → 工艺规程升级:扫 patterns.by_category,满足阈值生成 PROP-PROCESS-{category}。

    阈值(防泛滥):
      - total >= 3:样本量足够才提建议(避免 1-2 条样本即生)
      - rejection_rate_pct >= 50%:驳回率过半才有规程化价值
      - lesson != null:_consolidate_patterns 已写出明确建议文本
      - 该 category 没有"已固化的 lesson":避免重复推荐
      - 同时活跃 PROP-PROCESS-{category} 不超过 1 张:走 _proposal_store 去重

    设计参考 [[lingjing-decision-card-anatomy]] 严格准入:走 _ensure_proposal 真实生成 proposal。
    设计参考 [[lingjing-roadmap-real-interface-driven]] P0:patterns 元规律 → 工艺员拍板 → APS 写回。

    返回:本次扫描后活跃的 PROP-PROCESS proposal 数量。
    """
    patterns = _load_patterns()
    by_category = patterns.get("by_category") or {}
    if not by_category:
        return 0

    # 已固化的 lesson 集合(后续在 _apply_lesson_to_route 写入 metadata)
    applied = set()
    for item in (patterns.get("metadata") or {}).get("applied_lessons", []):
        cat = item.get("category")
        code = item.get("code")
        if cat and code:
            applied.add(f"{cat}:{code}")

    active_categories: set = set()

    for cat, cb in by_category.items():
        total = cb.get("total", 0)
        rate = cb.get("rejection_rate_pct", 0)
        lesson = cb.get("lesson")
        primary_code = cb.get("primary_rejection_code")
        if total < 3:
            continue
        if rate < 50:
            continue
        if not lesson or not primary_code:
            continue
        if f"{cat}:{primary_code}" in applied:
            continue

        active_categories.add(cat)

        proposal_id = f"PROP-PROCESS-{cat}"
        existing = _proposal_store.get(proposal_id)
        if existing and existing.get("status") in ("mock_executed", "rejected", "approved"):
            # 用户已拍板的不重生成,等 tracking 推进
            continue

        # 找 lesson 适用的真实工艺路线(优先 primary_path 对应的 product_type 之一)
        # 当前 mock:航空件场景下默认显示 ROUTE-AS001 TC4 翼梁,接入后按 part 真实关联路线
        applicable_route_hint = "ROUTE-AS001"  # 真实接入后由 part → product_type → route 真实派生
        primary_part_in_cat = (cb.get("parts") or ["该类件"])[0]

        primary_rejection_pct = cb.get("primary_rejection_pct", 0)

        _proposal_store[proposal_id] = {
            "status": "pending_approval",
            "eventId": f"EVT-PROCESS-{cat}",
            "partName": primary_part_in_cat,
            "category": "process_revision",
            "agentRole": "engineer",  # 工艺员拍板
            "approved_at": None,
            "tracking": None,
            "recommendation": {
                "path": "process_revision",
                "path_label": "固化进规程 v2",
                "confidence": "高" if total >= 5 else "中",
                "reason": lesson,
            },
            "process_revision_context": {
                "category": cat,
                "primary_rejection_code": primary_code,
                "primary_rejection_pct": primary_rejection_pct,
                "rejection_rate_pct": rate,
                "total_samples": total,
                "applicable_route_hint": applicable_route_hint,
                "lesson_text": lesson,
                "scanned_at": _to_zulu(datetime.now(timezone.utc)),
            },
        }

    # 校验:已存在但 category 不再满足阈值的 proposal → auto_dismiss(规则降级,如样本被加新数据后驳回率回落)
    for pid, entry in list(_proposal_store.items()):
        if not pid.startswith("PROP-PROCESS-"):
            continue
        cat = pid.replace("PROP-PROCESS-", "", 1)
        if cat in active_categories:
            continue
        if entry.get("status") == "pending_approval":
            entry["status"] = "auto_dismissed"
            entry["dismissed_at"] = _to_zulu(datetime.now(timezone.utc))
            entry["dismiss_reason"] = "驳回率已回落或 lesson 已固化,建议自动消除"

    _save_proposals()
    return len([p for p in _proposal_store.values()
                if (p.get("status") == "pending_approval"
                    and p.get("category") == "process_revision")])


def _scan_low_stock_replenish_proposals() -> int:
    """秘书巡检:库存逼近安全线但未缺料的物料 → 自动生成 PROP-EARLY-WARN-{partId} 提前补货 proposal。

    与 _scan_low_completeness_proposals(工单维度齐套率)互补:
    - 工单维度(EVT-EARLY → PROP-EARLY-{ref}):某工单 ≥2 件物料缺料 + 齐套率低
    - 物料维度(EVT-WARN → PROP-EARLY-WARN-{partId}):单件库存逼近安全线 + 7 天内有 MO 需求

    设计参考 [[lingjing-roadmap-real-interface-driven]] P1a + [[lingjing-anti-event-multiplication]]:
    复用 early_purchase category(workflow 一样) + 用 PROP-EARLY-WARN 区分维度避免堆事件类。

    数据源:InvenTree /api/part/?low_stock=true(已有真实接口) + materials.json safety_stock。
    去重(防同 part 占多卡,违反 [[lingjing-anti-event-multiplication]]):
    - 已有活跃 PROP-SUB-(替代件审批)→ 跳过
    - 已有活跃 PROP-EARLY-{ref}(齐套率)且 part 在该 MO 缺料清单 → 跳过
    - 已有活跃 PO-DRAFT-{id}(草案 PO,绑定 EVT-MISS)→ 跳过(已是 EVT-MISS 不是逼近)
    """
    # 拉真实 InvenTree 低库存清单
    try:
        resp = httpx.get(
            f"{INVENTREE_URL}/api/part/",
            params={"limit": 100, "active": True, "low_stock": True},
            timeout=5,
            trust_env=False,
        )
        resp.raise_for_status()
        data = resp.json()
        parts = data if isinstance(data, list) else data.get("results", [])
    except Exception:
        return 0

    # 收集已被其他 proposal 覆盖的 part(防堆叠)
    covered_parts = set()
    for pid, entry in _proposal_store.items():
        cat = entry.get("category")
        status = entry.get("status", "")
        if status not in ("pending_approval", "mock_executed"):
            continue
        # 替代件类:覆盖 part
        if cat == "substitution_request":
            covered_parts.add(entry.get("partName", ""))
        # 直采类(PO-DRAFT 绑 EVT-MISS):覆盖 part
        elif cat == "purchase_order":
            covered_parts.add(entry.get("partName", ""))
        # 工单齐套率类:覆盖该 MO 涉及的所有 risky parts
        elif cat == "early_purchase":
            ctx = entry.get("completeness_context") or {}
            top = ctx.get("top_part_names", "")
            for p in top.split("、"):
                if p.strip():
                    covered_parts.add(p.strip())
            # 主缺料件
            covered_parts.add(entry.get("partName", ""))

    # 防堆叠预过滤：covered_parts 在 caller 侧（读其他 proposal 内部状态，N=1 不进内核）
    eligible = [p for p in parts if p.get("name") and p.get("name") not in covered_parts]

    # 声明驱动生成（巡检规则引擎，见 inspection_rules.LOW_STOCK）。
    # InvenTree part 列表包伪节点喂解释器，driver 抽象兑现"换数据源不动引擎"。
    from inspection_rules import generate_low_stock
    today = datetime.now(timezone.utc).date()
    generated = generate_low_stock(eligible, today, _to_zulu(datetime.now(timezone.utc)))

    active_warn_parts: set = set()
    for proposal_id, entry in generated.items():
        active_warn_parts.add(entry.get("partName", ""))
        existing = _proposal_store.get(proposal_id)
        if existing and existing.get("status") in ("mock_executed", "rejected"):
            continue
        _proposal_store[proposal_id] = entry

    # 校验:已不再 active 的 PROP-EARLY-WARN → auto_dismiss
    for pid, entry in list(_proposal_store.items()):
        if not pid.startswith("PROP-EARLY-WARN-"):
            continue
        if entry.get("partName") in active_warn_parts:
            continue
        if entry.get("status") == "pending_approval":
            entry["status"] = "auto_dismissed"
            entry["dismissed_at"] = _to_zulu(datetime.now(timezone.utc))
            entry["dismiss_reason"] = "库存已回升或被其他 proposal 覆盖,提醒自动消除"

    _save_proposals()
    return len([p for p in _proposal_store.values()
                if p.get("status") == "pending_approval" and str(p.get("category")) == "early_purchase"
                and any(pid.startswith("PROP-EARLY-WARN-") for pid, e in _proposal_store.items() if e is p)])


def _scan_po_overdue_proposals() -> int:
    """秘书巡检:已下达但 expected_arrival < today 且未到货的 PO → 自动生成 PROP-PO-EXPEDITE-{po_id}。

    设计参考 [[lingjing-decision-card-triggers]] 卡 3 + [[lingjing-decision-card-anatomy]] 严格准入。
    数据源:mock_data/objects/purchase_orders.json(单一真相源,接 InvenTree 时换数据来源,proposal 逻辑零改动)。
    主责:采购员(单角色 AI 操作系统当前阶段聚焦)。
    去重:同一 PO 一张 proposal,已 mock_executed 不重生成。
    自愈:已收货(actual_arrival)或 PO 状态 != Placed → auto_dismiss。
    """
    try:
        from data_helpers import _load_all_objects, get_neighbors_by_link, reset_cache
        # 巡检前清缓存,确保启动时新增的 mock_data/objects/purchase_orders.json 能被读到
        reset_cache()
        all_objects = _load_all_objects()
    except Exception:
        return 0

    today = datetime.now(timezone.utc).date()
    active_po_ids: set = set()

    # 声明驱动生成（巡检规则引擎，见 inspection_rules.PO_OVERDUE）。
    # 生成器纯产出骨架+context+recommendation；去重/自愈/落盘仍由本函数持有。
    from inspection_rules import generate_po_overdue
    now_zulu = _to_zulu(datetime.now(timezone.utc))
    generated = generate_po_overdue(all_objects, today, now_zulu)
    for proposal_id, entry in generated.items():
        po_id = proposal_id.replace("PROP-PO-EXPEDITE-", "", 1)
        active_po_ids.add(po_id)
        existing = _proposal_store.get(proposal_id)
        # 已处置态不重生成（与老 scan dedup 一致）
        if existing and existing.get("status") in ("mock_executed", "rejected", "approved"):
            continue
        _proposal_store[proposal_id] = entry

    # 校验:已不再逾期的 PROP-PO-EXPEDITE → auto_dismiss
    for pid, entry in list(_proposal_store.items()):
        if not pid.startswith("PROP-PO-EXPEDITE-"):
            continue
        po_id = pid.replace("PROP-PO-EXPEDITE-", "", 1)
        if po_id in active_po_ids:
            continue
        if entry.get("status") == "pending_approval":
            entry["status"] = "auto_dismissed"
            entry["dismissed_at"] = _to_zulu(datetime.now(timezone.utc))
            entry["dismiss_reason"] = "PO 已到货或状态变更,逾期提醒自动消除"

    _save_proposals()
    return len([p for p in _proposal_store.values()
                if p.get("status") == "pending_approval" and str(p.get("category")) == "po_expedite"])


# ── 预测卡(雷达):未逾期但有逾期风险的在途 PO → PROP-PO-ATRISK ──────────────
_PREDICTION_LOG_PATH = os.path.join(os.path.dirname(__file__), ".data", "prediction_log.jsonl")
_AT_RISK_NEAR_DAYS = 4
_AT_RISK_ONTIME_THRESHOLD = 0.90
_AT_RISK_FLAGS = ("lead_time_risk", "shipment_delay")
_RISK_FLAG_LABELS = {
    "lead_time_risk": "交期不稳定风险",
    "shipment_delay": "发货延迟风险",
}


def _append_prediction_log(entry: dict) -> None:
    """预警卡预测日志(规则自生数据底座)。PO 真到货后由对账回填 actual_outcome。"""
    try:
        os.makedirs(os.path.dirname(_PREDICTION_LOG_PATH), exist_ok=True)
        with open(_PREDICTION_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _scan_po_at_risk_proposals() -> int:
    """秘书巡检(雷达):已下达、未逾期但有逾期风险的在途 PO → PROP-PO-ATRISK-{po_id} 预警卡。

    与 _scan_po_overdue_proposals 并行:overdue 管"已经晚了"(报警器),at_risk 管"还没晚但快了"(雷达)。
    触发:status==Placed 且 qty_received==0 且 expected_arrival>=today 且未被 overlay expedited,
         临近到期(<=4 天) 且 (supplier.on_time_rate<0.90 或 risk_flag in lead_time_risk/shipment_delay)。
    lead_time_days>=30 作紧急度加权(长周期料缺了补不回来),不单独触发。

    诚实红线 [[lingjing-real-product-not-demo]]:卡面只用真实字段,不写"平均延误 X 天"(无数据支撑)。
    每生成一张卡埋 prediction_log,PO 真到货后回填 actual_outcome → 规则自生数据底座。
    数据源:mock_data/objects/{purchase_orders,suppliers,materials}.json(单一真相源)。
    """
    try:
        from data_helpers import _load_all_objects, reset_cache
        reset_cache()
        all_objects = _load_all_objects()
    except Exception:
        return 0

    today = datetime.now(timezone.utc).date()
    active_po_ids: set = set()

    # 声明驱动生成（巡检规则引擎，见 inspection_rules.PO_AT_RISK）。
    # risk_score/signals_used 由生成器的 extra_context 算进 *_context；
    # prediction_log 这类磁盘副作用仍由本函数持有（N=1 不进内核）。
    from inspection_rules import generate_po_at_risk
    generated = generate_po_at_risk(all_objects, today, _to_zulu(datetime.now(timezone.utc)))
    for proposal_id, entry in generated.items():
        po_id = proposal_id.replace("PROP-PO-ATRISK-", "", 1)
        active_po_ids.add(po_id)
        existing = _proposal_store.get(proposal_id)
        # 已处置 / 已有活跃预警 → 不重复生成、不重复写 log
        if existing and existing.get("status") in ("mock_executed", "rejected", "approved", "pending_approval"):
            continue
        _proposal_store[proposal_id] = entry
        ctx = entry.get("po_at_risk_context") or {}
        _append_prediction_log({
            "po_id": po_id,
            "part_name": ctx.get("part_name", ""),
            "supplier_id": ctx.get("supplier_id", ""),
            "predicted_at": ctx.get("scanned_at"),
            "expected_arrival": ctx.get("expected_arrival", ""),
            "risk_score": ctx.get("risk_score"),
            "signals_used": ctx.get("signals_used"),
            "predicted_outcome": "at_risk_overdue",
            "actual_outcome": None,
        })

    # 校验:已到货/已逾期转催单/已处置 → at_risk 预警 auto_dismiss
    for pid, entry in list(_proposal_store.items()):
        if not pid.startswith("PROP-PO-ATRISK-"):
            continue
        po_id = pid.replace("PROP-PO-ATRISK-", "", 1)
        if po_id in active_po_ids:
            continue
        if entry.get("status") == "pending_approval":
            entry["status"] = "auto_dismissed"
            entry["dismissed_at"] = _to_zulu(datetime.now(timezone.utc))
            entry["dismiss_reason"] = "PO 已到货/已逾期转催单/状态变更,预警自动消除"

    _save_proposals()
    return len([p for p in _proposal_store.values()
                if p.get("status") == "pending_approval" and str(p.get("category")) == "po_at_risk"])


def _scan_permission_expire_proposals() -> int:
    """秘书巡检:901厂房权限将到期(阈值 7 天) → PROP-901-EXPIRE-{perm_id} 续期提醒 proposal。

    镜像 _scan_po_overdue_proposals 的 dedup/heal/落盘 模式。
    声明驱动:generate_permission_expire(inspection_rules)产出骨架+context+recommendation。
    去重:同一权限 id 已 mock_executed/rejected/approved 不重生成。
    自愈:权限已续期/已删除/已过滤 → auto_dismiss。
    主责:workshop_supervisor（车间主任视角）。
    """
    try:
        from data_helpers import _load_all_objects, reset_cache
        reset_cache()
        all_objects = _load_all_objects()
    except Exception:
        return 0

    today = datetime.now(timezone.utc).date()
    active_perm_ids: set = set()

    from inspection_rules import generate_permission_expire
    now_zulu = _to_zulu(datetime.now(timezone.utc))
    generated = generate_permission_expire(all_objects, today, now_zulu)
    for proposal_id, entry in generated.items():
        perm_id = proposal_id.split("access_permission:", 1)[-1]
        active_perm_ids.add(perm_id)
        existing = _proposal_store.get(proposal_id)
        if existing and existing.get("status") in ("mock_executed", "rejected", "approved"):
            continue
        _proposal_store[proposal_id] = entry

    # auto_dismiss:已不在活跃集合里的 PROP-901-EXPIRE → 权限已续期/处理/不再满足条件
    for pid, entry in list(_proposal_store.items()):
        if not pid.startswith("PROP-901-EXPIRE-"):
            continue
        perm_id = pid.split("access_permission:", 1)[-1]
        if perm_id in active_perm_ids:
            continue
        if entry.get("status") == "pending_approval":
            entry["status"] = "auto_dismissed"
            entry["dismissed_at"] = _to_zulu(datetime.now(timezone.utc))
            entry["dismiss_reason"] = "权限已续期或已处理,到期预警自动消除"

    _save_proposals()
    return len([p for p in _proposal_store.values()
                if p.get("status") == "pending_approval" and str(p.get("category")) == "permission_expire"])


def _scan_no_supplier_substitution_proposals() -> int:
    """秘书巡检:无在册供应商的物料 → 自动生成 substitution_request proposal。

    解决问题:proposal_EVT-MISS-{id}_X 之前由用户路径触发,startup 重启后丢失。
    架构师视角:这是真路径——_PARTS_WITHOUT_SUPPLIER 物料就该走替代件,
    秘书应当主动生成 proposal 让工艺员看到审批入口。

    设计参考 [[lingjing-decision-card-anatomy]] 严格准入 + [[lingjing-roadmap-real-interface-driven]]。

    数据源:_PARTS_WITHOUT_SUPPLIER 集合 + mock_data/objects/materials.json(直接读,
    不依赖 8082 ontology 缓存,避免 startup 时序问题)。
    接入 WMS supplier_parts 后 _PARTS_WITHOUT_SUPPLIER 由实时查询替换。

    去重:同 part 已有活跃 substitution proposal 跳过。
    """
    # 与 _recommend_resolution 同源派生（避免硬编码漂移，见 _derive_parts_without_supplier）
    parts_without_supplier = _derive_parts_without_supplier()

    # 读 materials.json 验证 part 存在 + 拿 part 元数据(part_name 校对 + EVT-MISS-id 派生)
    materials_path = os.path.join(os.path.dirname(__file__), "mock_data", "objects", "materials.json")
    try:
        with open(materials_path, encoding="utf-8") as f:
            materials = json.load(f) or []
    except Exception:
        return 0

    # 收集已有活跃 substitution proposal 的 part(去重)
    active_subs_parts = set()
    for pid, entry in _proposal_store.items():
        if entry.get("category") != "substitution_request":
            continue
        if entry.get("status") not in ("pending_approval", "mock_executed"):
            continue
        part = entry.get("partName", "")
        if part:
            active_subs_parts.add(part)

    generated = 0
    for mat in materials:
        part_name = mat.get("part_name", "")
        if not part_name or part_name not in parts_without_supplier:
            continue
        if part_name in active_subs_parts:
            continue

        # EVT-MISS-id 优先用 inventree_id,无则降级用 part_name 哈希
        inv_id = mat.get("inventree_id") or mat.get("id") or ""
        event_id = f"EVT-MISS-{inv_id}" if inv_id else f"EVT-MISS-{part_name.replace(' ', '_')}"

        safe_part = part_name.replace(" ", "_").replace("/", "_")
        proposal_id = f"PROP-SUB-{safe_part}"
        if _proposal_store.get(proposal_id, {}).get("status") in ("rejected", "mock_executed"):
            continue

        now_zulu = _to_zulu(datetime.now(timezone.utc))
        _proposal_store[proposal_id] = {
            "status": "mock_executed",  # 已派发到工艺员,等待审批
            "eventId": event_id,
            "partName": part_name,
            "category": "substitution_request",
            "approved_at": now_zulu,
            "tracking": {
                "current_step": "mock_executed",
                "steps": [
                    {**step, "completed_at": now_zulu if step["key"] == "mock_executed" else None}
                    for step in _SUBSTITUTION_STEPS
                ],
            },
            "recommendation": {
                "path": "substitution_request",
                "path_label": "申请替代件",
                "confidence": "高",
                "reason": "该件无在册供应商,需触发替代件审批",
            },
        }
        active_subs_parts.add(part_name)
        generated += 1

    if generated:
        _save_proposals()
    return generated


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


@app.get("/orchestrator/proposals")
def list_proposals():
    return {"proposals": [{"id": k, **v} for k, v in _proposal_store.items()]}


@app.get("/orchestrator/proposals/{proposal_id}")
def get_proposal(proposal_id: str):
    if proposal_id not in _proposal_store:
        raise HTTPException(404, f"Proposal {proposal_id} not found")
    return {"id": proposal_id, **_proposal_store[proposal_id]}


@app.get("/orchestrator/receipts")
def list_receipts():
    """最新回执列表，供首页时间轴增量读取。"""
    return {"receipts": list(_approved_receipts[-20:])}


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


# ── 意图路由映射（LLM route → workbench scene） ───────────────────────────────

_ROUTE_TO_SCENE: dict[str, str] = {
    "wms_query":     "material-shortage",
    "mes_wms_query": "material-shortage",
    "mes_query":     "production-schedule",
}

_SHORTAGE_KEYWORDS = re.compile(
    r"缺料|缺货|备料|物料不足|库存不够|库存低|缺口|缺件|补货|短缺"
)
_SCHEDULE_KEYWORDS = re.compile(
    r"排程|生产计划|工单|交期|产能|排产|生产进度"
)


def _classify_scene(message: str, lm_route: str) -> str:
    """路由判断：优先正则关键词，未命中时用 LLM 兜底判断。"""
    if _SHORTAGE_KEYWORDS.search(message):
        return "material-shortage"
    if _SCHEDULE_KEYWORDS.search(message):
        return "production-schedule"

    # 正则未命中，用 LLM 兜底判断是否属于缺料场景
    fallback = _ROUTE_TO_SCENE.get(lm_route)
    if fallback:
        return fallback

    # LLM 本轮已分类为 wms/mes 相关，但未被关键词命中 → 询问 LLM 一次
    try:
        _llm_scene_resp = ark.chat.completions.create(
            model=ARK_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "你是工厂 AI 系统的意图分类器。"
                        "判断用户问题是否与物料缺料/库存不足相关。"
                        "只回复 yes 或 no，不要说其他内容。"
                    ),
                },
                {"role": "user", "content": message},
            ],
            max_tokens=5,
        )
        answer = _llm_scene_resp.choices[0].message.content.strip().lower()
        if "yes" in answer:
            return "material-shortage"
    except Exception:
        pass

    return "general-query"


def _build_conclusion(scene: str, context_summary: str) -> dict | None:
    """构造结构化 conclusion，含 top_items 和 action_proposals。"""
    if scene != "material-shortage":
        return None

    # ── 从 ontology/events/overview 取汇总数字 ────────────────────────────────
    # 严格区分:接口可达且返 200 = ok,其余视作 error,避免静默退化为"今日暂无"
    overview: dict = {}
    overview_ok = False
    try:
        r_ov = _local_get("http://127.0.0.1:8082/ontology/events/overview", timeout=4)
        if r_ov.status_code == 200:
            overview = r_ov.json()
            overview_ok = True
    except Exception:
        overview_ok = False

    # ── 从 ontology/events 取 top 缺料事件 ────────────────────────────────────
    top_items = _fetch_shortage_top_items(3)

    # 上游不可达:返回明确 error,前端据此显示"数据源临时不可达"而非"今日无事"
    if not overview_ok and not top_items:
        return {
            "status": "error",
            "headline": "数据源临时不可达",
            "ai_suggestion": "ontology 服务可能未启动或响应超时,请稍后重试",
            "top_items": [],
            "action_proposals": [],
            "report": None,
        }

    total = overview.get("totalEvents", 0)
    high  = overview.get("highPriorityCount", 0)

    # ── headline ──────────────────────────────────────────────────────────────
    if total:
        headline = (
            f"今天 {total} 种物料缺口，P1 级 {high} 件影响本周在产工单交付"
        )
    elif top_items:
        headline = f"今天发现 {len(top_items)} 种物料缺口，需要优先处理"
    else:
        headline = "今日暂无高优先级缺料事件"

    # ── ai_suggestion ─────────────────────────────────────────────────────────
    if top_items:
        first = top_items[0]
        ai_suggestion = f"建议先处理 {first['part_name']}，缺口最大且供应商{'有货' if first['supplier_available'] else '暂无货，建议排查替代件'}"
    else:
        ai_suggestion = "暂无方案，建议查看缺料工作台了解详情"

    # ── action_proposals ─────────────────────────────────────────────────────
    action_proposals = []
    for i, it in enumerate(top_items):
        shortage = it["shortage_qty"] or 10
        qty = int(shortage) + 5
        # 优先用 ontology 真实 PO ID，保证与工作台状态共用同一个 key
        ontology_pid = _fetch_ontology_po_id(it["event_id"])
        pid = ontology_pid or f"PO-DRAFT-{it['event_id']}-{i:02d}"
        existing = _proposal_store.get(pid)
        status   = existing["status"] if existing else "pending_approval"

        if it["supplier_available"]:
            proposal = {
                "id": pid,
                "type": "issue_purchase_order",
                "category": "purchase_order",
                "target_role": "procurement",
                "description": f"向推荐供应商下单 {it['part_name']} {qty} 件",
                "part_name": it["part_name"],
                "quantity": qty,
                "supplier_name": "待系统推荐",
                "risk": "价格可能高于标准价，请确认授权范围",
                "requires_approval": True,
                "status": status,
                "target_event_id": it["event_id"],
            }
            category_hint = "purchase_order"
        else:
            # 替代件申请：状态机由 PLM/工艺员驱动，当前 mock 数据，schema 按真实接入预留
            proposal = {
                "id": pid,
                "type": "request_alternative_part",
                "category": "substitution_request",
                "target_role": "engineer",
                "description": f"{it['part_name']} 暂无现货供应商，发起替代件审批申请",
                "part_name": it["part_name"],
                "quantity": qty,
                "supplier_name": None,
                "risk": "无现货供应商，需工艺员确认替代件兼容性",
                "requires_approval": True,
                "status": status,
                "target_event_id": it["event_id"],
                "substitution": {
                    "from_part": {"name": it["part_name"]},
                    # to_part 由工艺员审批时填入；接入 PLM 后由 EDA/工艺规程库提供候选
                    "to_part": None,
                    # 兼容性报告：接入后由 EDA/CAD/电气仿真生成
                    "compatibility_report": None,
                },
            }
            category_hint = "substitution_request"

        action_proposals.append(proposal)
        if not existing:
            _ensure_proposal(pid, event_id=it["event_id"], part_name=it["part_name"], category=category_hint)

        # 把当前 tracking 状态带到 proposal（前端用于按推进步骤切换文案）
        # 接入真实业务后由各上游系统提供 tracking 状态
        store_entry = _proposal_store.get(pid)
        if store_entry and store_entry.get("tracking"):
            proposal["tracking"] = store_entry.get("tracking")

    # 5 段汇报框架（事实/分析/结论/方案/推荐理由）— 按领导评审方向 ① 解释性 + 汇报框架
    report = _build_report(overview, top_items, action_proposals)

    return {
        "status": "ok",
        "headline": headline,
        "top_items": top_items,
        "ai_suggestion": ai_suggestion,
        "action_proposals": action_proposals,
        "report": report,
    }


def _build_report(overview: dict, top_items: list, action_proposals: list) -> dict:
    """构造 5 段汇报框架。
    事实层：真数据（来自 ontology / WMS / MES）
    分析层：业务规则推导（接入 LLM 后由 LLM 润色文案）
    结论层 / 推荐理由：模板生成（接入 LLM 后由 LLM 重写为更人话的句子）
    接入 LLM 时只换 analysis_steps / conclusion_reason / recommendation_rationale 的文案部分，
    facts 永远确定性产生（防 LLM 幻觉编造事实数据，破坏互信）。
    """
    from datetime import datetime as _dt
    from datetime import timezone as _tz

    total = int(overview.get("totalEvents") or 0)
    high  = int(overview.get("highPriorityCount") or 0)
    pending = int(overview.get("pendingCount") or 0)

    # ── 事实层（确定性数据，永远不让 LLM 编） ────────────────────────────────
    facts = [
        {"label": "数据来源", "value": "WMS 库存监控 + MES 在产工单 + 供应商在册表"},
        {"label": "扫描时间", "value": _dt.now(_tz.utc).strftime("%Y-%m-%d %H:%M")},
        {"label": "影响事项", "value": f"{total} 件库存事件，其中 P1 级 {high} 件 / 待处理 {pending} 件"},
        {"label": "本次聚焦", "value": f"前 {len(top_items)} 件最紧迫缺料"},
    ]

    # ── 分析层（步骤 + 发现，规则推导） ──────────────────────────────────────
    no_supplier_count = sum(1 for it in top_items if not it.get("supplier_available"))
    has_supplier_count = len(top_items) - no_supplier_count
    biggest = top_items[0] if top_items else None

    analysis_steps = []
    analysis_steps.append({
        "step": "对照供应商在册表",
        "finding": (
            f"{len(top_items)} 件缺料中，{has_supplier_count} 件可补采，"
            f"{no_supplier_count} 件无在册供应商需走替代审批"
            if no_supplier_count else
            f"{len(top_items)} 件缺料均有在册供应商，可走采购流程"
        ),
    })
    analysis_steps.append({
        "step": "评估在途补货",
        "finding": "暂无在途补货可缓解（接入 InvenTree purchase_orders 后由真数据替换）",
    })
    if biggest:
        analysis_steps.append({
            "step": "排序紧迫度",
            "finding": (
                f"{biggest['part_name']} 缺口最大（{biggest.get('shortage_qty', '?')} 件），"
                f"优先级 {biggest.get('priority', 'P?')}"
            ),
        })

    # ── 结论层（核心判断 + 为什么） ──────────────────────────────────────────
    if no_supplier_count and has_supplier_count:
        conclusion_reason = (
            f"{len(top_items)} 件 P1 缺料中，{has_supplier_count} 件可立即下达采购、"
            f"{no_supplier_count} 件需提交工艺员审批替代件。"
            f"建议优先处理 {biggest['part_name']}，缺口最大且对在产工单影响最大。"
            if biggest else "建议按缺口和影响范围排序处置。"
        )
    elif no_supplier_count == len(top_items):
        conclusion_reason = (
            f"全部 {len(top_items)} 件缺料均无在册供应商，"
            f"需走替代件审批流程，建议同步通知工艺员。"
        )
    else:
        conclusion_reason = (
            f"{len(top_items)} 件 P1 缺料均可通过采购补货解决，"
            f"建议优先处理 {biggest['part_name']}，缺口最大。"
            if biggest else "建议按缺口和影响范围排序处置。"
        )

    # ── 推荐理由层（每个 proposal 的 rank 和 reason） ────────────────────────
    recommendation_rationale = []
    for i, p in enumerate(action_proposals):
        # 当前按 top_items 顺序排（缺口降序）— 接入 LLM 后由多维评分排序（成本/时效/风险）
        rank = i + 1
        if p.get("category") == "substitution_request":
            reason = "无在册供应商，建议优先提交工艺员审批以获得替代件"
        else:
            reason = (
                f"缺口最大且供应商有货，建议优先下达"
                if rank == 1 else
                f"次优先级，待主要缺料处置后跟进"
            )
        recommendation_rationale.append({
            "proposal_id": p.get("id"),
            "rank": rank,
            "reason": reason,
        })

    # ── 置信度 + 建议态度（规则化） ──────────────────────────────────────────
    # 接入真实业务后由数据完整度评估 + 历史决策反馈学习驱动
    confidence = "high" if top_items else "low"
    advice = "可执行" if top_items and biggest and biggest.get("supplier_available") else "建议观察"

    return {
        "facts": facts,
        "analysis_steps": analysis_steps,
        "conclusion_reason": conclusion_reason,
        "recommendation_rationale": recommendation_rationale,
        "confidence": confidence,
        "advice": advice,
    }


def _fetch_shortage_top_items(limit: int = 3) -> list:
    try:
        r = _local_get("http://127.0.0.1:8082/ontology/events",
                       params={"limit": limit, "sortBy": "priority"}, timeout=4)
        if r.status_code == 200:
            items = []
            for evt in r.json().get("items", [])[:limit]:
                # supplier_available 真实接入路径：ontology 应提供 has_supplier 字段
                # （由 WMS supplier_parts 表实时查询）。当前 ontology 暂未提供该字段，
                # fallback 到 businessImpactLevel + recommendedAction 文本推断。
                has_supplier_field = evt.get("hasSupplier")
                if has_supplier_field is not None:
                    supplier_available = bool(has_supplier_field)
                else:
                    rec_action = (evt.get("recommendedAction") or "") + (evt.get("actionDescription") or "")
                    needs_substitution = ("替代" in rec_action) or (evt.get("businessImpactLevel") == "critical")
                    supplier_available = not needs_substitution
                items.append({
                    "part_name": evt.get("affectedEntity", ""),
                    "shortage_qty": _parse_shortage_qty(evt.get("affectedScope", "")),
                    "priority": evt.get("priority", "P2"),
                    "event_id": evt.get("eventId", evt.get("id", "")),
                    "supplier_available": supplier_available,
                    "business_summary": evt.get("businessSummary", ""),
                })
            return items
    except Exception:
        pass
    return []


def _build_structured_result(scene: str) -> dict:
    """构造完整结构化结果：intent / sceneContext / agentAnalyses / actionProposals"""
    if scene != "material-shortage":
        return {}

    top_items = _fetch_shortage_top_items(5)

    # ── intent ────────────────────────────────────────────────────────────────
    intent = {
        "scene": "material-shortage",
        "role": "procurement_followup",
        "goal": "查看今日缺料风险并生成处理建议",
        "requiredOutputs": ["shortage_events", "impact_chain", "action_proposals"],
    }

    # ── sceneContext ──────────────────────────────────────────────────────────
    overview = {}
    try:
        r = _local_get("http://127.0.0.1:8082/ontology/events/overview", timeout=4)
        if r.status_code == 200:
            overview = r.json()
    except Exception:
        pass

    scene_context = {
        "overview": overview,
        "events": top_items,
        "topRisks": [
            {
                "eventId": it["event_id"],
                "partName": it["part_name"],
                "shortageQty": it["shortage_qty"],
                "priority": it["priority"],
                "risk": "影响在产工单及交付",
            }
            for it in top_items[:3]
        ],
    }

    # ── agentAnalyses ─────────────────────────────────────────────────────────
    agent_analyses = [
        {
            "agent": "ontology-agent",
            "label": "本体分析助手",
            "status": "done",
            "summary": f"已识别 {len(top_items)} 个缺料事件，影响链分析完成",
        },
        {
            "agent": "inventory-agent",
            "label": "库存分析助手",
            "status": "done",
            "summary": f"高优先级缺口 {len([i for i in top_items if i['priority'] == 'P1'])} 件，已确认供应商信息",
        },
        {
            "agent": "procurement-agent",
            "label": "采购跟单助手",
            "status": "done",
            "summary": f"已生成 {min(len(top_items), 3)} 条待确认处理草案",
        },
    ]

    # ── actionProposals ───────────────────────────────────────────────────────
    proposals = []
    for i, it in enumerate(top_items[:3]):
        ontology_pid = _fetch_ontology_po_id(it["event_id"])
        pid = ontology_pid or f"proposal_{it['event_id']}_{i}"
        # 复用内存里已有状态（刷新后不重置已拍板的）
        existing = _proposal_store.get(pid)
        status = existing["status"] if existing else "pending_approval"
        shortage = it["shortage_qty"] or 10
        qty = int(shortage) + 5
        proposals.append({
            "id": pid,
            "title": f"优先补采 {it['part_name']}",
            "type": "create_purchase_draft",
            "targetEventId": it["event_id"],
            "description": f"为受影响工单补采关键缺料物料，建议数量 {qty} 件",
            "reason": it.get("business_summary") or f"当前库存低于需求，缺口 {shortage} 件",
            "risk": "若不处理，相关高优先级工单可能延期交付",
            "params": {
                "partName": it["part_name"],
                "quantity": qty,
                "supplier": "待系统推荐",
            },
            "requiresApproval": True,
            "status": status,
        })
        # 初次写入内存
        if not existing:
            _ensure_proposal(pid, event_id=it["event_id"], part_name=it["part_name"])

    return {
        "intent": intent,
        "sceneContext": scene_context,
        "agentAnalyses": agent_analyses,
        "actionProposals": proposals,
    }


def _parse_shortage_qty(scope: str) -> float | None:
    import re as _re
    m = _re.search(r"缺口\s*([\d.]+)", scope)
    return float(m.group(1)) if m else None


def _fetch_ontology_po_id(event_id: str) -> str | None:
    """查 ontology draft-po 端点，返回真实 PO ID；查不到返回 None。"""
    try:
        r = _local_get(f"http://127.0.0.1:8082/ontology/events/{event_id}/draft-po", timeout=3)
        if r.status_code == 200:
            pos = r.json().get("draft_pos", [])
            if pos:
                return pos[0].get("id")
    except Exception:
        pass
    return None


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
    for proposal_id in list(_proposal_store.keys()):
        _ensure_proposal(proposal_id)
        _sync_proposal_tracking(proposal_id)
    _rebuild_receipts_from_proposals()
    _save_proposals()
    for ev in _event_registry:
        _start_poller(ev)
    for proposal_id, entry in _proposal_store.items():
        if entry.get("status") == "mock_executed":
            _schedule_proposal_tracking(proposal_id)
    print(f"Orchestrator started. {len(_event_registry)} events loaded.")


if __name__ == "__main__":
    import uvicorn
    # 启动时算一次 patterns,确保飞轮第二层有兜底数据
    try:
        _consolidate_patterns()
    except Exception:
        pass
    uvicorn.run(app, host="0.0.0.0", port=8083)

