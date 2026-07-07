"""proposal_action 处置文案契约测试（SDD P0，2026-06-23）。

锁的是 orchestrator.proposal_action 按 category 分支产出的
message / receipt.agentLabel / receipt.action 文案。这些字符串直接进时间轴
和回执卡，改一个字用户就看得见 —— 故冻成契约，重构消费层时红灯提醒。

当前 4 类 category 的分支（orchestrator.py L1457-1522）：
  - substitution_request → 工艺助手 / 替代件文案
  - po_expedite         → 采购助手 / 催单文案（带 supplier/po_ref 插值）
  - po_at_risk          → 采购助手 / 发货确认文案
  - else（含 permission_expire）→ 采购助手 / 采购补货兜底文案 ★

★ permission_expire 当前掉进 else 分支，吐「采购草案已确认」文案 —— 这是
901 线消费层未抽象的已知缺口（任务书 P0.5 重构目标）。本测试用 xfail 锚定
「现状是错的、重构后应改」，重构落地时去掉 xfail 转正向断言。

隔离：monkeypatch _save_proposals / _schedule_proposal_tracking 为 no-op，
避免落盘与遗留 asyncio 后台任务；直接 seed _proposal_store 绕开网络。
"""
from __future__ import annotations

import pytest

import orchestrator as orch


@pytest.fixture(autouse=True)
def _isolate(monkeypatch):
    """切断落盘与后台 tracking 任务，让 proposal_action 成为纯函数。"""
    import proposal_action as pa
    monkeypatch.setattr(pa, "_save_proposals", lambda *a, **k: None)
    monkeypatch.setattr(orch, "_schedule_proposal_tracking", lambda *a, **k: None)
    monkeypatch.setattr(orch, "_complete_tracking_step", lambda *a, **k: None)
    monkeypatch.setattr(pa, "_append_receipt", lambda *a, **k: None)


def _seed(pid: str, category: str, extra: dict | None = None):
    entry = {
        "status": "pending_approval",
        "eventId": "EVT-TEST",
        "partName": "测试物料",
        "category": category,
        "recommendation": {"path": "x", "summary": "y"},
    }
    if extra:
        entry.update(extra)
    orch._proposal_store[pid] = entry


async def _act(pid: str, action: str) -> dict:
    return await orch.proposal_action(
        orch.ProposalActionRequest(proposal_id=pid, action=action)
    )


async def test_substitution_approve_message():
    """substitution_request 批准：工艺助手 + 替代件提交文案。"""
    _seed("PROP-SUB", "substitution_request")
    out = await _act("PROP-SUB", "approve")
    assert out["message"] == "替代件申请已提交工艺员审批"
    assert out["receipt"]["agentLabel"] == "工艺助手"
    assert "替代件申请" in out["receipt"]["action"]


async def test_po_expedite_approve_message():
    """po_expedite 批准：采购助手 + 催单文案，supplier/po_ref 插值。"""
    _seed("PROP-EXP", "po_expedite", {
        "po_overdue_context": {
            "po_id": "PO-2026-0418",
            "po_reference": "PO-2026-0418",
            "supplier_name": "成都航发",
        },
    })
    out = await _act("PROP-EXP", "approve")
    assert out["message"] == "催单函已发出,成都航发 已收到加急要求"
    assert out["receipt"]["agentLabel"] == "采购助手"
    assert "成都航发" in out["receipt"]["action"]
    assert "PO-2026-0418" in out["receipt"]["action"]


async def test_po_at_risk_approve_message():
    """po_at_risk 批准：采购助手 + 发货确认文案。"""
    _seed("PROP-RISK", "po_at_risk", {
        "po_at_risk_context": {
            "po_id": "PO-2026-0500",
            "po_reference": "PO-2026-0500",
            "supplier_name": "西安精工",
        },
    })
    out = await _act("PROP-RISK", "approve")
    assert out["message"] == "已向 西安精工 确认 PO-2026-0500 发货状态"
    assert out["receipt"]["agentLabel"] == "采购助手"
    assert "西安精工" in out["receipt"]["action"]


async def test_reject_message_generic():
    """否决：统一兜底文案（与 category 无关，substitution 除外）。"""
    _seed("PROP-EXP-R", "po_expedite", {
        "po_overdue_context": {"po_id": "PO-X", "po_reference": "PO-X", "supplier_name": "供应商"},
    })
    out = await _act("PROP-EXP-R", "reject")
    assert out["status"] == "rejected"
    assert out["message"] == "已暂缓催单"


async def test_permission_expire_has_dedicated_message():
    """permission_expire 批准：有专属续期文案 + 安全助手标签（P0.5 消费层抽象后转正）。"""
    _seed("PROP-901", "permission_expire", {
        "agentRole": "workshop_supervisor",
        "permission_expire_context": {
            "permission_id": "access_permission:PERM-901-001",
            "person_name": "李明",
            "remaining_days": 5,
        },
    })
    out = await _act("PROP-901", "approve")
    assert "采购" not in out["message"], "901 不该吐采购文案"
    assert out["receipt"]["agentLabel"] == "安全助手", "901 应是安全助手"
    assert "李明" in out["message"], "应包含申请人姓名"


async def test_process_upgrade_approve_message():
    """process_revision 批准：工艺助手 + 升版处置文案。"""
    _seed("PROP-UPG", "process_revision", {
        "process_revision_context": {
            "route_id": "ROUTE-FLY-CTRL-V1",
            "route_name": "飞控板 V1 工艺路线",
            "new_version": "v2.0",
            "mo_count": 3,
            "completeness": 30,
        },
    })
    out = await _act("PROP-UPG", "approve")
    assert out["status"] == "mock_executed", \
        f"对外状态仍为 mock_executed, 得到 {out['status']}"
    assert out["receipt"]["agentLabel"] == "工艺助手", \
        f"agentLabel 应为工艺助手, 得到 {out['receipt']['agentLabel']}"
    assert "升版" in out["message"], \
        f"message 应包含升版, 得到 {out['message']}"
    assert "飞控板 V1 工艺路线" in out["receipt"]["action"], \
        f"receipt action 应包含路线名, 得到 {out['receipt']['action']}"
    assert "v2.0" in out["receipt"]["action"], \
        f"receipt action 应包含新版本号, 得到 {out['receipt']['action']}"


async def test_process_upgrade_missing_completeness_still_returns():
    """缺失 completeness → 引擎不走错分支，流程仍正常返回。"""
    _seed("PROP-UPG-MISS", "process_revision", {
        "process_revision_context": {
            "route_id": "ROUTE-FLY-CTRL-V1",
            "route_name": "飞控板 V1 工艺路线",
            "new_version": "v2.0",
            "mo_count": 3,
            # completeness 缺失 — 不应被默认成 0 误走 notify_wait
        },
    })
    out = await _act("PROP-UPG-MISS", "approve")
    # 引擎不崩溃、不抛异常
    assert out["status"] == "mock_executed"
    assert out["receipt"]["agentLabel"] == "工艺助手"
