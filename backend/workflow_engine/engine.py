"""WorkflowEngine — DAG execution engine.

Adapted from junliang onto_platform/event/engine.py.
Stripped: EventRepository (no node_executions table — sync short flow),
          WebSocketManager, _maybe_generate_report.
Kept: _resolve_ref, _execute_sub_flow (core DAG loop), _activate_next_nodes,
      _eval_condition (simple string conditions), _build_graph.
"""

import logging
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from workflow_engine.models import (
    EdgeDefinition,
    GlobalVarDef,
    NodeDefinition,
    ParamDef,
    WorkflowDefinition,
)
from workflow_engine.executors import execute as _execute_action

logger = logging.getLogger("workflow_engine")


# ── ExecutionContext ────────────────────────────────────

@dataclass
class ExecutionContext:
    """Global context for a single workflow execution (sync short flow)."""
    workflow_id: str
    input_data: dict[str, Any]
    node_outputs: dict[str, dict[str, Any]] = field(default_factory=dict)
    variables: dict[str, Any] = field(default_factory=dict)
    steps: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None

    def _now(self) -> str:
        return datetime.now(timezone.utc).isoformat()


# ── Module-level helpers ────────────────────────────────

def _resolve_ref(source: str, variables: dict[str, Any]) -> Any:
    """Resolve a ${...} reference.

    Supports:
    - ${node_id.param} / nested paths
    - ${global.name} for global variables
    """
    if source.startswith("${") and source.endswith("}"):
        path = source[2:-1]
        # 1. __all__ macro — return all node outputs
        if path == "__all__":
            return {k: v for k, v in variables.items() if not k.startswith("global.")}
        # 2. Global namespace takes precedence
        if path.startswith("global."):
            return variables.get(path)
        # 3. Try flat key lookup
        if path in variables:
            return variables[path]
        # 4. Nested traversal
        parts = path.split(".")
        value: Any = variables
        for part in parts:
            if isinstance(value, dict):
                value = value.get(part)
            else:
                return None
        return value
    return source


def resolve_node_inputs(
    params: list[ParamDef],
    variables: dict[str, Any],
) -> dict[str, Any]:
    """Resolve ParamDef list into {name: value} dict."""
    result: dict[str, Any] = {}
    for p in params:
        if p.source:
            result[p.name] = _resolve_ref(p.source, variables)
        else:
            result[p.name] = p.default
    return result


# ── Condition evaluator (simple string conditions) ────

def _resolve_bare_var(name: str, variables: dict[str, Any]) -> Any:
    """Resolve a bare variable name that may live under a node prefix."""
    # 1. Flat key lookup
    if name in variables:
        return variables[name]
    # 2. Try ${name} through _resolve_ref
    resolved = _resolve_ref(f"${{{name}}}", variables)
    if resolved is not None:
        return resolved
    # 3. Scan node outputs for field match
    for key, value in variables.items():
        if isinstance(value, dict) and name in value:
            return value[name]
    return None


def _eval_condition(condition: str | None, variables: dict[str, Any]) -> bool:
    """Evaluate a condition expression.

    Supports:
      - Single comparison: >, <, >=, <=, ==, !=
      - Compound: segments joined by && (AND logic)
    Example: "days_overdue > 0" or "mo_count > 0 && completeness < 50"
    """
    if condition is None:
        return True  # unconditional edge → always active

    import re

    # Compound condition: split by &&, all segments must be true
    if "&&" in condition:
        segments = [seg.strip() for seg in condition.split("&&")]
        return all(
            _eval_single_condition(seg, variables, re)
            for seg in segments
        )

    return _eval_single_condition(condition, variables, re)


