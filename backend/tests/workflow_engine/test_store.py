"""WorkflowStore CRUD tests."""

import pytest
from workflow_engine.store import WorkflowStore
from workflow_engine.models import WorkflowDefinition


@pytest.fixture
def store(tmp_path):
    return WorkflowStore(flows_dir=tmp_path)


class TestWorkflowStore:
    """WorkflowStore CRUD: save → load → list."""

    def test_save_and_load_roundtrip(self, store):
        flow = WorkflowDefinition(
            workflow_id="test_flow_v1",
            version=2,
            name="测试流程",
            category="test",
            nodes=[],
            edges=[],
        )
        store.save(flow)
        loaded = store.load("test_flow_v1")
        assert loaded is not None
        assert loaded.workflow_id == "test_flow_v1"
        assert loaded.name == "测试流程"
        assert loaded.version == 2

    def test_load_missing_returns_none(self, store):
        assert store.load("nonexistent") is None

    def test_list_returns_ids(self, store):
        store.save(WorkflowDefinition(workflow_id="a", version=2))
        store.save(WorkflowDefinition(workflow_id="b", version=2))
        ids = store.list()
        assert "a" in ids
        assert "b" in ids

    def test_register_dict_flow(self, store):
        flow = store.register({
            "workflow_id": "test_dict_v1",
            "version": 2,
            "name": "字典注册",
            "category": "test",
            "nodes": [
                {"id": "start", "type": "start"},
                {"id": "step", "type": "action", "action": "echo",
                 "inputs": {"msg": "${start.msg}"}},
                {"id": "end", "type": "end"},
            ],
            "edges": [
                {"from": "start", "to": "step"},
                {"from": "step", "to": "end"},
            ],
        })
        assert flow.workflow_id == "test_dict_v1"
        loaded = store.load("test_dict_v1")
        assert loaded is not None
        assert len(loaded.nodes) == 3
