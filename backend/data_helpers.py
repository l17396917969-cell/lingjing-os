"""灵云智 Layer 2 通用数据查询 helper（按 Palantir Foundry Ontology 模式设计）

设计原则：
- 单一真相源：所有视图（图谱 / 卡片 / 时间线）都从这层 helper 取数据
- 数据源切换无感：Neo4j 可用走 Cypher 查询，不可用自动降级 JSON
- schema 严格对齐 Foundry：Object + Link + Property 三层

接入真实业务后：
- mock_data/objects/*.json 由 PLM/WMS/MES 实时数据替换（同 schema）
- 或 Neo4j 数据库由数据工程师持续更新
- 业务代码（卡片 API / 图谱 API）零改动

参考记忆：[[lingjing-mock-as-truth-source]]
"""

from __future__ import annotations
import json
import os
from typing import Any
from collections import defaultdict

_BASE = os.path.join(os.path.dirname(__file__), "mock_data")
_OBJECTS_DIR = os.path.join(_BASE, "objects")
_LINKS_DIR = os.path.join(_BASE, "links")

# 决策写回 overlay：approve 后把对象的派生处置态（如 PO 已催单/加急中）写到这里，
# 读取时合并进对象 data，让 cosmos/工作面跨视图显示已处理态。mock_data 保持干净真相源不动。
# 跨进程：8083 写 overlay 文件，8082 靠 _load_all_objects 的 mtime 签名感知变更并重建合并缓存。
_OVERLAY_PATH = os.path.join(os.path.dirname(__file__), "data", "overlay", "object_state.json")

# ── 内存缓存：进程内首次读取后常驻 ──────────────────────────────────────────
_base_objects_cache: dict[str, dict] | None = None   # 纯 mock 基线
_objects_cache: dict[str, dict] | None = None         # 基线 + overlay 合并结果
_overlay_sig: float | None = None                     # 构建合并缓存时 overlay 文件的 mtime
_links_cache: list[dict] | None = None
_link_index_cache: dict | None = None


def _load_base_objects() -> dict[str, dict]:
    """读取所有 ObjectType 实例（纯 mock 基线，不含 overlay），按 id 索引。"""
    global _base_objects_cache
    if _base_objects_cache is not None:
        return _base_objects_cache

    result: dict[str, dict] = {}
    for fname in os.listdir(_OBJECTS_DIR):
        if not fname.endswith(".json"):
            continue
        path = os.path.join(_OBJECTS_DIR, fname)
        try:
            with open(path, encoding="utf-8") as f:
                items = json.load(f)
        except Exception:
            continue
        if not isinstance(items, list):
            continue
        for item in items:
            node_id = item.get("id")
            if not node_id:
                continue
            result[node_id] = _to_graph_node(item, fname.replace(".json", ""))
    _base_objects_cache = result
    return result


