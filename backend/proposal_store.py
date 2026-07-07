"""
proposal_store — Proposal state, step lists, and read routes.

Owns:
  - Global in-memory stores (_proposal_store, _proposal_tracking_tasks, _approved_receipts)
  - Workflow step lists and registry
  - Persistence helpers (_load_json_dict, _save_proposals)
  - Tracking structure helpers (_make_tracking, _normalize_tracking)
  - Receipt helpers (_append_receipt, _rebuild_receipts_from_proposals)
  - Read-only routes: GET /orchestrator/proposals, /orchestrator/proposals/{id}, /orchestrator/receipts

Does NOT own:
  - _ensure_proposal (calls _recommend_resolution — stays in orchestrator)
  - _complete_tracking_step / _sync_proposal_tracking / _run_proposal_tracking (call _emit_scenario_knowledge)
  - _schedule_proposal_tracking (calls asyncio.create_task over _run_proposal_tracking)
"""

import asyncio
import json
import os
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from fastapi import APIRouter, HTTPException

if TYPE_CHECKING:
    pass

# ── File paths ─────────────────────────────────────────────────────────────────

PROPOSALS_FILE = os.path.join(os.path.dirname(__file__), "proposals.json")

# 知会记录留存天数（可配置，默认 30）。超过此天数的 notified 条目在巡检收尾时清理。
NOTIFIED_RETENTION_DAYS = 30

# ── In-memory stores ───────────────────────────────────────────────────────────

_proposal_store: dict[str, dict] = {}
_proposal_tracking_tasks: dict[str, asyncio.Task] = {}
_approved_receipts: list[dict] = []

# ── Workflow step lists ────────────────────────────────────────────────────────

_TRACKING_STEPS: list[dict[str, object]] = [
    {"key": "mock_executed",      "label": "已下单",       "offset_seconds": 0},
    {"key": "supplier_confirmed", "label": "供应商确认",   "offset_seconds": 8},
    {"key": "in_transit",         "label": "在途",          "offset_seconds": 23},
    {"key": "delivered",          "label": "到货",          "offset_seconds": 45},
]

_SUBSTITUTION_STEPS: list[dict[str, object]] = [
    {"key": "mock_executed",           "label": "申请已提交工艺员",          "offset_seconds": 0},
    {"key": "compatibility_check",     "label": "兼容性分析完成",            "offset_seconds": 6},
    {"key": "engineering_approved",    "label": "工艺员批准",                "offset_seconds": 18},
    {"key": "wms_substitution_active", "label": "WMS 替代件已启用",          "offset_seconds": 30},
    {"key": "event_resolved",          "label": "缺口已通过替代件解决",      "offset_seconds": 40},
]

_EARLY_PURCHASE_STEPS: list[dict[str, object]] = [
    {"key": "mock_executed",      "label": "提前采购单已发",              "offset_seconds": 0},
    {"key": "supplier_confirmed", "label": "供应商加急确认",              "offset_seconds": 6},
    {"key": "in_transit",         "label": "在途",                        "offset_seconds": 18},
    {"key": "delivered",          "label": "到货,工单齐套率已恢复",       "offset_seconds": 36},
]

_PROCESS_REVISION_STEPS: list[dict[str, object]] = [
    {"key": "mock_executed",        "label": "工艺员已批准,经验进入规程审定流程", "offset_seconds": 0},
    {"key": "route_v2_published",   "label": "工艺规程 v2 已发布(APS 写回)",     "offset_seconds": 0},
    {"key": "recommend_updated",    "label": "系统推荐已基于新规程更新",          "offset_seconds": 0},
]

_PO_EXPEDITE_STEPS: list[dict[str, object]] = [
    {"key": "mock_executed",          "label": "已发催单函给供应商",     "offset_seconds": 0},
    {"key": "supplier_acknowledged",  "label": "供应商已确认加急",       "offset_seconds": 10},
    {"key": "in_transit",             "label": "在途加急运输",            "offset_seconds": 25},
    {"key": "delivered",              "label": "到货,逾期已闭环",        "offset_seconds": 45},
]

