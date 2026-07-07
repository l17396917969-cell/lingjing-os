"""Draft/publish lifecycle: only published flows are loaded into the engine.

A flow's `status` gates whether the engine will execute it:
- status="published" (default) → loaded into engine cache, runnable
- status="draft"                → persisted by store, but NOT loaded/runnable
"""

import pytest
from workflow_engine.store import WorkflowStore
from workflow_engine.models import WorkflowDefinition
from workflow_engine.engine import WorkflowEngine


@pytest.fixture
def store(tmp_path):
    return WorkflowStore(flows_dir=tmp_path)


def _minimal_flow(wid: str, status: str | None = None) -> WorkflowDefinition:
    """A valid start→end flow. status omitted → rely on model default."""
    data = {
        "workflow_id": wid,
        "version": 2,
        "name": wid,
        "category": "test",
        "nodes": [
            {"id": "start", "type": "start"},
            {"id": "end", "type": "end"},
        ],
        "edges": [{"from": "start", "to": "end"}],
    }
    if status is not None:
        data["status"] = status
    return WorkflowDefinition(**data)


class TestDraftPublishLifecycle:
    def test_default_status_is_published(self):
        """A flow with no explicit status is published (byte-compatible with existing flows)."""
        flow = _minimal_flow("no_status")
        assert flow.status == "published"

    def test_published_flow_is_loaded(self, store):
        """Published flows are loaded into the engine cache and runnable."""
        store.save(_minimal_flow("pub_flow", status="published"))
        engine = WorkflowEngine(store=store)
        assert "pub_flow" in engine._flows

    def test_draft_flow_not_loaded_into_engine(self, store):
        """Draft flows are refused by run() — engine reports not-found."""
        store.save(_minimal_flow("draft_flow", status="draft"))
        engine = WorkflowEngine(store=store)
        result = engine.run("draft_flow", {})
        assert result["status"] == "failed"
        assert "not found" in result["error"].lower()

    def test_draft_excluded_from_engine_cache(self, store):
        """Draft flow is persisted by the store but absent from the engine cache."""
        store.save(_minimal_flow("draft_flow", status="draft"))
        engine = WorkflowEngine(store=store)
        assert "draft_flow" not in engine._flows
        # store still has it — draft is persisted, just not executable
        assert store.load("draft_flow") is not None


class TestSetStatus:
    """store.set_status flips a flow's lifecycle state and persists it."""

    def test_publish_makes_flow_runnable(self, store):
        store.save(_minimal_flow("wf", status="draft"))
        updated = store.set_status("wf", "published")
        assert updated.status == "published"
        # a fresh engine now loads it
        engine = WorkflowEngine(store=WorkflowStore(flows_dir=store._dir))
        assert "wf" in engine._flows

    def test_unpublish_removes_from_engine(self, store):
        store.save(_minimal_flow("wf", status="published"))
        updated = store.set_status("wf", "draft")
        assert updated.status == "draft"
        engine = WorkflowEngine(store=WorkflowStore(flows_dir=store._dir))
        assert "wf" not in engine._flows

    def test_set_status_missing_returns_none(self, store):
        assert store.set_status("nope", "published") is None
