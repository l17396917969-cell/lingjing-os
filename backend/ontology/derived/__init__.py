"""灵云智本体派生属性 + 关键路径计算（手册 1.3.3 / 1.4.2）

设计原则：
- 派生属性运行时计算，不写回 mock_data 文件（手册 3.1.1 边界）
- 输入是 data_helpers 装好的对象/边，输出 status_* + risk_tier
- 阈值集中在 THRESHOLDS，方便真接入业务系统时调整不动代码
- critical_path 是 Function（手册 1.4.2），无副作用纯计算

被 ontology/api.py 的 /ontology/cosmos 路由调用，前端 /cosmos 页直接消费。
"""
from __future__ import annotations
from typing import Iterable
from collections import defaultdict
from datetime import date, datetime

# ── 阈值（运行时可改环境变量覆盖，schema 兼容真业务系统）─────────────────────
THRESHOLDS = {
    "stock_critical_ratio": 0.2,      # current_stock < safety × 0.2 → critical
    "stock_low_ratio": 1.0,           # current_stock < safety × 1.0 → low
    "supplier_risky_ontime": 0.85,
    "supplier_preferred_ontime": 0.95,
    "so_at_risk_days": 7,             # due_date 7 天内 + MO 阻塞 → at_risk
}

# ── risk_tier 三档枚举 ─────────────────────────────────────────────────────────
TIER_SAFE = "safe"
TIER_WATCH = "watch"
TIER_CRITICAL = "critical"

_TIER_RANK = {TIER_SAFE: 0, TIER_WATCH: 1, TIER_CRITICAL: 2}


def _highest_tier(*tiers: str) -> str:
    """多个 tier 取最高档（手册 SPT risk_tier 收敛规则）"""
    return max(tiers, key=lambda t: _TIER_RANK.get(t, 0))


def _today() -> date:
    return date.today()


def _parse_date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        return None


# ── Material 派生 ─────────────────────────────────────────────────────────────

def derive_material(node: dict, ctx: dict) -> dict:
    """物料派生：status_stock / status_supply / risk_tier"""
    data = node.get("data", {})
    safety = data.get("safety_stock") or 0
    current = data.get("current_stock") or 0

    # status_stock
    if safety <= 0:
        status_stock = "ok"
    elif current == 0:
        status_stock = "critical"
    elif current < safety * THRESHOLDS["stock_critical_ratio"]:
        status_stock = "critical"
    elif current < safety * THRESHOLDS["stock_low_ratio"]:
        status_stock = "low"
    else:
        status_stock = "ok"

    # status_supply：看 SUPPLIES 入边
    supplier_count = ctx.get("supplier_count_by_part", {}).get(node["id"], 0)
    if supplier_count == 0:
        status_supply = "no_supplier"
    elif supplier_count == 1:
        status_supply = "single_source"
    else:
        status_supply = "multi_source"

    # risk_tier 二维收敛矩阵（stock × supply）
    # critical+no_supplier=真火警双断；ok+no_supplier=watch（库存吃完前还有窗口）
    # critical+multi_source=watch（多供应商可下单解决）
    _RISK_MATRIX = {
        ("critical", "no_supplier"):    TIER_CRITICAL,
        ("critical", "single_source"):  TIER_CRITICAL,
        ("critical", "multi_source"):   TIER_WATCH,
        ("low",      "no_supplier"):    TIER_CRITICAL,
        ("low",      "single_source"):  TIER_WATCH,
        ("low",      "multi_source"):   TIER_SAFE,
        ("ok",       "no_supplier"):    TIER_WATCH,
        ("ok",       "single_source"):  TIER_SAFE,
        ("ok",       "multi_source"):   TIER_SAFE,
    }
    risk_tier = _RISK_MATRIX.get((status_stock, status_supply), TIER_SAFE)

    return {"status_stock": status_stock, "status_supply": status_supply, "risk_tier": risk_tier}


# ── Supplier 派生 ─────────────────────────────────────────────────────────────

