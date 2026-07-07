"""
workflow_engine API routes.

CRUD for workflow definitions + DAG validation + connector config validation.
"""

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException

from workflow_engine.models import WorkflowDefinition
from workflow_engine.store import WorkflowStore

router = APIRouter()

FLOWS_DIR = Path(__file__).parent / "flows"
_store = WorkflowStore(flows_dir=FLOWS_DIR)  # module-level singleton


# ── DAG validation ──────────────────────────────────────

def _validate_dag(flow: WorkflowDefinition) -> list[str]:
    """Validate workflow DAG. Returns list of errors (empty = valid)."""
    errors: list[str] = []

    # 1. Exactly 1 start / 1 end, with id == "start" / "end"
    starts = [n for n in flow.nodes if n.type == "start"]
    ends = [n for n in flow.nodes if n.type == "end"]
    if len(starts) != 1:
        errors.append(f"需要恰好 1 个 start 节点，当前 {len(starts)}")
    elif starts[0].id != "start":
        errors.append("start 节点的 id 必须为 'start'")
    if len(ends) != 1:
        errors.append(f"需要恰好 1 个 end 节点，当前 {len(ends)}")
    elif ends[0].id != "end":
        errors.append("end 节点的 id 必须为 'end'")

    # 2. Unique node IDs
    ids = [n.id for n in flow.nodes]
    if len(ids) != len(set(ids)):
        errors.append("存在重复的节点 ID")

    # 3. Edge endpoints must exist
    node_ids = set(ids)
    for e in flow.edges:
        if e.from_node not in node_ids:
            errors.append(f"边 from={e.from_node} 指向不存在的节点")
        if e.to_node not in node_ids:
            errors.append(f"边 to={e.to_node} 指向不存在的节点")

    # 4. start cannot be target, end cannot be source
    for e in flow.edges:
        if e.to_node in {s.id for s in starts}:
            errors.append(f"边 {e.from_node}→{e.to_node}：不可连向 start 节点")
        if e.from_node in {s.id for s in ends}:
            errors.append(f"边 {e.from_node}→{e.to_node}：end 节点不可有出边")

    # 4a. Same source: no mixing conditional + unconditional edges
    sorted_edges = sorted(flow.edges, key=lambda e: e.order)
    for nid in node_ids:
        out_edges = [e for e in sorted_edges if e.from_node == nid]
        has_cond = any(e.condition is not None for e in out_edges)
        has_uncond = any(e.condition is None for e in out_edges)
        if has_cond and has_uncond and len(out_edges) > 1:
            errors.append(f"节点 {nid} 的出口边禁止混用条件边和无条件边")

    # 5. No cycles (topological sort)
    in_degree: dict[str, int] = {n.id: 0 for n in flow.nodes}
    adj: dict[str, list[str]] = {n.id: [] for n in flow.nodes}
    for e in flow.edges:
        if e.from_node in adj:
            adj.setdefault(e.from_node, []).append(e.to_node)
            in_degree[e.to_node] = in_degree.get(e.to_node, 0) + 1

    queue = [nid for nid, deg in in_degree.items() if deg == 0]
    visited = 0
    while queue:
        nid = queue.pop(0)
        visited += 1
        for to_node in adj.get(nid, []):
            in_degree[to_node] -= 1
            if in_degree[to_node] == 0:
                queue.append(to_node)
    if visited != len(flow.nodes):
        errors.append("流程定义包含环路")

    # 6. Full reachability
    if not errors:
        start_id = starts[0].id
        end_id = ends[0].id

        # Forward: all nodes reachable from start
        reachable: set[str] = set()
        q = [start_id]
        reachable.add(start_id)
        while q:
            nid = q.pop(0)
            for to_node in adj.get(nid, []):
                if to_node not in reachable:
                    reachable.add(to_node)
                    q.append(to_node)
        all_ids = {n.id for n in flow.nodes}
        unreachable = all_ids - reachable
        if unreachable:
            errors.append(f"以下节点从 start 不可达：{', '.join(sorted(unreachable))}")

        # Reverse: all non-end nodes must reach end
        rev_adj: dict[str, list[str]] = {n.id: [] for n in flow.nodes}
        for e in flow.edges:
            rev_adj.setdefault(e.to_node, []).append(e.from_node)
        reaches_end: set[str] = set()
        q = [end_id]
        reaches_end.add(end_id)
        while q:
            nid = q.pop(0)
            for pred in rev_adj.get(nid, []):
                if pred not in reaches_end:
                    reaches_end.add(pred)
                    q.append(pred)
        dead_ends = (all_ids - {end_id}) - reaches_end
        if dead_ends:
            errors.append(f"以下节点无法到达 end：{', '.join(sorted(dead_ends))}")

    # 7. Sub-flow reference validation
    errors.extend(_validate_sub_flow_refs(flow))

    return errors


