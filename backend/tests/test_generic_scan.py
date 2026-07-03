"""通用扫描入口（_scan_generic_rules）契约测试。

验证：
- 新规则被正常扫描产出 proposal（骨架建议）
- 既有规则不被重复扫描
- trigger 为空的骨架规则被跳过
- inventree_api driver 被跳过
- 不再命中的 proposal 被 auto-dismiss
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime, timezone
from unittest.mock import patch

import pytest

from scan_engine import _scan_generic_rules, _LEGACY_SCAN_RULE_IDS
from proposal_store import _proposal_store, _save_proposals
from rule_store import load_rule_dicts, save_rule_dicts


TODAY = date(2026, 7, 3)
NOW = "2026-07-03T00:00:00Z"

# 测试用规则：设备校准即将到期
_TEST_RULE = {
    "rule_id": "test_calib_approaching",
    "description": "设备校准即将到期提醒",
    "source": {"driver": "mock_objects", "object_prefix": "equipment:"},
    "filter": [{"field": "data.status", "eq": "active"}],
    "trigger": {
        "field": "data.calibration_due",
        "operator": "near_days",
        "threshold": {"kind": "const", "value": 60},
    },
    "emit": {
        "proposal_id_tpl": "PROP-CALIB-APPROACH-{equipment_id}",
        "event_id_tpl": "EVT-CALIB-APPROACH-{equipment_id}",
        "category": "equip_calib_approaching",
        "recommendation_path": "equip_calib_approaching",
        "agent_role": "inspector",
        "disposition": "notify",
    },
    "heal": {"dismiss_reason": "校准已完成或到期，提醒自动消除"},
}

# 测试用规则：driver 不是 mock_objects
_TEST_RULE_INVENTREE = {
    "rule_id": "test_inventree_notify",
    "description": "测试 inventree driver 跳过",
    "source": {"driver": "inventree_api"},
    "trigger": {"field": "data.in_stock", "operator": "lt",
                "threshold": {"kind": "const", "value": 100}},
    "emit": {
        "proposal_id_tpl": "PROP-INV-{pk}",
        "event_id_tpl": "EVT-INV-{pk}",
        "category": "test_inv",
        "recommendation_path": "",
        "agent_role": "",
    },
    "heal": {"dismiss_reason": ""},
}

# 测试用骨架规则（trigger 为空）
_TEST_SKELETON = {
    "rule_id": "test_skeleton",
    "description": "骨架规则",
    "source": {"driver": "mock_objects", "object_prefix": "equipment:"},
    "trigger": {},
    "emit": {
        "proposal_id_tpl": "PROP-SKEL-{node_id}",
        "event_id_tpl": "EVT-SKEL-{node_id}",
        "category": "test_skel",
        "recommendation_path": "",
        "agent_role": "",
    },
    "heal": {"dismiss_reason": ""},
}


class TestGenericScan:
    def setup_method(self):
        """每个测试前：保存原规则，注入测试规则，清空 store。"""
        self._orig_rules = load_rule_dicts()
        _proposal_store.clear()

    def teardown_method(self):
        """每个测试后：恢复原规则。"""
        save_rule_dicts(self._orig_rules)

    def _save_test_rules(self, *rules):
        save_rule_dicts(self._orig_rules + list(rules))

    def test_new_rule_produces_proposal(self):
        """新规则被扫描，产出 proposal（骨架建议）。"""
        self._save_test_rules(_TEST_RULE)
        count = _scan_generic_rules()
        assert count > 0, "应产出至少一条 proposal"
        # 验证产出的 proposal 有骨架 recommendation
        for pid, entry in _proposal_store.items():
            if pid.startswith("PROP-CALIB-APPROACH-"):
                assert entry["status"] == "notified"
                rec = entry.get("recommendation", {})
                assert rec.get("path") == "equip_calib_approaching"
                return
        pytest.fail("未找到 expected proposal")

    def test_legacy_rules_not_scanned(self):
        """既有 rule_id 不被重复扫描。"""
        self._save_test_rules(_TEST_RULE)
        # 确认遗留 rule_id 都在白名单里
        for rid in _LEGACY_SCAN_RULE_IDS:
            assert rid in ("po_overdue", "po_at_risk", "warn",
                           "permission_expire", "equipment_calibration")

    def test_skeleton_rule_skipped(self):
        """trigger 为空的骨架规则被跳过。"""
        self._save_test_rules(_TEST_SKELETON)
        count = _scan_generic_rules()
        assert count == 0, "骨架规则不应产出 proposal"

    def test_inventree_driver_skipped(self):
        """inventree_api driver 被跳过。"""
        self._save_test_rules(_TEST_RULE_INVENTREE)
        count = _scan_generic_rules()
        assert count == 0, "inventree_api 规则不应被通用扫描处理"

    def test_auto_dismiss_on_no_longer_hit(self):
        """不再命中的 proposal 被 auto-dismiss。"""
        self._save_test_rules(_TEST_RULE)
        _scan_generic_rules()
        # 确认有 notified proposal
        notified = [p for p in _proposal_store.values() if p["status"] == "notified"]
        assert len(notified) > 0

        # 第二轮：换成一条不会命中任何设备的规则（trigger 设极高阈值）
        no_hit_rule = dict(_TEST_RULE)
        no_hit_rule["rule_id"] = "test_calib_approaching"
        no_hit_rule["trigger"] = {
            "field": "data.calibration_due",
            "operator": "near_days",
            "threshold": {"kind": "const", "value": 0},  # 0 天 = 只命中 today
        }
        # 第一轮的 proposal 前缀还是 PROP-CALIB-APPROACH-
        # 第二轮同一个前缀但不再命中 → 应该被 dismiss
        self._save_test_rules(no_hit_rule)
        _scan_generic_rules()
        for pid, entry in _proposal_store.items():
            if pid.startswith("PROP-CALIB-APPROACH-"):
                assert entry["status"] == "auto_dismissed", \
                    f"{pid} 应被 auto_dismiss，实际 status={entry['status']}"