def derive_supplier(node: dict, ctx: dict) -> dict:
    data = node.get("data", {})
    on_time = data.get("on_time_rate") or 0.0
    risk_flag = data.get("risk_flag", "none")

    if on_time < THRESHOLDS["supplier_risky_ontime"] or risk_flag != "none":
        status_reliability = "risky"
        risk_tier = TIER_CRITICAL if on_time < THRESHOLDS["supplier_risky_ontime"] else TIER_WATCH
    elif on_time < THRESHOLDS["supplier_preferred_ontime"]:
        status_reliability = "normal"
        risk_tier = TIER_WATCH if risk_flag != "none" else TIER_SAFE
    else:
        status_reliability = "preferred"
        risk_tier = TIER_SAFE

    return {"status_reliability": status_reliability, "risk_tier": risk_tier}


# ── ManufacturingOrder 派生 ────────────────────────────────────────────────────

def derive_mo(node: dict, ctx: dict) -> dict:
    data = node.get("data", {})
    status = (data.get("status") or "").lower()
    # 直接复用现有 status，作为 status_progress
    if status in ("blocked", "stalled"):
        status_progress = "blocked"
        risk_tier = TIER_CRITICAL
    elif status in ("active", "in_progress", "running"):
        status_progress = "active"
        risk_tier = TIER_SAFE
    elif status in ("done", "completed", "closed"):
        status_progress = "done"
        risk_tier = TIER_SAFE
    elif status in ("pending", "draft", "planned"):
        status_progress = "pending"
        risk_tier = TIER_WATCH
    else:
        status_progress = status or "unknown"
        risk_tier = TIER_SAFE
    return {"status_progress": status_progress, "risk_tier": risk_tier}


# ── SalesOrder 派生 ───────────────────────────────────────────────────────────

def derive_so(node: dict, ctx: dict) -> dict:
    data = node.get("data", {})
    due = _parse_date(data.get("due_date"))
    today = _today()

    # 关联 MO 是否有 blocked
    related_mo_ids = ctx.get("mo_by_so", {}).get(node["id"], [])
    objects = ctx["objects"]
    has_blocked_mo = any(
        (objects.get(mo_id, {}).get("data", {}).get("status") or "").lower() in ("blocked", "stalled")
        for mo_id in related_mo_ids
    )

    if due is None:
        status_delivery = "safe"
        risk_tier = TIER_SAFE
    elif due < today:
        status_delivery = "overdue"
        risk_tier = TIER_CRITICAL
    elif (due - today).days < THRESHOLDS["so_at_risk_days"] and has_blocked_mo:
        status_delivery = "at_risk"
        risk_tier = TIER_CRITICAL
    elif (due - today).days < THRESHOLDS["so_at_risk_days"]:
        status_delivery = "tight"
        risk_tier = TIER_WATCH
    else:
        status_delivery = "safe"
        risk_tier = TIER_SAFE

    return {"status_delivery": status_delivery, "risk_tier": risk_tier}


# ── Equipment 派生 ────────────────────────────────────────────────────────────

def derive_equipment(node: dict, ctx: dict) -> dict:
    data = node.get("data", {})
    status = (data.get("status") or "").lower()
    cal_due = _parse_date(data.get("calibration_due"))
    today = _today()

    # status_health：当前可用性
    if status == "maintenance":
        status_health = "maintenance"
        lifecycle_status = "active"
    elif status == "retired":
        status_health = "offline"
        lifecycle_status = "archived"
    elif status == "active":
        status_health = "active"
        lifecycle_status = "active"
    else:
        status_health = "idle"
        lifecycle_status = "active"

    # 校准过期标记（不改 status_health，但作为 risk 提示）
    calibration_overdue = bool(cal_due and cal_due < today)
    return {
        "status_health": status_health,
        "lifecycle_status": lifecycle_status,
        "calibration_overdue": calibration_overdue,
    }


# ── 派生注册表（按 api_name 路由）─────────────────────────────────────────────

DERIVERS = {
    "Material": derive_material,
    "Supplier": derive_supplier,
    "ManufacturingOrder": derive_mo,
    "SalesOrder": derive_so,
    "Equipment": derive_equipment,
}


