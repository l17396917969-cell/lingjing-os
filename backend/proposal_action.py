"""
proposal_action — Proposal approve/reject route.

Owns:
  - POST /orchestrator/proposals/action
  - ProposalActionRequest model

Depends on:
  - proposal_store: state, _proposal_store, _proposal_tracking_tasks, _append_receipt,
    _save_proposals, _normalize_tracking, _make_tracking, _to_zulu, _now
  - category_meta: CATEGORY_META
  - orchestrator (lazy import inside route to avoid circular): _ensure_proposal,
    _complete_tracking_step, _schedule_proposal_tracking
"""

from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from category_meta import CATEGORY_META
from proposal_store import (
    _proposal_store,
    _proposal_tracking_tasks,
    _append_receipt,
    _save_proposals,
    _normalize_tracking,
    _make_tracking,
    _to_zulu,
    _now,
)

router = APIRouter()


class ProposalActionRequest(BaseModel):
    proposal_id: str
    action: str  # "approve" | "reject"


@router.post("/orchestrator/proposals/action")
async def proposal_action(req: ProposalActionRequest):
    import orchestrator as _orch  # lazy: avoids circular at import time

    pid = req.proposal_id
    action = req.action.lower()
    if action not in ("approve", "reject"):
        raise HTTPException(400, "action must be approve or reject")

    entry = _orch._ensure_proposal(pid)

    if action == "approve":
        approved_at = entry.get("approved_at") or _to_zulu(datetime.now(timezone.utc))
        entry["status"] = "mock_executed"
        entry["approved_at"] = approved_at
        category = entry.get("category")
        entry["tracking"] = _normalize_tracking(entry.get("tracking"), approved_at, category) or _make_tracking(approved_at, category)
        _orch._complete_tracking_step(pid, "mock_executed", approved_at)
        _orch._schedule_proposal_tracking(pid)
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

    cat_now = _proposal_store[pid].get("category")
    entry_now = _proposal_store[pid]

    # 默认值（兜底 else 分支用）
    message = "已处理" if action == "approve" else "已否决"
    agent_label = "采购助手"
    receipt_action = f"正在跟进 {entry_now.get('partName', '物料')} 补货" if action == "approve" else "方案已否决"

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
