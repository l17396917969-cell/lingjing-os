"""notified 留存期清理契约测试。

验证 A2 留存期：31 天前清、29 天前留、非 notified 不动、缺失/非法日期兜底。
（防覆盖和自动消解分别由 test_generic_scan.py 和既有 auto-dismiss 路径覆盖。）
"""
from __future__ import annotations

from datetime import datetime, timezone, timedelta

from scan_engine import _cleanup_expired_notifications
from proposal_store import _proposal_store, _save_proposals, NOTIFIED_RETENTION_DAYS


NOW = "2026-07-03T00:00:00Z"
PROPOSAL_ID = "PROP-TEST-NOTIFY-001"


class TestNotifiedLifecycle:
    def setup_method(self):
        _proposal_store.clear()

    def _make_notified(self, pid=PROPOSAL_ID, scanned_at=NOW, status="notified",
                       part_name="测试物料", category="test_cat"):
        _proposal_store[pid] = {
            "status": status,
            "eventId": f"EVT-{pid}",
            "partName": part_name,
            "category": category,
            "scanned_at": scanned_at,
            "recommendation": {"path": "test_path"},
        }

    def test_retention_31_days_cleans(self):
        """scanned_at 设为 31 天前: 清理生效。"""
        old = (datetime.now(timezone.utc) - timedelta(days=NOTIFIED_RETENTION_DAYS + 1)).isoformat()
        self._make_notified(scanned_at=old)
        _cleanup_expired_notifications()
        assert PROPOSAL_ID not in _proposal_store

    def test_retention_29_days_kept(self):
        """scanned_at 设为 29 天前: 保留。"""
        recent = (datetime.now(timezone.utc) - timedelta(days=NOTIFIED_RETENTION_DAYS - 1)).isoformat()
        self._make_notified(scanned_at=recent)
        _cleanup_expired_notifications()
        assert PROPOSAL_ID in _proposal_store
        assert _proposal_store[PROPOSAL_ID]["status"] == "notified"

    def test_non_notified_untouched(self):
        """非 notified 记录不被清理。"""
        self._make_notified(status="pending_approval")
        _cleanup_expired_notifications()
        assert PROPOSAL_ID in _proposal_store
        assert _proposal_store[PROPOSAL_ID]["status"] == "pending_approval"

    def test_cleanup_handles_missing_scanned_at(self):
        """scanned_at 缺失时不移除（安全兜底）。"""
        self._make_notified(scanned_at="")
        del _proposal_store[PROPOSAL_ID]["scanned_at"]
        _cleanup_expired_notifications()
        assert PROPOSAL_ID in _proposal_store

    def test_cleanup_handles_bad_date(self):
        """非法日期格式不移除。"""
        self._make_notified(scanned_at="not-a-date")
        _cleanup_expired_notifications()
        assert PROPOSAL_ID in _proposal_store
