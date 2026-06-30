"""P0 契约测试 — WorkflowEngine.run() 接口签名 + 输出 shape

这些测试在引擎实现前先写，确认 RED 后再进入 Step 2-4 GREEN。
所有测试用 schema-aware 夹具，不读 mock 实例。
"""

import json
import pytest


# ── 流程定义夹具 ──────────────────────────────────────────────

@pytest.fixture
def linear_flow_definition():
    """4 步线性流程：start→A→B→end，无条件分支。"""
    return {
        "workflow_id": "test_linear_v1",
        "version": 2,
        "name": "线性流程测试",
        "category": "test",
        "nodes": [
            {"id": "start", "type": "start"},
            {"id": "step_a", "type": "action", "action": "noop",
             "inputs": {"msg": "${start.msg}"}},
            {"id": "step_b", "type": "action", "action": "noop",
             "inputs": {"prev": "${step_a.output}"}},
            {"id": "end", "type": "end"},
        ],
        "edges": [
            {"from": "start",  "to": "step_a"},
            {"from": "step_a", "to": "step_b"},
            {"from": "step_b", "to": "end"},
        ],
    }


@pytest.fixture
def conditional_flow_definition():
    """条件分支流程：start→check→(逾期→alert, 未逾期→report)→end。条件在边上。"""
    return {
        "workflow_id": "test_conditional_v1",
        "version": 2,
        "name": "条件分支测试",
        "category": "test",
        "nodes": [
            {"id": "start",  "type": "start"},
            {"id": "check",  "type": "action", "action": "noop",
             "inputs": {"value": "${start.value}"}},
            {"id": "alert",  "type": "action", "action": "noop"},
            {"id": "report", "type": "action", "action": "noop"},
            {"id": "end",    "type": "end"},
        ],
        "edges": [
            {"from": "start",  "to": "check"},
            {"from": "check",  "to": "alert",  "condition": "value > 10"},
            {"from": "check",  "to": "report", "condition": "value <= 10"},
            {"from": "alert",  "to": "end"},
            {"from": "report", "to": "end"},
        ],
    }


@pytest.fixture
def variable_flow_definition():
    """变量传递流程：验证 ${node.field} 语法。"""
    return {
        "workflow_id": "test_variable_v1",
        "version": 2,
        "name": "变量传递测试",
        "category": "test",
        "nodes": [
            {"id": "start",   "type": "start"},
            {"id": "step_a",  "type": "action", "action": "echo",
             "inputs": {"po_id": "${start.po_id}", "supplier": "${start.supplier}"}},
            {"id": "step_b",  "type": "action", "action": "echo",
             "inputs": {"ref_id": "${step_a.po_id}", "ref_supplier": "${step_a.supplier}"}},
            {"id": "end",     "type": "end"},
        ],
        "edges": [
            {"from": "start",  "to": "step_a"},
            {"from": "step_a", "to": "step_b"},
            {"from": "step_b", "to": "end"},
        ],
    }


# ── P0 契约测试 ───────────────────────────────────────────

class TestWorkflowEngineContract:
    """P0: 接口签名 + 输出 shape。引擎不存在 → 红灯。"""

    def test_run_signature(self):
        """run(workflow_id, context) → 返回 dict 含 status/steps/outputs。"""
        from workflow_engine.engine import WorkflowEngine

        engine = WorkflowEngine()
        result = engine.run("test_linear_v1", {"msg": "hello"})

        assert isinstance(result, dict), "返回值必须是 dict"
        assert "status" in result, "result 必须含 status"
        assert result["status"] in ("completed", "failed"), \
            f"status 须为 completed 或 failed, 得到 {result['status']}"
        assert "steps" in result, "result 必须含 steps"
        assert isinstance(result["steps"], list), "steps 必须是 list"
        if result["steps"]:
            step = result["steps"][0]
            assert "node_id" in step, "每个 step 必须含 node_id"
            assert "status" in step, "每个 step 必须含 status"
            assert "output" in step, "每个 step 必须含 output"

    def test_linear_flow(self, linear_flow_definition):
        """线性流程——所有节点按顺序执行。"""
        from workflow_engine.engine import WorkflowEngine

        engine = WorkflowEngine()
        # 注入流程定义到 store（Step 3 才建 store，此处留接口钩子）
        engine._register_flow(linear_flow_definition)

        result = engine.run("test_linear_v1", {"msg": "hello"})

        assert result["status"] == "completed", \
            f"线性流程应成功, 得到 {result['status']}"
        assert len(result["steps"]) == 3, \
            f"应执行 2 action + 1 end = 3 节点, 得到 {len(result['steps'])}"
        node_ids = [s["node_id"] for s in result["steps"]]
        assert "step_a" in node_ids and "step_b" in node_ids, \
            f"应有 step_a 和 step_b, 得到 {node_ids}"

    def test_conditional_branch_overdue(self, conditional_flow_definition):
        """条件分支——逾期路径（value > 10）走 alert。"""
        from workflow_engine.engine import WorkflowEngine

        engine = WorkflowEngine()
        engine._register_flow(conditional_flow_definition)

        result = engine.run("test_conditional_v1", {"value": 15})

        assert result["status"] == "completed"
        executed = [s["node_id"] for s in result["steps"]]
        assert "alert" in executed, f"value=15(>10) 应走 alert 路径, 得到 {executed}"
        assert "report" not in executed, \
            f"value=15(>10) 不应走 report 路径, 得到 {executed}"

    def test_conditional_branch_normal(self, conditional_flow_definition):
        """条件分支——正常路径（value <= 10）走 report。"""
        from workflow_engine.engine import WorkflowEngine

        engine = WorkflowEngine()
        engine._register_flow(conditional_flow_definition)

        result = engine.run("test_conditional_v1", {"value": 5})

        assert result["status"] == "completed"
        executed = [s["node_id"] for s in result["steps"]]
        assert "report" in executed, f"value=5(<=10) 应走 report 路径, 得到 {executed}"
        assert "alert" not in executed, \
            f"value=5(<=10) 不应走 alert 路径, 得到 {executed}"

    def test_variable_resolution(self, variable_flow_definition):
        """${node.field} 变量从上游节点输出传递到下游节点输入。"""
        from workflow_engine.engine import WorkflowEngine

        engine = WorkflowEngine()
        engine._register_flow(variable_flow_definition)

        result = engine.run("test_variable_v1", {
            "po_id": "PO-2026-001",
            "supplier": "SUP-042",
        })

        assert result["status"] == "completed"
        # step_a 应回显 start 的输入
        step_a_output = next(
            (s["output"] for s in result["steps"] if s["node_id"] == "step_a"), {}
        )
        assert step_a_output.get("po_id") == "PO-2026-001", \
            f"${start.po_id} 应解析为 PO-2026-001, 得到 {step_a_output.get('po_id')}"
        assert step_a_output.get("supplier") == "SUP-042", \
            f"${start.supplier} 应解析为 SUP-042, 得到 {step_a_output.get('supplier')}"

        # step_b 应回显 step_a 的输出
        step_b_output = next(
            (s["output"] for s in result["steps"] if s["node_id"] == "step_b"), {}
        )
        assert step_b_output.get("ref_id") == "PO-2026-001", \
            f"${step_a.po_id} 应跨节点传递, 得到 {step_b_output.get('ref_id')}"
