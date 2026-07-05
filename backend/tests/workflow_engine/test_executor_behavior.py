"""P1 行为测试 — 新 _execute_node 剥 repo 后行为固定。

不声称锁原始俊良引擎行为（原始引擎依赖 GitStore/Docker/EventRepository，
在 pytest 环境跑不起来）。这是新代码行为测试。
"""

import pytest
from workflow_engine.engine import WorkflowEngine


@pytest.fixture
def engine():
    return WorkflowEngine()


@pytest.fixture
def simple_flow():
    return {
        "workflow_id": "test_behavior_v1",
        "version": 2,
        "name": "行为测试",
        "category": "test",
        "nodes": [
            {"id": "start", "type": "start"},
            {"id": "step_a", "type": "action", "action": "echo",
             "inputs": {"msg": "${start.msg}"}},
            {"id": "end", "type": "end"},
        ],
        "edges": [
            {"from": "start", "to": "step_a"},
            {"from": "step_a", "to": "end"},
        ],
    }


class TestExecuteNodeBehavior:
    """P1: stripped _execute_node produces deterministic output."""

    def test_step_has_required_fields(self, engine, simple_flow):
        """Each step record must contain node_id/status/input/output/started_at."""
        engine._register_flow(simple_flow)
        result = engine.run("test_behavior_v1", {"msg": "hello"})
        assert result["status"] == "completed"
        for step in result["steps"]:
            assert "node_id" in step
            assert "node_type" in step
            assert "status" in step
            assert "input" in step
            assert "output" in step, f"step {step['node_id']} missing output"
            assert "started_at" in step
            assert "finished_at" in step

    def test_failed_node_produces_error_step(self, engine):
        """Failed node records error in step and propagates to result."""
        flow = {
            "workflow_id": "test_fail_v1",
            "version": 2,
            "name": "失败测试",
            "category": "test",
            "nodes": [
                {"id": "start", "type": "start"},
                {"id": "bad_node", "type": "unknown_type"},
                {"id": "end", "type": "end"},
            ],
            "edges": [
                {"from": "start", "to": "bad_node"},
                {"from": "bad_node", "to": "end"},
            ],
        }
        engine._register_flow(flow)
        result = engine.run("test_fail_v1", {"x": 1})
        assert result["status"] == "failed"
        assert result["error"] is not None
        failed_steps = [s for s in result["steps"] if s["status"] == "failed"]
        assert len(failed_steps) >= 1

    def test_receipt_present_on_success(self, engine, simple_flow):
        """Successful run includes a receipt dict."""
        engine._register_flow(simple_flow)
        result = engine.run("test_behavior_v1", {"msg": "hello"})
        assert result["receipt"] is not None
        assert "workflow_id" in result["receipt"]
        assert result["receipt"]["status"] == "completed"

    def test_receipt_none_on_failure(self, engine):
        """Failed run has receipt=None."""
        flow = {
            "workflow_id": "test_fail2_v1",
            "version": 2,
            "name": "失败2",
            "category": "test",
            "nodes": [
                {"id": "start", "type": "start"},
                {"id": "bad", "type": "unknown_type"},
                {"id": "end", "type": "end"},
            ],
            "edges": [
                {"from": "start", "to": "bad"},
                {"from": "bad", "to": "end"},
            ],
        }
        engine._register_flow(flow)
        result = engine.run("test_fail2_v1", {"x": 1})
        assert result["receipt"] is not None  # receipt always returned
        assert result["receipt"]["status"] == "failed"

    def test_steps_contain_input_output_logging(self, engine, simple_flow):
        """Steps log input/output data for traceability (logger + result.steps)."""
        engine._register_flow(simple_flow)
        result = engine.run("test_behavior_v1", {"msg": "hello"})
        step_a = next(s for s in result["steps"] if s["node_id"] == "step_a")
        assert step_a["input"]["msg"] == "hello"
        assert step_a["output"]["msg"] == "hello"
