"""_ensure_proposal *_context 透传契约测试。

新机制（375a158 之后）：所有以 `_context` 结尾的字段自动透传，无需手动加白名单。
非 `_context` 结尾的字段仍被丢弃（防脏字段流到前端）。

本测试锁定两条契约：
  1. 任何 *_context 字段原样透传（新场景自动覆盖，无漂移风险）
  2. 非 _context 字段被丢弃（保留旧防护）

注意：_ensure_proposal 读模块级 _proposal_store。这里直接 seed store，
并显式传 event_id / part_name + 在 entry 里塞 recommendation，
绕开 _resolve_proposal_meta / _recommend_resolution 的 8082 网络调用。
"""
from __future__ import annotations

import orchestrator as orch

# 已知 *_context 字段（用于 test_known_context_fields_pass_through）。
# 新增场景时在此追加——红灯提醒「场景 context 没覆盖到」。
KNOWN_CONTEXT_FIELDS = {
    "rejection_context",
    "completeness_context",
    "process_revision_context",
    "warn_context",
    "po_overdue_context",
    "po_at_risk_context",
    "permission_expire_context",
    "approval_context",
    "equipment_calibration_context",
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


def test_any_context_suffix_passes_through():
    """以 _context 结尾的字段，无论是否在已知集合里，都应透传（suffix 机制）。"""
    pid = "PROP-CTX-SUFFIX"
    payload = {"x": 1}
    _seed(pid, {"some_future_scene_context": payload})

    out = orch._ensure_proposal(pid, event_id="EVT-TEST-901", part_name="测试物料")

    assert "some_future_scene_context" in out, "*_context 字段未透传"
    assert out["some_future_scene_context"] == payload


def test_non_context_field_is_dropped():
    """非 _context 结尾的字段必须被丢弃（防脏字段流前端）。"""
    pid = "PROP-ROGUE"
    _seed(pid, {"rogue_field": "should vanish", "also_bad": 999})

    out = orch._ensure_proposal(pid, event_id="EVT-TEST-901", part_name="测试物料")

    assert "rogue_field" not in out
    assert "also_bad" not in out


def test_known_context_fields_pass_through():
    """已知 *_context 字段全部透传，集合变动时本测试红灯（场景覆盖检查）。"""
    pid = "PROP-KNOWN-CTX"
    sentinels = {f: {"_sentinel": f} for f in KNOWN_CONTEXT_FIELDS}
    _seed(pid, sentinels)

    out = orch._ensure_proposal(pid, event_id="EVT-TEST-901", part_name="测试物料")

    for field in KNOWN_CONTEXT_FIELDS:
        assert field in out, f"{field} 未透传"
        assert out[field] == {"_sentinel": field}, f"{field} 内容被篡改"


def test_core_keys_always_present():
    """归一化结果恒含核心键，与 context 机制无关。"""
    pid = "PROP-CORE-KEYS"
    _seed(pid, {})

    out = orch._ensure_proposal(pid, event_id="EVT-TEST-901", part_name="测试物料")

    for key in ("status", "eventId", "partName", "category", "recommendation", "tracking"):
        assert key in out, f"核心键 {key} 缺失"