_PO_CONFIRM_STEPS: list[dict[str, object]] = [
    {"key": "mock_executed",          "label": "已向供应商发确认函",           "offset_seconds": 0},
    {"key": "supplier_acknowledged",  "label": "供应商已回复发货状态",         "offset_seconds": 10},
    {"key": "in_transit",             "label": "确认在途、按期推进",           "offset_seconds": 25},
    {"key": "delivered",              "label": "到货,风险已排除",             "offset_seconds": 45},
]

_PERMISSION_RENEWAL_STEPS: list[dict[str, object]] = [
    {"key": "mock_executed",           "label": "权限续期提醒已发送",    "offset_seconds": 0},
    {"key": "supervisor_acknowledged", "label": "监督员已确认续期需求",  "offset_seconds": 10},
    {"key": "in_transit",              "label": "园区系统续期中",         "offset_seconds": 25},
    {"key": "delivered",               "label": "权限已续期,提醒已闭环", "offset_seconds": 45},
]

_WORKFLOW_REGISTRY: dict[str, list[dict[str, object]]] = {
    "purchase_order":       _TRACKING_STEPS,
    "substitution_request": _SUBSTITUTION_STEPS,
    "early_purchase":       _EARLY_PURCHASE_STEPS,
    "process_revision":     _PROCESS_REVISION_STEPS,
    "po_expedite":          _PO_EXPEDITE_STEPS,
    "po_at_risk":           _PO_CONFIRM_STEPS,
    "permission_expire":    _PERMISSION_RENEWAL_STEPS,
}


_PO_EXPEDITE_FUTURE_STEPS: list[dict[str, object]] = [
    {"key": "supplier_acknowledged",  "label": "供应商已确认加急",       "offset_seconds": 10},
    {"key": "in_transit",             "label": "在途加急运输",            "offset_seconds": 25},
    {"key": "delivered",              "label": "到货,逾期已闭环",        "offset_seconds": 45},
]

_po_expedite_all_steps_cache: list[dict[str, object]] | None = None


# ── Shared: derive tracking steps from a flow JSON ──

_flow_steps_cache: dict[str, list[dict[str, object]]] = {}


def _derive_steps_from_flow(category: str, workflow_id: str) -> list[dict[str, object]]:
    """Generic: derive tracking steps from a flow JSON. Cached per category."""
    if category in _flow_steps_cache:
        return _flow_steps_cache[category]
    import json
    from pathlib import Path
    flow_path = Path(__file__).parent / "workflow_engine" / "flows" / f"{workflow_id.split('_v')[0]}.json"
    try:
        flow = json.loads(flow_path.read_text(encoding="utf-8"))
        steps: list[dict[str, object]] = [
            {"key": n["id"], "label": n.get("name", n["id"]), "offset_seconds": 0}
            for n in flow["nodes"]
            if n["type"] not in ("start", "end")
        ]
        _flow_steps_cache[category] = steps
        return steps
    except Exception:
        return _TRACKING_STEPS  # fallback


def _po_expedite_all_steps() -> list[dict[str, object]]:
    """Derive po_expedite steps from flow JSON (single source of truth). Cached."""
    global _po_expedite_all_steps_cache
    if _po_expedite_all_steps_cache is not None:
        return _po_expedite_all_steps_cache
    # Include future steps for po_expedite
    steps = _derive_steps_from_flow("po_expedite", "po_expedite_v1")
    _po_expedite_all_steps_cache = steps + _PO_EXPEDITE_FUTURE_STEPS
    return _po_expedite_all_steps_cache


def _workflow_for(category: str | None) -> list[dict[str, object]]:
    # Engine-driven categories: derive steps from flow JSON via category_meta + workflow_bindings.
    # po_expedite is the only special case — it appends future tracking steps
    # (supplier_acknowledged / in_transit / delivered) after engine steps.
    if category:
        from category_meta import resolve_category_meta
        wf_id = resolve_category_meta(category).get("workflow_id")
        if wf_id:
            if category == "po_expedite":
                return _po_expedite_all_steps()
            return _derive_steps_from_flow(category, wf_id)
    return _WORKFLOW_REGISTRY.get(category or "", _TRACKING_STEPS)


# ── Persistence ────────────────────────────────────────────────────────────────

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


# ── Tracking structure helpers ─────────────────────────────────────────────────

