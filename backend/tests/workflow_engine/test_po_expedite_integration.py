"""P2 集成测试 — po_expedite 端到端：拍板 → 引擎执行 → 时间轴回执。

连接器使用 mock executor（R5），验交接非验真后端。
"""

import json
from pathlib import Path

import pytest
from workflow_engine.engine import WorkflowEngine
from workflow_engine.store import WorkflowStore
from workflow_engine.models import WorkflowDefinition


@pytest.fixture
def engine_with_flow():
    """Engine with po_expedite flow loaded."""
    engine = WorkflowEngine()
    flow_path = Path(__file__).parent.parent.parent / "workflow_engine" / "flows" / "po_expedite_v1.json"
    flow_data = json.loads(flow_path.read_text(encoding="utf-8"))
    engine._register_flow(flow_data)
    return engine


# ── Mock context matching real po_overdue_context shape ──

PO_EXPEDITE_CONTEXT = {
    "proposal_id": "PROP-EXP-001",
    "po_id": "PO-2026-0418",
    "supplier_id": "SUP-001",
    "supplier_name": "深圳华芯电子",
    "part_name": "IC ATmega328P",
    "days_overdue": 10,
}


class TestPoExpediteIntegration:
    """P2: po_expedite end-to-end workflow."""

    def test_approve_triggers_workflow(self, engine_with_flow):
        """拍板 po_expedite → 引擎执行 → 返回 completed + steps + receipt。"""
        result = engine_with_flow.run("po_expedite_v1", PO_EXPEDITE_CONTEXT)

        assert result["status"] == "completed", \
            f"流程应成功, 得到 {result['status']}: {result.get('error')}"
        assert len(result["steps"]) >= 2, \
            f"至少执行 start + 1 个下游节点, 得到 {len(result['steps'])} 步"
        assert result["receipt"] is not None, "必须产出 receipt 数据"

    def test_workflow_output_matches_receipt(self, engine_with_flow):
        """引擎输出 receipt 字段 — build_receipt 语义，proposal_action 负责落盘。"""
        result = engine_with_flow.run("po_expedite_v1", PO_EXPEDITE_CONTEXT)

        receipt = result["receipt"]
        assert receipt["workflow_id"] == "po_expedite_v1"
        assert receipt["category"] == "po_expedite"
        assert receipt["status"] == "completed"
        assert "timestamp" in receipt

    def test_independent_runs_consistent(self, engine_with_flow):
        """引擎是纯函数——相同输入产生相同节点执行顺序。orchestrator 层保证一拍板一次调用。"""
        result1 = engine_with_flow.run("po_expedite_v1", PO_EXPEDITE_CONTEXT)
        result2 = engine_with_flow.run("po_expedite_v1", PO_EXPEDITE_CONTEXT)

        # Both runs independent; each produces equivalent step sequence
        assert result1["status"] == "completed"
        assert result2["status"] == "completed"
        assert [s["node_id"] for s in result1["steps"]] == \
               [s["node_id"] for s in result2["steps"]], \
            "相同输入应产生相同执行顺序"

    def test_overdue_routes_notify(self, engine_with_flow):
        """逾期路径（days_overdue=10>0）应走 notify_supp。"""
        result = engine_with_flow.run("po_expedite_v1", PO_EXPEDITE_CONTEXT)

        executed = [s["node_id"] for s in result["steps"]]
        assert "notify_supp" in executed, \
            f"逾期应走 notify_supp, 得到 {executed}"

    def test_not_overdue_skips_notify(self, engine_with_flow):
        """未逾期路径（days_overdue=0）应跳过 notify_supp，直接 build_receipt。"""
        ctx = {**PO_EXPEDITE_CONTEXT, "days_overdue": 0}
        result = engine_with_flow.run("po_expedite_v1", ctx)

        executed = [s["node_id"] for s in result["steps"]]
        assert "notify_supp" not in executed, \
            f"未逾期不应走 notify_supp, 得到 {executed}"
        assert "build_receipt" in executed


class TestEngineWithStore:
    """Store → engine loading path — WorkflowEngine(WorkflowStore()) 全链路。"""

    def test_engine_loads_from_store(self, tmp_path):
        """保存流程到 store → 引擎从 store 加载 → 执行成功。"""
        store = WorkflowStore(flows_dir=tmp_path)
        store.save(WorkflowDefinition(
            workflow_id="store_test_v1",
            version=2,
            name="store加载测试",
            category="test",
            nodes=[
                {"id": "start", "type": "start"},
                {"id": "step", "type": "action", "action": "echo",
                 "inputs": {"msg": "${start.msg}"}},
                {"id": "end", "type": "end"},
            ],
            edges=[
                {"from": "start", "to": "step"},
                {"from": "step", "to": "end"},
            ],
        ))

        engine = WorkflowEngine(store=store)
        result = engine.run("store_test_v1", {"msg": "from_store"})

        assert result["status"] == "completed"
        step_outputs = [s["output"] for s in result["steps"] if s["node_id"] == "step"]
        assert len(step_outputs) == 1
        assert step_outputs[0].get("msg") == "from_store"