def _validate_sub_flow_refs(flow: WorkflowDefinition) -> list[str]:
    """Validate sub-flow references: missing, self-ref, cycles."""
    errors: list[str] = []
    sub_nodes = [n for n in flow.nodes if n.type == "sub_flow"]

    for n in sub_nodes:
        tid = n.target_workflow_id
        if not tid:
            errors.append(f"子流程节点 {n.id} 缺少 target_workflow_id")
            continue
        if tid == flow.workflow_id:
            errors.append(f"子流程节点 {n.id} 不可引用自身")
            continue

        target = _store.load(tid)
        if not target:
            errors.append(f"子流程节点 {n.id} 引用的流程 {tid} 不存在")
            continue

        # Indirect cycle detection
        if _has_cycle(tid, {flow.workflow_id}):
            errors.append(f"子流程节点 {n.id} 引用 {tid} 形成循环依赖")

    return errors


def _has_cycle(wf_id: str, visited: set) -> bool:
    """Check if wf_id creates a cycle given the visited set."""
    if wf_id in visited:
        return True
    visited.add(wf_id)
    target = _store.load(wf_id)
    if not target:
        return False
    for n in target.nodes:
        if n.type == "sub_flow" and n.target_workflow_id:
            if _has_cycle(n.target_workflow_id, visited.copy()):
                return True
    return False


# ── Helper: normalize empty conditions ────────────────────

def _normalize_edges(edges: list[dict]) -> list[dict]:
    """Normalize edge conditions: empty strings → None."""
    for e in edges:
        cond = e.get("condition")
        if cond is not None and (not isinstance(cond, str) or not cond.strip()):
            e["condition"] = None
    return edges


# ── Routes ────────────────────────────────────────────────

@router.get("/workflow/{workflow_id}")
def get_workflow(workflow_id: str):
    """Return a flow definition JSON for visualization."""
    flow = _store.load(workflow_id)
    if not flow:
        raise HTTPException(404, f"Workflow not found: {workflow_id}")
    return flow.model_dump(by_alias=True)


@router.get("/workflow")
def list_workflows():
    """List all workflow definitions (id + name + version + category + counts + updated_at)."""
    result = []
    seen: set[str] = set()
    for wid in _store.list():
        flow = _store.load(wid)
        if flow and flow.workflow_id not in seen:
            seen.add(flow.workflow_id)
            result.append({
                "workflow_id": flow.workflow_id,
                "name": flow.name,
                "version": flow.version,
                "category": flow.category,
                "status": flow.status,
                "node_count": len(flow.nodes),
                "edge_count": len(flow.edges),
                "updated_at": _store.mtime(wid),
            })
    return result


@router.post("/workflow/{workflow_id}")
def create_workflow(workflow_id: str, body: dict):
    """Create a new workflow definition."""
    if _store.load(workflow_id):
        raise HTTPException(409, f"Workflow {workflow_id} already exists")

    body["workflow_id"] = workflow_id
    body.setdefault("version", 1)
    body.setdefault("status", "draft")  # new flows start as draft; publish explicitly

    if "edges" in body:
        body["edges"] = _normalize_edges(body["edges"])

    flow = WorkflowDefinition(**body)
    errors = _validate_dag(flow)
    if errors:
        raise HTTPException(422, detail={"errors": errors})

    _store.save(flow)
    return flow.model_dump(by_alias=True)


@router.put("/workflow/{workflow_id}")
def update_workflow(workflow_id: str, body: dict):
    """Update a workflow definition with optimistic locking."""
    existing = _store.load(workflow_id)
    if not existing:
        raise HTTPException(404, f"Workflow not found: {workflow_id}")

    client_version = body.get("version")
    if client_version is None:
        raise HTTPException(400, "PUT 必须携带 version 字段")
    if client_version != existing.version:
        raise HTTPException(
            409,
            f"版本冲突：客户端 {client_version}，服务端 {existing.version}",
        )

    body["workflow_id"] = workflow_id
    body["version"] = existing.version + 1
    body.setdefault("status", existing.status)  # editing must not silently re-publish

    if "edges" in body:
        body["edges"] = _normalize_edges(body["edges"])

    flow = WorkflowDefinition(**body)
    errors = _validate_dag(flow)
    if errors:
        raise HTTPException(422, detail={"errors": errors})

    _store.save(flow)
    return flow.model_dump(by_alias=True)


@router.delete("/workflow/{workflow_id}")
def delete_workflow(workflow_id: str):
    """Delete a workflow definition. Refuses if referenced by other flows."""
    if not _store.load(workflow_id):
        raise HTTPException(404, f"Workflow not found: {workflow_id}")

    # Check if any other flow references this one as a sub-flow
    for wid in _store.list():
        if wid == workflow_id:
            continue
        flow = _store.load(wid)
        if flow:
            for n in flow.nodes:
                if n.type == "sub_flow" and n.target_workflow_id == workflow_id:
                    raise HTTPException(
                        409,
                        f"被流程 {wid} 引用，无法删除",
                    )

    _store.delete(workflow_id)
    return {"ok": True}