def _make_tracking(approved_at: str, category: str | None = None) -> dict:
    workflow = _workflow_for(category)
    first_key = str(workflow[0]["key"]) if workflow else "mock_executed"
    steps = [
        {
            "key": str(step["key"]),
            "label": str(step["label"]),
            "completed_at": approved_at if step["key"] == first_key else None,
        }
        for step in workflow
    ]
    return {
        "current_step": first_key,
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
    first_key = str(workflow[0]["key"]) if workflow else "mock_executed"
    steps = []
    for step in workflow:
        key = str(step["key"])
        prev = existing_steps.get(key, {})
        completed_at = prev.get("completed_at")
        if key == first_key and not completed_at:
            completed_at = approved_at
        steps.append({
            "key": key,
            "label": str(step["label"]),
            "completed_at": completed_at,
        })

    current_step = str(base.get("current_step") or first_key)
    if current_step not in {str(step["key"]) for step in workflow}:
        current_step = first_key

    return {
        "current_step": current_step,
        "steps": steps,
    }


# ── Receipt helpers ────────────────────────────────────────────────────────────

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


# ── Time helpers ──────────────────────────────────────────────────────────────

def _to_zulu(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ── Notification read-state ─────────────────────────────────────────────────────

def mark_notification_read(proposal_id: str) -> bool:
    """将一条知会（status=notified）标记为已读并持久化。

    已读态只对知会档有意义：仅 status==notified 生效，其余（未知 id / 决策卡等）
    返回 False 不改动。重复调用幂等——首次 read_at 不被覆盖。
    """
    entry = _proposal_store.get(proposal_id)
    if entry is None or entry.get("status") != "notified":
        return False
    if not entry.get("read"):
        entry["read"] = True
        entry["read_at"] = _now()
        _save_proposals()
    return True


# ── Read-only routes ───────────────────────────────────────────────────────────

router = APIRouter()


@router.get("/orchestrator/proposals")
def list_proposals():
    return {"proposals": [{"id": k, **v} for k, v in _proposal_store.items()]}


@router.get("/orchestrator/proposals/{proposal_id}")
def get_proposal(proposal_id: str):
    if proposal_id not in _proposal_store:
        raise HTTPException(404, f"Proposal {proposal_id} not found")
    return {"id": proposal_id, **_proposal_store[proposal_id]}


@router.get("/orchestrator/notifications")
def list_notifications(role: str = ""):
    """返回所有知会（status=notified）记录，按 scanned_at 倒序。

    可选用 role 参数过滤（匹配 agentRole）。
    """
    items = []
    for pid, entry in _proposal_store.items():
        if entry.get("status") != "notified":
            continue
        if role and role != "admin" and entry.get("agentRole", "") != role:
            continue
        # 从 *_context 中取 scanned_at
        scanned_at = entry.get("scanned_at", "")
        if not scanned_at:
            for key in entry:
                if key.endswith("_context") and isinstance(entry[key], dict):
                    scanned_at = entry[key].get("scanned_at", "")
                    if scanned_at:
                        break
        part_name = entry.get("partName", "")
        rec_path = entry.get("recommendation", {}).get("path", "")
        title = part_name or entry.get("category", "") or entry.get("eventId", "") or "知会"
        items.append({
            "id": pid,
            "eventId": entry.get("eventId", ""),
            "partName": part_name,
            "category": entry.get("category", ""),
            "agentRole": entry.get("agentRole", ""),
            "scanned_at": scanned_at,
            "recommendation": rec_path,
            "title": title,
            "body": rec_path,
            "read": bool(entry.get("read", False)),
        })
    items.sort(key=lambda x: x.get("scanned_at", ""), reverse=True)
    unread_count = sum(1 for it in items if not it["read"])
    return {"notifications": items, "unread_count": unread_count}


@router.post("/orchestrator/notifications/mark-read")
def mark_notification_read_route(payload: dict):
    """将一条知会标记为已读。body: {"id": "<proposal_id>"}。

    未知 id / 非 notified 记录返回 ok=False，不抛错——已读态只对知会档有意义。
    """
    pid = payload.get("id", "")
    ok = mark_notification_read(pid)
    return {"ok": ok, "id": pid}


@router.get("/orchestrator/receipts")
def list_receipts():
    """最新回执列表，供首页时间轴增量读取。"""
    return {"receipts": list(_approved_receipts[-20:])}