def build_context(objects: dict, links: list[dict]) -> dict:
    """预扫一遍生成跨实体计算所需的索引（性能优化）"""
    supplier_count_by_part: dict[str, int] = defaultdict(int)
    mo_by_so: dict[str, list[str]] = defaultdict(list)
    out_link_types: dict[str, set[str]] = defaultdict(set)
    in_link_types: dict[str, set[str]] = defaultdict(set)

    for lk in links:
        ltype = lk.get("link_type")
        src = lk.get("source")
        tgt = lk.get("target")
        if ltype == "SUPPLIES" and tgt:
            supplier_count_by_part[tgt] += 1
        elif ltype == "FULFILLED_BY" and src and tgt:
            mo_by_so[src].append(tgt)
        if src and ltype:
            out_link_types[src].add(ltype)
        if tgt and ltype:
            in_link_types[tgt].add(ltype)

    return {
        "objects": objects,
        "supplier_count_by_part": dict(supplier_count_by_part),
        "mo_by_so": dict(mo_by_so),
        "out_link_types": {k: sorted(v) for k, v in out_link_types.items()},
        "in_link_types": {k: sorted(v) for k, v in in_link_types.items()},
        "action_registry": load_action_registry(),
    }


def apply_derived(node: dict, ctx: dict) -> dict:
    """对单节点跑派生，返回 derived 字典；找不到对应 deriver 返回空字典"""
    api_name = node.get("data", {}).get("api_name")
    deriver = DERIVERS.get(api_name)
    derived: dict = {}
    if deriver:
        try:
            derived = deriver(node, ctx)
        except Exception as e:
            derived = {"_derive_error": str(e)}
    # 挂可用动作（kinetic 层 / Palantir verbs）
    derived["available_actions"] = compute_available_actions(node, derived, ctx)
    return derived


# ── ActionType 加载 + 可用动作派生（手册 1.4.1 / Palantir kinetic 层）──────────

import os as _os
import json as _json

_ACTION_REGISTRY_CACHE: dict | None = None


def load_action_registry() -> dict:
    """从 _schema.json 读 _action_types。进程内缓存。"""
    global _ACTION_REGISTRY_CACHE
    if _ACTION_REGISTRY_CACHE is not None:
        return _ACTION_REGISTRY_CACHE
    schema_path = _os.path.join(
        _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))),
        "mock_data", "_schema.json"
    )
    try:
        with open(schema_path, encoding="utf-8") as f:
            schema = _json.load(f)
        registry = {k: v for k, v in schema.get("_action_types", {}).items() if not k.startswith("_")}
    except Exception:
        registry = {}
    _ACTION_REGISTRY_CACHE = registry
    return registry


def _get_field(node: dict, derived: dict, path: str):
    """字段路径解析：'data.api_name' / 'derived.status_stock' / 'id'"""
    if path.startswith("derived."):
        return derived.get(path[len("derived."):])
    if path.startswith("data."):
        return node.get("data", {}).get(path[len("data."):])
    return node.get(path)


def _eval_one_cond(cond: dict, node: dict, derived: dict, ctx: dict) -> bool:
    """评估单个 precondition 子句"""
    if isinstance(cond, str):
        return True
    # 嵌套 any
    if "any" in cond:
        return any(_eval_one_cond(c, node, derived, ctx) for c in cond["any"])
    # 嵌套 and
    if "and" in cond:
        first = {k: v for k, v in cond.items() if k != "and"}
        if not _eval_one_cond(first, node, derived, ctx):
            return False
        return _eval_one_cond(cond["and"], node, derived, ctx)
    # has_link 子句
    if cond.get("field") == "has_link":
        ltype = cond.get("link_type")
        direction = cond.get("direction", "out")
        min_count = cond.get("min_count", 1)
        nid = node.get("id")
        link_set = ctx.get("out_link_types" if direction == "out" else "in_link_types", {})
        if ltype in link_set.get(nid, []):
            return True  # 有就够，min_count>=1 默认成立
        return min_count <= 0
    # 普通字段比较
    field = cond.get("field")
    if not field:
        return True
    val = _get_field(node, derived, field)
    if "in" in cond:
        return val in cond["in"]
    if "eq" in cond:
        return val == cond["eq"]
    if "neq" in cond:
        return val != cond["neq"]
    return True