# ── Publish / unpublish ───────────────────────────────────

@router.post("/workflow/{workflow_id}/publish")
def publish_workflow(workflow_id: str):
    """Publish a flow → engine will load and execute it."""
    flow = _store.set_status(workflow_id, "published")
    if not flow:
        raise HTTPException(404, f"Workflow not found: {workflow_id}")
    return flow.model_dump(by_alias=True)


@router.post("/workflow/{workflow_id}/unpublish")
def unpublish_workflow(workflow_id: str):
    """Take a flow offline (back to draft) → engine stops loading it."""
    flow = _store.set_status(workflow_id, "draft")
    if not flow:
        raise HTTPException(404, f"Workflow not found: {workflow_id}")
    return flow.model_dump(by_alias=True)


# ── Connector validation ──────────────────────────────────

@router.post("/connector/validate")
def validate_connector_config(body: dict):
    """Validate connector config fields (no real connection test)."""
    errors: list[str] = []

    ctype = body.get("connector_type", "")
    if ctype not in ("sql", "rest_api"):
        errors.append(f"connector_type 必须为 sql 或 rest_api，当前 '{ctype}'")

    timeout = body.get("timeout_ms", 0)
    if not isinstance(timeout, (int, float)) or timeout <= 0:
        errors.append("timeout_ms 必须 > 0")

    retry = body.get("retry_count", 0)
    if not isinstance(retry, int) or retry < 0:
        errors.append("retry_count 必须 >= 0")

    method_id = body.get("method_id", "")
    if not method_id:
        errors.append("method_id 不能为空")

    if errors:
        raise HTTPException(422, detail={"errors": errors})

    return {
        "valid": True,
        "message": "配置校验通过（未执行真实连接测试）",
    }


# ── Workflow binding ─────────────────────────────────────

@router.post("/workflow-binding")
def set_workflow_binding(body: dict):
    """Bind a category to a workflow_id (data overlay, not source code).

    Body: {category, workflow_id}
    Writes to workflow_bindings.json — hot-effective, no restart.
    """
    from workflow_bindings import set_binding, load_bindings

    category = (body.get("category") or "").strip()
    workflow_id = (body.get("workflow_id") or "").strip()
    if not category:
        raise HTTPException(400, "category 不能为空")
    if not workflow_id:
        raise HTTPException(400, "workflow_id 不能为空")

    set_binding(category, workflow_id)
    # K7: 同步 card_scenarios.py — 确保新 category 有描述符条目
    try:
        import os as _os
        _sc_path = _os.path.join(_os.path.dirname(_os.path.dirname(__file__)), "ontology", "card_scenarios.py")
        from ontology.api import _append_card_scenario
        _append_card_scenario(_sc_path, category, category, "procurement")
    except Exception:
        pass
    return {"ok": True, "category": category, "workflow_id": workflow_id}


@router.get("/workflow-binding")
def list_workflow_bindings():
    """List all category→workflow_id bindings."""
    from workflow_bindings import load_bindings
    return load_bindings()


# ── Category meta ──────────────────────────────────────────

@router.get("/category-meta/{category}")
def get_category_meta(category: str):
    """返回 category 的 UI 处置元数据（单一真相源）。
    
    前端 ProposalActionPanel 从此端点取按钮文案、agent 身份、回执模板等，
    不自己维护 category→UI 映射。
    
    CATEGORY_META 的 lambda 字段（approve_message 等）传空 ctx 求值为占位文案；
    审批后的真实文案由 POST /action 返回的 receipt 覆盖。
    """
    from category_meta import resolve_category_meta

    meta = resolve_category_meta(category)

    # lambda 求值为占位字符串（空 ctx）
    empty_ctx: dict = {}
    empty_entry: dict = {}
    return {
        "category": category,
        "agent_role": meta.get("agent_role", "procurement"),
        "agent_label": meta.get("agent_label", "采购助手"),
        "confirm_label": meta.get("confirm_label", "确认下达"),
        "reject_label": meta.get("reject_label", "否决"),
        "receipt_approved": _eval_msg(meta.get("approve_receipt"), empty_ctx, empty_entry),
        "receipt_rejected": _eval_msg(meta.get("reject_receipt"), empty_ctx, empty_entry),
        "show_alternatives": meta.get("show_alternatives", False),
        "show_po_details": meta.get("show_po_details", False),
    }


def _eval_msg(fn, ctx: dict, entry: dict) -> str:
    """安全求值 lambda：传空 ctx → 占位文案。"""
    try:
        result = fn(ctx, entry) if callable(fn) else str(fn or "")
        return str(result)
    except Exception:
        return ""
