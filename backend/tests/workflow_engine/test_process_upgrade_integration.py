"""P2 集成测试 — process_upgrade 端到端：拍板 → 引擎执行 → 三路分支各自闭环。

全 action 节点，零 connector，不走 async。
"""
import json
from pathlib import Path

import pytest
from workflow_engine.engine import WorkflowEngine


@pytest.fixture
def engine_with_upgrade_flow():
    """Engine with process_upgrade flow loaded."""
    engine = WorkflowEngine()
    flow_path = (
        Path(__file__).parent.parent.parent
        / "workflow_engine" / "flows" / "process_upgrade_v1.json"
    )
    flow_data = json.loads(flow_path.read_text(encoding="utf-8"))
    engine._register_flow(flow_data)
    return engine


# ── Mock context — 工艺升版场景 ──

UPGRADE_CONTEXT = {
    "proposal_id": "PROP-UPG-001",
    "route_id": "ROUTE-FLY-CTRL-V1",
    "route_name": "飞控板 V1 工艺路线",
    "new_version": "v2.0",
}


class TestProcessUpgradeIntegration:
    """P2: process_upgrade 三路分支端到端。"""

    def test_mo_count_zero__routes_direct(self, engine_with_upgrade_flow):
        """无在制工单 → 直走 build_receipt_direct。"""
        ctx = {**UPGRADE_CONTEXT, "mo_count": 0, "completeness": 0}
        result = engine_with_upgrade_flow.run("process_upgrade_v1", ctx)

        assert result["status"] == "completed", \
            f"流程应成功, 得到 {result['status']}: {result.get('error')}"
        executed = [s["node_id"] for s in result["steps"]]
        assert "build_receipt_direct" in executed, \
            f"mo_count=0 应走 direct, 得到 {executed}"
        assert "notify_wait" not in executed
        assert "notify_switch" not in executed
        assert result["receipt"] is not None

    def test_low_completeness__routes_notify_wait(self, engine_with_upgrade_flow):
        """在制工单 + 齐套率低 → notify_wait。"""
        ctx = {**UPGRADE_CONTEXT, "mo_count": 3, "completeness": 30}
        result = engine_with_upgrade_flow.run("process_upgrade_v1", ctx)

        assert result["status"] == "completed"
        executed = [s["node_id"] for s in result["steps"]]
        assert "notify_wait" in executed, \
            f"completeness=30<50 应走 notify_wait, 得到 {executed}"
        assert "notify_switch" not in executed
        assert "build_receipt_direct" not in executed

        # 验证 receipt 携带 recommendation
        receipt = result["receipt"]
        assert receipt["status"] == "completed"
        assert receipt["category"] == "process_revision"

        # 从 notify_wait 节点输出中验证 recommendation
        wait_step = next(
            (s for s in result["steps"] if s["node_id"] == "notify_wait"), None
        )
        assert wait_step is not None
        assert wait_step["output"].get("recommendation") == "wait"

    def test_high_completeness__routes_notify_switch(self, engine_with_upgrade_flow):
        """在制工单 + 齐套率高 → notify_switch。"""
        ctx = {**UPGRADE_CONTEXT, "mo_count": 5, "completeness": 70}
        result = engine_with_upgrade_flow.run("process_upgrade_v1", ctx)

        assert result["status"] == "completed"
        executed = [s["node_id"] for s in result["steps"]]
        assert "notify_switch" in executed, \
            f"completeness=70>=50 应走 notify_switch, 得到 {executed}"
        assert "notify_wait" not in executed
        assert "build_receipt_direct" not in executed

        switch_step = next(
            (s for s in result["steps"] if s["node_id"] == "notify_switch"), None
        )
        assert switch_step is not None
        assert switch_step["output"].get("recommendation") == "switch"

    def test_independent_runs_consistent(self, engine_with_upgrade_flow):
        """相同输入 → 相同执行顺序。"""
        ctx = {**UPGRADE_CONTEXT, "mo_count": 3, "completeness": 30}
        r1 = engine_with_upgrade_flow.run("process_upgrade_v1", ctx)
        r2 = engine_with_upgrade_flow.run("process_upgrade_v1", ctx)

        assert [s["node_id"] for s in r1["steps"]] == \
               [s["node_id"] for s in r2["steps"]], \
            "相同输入应产生相同执行顺序"

    def test_receipt_carries_flow_specific_fields(self, engine_with_upgrade_flow):
        """E2 receipt 携带 flow 专属字段（route_id/route_name/new_version/recommendation）。"""
        ctx = {**UPGRADE_CONTEXT, "mo_count": 3, "completeness": 30}
        result = engine_with_upgrade_flow.run("process_upgrade_v1", ctx)

        receipt = result["receipt"]
        assert receipt["workflow_id"] == "process_upgrade_v1"
        assert receipt["category"] == "process_revision"

        # 从实际执行的 notify 节点输出中取回执内容
        wait_step = next(
            (s for s in result["steps"] if s["node_id"] == "notify_wait"), None
        )
        assert wait_step is not None
        out = wait_step["output"]
        assert out.get("route_id") == "ROUTE-FLY-CTRL-V1"
        assert out.get("route_name") == "飞控板 V1 工艺路线"
        assert out.get("new_version") == "v2.0"
        assert out.get("recommendation") == "wait"
        assert "在制工单齐套率低" in out.get("reason", "")