def _eval_single_condition(
    condition: str, variables: dict[str, Any], re_module=None
) -> bool:
    """Evaluate a single comparison: <var> <op> <value>."""
    import re as _re
    if re_module is None:
        re_module = _re

    # Try simple comparison: <var> <op> <value>
    m = re_module.match(
        r'^(\S+)\s*(>=|<=|!=|==|>|<)\s*(.+)$',
        condition.strip()
    )
    if not m:
        # Fallback: treat as truthiness check
        resolved = _resolve_ref(condition, variables)
        return bool(resolved)

    var_name, op, raw_right = m.group(1), m.group(2), m.group(3).strip()

    left = _resolve_bare_var(var_name, variables)

    # Resolve right side
    right = raw_right
    if raw_right.startswith("${") and raw_right.endswith("}"):
        right = _resolve_ref(raw_right, variables)

    # Try numeric comparison
    if left is None:
        return False  # variable missing → condition fails, don't default to 0
    try:
        left_num = float(left)
        right_num = float(right)
    except (ValueError, TypeError):
        left_num = None
        right_num = None

    if left_num is not None and right_num is not None:
        if op in (">",):
            return left_num > right_num
        if op in ("<",):
            return left_num < right_num
        if op in (">=",):
            return left_num >= right_num
        if op in ("<=",):
            return left_num <= right_num

    # String comparison
    left_str = str(left) if left is not None else ""
    right_str = str(right)

    if op in ("==",):
        return left_str == right_str
    if op in ("!=",):
        return left_str != right_str
    if op in (">",):
        return left_str > right_str
    if op in ("<",):
        return left_str < right_str

    return False


# ── DAG helpers ─────────────────────────────────────────

def _build_graph(edges: list[EdgeDefinition]) -> dict[str, list[str]]:
    """Build adjacency list: {from_node: [to_node, ...]}."""
    graph: dict[str, list[str]] = {}
    for e in edges:
        graph.setdefault(e.from_node, []).append(e.to_node)
    return graph


def _can_execute_dynamic(
    node_id: str,
    graph: dict[str, list[str]],
    active: set[str],
    executed: set[str],
) -> bool:
    """Check if all active predecessors have completed."""
    predecessors = [src for src, targets in graph.items() if node_id in targets]
    for pred in predecessors:
        if pred in active and pred not in executed:
            return False
    return True


# ── WorkflowEngine ──────────────────────────────────────

