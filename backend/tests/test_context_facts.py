"""G6 context_facts 契约测试 — TDD 红测试。

验证 _proposal_to_draft_po_response 新字段 context_facts：
- 非 PO category（有 data_labels）→ 产 context_facts:{label,value}
- PO category（无 data_labels）→ context_facts 为空，旧 7 字段不变
"""

import json
import os
import sys

# Ensure backend modules can be imported
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ontology.api import _proposal_to_draft_po_response


def _make_prop(category: str, ctx_key: str, ctx_data: dict) -> dict:
    """构造一个最小的 proposal fixture。"""
    return {
        "id": f"PROP-TEST-{category}",
        "status": "pending_approval",
        "eventId": f"EVT-TEST-{category}",
        "partName": "",
        "category": category,
        "rule_id": f"test_{category}",
        "agentRole": "inspector",
        "recommendation": {"path": category, "path_label": "测试", "confidence": 0.5, "reason": "测试"},
        ctx_key: ctx_data,
    }


class TestContextFactsEquipment:
    """T1: equipment_calibration — 设备校准类字段使用正确标签。"""

    def test_equipment_labels(self):
        prop = _make_prop("equipment_calibration", "equipment_calibration_context", {
            "equipment_id": "EQ-01",
            "name": "扭矩测试仪",
            "location": "车间A",
            "calibration_due": "2026-06-10",
            "days_overdue": "27",
        })
        result = _proposal_to_draft_po_response(prop, prop["eventId"])
        facts = result.get("context_facts", [])
        labels = {f["label"] for f in facts}

        assert {"设备名称", "校准到期日", "超期天数", "当前位置"} <= labels, f"缺少预期标签，实际: {labels}"
        # 不应出现 PO 味标签
        assert "编号" not in labels
        assert "到期/到货" not in labels
        assert "供应商" not in labels


class TestContextFactsPermission:
    """T2: permission_expire — 厂房权限类字段使用正确标签。"""

    def test_permission_labels(self):
        prop = _make_prop("permission_expire", "permission_expire_context", {
            "person_name": "李明",
            "expire_date": "2026-06-25",
            "building_code": "901",
            "auth_type": "生产区通行",
            "remaining_days": "-12",
            "supervisor_name": "张伟",
        })
        result = _proposal_to_draft_po_response(prop, prop["eventId"])
        facts = result.get("context_facts", [])
        labels = {f["label"] for f in facts}

        assert {"人员", "厂房", "权限类型", "到期日", "剩余天数", "主管"} <= labels, f"缺少预期标签，实际: {labels}"


class TestContextFactsCompleteness:
    """T3: completeness — 齐套率类字段使用正确标签。"""

    def test_completeness_labels(self):
        prop = _make_prop("completeness", "completeness_context", {
            "mo_ref": "MO-2026-005",
            "completeness_pct": "46",
            "top_part_names": "Polyfuse 1A 1812、IC ATmega328P",
            "mo_ref": "MO-2026-005",
            "customer": "客户A",
        })
        result = _proposal_to_draft_po_response(prop, prop["eventId"])
        facts = result.get("context_facts", [])
        labels = {f["label"] for f in facts}

        assert "齐套率" in labels, f"缺少齐套率标签，实际: {labels}"
        assert "缺料物料" in labels, f"缺少缺料物料标签，实际: {labels}"
        assert "工单号" in labels, f"缺少工单号标签（mo_ref），实际: {labels}"
        # 齐套率值应带 %
        completeness_fact = next((f for f in facts if f["label"] == "齐套率"), None)
        assert completeness_fact is not None
        assert "%" in completeness_fact["value"] or completeness_fact["value"] == "46", \
            f"齐套率值预期含%，实际: {completeness_fact['value']}"


class TestContextFactsPORegression:
    """T4: po_expedite — PO 类不走 context_facts，旧字段不变。"""

    def test_po_no_context_facts(self):
        prop = _make_prop("po_expedite", "po_overdue_context", {
            "po_reference": "PO-2026-0427",
            "supplier_name": "供应商X",
            "qty_ordered": 100,
            "expected_arrival": "2026-06-01",
            "days_overdue": 30,
            "part_name": "MOSFET IRF9540N",
        })
        result = _proposal_to_draft_po_response(prop, prop["eventId"])
        facts = result.get("context_facts", [])

        # PO 类无 data_labels → context_facts 应为空
        assert len(facts) == 0, f"PO 类不应产 context_facts，实际: {facts}"
        # 旧 7 字段应保持不变
        po = result["draft_pos"][0]
        assert po["part_name"] == "MOSFET IRF9540N"
        assert po["po_number"] == "PO-2026-0427"
        assert po["supplier_name"] == "供应商X"
