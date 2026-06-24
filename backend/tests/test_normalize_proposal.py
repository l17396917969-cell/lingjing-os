"""_ensure_proposal 白名单透传契约测试（SDD P0，2026-06-23）。

锁的是 orchestrator._ensure_proposal 的「字段白名单」行为：
proposal entry 里的 *_context 等业务上下文字段，只有在白名单内（见
orchestrator.py L317-333）才会透传到归一化结果，白名单外的字段被丢弃。

这是「接口静默吞字段」类 bug 的回归网（见记忆 lingjing-orchestrator-context-whitelist）：
新增 *_context 字段忘了加白名单 → 接口悄悄吞掉 → 决策卡缺数据。
本测试把当前白名单冻成契约，少一条就红灯。

注意：_ensure_proposal 读模块级 _proposal_store。这里直接 seed store，
并显式传 event_id / part_name + 在 entry 里塞 recommendation，
绕开 _resolve_proposal_meta / _recommend_resolution 的 8082 网络调用。
"""
from __future__ import annotations

import orchestrator as orch

# 当前白名单（orchestrator._ensure_proposal L304-333 逐条对应）。
# 改引擎时这个集合应同步变化，否则测试红灯提醒「白名单漂移」。
WHITELISTED_CONTEXT_FIELDS = {
    "rejection_context",
    "completeness_context",
    "process_revision_context",
    "warn_context",
    "po_overdue_context",
    "po_at_risk_context",
    "permission_expire_context",
    "approval_context",
}


def _seed(proposal_id: str, extra: dict) -> dict:
    """往 _proposal_store 塞一个最小可用 entry + extra 字段。

    recommendation 预置 → 跳过 _recommend_resolution；
    eventId/partName 预置 → 跳过 _resolve_proposal_meta。两者都不碰网络。
    """
    entry = {
        "status": "pending_approval",
        "eventId": "EVT-TEST-901",
        "partName": "测试物料",
        "category": "permission_expire",
        "recommendation": {"path": "permission_renew", "summary": "续期"},
    }
    entry.update(extra)
    orch._proposal_store[proposal_id] = entry
    return entry


def test_whitelisted_context_passes_through():
    """白名单内的 *_context 字段必须原样透传。"""
    pid = "PROP-WL-PASS"
    payload = {"permission_id": "access_permission:PERM-901-001", "remaining_days": 5}
    _seed(pid, {"permission_expire_context": payload})

    out = orch._ensure_proposal(pid, event_id="EVT-TEST-901", part_name="测试物料")

    assert "permission_expire_context" in out, "白名单字段被吞"
    assert out["permission_expire_context"] == payload, "透传后内容被改"


def test_non_whitelisted_field_is_dropped():
    """白名单外的业务字段必须被丢弃（防止脏字段悄悄流到前端）。"""
    pid = "PROP-WL-DROP"
    _seed(pid, {"some_unknown_context": {"x": 1}, "rogue_field": "should vanish"})

    out = orch._ensure_proposal(pid, event_id="EVT-TEST-901", part_name="测试物料")

    assert "some_unknown_context" not in out, "白名单外字段不该透传"
    assert "rogue_field" not in out, "白名单外字段不该透传"


def test_whitelist_is_frozen():
    """白名单契约冻结：逐个字段验证透传行为，集合变动时本测试红灯。

    给每个白名单字段塞一个哨兵值，断言全部透传。若某条从 _ensure_proposal
    删除（漏维护），对应断言失败，指明是哪条丢了。
    """
    pid = "PROP-WL-FROZEN"
    sentinels = {f: {"_sentinel": f} for f in WHITELISTED_CONTEXT_FIELDS}
    _seed(pid, sentinels)

    out = orch._ensure_proposal(pid, event_id="EVT-TEST-901", part_name="测试物料")

    for field in WHITELISTED_CONTEXT_FIELDS:
        assert field in out, f"白名单字段 {field} 未透传（白名单漂移？）"
        assert out[field] == {"_sentinel": field}, f"{field} 透传内容被篡改"


def test_core_keys_always_present():
    """归一化结果恒含核心键，与白名单无关。"""
    pid = "PROP-WL-CORE"
    _seed(pid, {})

    out = orch._ensure_proposal(pid, event_id="EVT-TEST-901", part_name="测试物料")

    for key in ("status", "eventId", "partName", "category", "recommendation", "tracking"):
        assert key in out, f"核心键 {key} 缺失"