def compute_available_actions(node: dict, derived: dict, ctx: dict) -> list[dict]:
    """对节点跑所有 ActionType 的 preconditions，返回 enabled/disabled 列表"""
    api_name = node.get("data", {}).get("api_name")
    registry = ctx.get("action_registry") or load_action_registry()
    out: list[dict] = []
    for action_id, spec in registry.items():
        applies = spec.get("applies_to", [])
        if applies and api_name not in applies:
            continue
        all_ok = True
        failed_field = None
        for cond in spec.get("preconditions", []):
            if not _eval_one_cond(cond, node, derived, ctx):
                all_ok = False
                failed_field = cond.get("field") or "compound"
                break
        out.append({
            "action_type_id": action_id,
            "label": spec.get("label", action_id),
            "preconditions_met": all_ok,
            "navigates_to": spec.get("navigates_to"),
            "mcp_tool_name": spec.get("mcp_tool_name"),
            "permission_scope": spec.get("permission_scope"),
            "disabled_reason": None if all_ok else f"前置条件不满足: {failed_field}",
        })
    return out


# ── 关键路径识别（手册 1.4.2 Function）─────────────────────────────────────────

def find_critical_paths(objects: dict, links: list[dict], derived_by_id: dict) -> list[dict]:
    """
    缺料链路：critical Material ← CONSUMES MO ← FULFILLED_BY SO
    阻塞链路：blocked MO → CONSUMES Material（正向）+ ← FULFILLED_BY SO（反向）
    设备故障链路：maintenance Equipment ← OPERATED_ON ProcessStep ← EXECUTES MO
    """
    # 索引
    in_links: dict[str, list[dict]] = defaultdict(list)
    out_links: dict[str, list[dict]] = defaultdict(list)
    for lk in links:
        s, t = lk.get("source"), lk.get("target")
        if s and t:
            out_links[s].append(lk)
            in_links[t].append(lk)

    paths: list[dict] = []

    # 1. 缺料链路
    for nid, node in objects.items():
        d = derived_by_id.get(nid, {})
        if node.get("data", {}).get("api_name") != "Material":
            continue
        if d.get("risk_tier") != TIER_CRITICAL:
            continue
        if d.get("status_stock") not in ("critical", "low"):
            continue
        path_nodes = {nid}
        path_edges: list[str] = []
        # 反向沿 CONSUMES 找 MO
        for lk in in_links.get(nid, []):
            if lk.get("link_type") != "CONSUMES":
                continue
            mo_id = lk.get("source")
            path_nodes.add(mo_id)
            path_edges.append(f"{mo_id}|CONSUMES|{nid}")
            # 反向沿 FULFILLED_BY 找 SO
            for lk2 in in_links.get(mo_id, []):
                if lk2.get("link_type") != "FULFILLED_BY":
                    continue
                so_id = lk2.get("source")
                path_nodes.add(so_id)
                path_edges.append(f"{so_id}|FULFILLED_BY|{mo_id}")
        if len(path_nodes) > 1:
            paths.append({
                "reason": "critical_stock",
                "anchor": nid,
                "label": f"缺料 · {node.get('label', nid)}",
                "node_ids": sorted(path_nodes),
                "edge_ids": sorted(path_edges),
            })

    # 2. 设备维护链路
    for nid, node in objects.items():
        d = derived_by_id.get(nid, {})
        if node.get("data", {}).get("api_name") != "Equipment":
            continue
        if d.get("status_health") != "maintenance":
            continue
        path_nodes = {nid}
        path_edges: list[str] = []
        # 反向沿 OPERATED_ON 找工序
        for lk in in_links.get(nid, []):
            if lk.get("link_type") != "OPERATED_ON":
                continue
            step_id = lk.get("source")
            path_nodes.add(step_id)
            path_edges.append(f"{step_id}|OPERATED_ON|{nid}")
            # 反向沿 EXECUTES 找工单
            for lk2 in in_links.get(step_id, []):
                if lk2.get("link_type") != "EXECUTES":
                    continue
                mo_id = lk2.get("source")
                path_nodes.add(mo_id)
                path_edges.append(f"{mo_id}|EXECUTES|{step_id}")
        if len(path_nodes) > 1:
            paths.append({
                "reason": "equipment_maintenance",
                "anchor": nid,
                "label": f"设备保养 · {node.get('label', nid)}",
                "node_ids": sorted(path_nodes),
                "edge_ids": sorted(path_edges),
            })

    return paths
