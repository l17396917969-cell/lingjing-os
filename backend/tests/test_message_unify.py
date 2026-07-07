"""消息双源统一契约测试（Spec: docs/任务书/2026-07-06_任务书_消息双源统一.md）。

覆盖：
- T-A 服务端已读态持久化（proposal_store.mark_notification_read，E2 实现前全红）
- T-B notifications 端点返回 read + unread_count（E4 实现前全红）
- T-C 角色路由归口（proposal_store.py 端点已支持 agentRole 过滤，此处锁定防 E5/E6 回归）

T-D（disposition=notify → status=notified）已由
test_rule_disposition.py::test_notify_produces_notified_entry 覆盖，不重造。
"""
from __future__ import annotations

import proposal_store
from proposal_store import _proposal_store, list_notifications


def _make_notified(pid, agent_role="procurement", scanned_at="2026-07-06T00:00:00Z"):
    """构造一条 notified 知会档，字段对齐 list_notifications 的读取。"""
    _proposal_store[pid] = {
        "status": "notified",
        "eventId": f"EVT-{pid}",
        "partName": "测试物料",
        "category": "test_cat",
        "agentRole": agent_role,
        "scanned_at": scanned_at,
        "recommendation": {"path": "test_path"},
    }


# ── T-A · 服务端已读态持久化（E2 实现前全红）───────────────────────────────────
class TestMarkReadPersistence:
    def setup_method(self):
        _proposal_store.clear()

    def test_mark_read_sets_flag(self):
        """mark_notification_read → read=True 且有 read_at。"""
        _make_notified("PROP-N1")
        proposal_store.mark_notification_read("PROP-N1")
        assert _proposal_store["PROP-N1"]["read"] is True
        assert _proposal_store["PROP-N1"].get("read_at")

    def test_mark_read_persists(self, monkeypatch):
        """mark_read 必须调 _save_proposals 落盘（不绑文件格式，只锁持久化行为）。"""
        calls: list[int] = []
        monkeypatch.setattr(proposal_store, "_save_proposals", lambda *a, **k: calls.append(1))
        _make_notified("PROP-N1")
        proposal_store.mark_notification_read("PROP-N1")
        assert calls, "mark_notification_read 应调用 _save_proposals 持久化"

    def test_mark_read_idempotent(self):
        """重复 mark_read 不报错、保持 True、read_at 不被覆盖。"""
        _make_notified("PROP-N1")
        proposal_store.mark_notification_read("PROP-N1")
        first_at = _proposal_store["PROP-N1"]["read_at"]
        proposal_store.mark_notification_read("PROP-N1")
        assert _proposal_store["PROP-N1"]["read"] is True
        assert _proposal_store["PROP-N1"]["read_at"] == first_at

    def test_mark_read_unknown_id(self):
        """不存在的 id → 静默不崩，返回假值。"""
        assert not proposal_store.mark_notification_read("PROP-NOPE")

    def test_mark_read_only_notified(self):
        """非 notified proposal 调 mark_read → 拒绝（返回假值），不置 read。"""
        _proposal_store["PROP-PA"] = {"status": "pending_approval", "agentRole": "procurement"}
        assert not proposal_store.mark_notification_read("PROP-PA")
        assert not _proposal_store["PROP-PA"].get("read")


# ── T-B · notifications 端点契约扩展（E4 实现前全红）──────────────────────────
class TestNotificationsContract:
    def setup_method(self):
        _proposal_store.clear()

    def test_notifications_returns_read_field(self):
        """每条 notification 带 read 布尔字段。"""
        _make_notified("PROP-N1")
        result = list_notifications(role="procurement")
        assert result["notifications"]
        assert all("read" in n for n in result["notifications"])

    def test_notifications_unread_count(self):
        """顶层返回 unread_count = read=False 的条数。"""
        _make_notified("PROP-N1")
        _make_notified("PROP-N2")
        result = list_notifications(role="procurement")
        assert result["unread_count"] == 2

    def test_notifications_count_drops_on_read(self):
        """mark_read 一条后 unread_count 减 1。"""
        _make_notified("PROP-N1")
        _make_notified("PROP-N2")
        proposal_store.mark_notification_read("PROP-N1")
        result = list_notifications(role="procurement")
        assert result["unread_count"] == 1


# ── T-C · 角色路由归口（后端已实现，锁定防回归）──────────────────────────────
class TestRoleRouting:
    def setup_method(self):
        _proposal_store.clear()

    def test_role_filter_matches_agentrole(self):
        _make_notified("PROP-P1", agent_role="procurement")
        _make_notified("PROP-P2", agent_role="procurement")
        _make_notified("PROP-E1", agent_role="engineer")
        result = list_notifications(role="procurement")
        assert len(result["notifications"]) == 2

    def test_role_filter_excludes_others(self):
        _make_notified("PROP-E1", agent_role="engineer")
        result = list_notifications(role="procurement")
        assert len(result["notifications"]) == 0

    def test_empty_role_returns_all(self):
        _make_notified("PROP-P1", agent_role="procurement")
        _make_notified("PROP-E1", agent_role="engineer")
        result = list_notifications(role="")
        assert len(result["notifications"]) == 2
