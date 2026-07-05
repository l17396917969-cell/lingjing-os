"""WorkflowStore — stores workflow definitions.

Stage 1: file-based interim storage (JSON files under flows/).
MIGRATE to DB when Phase 1 config center delivers unified data access layer.
DEBT(#store-file): replace with DB-backed store after Phase 1.
Stores only workflow definitions; does NOT store node_executions (caveat 2.5).
"""

import json
from pathlib import Path

from workflow_engine.models import WorkflowDefinition, ParamDef

# Default flows directory relative to this file
FLOWS_DIR = Path(__file__).parent / "flows"


class WorkflowStore:
    """CRUD for workflow definitions."""

    def __init__(self, flows_dir: Path | None = None):
        self._dir = flows_dir or FLOWS_DIR
        self._dir.mkdir(parents=True, exist_ok=True)
        self._cache: dict[str, WorkflowDefinition] = {}

    def save(self, flow: WorkflowDefinition) -> None:
        """Save a workflow definition to disk."""
        path = self._dir / f"{flow.workflow_id}.json"
        path.write_text(flow.model_dump_json(indent=2, by_alias=True), encoding="utf-8")
        self._cache[flow.workflow_id] = flow

    def load(self, workflow_id: str) -> WorkflowDefinition | None:
        """Load a workflow definition from disk or cache."""
        if workflow_id in self._cache:
            return self._cache[workflow_id]

        path = self._dir / f"{workflow_id}.json"
        if not path.exists():
            return None

        data = json.loads(path.read_text(encoding="utf-8"))
        flow = WorkflowDefinition(**data)
        self._cache[workflow_id] = flow
        return flow

    def list(self) -> list[str]:
        """List all workflow IDs."""
        return [
            p.stem for p in self._dir.glob("*.json")
        ]

    def mtime(self, workflow_id: str) -> str | None:
        """Return the file's last-modified time as an ISO date string (YYYY-MM-DD), or None."""
        path = self._dir / f"{workflow_id}.json"
        if not path.exists():
            return None
        from datetime import datetime, timezone
        ts = path.stat().st_mtime
        return datetime.fromtimestamp(ts, tz=timezone.utc).astimezone().strftime("%Y-%m-%d")

    def set_status(self, workflow_id: str, status: str) -> WorkflowDefinition | None:
        """Flip a flow's lifecycle status ('draft' | 'published') and persist. None if missing."""
        flow = self.load(workflow_id)
        if not flow:
            return None
        flow.status = status
        self.save(flow)
        return flow

    def delete(self, workflow_id: str) -> bool:
        """Delete a workflow definition from disk and cache."""
        path = self._dir / f"{workflow_id}.json"
        existed = path.exists()
        path.unlink(missing_ok=True)
        self._cache.pop(workflow_id, None)
        return existed

    def register(self, flow_def: dict) -> WorkflowDefinition:
        """Register a dict-based flow definition (used by tests)."""
        # Convert dict inputs to ParamDef
        from workflow_engine.models import ParamDef
        nodes_data = []
        for n in flow_def.get("nodes", []):
            nd = dict(n)
            if isinstance(nd.get("inputs"), dict):
                nd["inputs"] = [
                    ParamDef(name=k, source=str(v) if v else None)
                    for k, v in nd["inputs"].items()
                ]
            nodes_data.append(nd)
        flow_def["nodes"] = nodes_data

        flow = WorkflowDefinition(**flow_def)
        self._cache[flow.workflow_id] = flow
        return flow
