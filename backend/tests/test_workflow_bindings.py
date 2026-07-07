"""workflow_bindings 数据覆盖层契约测试。

验证：
  - load_bindings() 文件不存在时返回空 dict
  - set_binding() 写入后 load_bindings() 可读到
  - proposal_action 读取优先级：JSON 命中优先，否则回退 CATEGORY_META
"""
from __future__ import annotations

import json
import os
import tempfile
from unittest.mock import patch

import pytest

import workflow_bindings as wb


class TestWorkflowBindings:
    """workflow_bindings.py 薄读写模块的契约。"""

    def test_load_returns_empty_when_file_missing(self):
        """文件不存在时 load_bindings() 返回空 dict。"""
        # 用临时不存在的路径覆盖 _BINDINGS_FILE
        with tempfile.TemporaryDirectory() as td:
            tmp = os.path.join(td, "nonexistent.json")
            with patch.object(wb, "_BINDINGS_FILE", tmp):
                assert wb.load_bindings() == {}

    def test_set_and_load_roundtrip(self):
        """set_binding 写入后 load_bindings 可读到，且同名 category 覆盖旧值。"""
        with tempfile.TemporaryDirectory() as td:
            tmp = os.path.join(td, "bindings.json")
            with patch.object(wb, "_BINDINGS_FILE", tmp):
                # 写
                wb.set_binding("test_cat", "wf_v1")
                bindings = wb.load_bindings()
                assert bindings == {"test_cat": "wf_v1"}

                # 覆盖
                wb.set_binding("test_cat", "wf_v2")
                bindings = wb.load_bindings()
                assert bindings == {"test_cat": "wf_v2"}

                # 追加另一条
                wb.set_binding("other_cat", "wf_other")
                bindings = wb.load_bindings()
                assert bindings == {"test_cat": "wf_v2", "other_cat": "wf_other"}

    def test_load_handles_corrupt_json(self):
        """JSON 损坏时 load_bindings() 返回空 dict 不抛异常。"""
        with tempfile.TemporaryDirectory() as td:
            tmp = os.path.join(td, "bindings.json")
            with open(tmp, "w", encoding="utf-8") as f:
                f.write("not json{{{")
            with patch.object(wb, "_BINDINGS_FILE", tmp):
                assert wb.load_bindings() == {}


class TestWorkflowBindingPriority:
    """proposal_action 的 workflow_id 读取优先级。

    铁律：JSON 命中优先 → CATEGORY_META 回退。
    """

    async def test_fallback_to_meta_when_bindings_empty(self, monkeypatch):
        """空 JSON + CATEGORY_META 无 workflow_id → 不跑引擎（P1 后走 resolve_category_meta）。"""
        import proposal_action as pa
        import orchestrator as orch
        import category_meta

        monkeypatch.setattr(pa, "_save_proposals", lambda *a, **k: None)
        monkeypatch.setattr(orch, "_schedule_proposal_tracking", lambda *a, **k: None)
        monkeypatch.setattr(orch, "_complete_tracking_step", lambda *a, **k: None)
        monkeypatch.setattr(pa, "_append_receipt", lambda *a, **k: None)
        # P1: monkeypatch resolve_category_meta 的 load_bindings 源，返回空 {}
        monkeypatch.setattr(category_meta, "_get_load_bindings", lambda: lambda: {})

        orch._proposal_store["PROP-BIND-FB"] = {
            "status": "pending_approval",
            "eventId": "EVT-TEST-BIND",
            "partName": "测试物料",
            "category": "po_expedite",
            "po_overdue_context": {
                "po_id": "PO-2026-TEST",
                "po_reference": "PO-2026-TEST",
                "supplier_name": "测试供应商",
            },
            "recommendation": {"path": "x", "summary": "y"},
        }

        with patch("workflow_engine.engine.WorkflowEngine") as mock_eng_cls:
            result = await orch.proposal_action(
                orch.ProposalActionRequest(proposal_id="PROP-BIND-FB", action="approve")
            )

        # P0 后 CATEGORY_META 不再硬编码 workflow_id，空 bindings → 无引擎
        mock_eng_cls.assert_not_called()

    async def test_binding_overrides_meta(self, monkeypatch):
        """JSON 有绑定 → 优先读 JSON，不读 CATEGORY_META。"""
        import proposal_action as pa
        import orchestrator as orch
        import category_meta

        monkeypatch.setattr(pa, "_save_proposals", lambda *a, **k: None)
        monkeypatch.setattr(orch, "_schedule_proposal_tracking", lambda *a, **k: None)
        monkeypatch.setattr(orch, "_complete_tracking_step", lambda *a, **k: None)
        monkeypatch.setattr(pa, "_append_receipt", lambda *a, **k: None)
        # P1: monkeypatch resolve_category_meta 的 load_bindings 源
        # P4 L2: 使用真实存在的 flow 文件（po_expedite_v1.json），否则 resolve 会因为
        # flow 文件不存在而拒绝注入 workflow_id
        monkeypatch.setattr(category_meta, "_get_load_bindings", lambda: lambda: {"po_expedite": "po_expedite_v1"})

        orch._proposal_store["PROP-BIND-OV"] = {
            "status": "pending_approval",
            "eventId": "EVT-TEST-BIND2",
            "partName": "测试物料",
            "category": "po_expedite",
            "po_overdue_context": {
                "po_id": "PO-2026-TEST2",
                "po_reference": "PO-2026-TEST2",
                "supplier_name": "测试供应商",
            },
            "recommendation": {"path": "x", "summary": "y"},
        }

        with patch("workflow_engine.engine.WorkflowEngine") as mock_eng_cls:
            mock_eng = mock_eng_cls.return_value
            mock_eng.run.return_value = {"status": "completed", "steps": [], "receipt": {}}
            result = await orch.proposal_action(
                orch.ProposalActionRequest(proposal_id="PROP-BIND-OV", action="approve")
            )

        mock_eng.run.assert_called_once()
        call_args = mock_eng.run.call_args[0]
        assert call_args[0] == "po_expedite_v1", \
            f"JSON 命中应优先，期望 po_expedite_v1，实际={call_args[0]}"

    async def test_no_workflow_id_in_either_skips_engine(self, monkeypatch):
        """JSON 无绑定 + CATEGORY_META 无 workflow_id → 不跑引擎，原样走旧调度。"""
        import proposal_action as pa
        import orchestrator as orch

        monkeypatch.setattr(pa, "_save_proposals", lambda *a, **k: None)
        monkeypatch.setattr(orch, "_schedule_proposal_tracking", lambda *a, **k: None)
        monkeypatch.setattr(orch, "_complete_tracking_step", lambda *a, **k: None)
        monkeypatch.setattr(pa, "_append_receipt", lambda *a, **k: None)

        orch._proposal_store["PROP-BIND-NO"] = {
            "status": "pending_approval",
            "eventId": "EVT-TEST-BIND3",
            "partName": "测试物料",
            "category": "substitution_request",
            "recommendation": {"path": "x", "summary": "y"},
        }

        with patch.object(pa, "load_bindings", return_value={}):
            with patch("workflow_engine.engine.WorkflowEngine") as mock_eng_cls:
                result = await orch.proposal_action(
                    orch.ProposalActionRequest(proposal_id="PROP-BIND-NO", action="approve")
                )

        mock_eng_cls.assert_not_called()