def _read_overlay() -> dict[str, dict]:
    """读对象态 overlay 文件，缺失/损坏返回空。"""
    try:
        with open(_OVERLAY_PATH, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _overlay_mtime() -> float:
    try:
        return os.path.getmtime(_OVERLAY_PATH)
    except OSError:
        return 0.0


def _merge_overlay(base: dict[str, dict]) -> dict[str, dict]:
    """把 overlay 的 patch 合并进对象 data。base 不被修改（浅拷贝改写命中节点）。"""
    overlay = _read_overlay()
    if not overlay:
        return base
    merged = dict(base)
    for node_id, patch in overlay.items():
        node = merged.get(node_id)
        if not node or not isinstance(patch, dict):
            continue
        merged[node_id] = {**node, "data": {**node["data"], **patch}}
    return merged


def _load_all_objects() -> dict[str, dict]:
    """读取所有 ObjectType 实例（基线 + overlay 合并），按 id 索引。
    返回：{node_id: {id, label, fill, size, data}, ...}
    overlay 文件 mtime 变化时自动重建合并缓存，无需重启进程。
    """
    global _objects_cache, _overlay_sig
    base = _load_base_objects()
    sig = _overlay_mtime()
    if _objects_cache is not None and _overlay_sig == sig:
        return _objects_cache
    _objects_cache = _merge_overlay(base)
    _overlay_sig = sig
    return _objects_cache


_FILL_BY_API_NAME = {
    "Material": "#8b5cf6",
    "Supplier": "#22c55e",
    "ManufacturingOrder": "#f59e0b",
    "SalesOrder": "#0ea5e9",
    "ProcessStep": "#3b82f6",
    "ProcessRoute": "#6366f1",
    "Equipment": "#06b6d4",
    "PurchaseOrder": "#0891b2",
    "Event": "#ef4444",
    "Technician": "#06b6d4",
}

_API_NAME_BY_FILE = {
    "materials": "Material",
    "suppliers": "Supplier",
    "manufacturing_orders": "ManufacturingOrder",
    "sales_orders": "SalesOrder",
    "process_steps": "ProcessStep",
    "process_routes": "ProcessRoute",
    "equipment": "Equipment",
    "purchase_orders": "PurchaseOrder",
}


def _to_graph_node(raw: dict, file_basename: str) -> dict:
    """把实例数据转成 reagraph 节点格式，schema 与 Neo4j 输出对齐。"""
    api_name = _API_NAME_BY_FILE.get(file_basename, "Unknown")
    if api_name == "PurchaseOrder":
        # PO 节点须显示采购单号，不能降级到 part_name（否则与 Material 节点重名、看不出是哪张单）
        label = raw.get("reference") or raw.get("po_id") or raw.get("id")
    else:
        label = (
            raw.get("part_name")
            or raw.get("name")
            or raw.get("ref")
            or raw.get("step_name")
            or raw.get("route_name")
            or raw.get("supplier_id")
            or raw.get("id")
        )
    return {
        "id": raw["id"],
        "label": label,
        "fill": _FILL_BY_API_NAME.get(api_name, "#6b7280"),
        "size": 8,
        "data": {
            "nodeType": "ObjectType",
            "api_name": api_name,
            "group": raw.get("domain", "default"),
            **{k: v for k, v in raw.items() if k != "id"},
        },
    }


def _load_all_links() -> list[dict]:
    """读取所有 LinkType 关系。
    返回：[{source, target, link_type, ...extra}, ...]
    """
    global _links_cache
    if _links_cache is not None:
        return _links_cache

    result: list[dict] = []
    for fname in os.listdir(_LINKS_DIR):
        if not fname.endswith(".json"):
            continue
        path = os.path.join(_LINKS_DIR, fname)
        try:
            with open(path, encoding="utf-8") as f:
                items = json.load(f)
        except Exception:
            continue
        if isinstance(items, list):
            result.extend(items)
    _links_cache = result
    return result


def _build_link_index() -> dict:
    """构建邻居索引：{node_id: [(neighbor_id, link_type, direction, extra), ...]}"""
    global _link_index_cache
    if _link_index_cache is not None:
        return _link_index_cache

    index: dict[str, list] = defaultdict(list)
    for link in _load_all_links():
        src = link.get("source")
        tgt = link.get("target")
        ltype = link.get("link_type", "RELATED")
        if not src or not tgt:
            continue
        extra = {k: v for k, v in link.items() if k not in ("source", "target", "link_type")}
        index[src].append((tgt, ltype, "out", extra))
        index[tgt].append((src, ltype, "in", extra))
    _link_index_cache = dict(index)
    return _link_index_cache


# ── 数据源适配层（mock → WMS/MES 契约）────────────────────────────────────────
# DATA_SOURCE=mock 时，_fetch_source_data 经这层把 mock 对象 reshape 成
# _call_mcp_tool(InvenTree/Dolibarr) 原本返回的契约，下游 _build_events_and_summary 零改。
# 接真系统时 DATA_SOURCE=inventree，本层不参与。参考 [[lingjing-mock-as-truth-source]]

# 工单状态：mock 用小写枚举，下游 _build_events_and_summary 按首字母大写匹配
_WO_STATUS_MAP = {
    "draft": "Draft",
    "validated": "Validated",
    "in_progress": "In Progress",
    "produced": "Produced",
    "cancelled": "Cancelled",
}


def _objects_by_api(api_name: str) -> list[dict]:
    return [
        n for n in _load_all_objects().values()
        if n.get("data", {}).get("api_name") == api_name
    ]


def mock_low_stock() -> list[dict]:
    """Material 中 current_stock < safety_stock 的项 → wms_list_low_stock 契约。"""
    out = []
    for n in _objects_by_api("Material"):
        d = n["data"]
        in_stock = d.get("current_stock", 0) or 0
        min_stock = d.get("safety_stock", 0) or 0
        if in_stock < min_stock:
            out.append({
                "id": n["id"],
                "name": d.get("part_name") or n["label"],
                "in_stock": in_stock,
                "minimum_stock": min_stock,
                "shortage": min_stock - in_stock,
                "status": "CRITICAL" if in_stock == 0 else "LOW",
            })
    return out


def mock_work_orders() -> list[dict]:
    """ManufacturingOrder → mes_list_work_orders 契约。"""
    out = []
    for n in _objects_by_api("ManufacturingOrder"):
        d = n["data"]
        raw_status = (d.get("status") or "").lower()
        out.append({
            "id": n["id"],
            "ref": d.get("ref") or n["label"],
            "product_id": d.get("customer_order_ref"),
            "product_label": d.get("product_label") or d.get("current_step"),
            "qty_to_produce": d.get("qty_planned"),
            "status_code": raw_status,
            "status": _WO_STATUS_MAP.get(raw_status, d.get("status") or ""),
            "note": d.get("note"),
        })
    return out


def mock_parts() -> list[dict]:
    """全部 Material → wms_list_parts 契约。"""
    out = []
    for n in _objects_by_api("Material"):
        d = n["data"]
        out.append({
            "id": n["id"],
            "name": d.get("part_name") or n["label"],
            "description": d.get("description"),
            "minimum_stock": d.get("safety_stock", 0) or 0,
            "in_stock": d.get("current_stock", 0) or 0,
        })
    return out


def mock_suppliers() -> list[dict]:
    """全部 Supplier → wms_list_suppliers 契约。含完整字段供态势仪表盘聚合。"""
    out = []
    for n in _objects_by_api("Supplier"):
        d = n["data"]
        out.append({
            "id": n["id"],
            "supplier_id": d.get("supplier_id"),
            "name": d.get("name") or d.get("supplier_id") or n["label"],
            "on_time_rate": d.get("on_time_rate"),
            "on_time_rate_prev": d.get("on_time_rate_prev"),
            "risk_flag": d.get("risk_flag"),
            "tier": d.get("tier"),
        })
    return out


def mock_purchase_orders() -> list[dict]:
    """全部 PurchaseOrder 原始数据，供供应商风险/消息种子聚合。"""
    out = []
    for n in _objects_by_api("PurchaseOrder"):
        d = n["data"]
        out.append({
            "id": n["id"],
            "po_id": d.get("po_id"),
            "reference": d.get("reference"),
            "supplier_id": d.get("supplier_id"),
            "part_name": d.get("part_name"),
            "qty_ordered": d.get("qty_ordered"),
            "qty_received": d.get("qty_received", 0),
            "status": d.get("status"),
            "expected_arrival": d.get("expected_arrival"),
            "actual_arrival": d.get("actual_arrival"),
        })
    return out


def mock_materials() -> list[dict]:
    """全部 Material 原始数据，供物料缺口聚合。"""
    out = []
    for n in _objects_by_api("Material"):
        d = n["data"]
        out.append({
            "id": n["id"],
            "part_name": d.get("name") or d.get("part_name") or n.get("label", ""),
            "in_stock": d.get("in_stock", 0),
            "min_stock": d.get("min_stock", d.get("safety_stock", 0)),
            "unit": d.get("unit", "件"),
        })
    return out


# ── 公共查询 API（业务代码调这层） ─────────────────────────────────────────────


def get_object(node_id: str) -> dict | None:
    """按 id 查单个对象，返回完整 graph node 格式。"""
    return _load_all_objects().get(node_id)


def get_part(part_name: str) -> dict | None:
    """按 partName 查物料对象。精确没命中时退化到模糊匹配（label/id 包含），
    用于支持用户输入短词（如"Polyfuse"匹配"part:Polyfuse 1A 1812"）。"""
    exact = get_object(f"part:{part_name}")
    if exact:
        return exact
    objects = _load_all_objects()
    q = part_name.lower().strip()
    if not q:
        return None
    for obj_id, node in objects.items():
        if not obj_id.startswith("part:"):
            continue
        if q in obj_id.lower() or q in str(node.get("label", "")).lower():
            return node
    return None


def get_mo(ref: str) -> dict | None:
    """按 ref 查工单对象。"""
    return get_object(f"mo:{ref}")


def get_supplier(supplier_id: str) -> dict | None:
    return get_object(f"supplier:{supplier_id}")


def search_object(query: str) -> dict | None:
    """模糊匹配：按 label / api_name / id 找第一个匹配的对象。"""
    objects = _load_all_objects()
    q = query.lower().strip()
    if not q:
        return None
    # 精确 id 匹配
    if query in objects:
        return objects[query]
    # 各前缀拼接匹配
    for prefix in ("part:", "mo:", "supplier:", "so:", "workstep:", "route:", "event:", "equipment:"):
        candidate_id = f"{prefix}{query}"
        if candidate_id in objects:
            return objects[candidate_id]
    # 模糊匹配 label
    for node in objects.values():
        if q in str(node.get("label", "")).lower():
            return node
        if q in str(node.get("id", "")).lower():
            return node
    return None


def get_neighbors(node_id: str, depth: int = 1, limit: int = 60) -> dict:
    """以 node_id 为中心，拉 N 跳邻居子图。
    返回：{nodes: [...], edges: [...], center: node_id}
    边格式与 reagraph 对齐。
    """
    objects = _load_all_objects()
    index = _build_link_index()

    if node_id not in objects:
        return {"nodes": [], "edges": [], "center": None}

    visited = {node_id}
    frontier = [node_id]
    edges_set = set()
    edges_out: list[dict] = []
    depth = max(1, min(depth, 3))

    for _ in range(depth):
        next_frontier = []
        for nid in frontier:
            for neighbor_id, ltype, direction, extra in index.get(nid, []):
                if neighbor_id not in visited:
                    visited.add(neighbor_id)
                    next_frontier.append(neighbor_id)
                # 边去重
                src, tgt = (nid, neighbor_id) if direction == "out" else (neighbor_id, nid)
                edge_key = f"{src}|{ltype}|{tgt}"
                if edge_key in edges_set:
                    continue
                edges_set.add(edge_key)
                edges_out.append({
                    "id": edge_key,
                    "source": src,
                    "target": tgt,
                    "label": ltype,
                    **{k: v for k, v in extra.items() if k in ("qty_required", "qty_in_stock", "sequence", "completed_at", "electrical_compat", "mechanical_compat", "process_compat", "cost_diff_pct")},
                })
                if len(visited) >= limit:
                    break
            if len(visited) >= limit:
                break
        if len(visited) >= limit:
            break
        frontier = next_frontier

    nodes_out = []
    center_node = objects[node_id]
    # 中心节点放大 + 标记
    center_node = {**center_node, "size": 14, "data": {**center_node["data"], "isCenter": True}}
    nodes_out.append(center_node)
    for nid in visited:
        if nid == node_id:
            continue
        if nid in objects:
            nodes_out.append(objects[nid])

    return {"nodes": nodes_out, "edges": edges_out, "center": node_id}


def get_neighbors_by_link(node_id: str, link_type: str, direction: str = "any") -> list[dict]:
    """按 LinkType 拉邻居（用于卡片字段：受影响工单 / 关键物料 / 替代件等）。
    direction: 'out' (node 是 source) / 'in' (node 是 target) / 'any'
    返回：[{neighbor_node, extra_link_fields}, ...]
    """
    objects = _load_all_objects()
    index = _build_link_index()
    result = []
    for neighbor_id, ltype, dir_, extra in index.get(node_id, []):
        if ltype != link_type:
            continue
        if direction != "any" and direction != dir_:
            continue
        nb = objects.get(neighbor_id)
        if not nb:
            continue
        result.append({"node": nb, "link": {"link_type": ltype, "direction": dir_, **extra}})
    return result


def get_impact_chain(part_name: str, max_orders: int = 10) -> list[dict]:
    """物料影响链：找出该物料关联的所有工单 + 工单对应的销售订单 + 客户。
    用于"受影响工单"卡片 / 影响范围卡片。
    """
    part_id = f"part:{part_name}"
    mos = get_neighbors_by_link(part_id, "CONSUMES", direction="in")  # MO CONSUMES Material
    objects = _load_all_objects()

    chain = []
    for entry in mos[:max_orders]:
        mo_node = entry["node"]
        link_extra = entry["link"]
        mo_id = mo_node["id"]
        # 找对应的 SO
        so_links = get_neighbors_by_link(mo_id, "FULFILLED_BY", direction="in")
        so_node = so_links[0]["node"] if so_links else None
        chain.append({
            "mo": mo_node["data"],
            "so": so_node["data"] if so_node else None,
            "qty_required": link_extra.get("qty_required"),
            "qty_in_stock": link_extra.get("qty_in_stock"),
            "shortage": (link_extra.get("qty_required", 0) or 0) - (link_extra.get("qty_in_stock", 0) or 0),
        })
    # 按工单交期升序（紧迫度优先）
    chain.sort(key=lambda c: c["mo"].get("due_date", "9999-12-31"))
    return chain


def get_critical_parts(mo_ref: str) -> list[dict]:
    """工单关键物料：列出该工单消耗的所有物料 + 短缺数量 + 风险等级。
    用于"关键物料"卡片。
    """
    mo_id = f"mo:{mo_ref}"
    parts = get_neighbors_by_link(mo_id, "CONSUMES", direction="out")  # MO CONSUMES Material
    result = []
    for entry in parts:
        part_node = entry["node"]
        link_extra = entry["link"]
        qty_req = link_extra.get("qty_required", 0) or 0
        qty_stock = link_extra.get("qty_in_stock", 0) or 0
        shortage = max(qty_req - qty_stock, 0)
        risk = part_node["data"].get("risk_level", "low")
        # 按缺口推升风险
        if shortage > 0:
            risk = "high" if risk == "high" or shortage >= qty_req else "medium"
        result.append({
            "part_name": part_node["data"].get("part_name") or part_node["label"],
            "qty_required": qty_req,
            "qty_in_stock": qty_stock,
            "shortage": shortage,
            "risk": risk,
            "note": part_node["data"].get("description") or "",
        })
    # 按风险 desc 排序
    risk_order = {"high": 0, "medium": 1, "low": 2}
    result.sort(key=lambda r: risk_order.get(r["risk"], 3))
    return result


# ── 决策写回 overlay（approve 后写对象态，跨视图显示已处理）────────────────────


def get_object_overlay(node_id: str) -> dict:
    """取某对象当前的 overlay patch（无则空 dict）。"""
    return _read_overlay().get(node_id) or {}


def set_object_overlay(node_id: str, patch: dict) -> None:
    """把 patch 合并写入 node_id 的 overlay，并清缓存让本进程立即生效。
    其他进程靠 _load_all_objects 的 mtime 签名感知文件变化。原子写避免读到半截。
    """
    overlay = _read_overlay()
    cur = overlay.get(node_id) or {}
    cur.update(patch)
    overlay[node_id] = cur
    os.makedirs(os.path.dirname(_OVERLAY_PATH), exist_ok=True)
    tmp = _OVERLAY_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(overlay, f, ensure_ascii=False, indent=2)
    os.replace(tmp, _OVERLAY_PATH)
    reset_cache()


def reset_cache():
    """开发期热更：清缓存让新数据立刻生效。"""
    global _base_objects_cache, _objects_cache, _overlay_sig, _links_cache, _link_index_cache
    _base_objects_cache = None
    _objects_cache = None
    _overlay_sig = None
    _links_cache = None
    _link_index_cache = None