class WorkflowEngine:
    """Synchronous DAG execution engine for short workflows.

    run(workflow_id, context) → {status, steps, receipt, outputs}
    No node_executions table — sync short flow, trace via logger + result.steps.

    Flows loaded via WorkflowStore (file-based interim → DB after Phase 1).
    DEBT(#store-file): replace file store with DB-backed store.
    """

    def __init__(self, store: Any = None):
        self._flows: dict[str, WorkflowDefinition] = {}
        self._store = store
        # Preload flows from store if available
        if self._store:
            self._reload_from_store()

    def _reload_from_store(self):
        """Reload all flows from the store into cache, keyed by workflow_id."""
        if not self._store:
            return
        for wf_id in self._store.list():
            flow = self._store.load(wf_id)
            if flow:
                self._flows[flow.workflow_id] = flow

    # ── Public API ──

    def run(
        self,
        workflow_id: str,
        input_data: dict[str, Any],
    ) -> dict[str, Any]:
        """Execute a workflow synchronously. Returns {status, steps, receipt, outputs}."""
        flow = self._flows.get(workflow_id)
        if not flow:
            return {
                "status": "failed",
                "steps": [],
                "receipt": None,
                "outputs": {},
                "error": f"Workflow not found: {workflow_id}",
            }

        ctx = ExecutionContext(
            workflow_id=workflow_id,
            input_data=input_data,
        )

        try:
            outputs = self._execute_sub_flow(flow, ctx)
            receipt = self._build_receipt(flow, ctx)
            return {
                "status": "completed",
                "steps": ctx.steps,
                "receipt": receipt,
                "outputs": outputs,
            }
        except Exception as e:
            logger.exception("Workflow %s failed", workflow_id)
            ctx.error = str(e)
            return {
                "status": "failed",
                "steps": ctx.steps,
                "receipt": None,
                "outputs": {},
                "error": str(e),
            }

    def _register_flow(self, flow_def: dict | WorkflowDefinition):
        """Register a workflow definition (used by tests before store exists)."""
        if isinstance(flow_def, dict):
            # Convert dict inputs to ParamDef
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
        else:
            flow = flow_def
        self._flows[flow.workflow_id] = flow

    # ── Core DAG loop ──

    def _execute_sub_flow(
        self,
        flow: WorkflowDefinition,
        ctx: ExecutionContext,
    ) -> dict[str, Any]:
        """Execute workflow using dynamic edge routing."""
        graph = _build_graph(flow.edges)
        active: set[str] = set()
        executed: set[str] = set()
        queue: deque[str] = deque()

        # Seed global variables
        for g in flow.globals:
            ctx.variables[f"global.{g.name}"] = g.default

        # Pre-execute start node
        start_node = flow.get_node("start")
        if start_node:
            logger.info("[%s] Pre-executing start node", ctx.workflow_id)
            start_outputs = self._execute_start_node(start_node, ctx)
            ctx.node_outputs["start"] = start_outputs
            ctx.variables["start"] = start_outputs
            for key, value in start_outputs.items():
                ctx.variables[f"start.{key}"] = value
            active.add("start")
            executed.add("start")
            _activate_next_nodes(
                "start", flow, graph, ctx, active, queue, _eval_condition
            )

        # Main queue loop
        while queue:
            node_id = queue.popleft()
            if node_id in executed:
                continue

            if not _can_execute_dynamic(node_id, graph, active, executed):
                queue.append(node_id)
                continue

            node = flow.get_node(node_id)
            if not node:
                executed.add(node_id)
                continue

            self._execute_node(node, ctx)
            executed.add(node_id)
            _activate_next_nodes(
                node_id, flow, graph, ctx, active, queue, _eval_condition
            )

        end_node = flow.get_node("end")
        return ctx.node_outputs.get("end", {}) if end_node else {}

    # ── Node execution (stripped repo) ──

    def _execute_node(
        self,
        node: NodeDefinition,
        ctx: ExecutionContext,
    ) -> None:
        """Execute a single node — stripped repo, logger + result.steps."""
        node_id = node.id
        node_type = node.type

        # Resolve input data for logging
        node_input: dict[str, Any] = {}
        if node_type == "start":
            node_input = {p.name: ctx.input_data.get(p.name, p.default) for p in node.input_params}
        else:
            node_input = resolve_node_inputs(node.input_params, ctx.variables)

        logger.info("[%s] Executing node: %s (%s)", ctx.workflow_id, node_id, node_type)
        logger.info("[%s] Node %s input: %s", ctx.workflow_id, node_id, node_input)

        step = {
            "node_id": node_id,
            "node_type": node_type,
            "input": node_input,
            "status": "running",
            "started_at": ctx._now(),
        }

        try:
            # Dispatch by type
            if node_type == "start":
                result = self._execute_start_node(node, ctx)
            elif node_type == "end":
                result = self._execute_end_node(node, ctx)
            elif node_type == "set_variable":
                result = self._execute_set_variable_node(node, ctx)
            elif node_type == "connector":
                result = self._execute_connector_node(node, ctx)
            elif node_type == "action":
                result = self._execute_action_node(node, ctx)
            else:
                raise ValueError(f"Unknown node type: {node_type}")

            logger.info("[%s] Node %s output: %s", ctx.workflow_id, node_id, result)

            # Store output for variable resolution
            ctx.node_outputs[node_id] = result
            ctx.variables[node_id] = result
            for key, value in result.items():
                ctx.variables[f"{node_id}.{key}"] = value

            step["status"] = "completed"
            step["output"] = result

        except Exception as e:
            logger.error("[%s] Node %s failed: %s", ctx.workflow_id, node_id, e)
            step["status"] = "failed"
            step["error"] = str(e)
            ctx.steps.append(step)
            raise

        step["finished_at"] = ctx._now()
        ctx.steps.append(step)

    # ── Node-type executors ──

    def _execute_start_node(
        self,
        node: NodeDefinition,
        ctx: ExecutionContext,
    ) -> dict[str, Any]:
        """Start node: pass through input_data."""
        return dict(ctx.input_data)

    def _execute_end_node(
        self,
        node: NodeDefinition,
        ctx: ExecutionContext,
    ) -> dict[str, Any]:
        """End node: return all node outputs."""
        return dict(ctx.node_outputs)

    def _execute_set_variable_node(
        self,
        node: NodeDefinition,
        ctx: ExecutionContext,
    ) -> dict[str, Any]:
        """Set global variable."""
        result: dict[str, Any] = {}
        for p in node.input_params:
            val = _resolve_ref(p.source, ctx.variables) if p.source else p.default
            ctx.variables[f"global.{p.name}"] = val
            result[p.name] = val
        return result

    def _execute_connector_node(
        self,
        node: NodeDefinition,
        ctx: ExecutionContext,
    ) -> dict[str, Any]:
        """Connector node: staged — returns echo of inputs for testing."""
        resolved = resolve_node_inputs(node.input_params, ctx.variables)
        logger.info("[%s] Connector %s (ref=%s) resolved: %s",
                     ctx.workflow_id, node.id, node.ref, resolved)
        # Stage 1: echo inputs; real connector execution in Step 5
        return {**resolved, "_connector_ref": node.ref}

    def _execute_action_node(
        self,
        node: NodeDefinition,
        ctx: ExecutionContext,
    ) -> dict[str, Any]:
        """Action node: dispatch to declarative executor."""
        action_type = node.action or "noop"
        resolved = resolve_node_inputs(node.input_params, ctx.variables)
        logger.info("[%s] Action %s (%s) resolved: %s",
                     ctx.workflow_id, node.id, action_type, resolved)
        return _execute_action(action_type, resolved)

    # ── Receipt builder ──

    def _build_receipt(
        self,
        flow: WorkflowDefinition,
        ctx: ExecutionContext,
    ) -> dict[str, Any]:
        """Build receipt data from workflow execution result.

        Engine produces receipt data (build_receipt semantics);
        proposal_action calls _append_receipt to persist. (Boundary rule 4)
        """
        return {
            "workflow_id": ctx.workflow_id,
            "category": flow.category,
            "status": "completed" if not ctx.error else "failed",
            "steps_count": len(ctx.steps),
            "timestamp": ctx._now(),
        }


# ── Edge activation ─────────────────────────────────────

def _activate_next_nodes(
    node_id: str,
    flow: WorkflowDefinition,
    graph: dict[str, list[str]],
    ctx: ExecutionContext,
    active: set[str],
    queue: deque[str],
    eval_fn=None,
) -> None:
    """Evaluate outgoing edges and activate matching branches."""
    if eval_fn is None:
        eval_fn = _eval_condition

    outgoing = [e for e in flow.edges if e.from_node == node_id]
    logger.info("[%s] Node %s has %d outgoing edges", ctx.workflow_id, node_id, len(outgoing))

    for edge in outgoing:
        cond_result = eval_fn(edge.condition, ctx.variables)
        logger.info("[%s] Edge %s→%s condition=%s → %s",
                     ctx.workflow_id, edge.from_node, edge.to_node,
                     edge.condition, cond_result)

        if cond_result:
            if edge.to_node not in active:
                active.add(edge.to_node)
                queue.append(edge.to_node)
                logger.info("[%s] Activated node: %s", ctx.workflow_id, edge.to_node)

            # Conditional edges use first-hit semantics (branch routing).
            # Unconditional edges all activate (fan-out).
            if edge.condition is not None:
                break
