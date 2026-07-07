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

from category_meta import CATEGORY_META, resolve_category_meta
from workflow_bindings import load_bindings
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

    # 档位准入：notified（只知会，不进决策队列）和 log_only（仅记录，本不该有 proposal）
    # 不允许 approve/reject。pending_approval 及可重复处置的态原样放行。
    current_status = entry.get("status")
    if current_status == "notified":
        raise HTTPException(409, "该记录为知会消息，不参与审批")
    if current_status == "log_only":
        raise HTTPException(409, "该记录为仅记录，不参与审批")

    if action == "approve":
        approved_at = entry.get("approved_at") or _to_zulu(datetime.now(timezone.utc))
        category = entry.get("category")
        _cat_meta = resolve_category_meta(category)
        is_engine_category = bool(_cat_meta.get("workflow_id"))

        entry["status"] = "mock_executed"
        entry["approved_at"] = approved_at
        entry["tracking"] = _normalize_tracking(entry.get("tracking"), approved_at, category) or _make_tracking(approved_at, category)

        # Legacy scheduler: only for non-engine categories.
        # Engine-driven categories handle step completion via WorkflowEngine.run().
        if not is_engine_category:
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
    agent_role = "procurement"
    receipt_action = f"正在跟进 {entry_now.get('partName', '物料')} 补货" if action == "approve" else "方案已否决"

    # P4: 改为 resolve_category_meta，disposition_meta.json 的字符串模板
    # 已由 G2a 编译为 callable，对已知/未知 category 统一调用。
    _meta = resolve_category_meta(cat_now)
    if _meta:
        _ctx = entry_now.get(_meta.get("ctx_key") or "") or {}
        if _meta.get("agent_label"):
            agent_label = _meta["agent_label"]
        if _meta.get("agent_role"):
            agent_role = _meta.get("agent_role", "procurement")
        if action == "approve":
            if _meta.get("approve_message"):
                message = _meta["approve_message"](_ctx, entry_now)
            if _meta.get("approve_receipt"):
                receipt_action = _meta["approve_receipt"](_ctx, entry_now)
            # M1: 通用 overlay 执行器（读 disposition_meta.json 配置）
            from category_meta import _execute_post_approve_effect
            _execute_post_approve_effect(_ctx, approved_at, cat_now)

            # ── 引擎执行：workflow_id 来自 resolve（已含 L2 flow 文件存在检查）──
            workflow_id = _meta.get("workflow_id")
            if workflow_id:
                from workflow_engine.engine import WorkflowEngine
                from workflow_engine.store import WorkflowStore
                eng = WorkflowEngine(store=WorkflowStore())
                wf_result = eng.run(workflow_id, {"proposal_id": pid, **_ctx})
                if wf_result.get("status") == "completed":
                    engine_keys = {s["node_id"] for s in wf_result["steps"]
                                   if s["node_type"] not in ("start", "end") and s["status"] == "completed"}
                    if engine_keys:
                        tracking = entry.get("tracking", {})
                        steps = tracking.get("steps", [])
                        now_ts = _to_zulu(datetime.now(timezone.utc))
                        last_key = None
                        for s in steps:
                            if s.get("key") in engine_keys:
                                s["completed_at"] = now_ts
                                last_key = s["key"]
                        if last_key:
                            tracking["current_step"] = last_key
                        entry["tracking"] = tracking
                        _save_proposals()
                        # ── 为引擎完成的步骤创建回执，让首页时间轴可读 ──
                        _append_receipt({
                            "proposal_id": pid,
                            "event_id": entry.get("eventId", ""),
                            "category": entry.get("category", "purchase_order"),
                            "status": "mock_executed",
                            "part_name": entry.get("partName", "该物料"),
                            "timestamp": approved_at,
                        })
                        for s in steps:
                            if s.get("key") in engine_keys:
                                _append_receipt({
                                    "proposal_id": pid,
                                    "event_id": entry.get("eventId", ""),
                                    "category": entry.get("category", "purchase_order"),
                                    "status": "tracking_progress",
                                    "tracking_step": s.get("key"),
                                    "tracking_label": s.get("label", s.get("key")),
                                    "part_name": entry.get("partName", "该物料"),
                                    "timestamp": s.get("completed_at", now_ts),
                                })
                # ── D2: 引擎执行报告落盘（断层 6 修复）──
                # 只存 node_details 必要字段（入参/出参摘要/耗时/状态），不存全量中间态。
                receipt = wf_result.get("receipt")
                if receipt:
                    entry["execution_receipt"] = receipt
                    _save_proposals()
        else:
            if _meta.get("reject_message"):
                message = _meta["reject_message"](_ctx, entry_now)
            if _meta.get("reject_receipt"):
                receipt_action = _meta["reject_receipt"](_ctx, entry_now)

    return {
        "proposal_id": pid,
        "status": new_status,
        "message": message,
        "receipt": {
            "agentLabel": agent_label,
            "agentRole": agent_role,
            "action": receipt_action,
            "trigger": f"你确认了处理建议 {pid}" if action == "approve" else f"你否决了处理建议 {pid}",
            "timestamp": _now(),
        },
    }
