"""
P3 补充测试 — _event_category / weeklyDelta 对 po_at_risk 的覆盖

验证 scn.key 改名后 SCENARIO_ROLLUP 仍能正确命中。
"""

import json
import os
import sys
import pytest

sys.path.insert(0, os.path.dirname(__file__))

from event_renderer import render_event


@pytest.fixture(scope="module")
def templates():
    path = os.path.join(os.path.dirname(__file__), "..", "event_templates.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


class TestScenarioRollup:
    """_event_category 通过 SCENARIO_ROLLUP 正确映射。"""

    def test_po_at_risk_rolls_into_po_overdue(self, templates):
        """po_at_risk 事件应归类到 po_overdue 分组。"""
        ctx = {
            "po_id": "PO-2026-0515",
            "part_name": "IC ATmega328P",
            "supplier_name": "深圳华强电子",
            "days_until_due": 9,
            "expected_arrival": "2026-07-10",
            "po_reference": "PO-2026-0515",
            "qty_ordered": 3000,
            "qty_received": 0,
        }
        evt = render_event(templates["po_at_risk"], ctx, "2026-07-01T00:00:00Z")
        assert evt is not None
        assert evt["eventCode"].startswith("EVT-PO-ATRISK-")

        # 验证 _event_category → SCENARIO_ROLLUP 命中
        from ontology.api import _event_category
        cat = _event_category(evt)
        assert cat == "po_overdue", \
            f"po_at_risk should roll into po_overdue via SCENARIO_ROLLUP, got {cat}"

    def test_equipment_calibration_rollup(self, templates):
        """equipment_calibration 事件应归类到 equipment_calibration 分组。"""
        ctx = {
            "equipment_id": "TORQUE-TESTER-01",
            "name": "Tohnichi 数字扭矩测试仪",
            "location": "B3检测室",
            "calibration_due": "2026-06-05",
            "days_overdue": 26,
        }
        evt = render_event(templates["equipment_calibration"], ctx, "2026-07-01T00:00:00Z")
        assert evt is not None

        from ontology.api import _event_category
        cat = _event_category(evt)
        assert cat == "equipment_calibration"

    def test_permission_expire_rollup(self, templates):
        """permission_expire 事件应归类到 permission_expire 分组。"""
        ctx = {
            "permission_id": "PERM-901-001",
            "person_name": "李明",
            "building_code": "901",
            "expire_date": "2026-06-28",
            "remaining_days": 2,
        }
        evt = render_event(templates["permission_expire"], ctx, "2026-07-01T00:00:00Z")
        assert evt is not None

        from ontology.api import _event_category
        cat = _event_category(evt)
        assert cat == "permission_expire"

    def test_po_expedite_rollup(self, templates):
        """po_expedite 事件应归类到 po_overdue 分组。"""
        ctx = {
            "po_id": "PO-2026-0427",
            "part_name": "Polyfuse 1A 1812",
            "supplier_name": "东莞万联电子",
            "days_overdue": 7,
            "expected_arrival": "2026-06-24",
            "po_reference": "PO-2026-0427",
            "qty_ordered": 5000,
        }
        evt = render_event(templates["po_expedite"], ctx, "2026-07-01T00:00:00Z")
        assert evt is not None

        from ontology.api import _event_category
        cat = _event_category(evt)
        assert cat == "po_overdue"

    def test_completeness_rollup(self, templates):
        """completeness (early_purchase) 事件应归类到 material_shortage 分组。"""
        ctx = {
            "mo_ref": "MO-2026-005",
            "completeness_pct": 45,
            "risky_parts_count": 3,
            "customer": "成都飞机制造",
            "top_part_names": "IC ATmega328P, Polyfuse 1A 1812",
        }
        evt = render_event(templates["completeness"], ctx, "2026-07-01T00:00:00Z")
        assert evt is not None

        from ontology.api import _event_category
        cat = _event_category(evt)
        assert cat == "material_shortage"
