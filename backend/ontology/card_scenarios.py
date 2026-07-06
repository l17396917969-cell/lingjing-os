"""决策卡场景描述符注册表。

加一个走 _build_decision_items 渲染路径的业务场景 = 这里追加一条 CardScenario，
消费函数（_build_urgency / _build_primary_action / _build_decision_items）查表即可，
不再逐场景手接 elif / 排除链。

每条描述符的 summary / urgency / primary_action / impact_meta 从 ontology/api.py 原
逐场景分支逐字搬入（byte-identical 门控保证），并补齐前端此前散在 DecisionCards.tsx
的 meta_chips / deep_query / detail_route（设备校准的这三项是本轮新补的承接缺口）。

不纳入：采购默认线（EVT-MISS/WARN/URG/WO，走消费函数原 else 兜底）、工艺员独立管道
（substitution / process_revision，走 _build_engineer_decision_items）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional
from urllib.parse import urlencode


@dataclass(frozen=True)
class CardScenario:
    key: str                                   # 场景标识（与 orchestrator proposal category 对齐）
    event_prefix: str                          # 事件号前缀（默认匹配用）
    app_id: str                                # 事件 appId
    agent_role: str
    agent_label: str
    summary: Callable[[dict, str], str]        # (data, part_name) -> summary
    urgency: Callable[[dict, dict], dict]      # (evt, data) -> {label, level}
    primary_action: Callable[[dict], dict]     # (evt) -> {label, type}
    impact_meta: Callable[[dict], dict]        # (data) -> impact_meta 增量（snake_case 键）
    meta_chips: Callable[[dict], list]         # (item) -> 前端"关键数据"行
    deep_query: Callable[[dict], str]          # (item) -> 深度分析问句
    detail_route: Callable[[dict], Optional[str]]  # (item) -> 详情 targetPath
    matcher: Optional[Callable[[str, dict], bool]] = None  # 自定义匹配（默认 startswith）
    # ── 阶段2：事件构建去重。命中 proposal_category 的提案派生事件，event_factory
    # 把 context 包成事件 dict（返回 None = 该提案跳过）。无 factory 的场景（warn_replenish
    # 走 _enrich_warn_events_with_proposals 升级既有事件，不新建）保持 None。[[card_scenarios]]
    proposal_category: str = ""                     # orchestrator proposal.category
    context_key: str = ""                           # proposal 上挂的 *_context 键
    event_factory: Optional[Callable[[dict, dict, str], Optional[dict]]] = None  # (ctx, proposal, now) -> event|None
    # ── 回执文案：把 orchestrator receipt 包成时间轴条目的语义部件（action/trigger/stage/
    # evidence）。命中 scenario_by_category(receipt.category) 且 receipt 非 None 时，
    # _merge_orchestrator_receipts 查表取代 per-category elif。无 receipt 的场景（采购默认线
    # po_expedite/po_confirm_shipment 走 else 兜底、substitution 走独立分支）保持 None。[[card_scenarios]]
    receipt: Optional[Callable[[dict], dict]] = None  # (rctx) -> {action, trigger, stage, evidenceLabel, evidenceUrl}


# ── 通用 deep_query 兜底（EVT-EARLY / EVT-WARN-PROP 复用 buildDeepQuery 通用分支）──
def _generic_deep(item: dict) -> str:
    if item.get("partName"):
        return f"{item['partName']} 这件物料的库存水位、供应商履约率和最近事件怎么样？"
    return f"请深入分析这个事项：{item.get('summary', '')}"


def _material_shortage_route(item: dict) -> str:
    eid = item.get("sourceEventId")
    return f"/workbench/material-shortage?eventId={eid}" if eid else "/workbench/material-shortage"


# ══ EVT-EARLY 齐套率预警（工单维度）══════════════════════════════════════════
def _early_summary(data: dict, part_name: str) -> str:
    mo_ref = data.get("trigger_mo", "")
    completeness = data.get("completeness_pct", 0)
    risky_count = data.get("all_risky_count", 0)
    customer = data.get("customer", "")
    if mo_ref:
        return f"工单 {mo_ref}{'(' + customer + ')' if customer else ''} 齐套率 {completeness}%"
    return f"齐套率预警:{risky_count} 件物料未达交付量"


def _early_urgency(evt: dict, data: dict) -> dict:
    completeness_pct = data.get("completeness_pct", 100)
    if completeness_pct <= 30:
        return {"label": "齐套率严重不足,今日必拍", "level": "critical"}
    elif completeness_pct <= 50:
        return {"label": "齐套率偏低,3 天内决策", "level": "high"}
    else:
        return {"label": "齐套率走低,本周关注", "level": "medium"}


def _early_meta(data: dict) -> dict:
    return {
        "risky_parts_count": data.get("all_risky_count", 0),
        "mo_ref": data.get("trigger_mo", ""),
    }


def _early_chips(item: dict) -> list:
    chips = []
    n = item.get("riskyPartsCount")
    if n and n > 0:
        chips.append(f"{n} 件物料未达交付量")
    return chips


# ══ EVT-WARN-PROP 库存逼近（物料维度，is_warn_replenish 标识）═════════════════
def _warn_summary(data: dict, part_name: str) -> str:
    ratio = data.get("ratio_to_safety_pct", 0)
    return f"{part_name} 库存逼近 {ratio}%"


def _warn_urgency(evt: dict, data: dict) -> dict:
    ratio = data.get("ratio_to_safety_pct", 100)
    if ratio <= 25:
        return {"label": "已逼近安全线 25%,本周内拍板", "level": "high"}
    elif ratio <= 50:
        return {"label": "库存走低,本月关注", "level": "medium"}
    else:
        return {"label": "库存逼近安全线,持续监控", "level": "medium"}


def _warn_meta(data: dict) -> dict:
    in_stock = data.get("in_stock", 0) or 0
    safety = data.get("safety_stock", 0) or 0
    return {
        "warn_in_stock": round(float(in_stock)),
        "warn_safety_stock": round(float(safety)),
        "warn_shortage_to_safety": data.get("shortage_to_safety", 0),
    }


def _warn_chips(item: dict) -> list:
    return []


# ══ EVT-PO-OVERDUE 采购订单逾期（订单维度）═══════════════════════════════════
def _po_overdue_summary(data: dict, part_name: str) -> str:
    po_ref = data.get("po_reference", "")
    return f"{po_ref} 采购逾期"


def _po_overdue_urgency(evt: dict, data: dict) -> dict:
    days = data.get("days_overdue", 0)
    if days >= 5:
        return {"label": "今日必拍", "level": "critical"}
    elif days >= 3:
        return {"label": "3 天内拍板", "level": "high"}
    else:
        return {"label": "本周内", "level": "medium"}


def _po_overdue_action(evt: dict) -> dict:
    return {"label": "催单", "type": "confirm"}


def _po_overdue_meta(data: dict) -> dict:
    on_time_rate = data.get("supplier_on_time_rate")
    on_time_pct = int(on_time_rate * 100) if isinstance(on_time_rate, (int, float)) else None
    return {
        "po_supplier_name": data.get("supplier_name", ""),
        "po_supplier_on_time_pct": on_time_pct,
        "po_supplier_risk_flag": data.get("supplier_risk_flag", "none"),
        "po_qty_ordered": data.get("qty_ordered", 0),
        "po_part_name": data.get("name", ""),
        "po_reference": data.get("po_reference", ""),
        "po_days_overdue": data.get("days_overdue", 0),
        "po_expected_arrival": data.get("expected_arrival", ""),
    }


def _po_overdue_chips(item: dict) -> list:
    chips = []
    if item.get("poDaysOverdue") and item["poDaysOverdue"] > 0:
        chips.append(f"已逾 {item['poDaysOverdue']} 天")
    if item.get("poSupplierName") and isinstance(item.get("poSupplierOnTimePct"), int):
        chips.append(f"{item['poSupplierName']} 履约率 {item['poSupplierOnTimePct']}%")
    if item.get("poPartName") and item.get("poQtyOrdered"):
        chips.append(f"{item['poPartName']} × {item['poQtyOrdered']} 件")
    return chips


def _po_overdue_deep(item: dict) -> str:
    if not item.get("poReference"):
        return _generic_deep(item)
    segs = []
    if item.get("poPartName"):
        segs.append(item["poPartName"])
    if item.get("poSupplierName"):
        segs.append(f"供应商 {item['poSupplierName']}")
    tail = f"{' / '.join(segs)} 历史履约情况如何，有没有备选方案？" if segs else "历史履约和备选方案如何？"
    return f"{item['poReference']} 这张采购单逾期了，{tail}"


# ══ EVT-PO-ATRISK 采购订单逾期风险预测（订单维度，雷达）═══════════════════════
def _po_atrisk_summary(data: dict, part_name: str) -> str:
    po_ref = data.get("po_reference", "")
    return f"{po_ref} 到货风险"


def _po_atrisk_urgency(evt: dict, data: dict) -> dict:
    days_until = data.get("days_until_due", 99)
    risk_score = data.get("risk_score", 0)
    if days_until <= 2 and risk_score >= 50:
        return {"label": "临近到货且风险高,今日确认", "level": "high"}
    elif days_until <= 4:
        return {"label": "到货临近,本周内确认", "level": "medium"}
    else:
        return {"label": "履约偏弱,持续关注", "level": "medium"}


def _po_atrisk_action(evt: dict) -> dict:
    return {"label": "确认发货状态", "type": "confirm"}


def _po_atrisk_meta(data: dict) -> dict:
    on_time_rate = data.get("supplier_on_time_rate")
    on_time_pct = int(on_time_rate * 100) if isinstance(on_time_rate, (int, float)) else None
    return {
        "po_supplier_name": data.get("supplier_name", ""),
        "po_supplier_on_time_pct": on_time_pct,
        "po_supplier_risk_flag": data.get("supplier_risk_flag", "none"),
        "po_qty_ordered": data.get("qty_ordered", 0),
        "po_part_name": data.get("name", ""),
        "po_reference": data.get("po_reference", ""),
        "po_expected_arrival": data.get("expected_arrival", ""),
        "po_days_until_due": data.get("days_until_due", 0),
        "po_risk_score": data.get("risk_score", 0),
        "po_long_lead": data.get("long_lead", False),
        "po_lead_time_days": data.get("lead_time_days", 0),
    }


def _po_atrisk_chips(item: dict) -> list:
    chips = []
    if item.get("poSupplierName") and isinstance(item.get("poSupplierOnTimePct"), int):
        chips.append(f"{item['poSupplierName']} 履约率 {item['poSupplierOnTimePct']}%")
    if item.get("poPartName") and item.get("poQtyOrdered"):
        chips.append(f"{item['poPartName']} × {item['poQtyOrdered']} 件")
    d = item.get("poDaysUntilDue")
    if isinstance(d, int) and d >= 0:
        chips.append(f"还有 {d} 天到货")
    if item.get("poLongLead") and item.get("poLeadTimeDays"):
        chips.append(f"计划交期 {item['poLeadTimeDays']} 天、缺了补不回来")
    return chips


def _po_atrisk_deep(item: dict) -> str:
    if not item.get("poReference"):
        return _generic_deep(item)
    sup = f"供应商 {item['poSupplierName']}" if item.get("poSupplierName") else "这家供应商"
    return (
        f"{item['poReference']} 还没逾期但有到货风险，{sup}最近的发货和履约情况如何？"
        f"该料有没有备选或安全库存可缓冲？"
    )


# ══ EVT-901-EXPIRE 厂房权限到期（人员维度）═══════════════════════════════════
def _permission_summary(data: dict, part_name: str) -> str:
    person = data.get("person_name", "")
    building = data.get("building_code", "901")
    return f"{person} 进{building}厂房权限将到期"


def _permission_urgency(evt: dict, data: dict) -> dict:
    remaining = data.get("remaining_days", 99)
    if remaining <= 2:
        return {"label": "权限 2 天内到期,今日办理", "level": "critical"}
    elif remaining <= 5:
        return {"label": f"权限剩 {remaining} 天,本周内续期", "level": "high"}
    else:
        return {"label": f"权限剩 {remaining} 天,请尽快确认", "level": "medium"}


def _permission_action(evt: dict) -> dict:
    return {"label": "确认续期", "type": "confirm"}


def _permission_meta(data: dict) -> dict:
    return {
        "permission_person_name": data.get("person_name", ""),
        "permission_building_code": data.get("building_code", "901"),
        "permission_expire_date": data.get("expire_date", ""),
        "permission_remaining_days": data.get("remaining_days", 0),
        "permission_supervisor_name": data.get("supervisor_name", ""),
        "permission_auth_type": data.get("auth_type", ""),
    }


def _permission_chips(item: dict) -> list:
    chips = []
    r = item.get("permissionRemainingDays")
    if isinstance(r, int) and r >= 0:
        chips.append(f"权限剩 {r} 天到期")
    if item.get("permissionExpireDate"):
        chips.append(f"到期日 {item['permissionExpireDate']}")
    if item.get("permissionSupervisorName"):
        chips.append(f"监督员 {item['permissionSupervisorName']}")
    return chips


def _permission_deep(item: dict) -> str:
    if not item.get("permissionPersonName"):
        return _generic_deep(item)
    building = item.get("permissionBuildingCode") or "901"
    return (
        f"{item['permissionPersonName']} 在 {building} 厂房的通行权限状态怎么样？"
        f"还剩多少天，续期流程是什么，不续期会有什么影响？"
    )


def _permission_route(item: dict) -> str:
    params = {}
    if item.get("proposalId"):
        params["proposalId"] = item["proposalId"]
    if item.get("permissionPersonName"):
        params["personName"] = item["permissionPersonName"]
    return f"/workbench/facility-access?{urlencode(params)}"


# ══ EVT-EQUIP-CALIB 设备校准超期（设备维度，质检员）═══════════════════════════
def _equip_summary(data: dict, part_name: str) -> str:
    equip_name = data.get("name", "设备")
    days = data.get("days_overdue", 0)
    return f"{equip_name} 校准超期 {days} 天"


def _equip_urgency(evt: dict, data: dict) -> dict:
    days = data.get("days_overdue", 0)
    if days >= 14:
        return {"label": "超期 2 周以上,今日安排", "level": "critical"}
    elif days >= 7:
        return {"label": f"超期 {days} 天,本周送检", "level": "high"}
    else:
        return {"label": f"超期 {days} 天,近期安排", "level": "medium"}


def _equip_action(evt: dict) -> dict:
    return {"label": "安排送检", "type": "confirm"}


def _equip_meta(data: dict) -> dict:
    return {
        "equip_name": data.get("name", ""),
        "equip_location": data.get("location", ""),
        "equip_calibration_due": data.get("calibration_due", ""),
        "equip_days_overdue": data.get("days_overdue", 0),
    }


def _equip_chips(item: dict) -> list:
    chips = []
    if item.get("equipCalibrationDue"):
        chips.append(f"原定校准 {item['equipCalibrationDue']}")
    if item.get("equipLocation"):
        chips.append(f"位置 {item['equipLocation']}")
    return chips


def _equip_deep(item: dict) -> str:
    equip = item.get("equipName") or item.get("partName") or "该设备"
    return (
        f"{equip} 这台设备的校准记录、超期影响和合规风险怎么样？"
        f"还有哪些设备临近校准到期？"
    )


def _equip_route(item: dict) -> str:
    """T1: 设备校准统一走通用处置面板，不再进图谱。"""
    eid = item.get("sourceEventId") or ""
    pid = item.get("proposalId") or ""
    params = []
    if pid:
        params.append(f"proposalId={pid}")
    if eid:
        params.append(f"eventId={eid}")
    return f"/workbench/material-shortage?{'&'.join(params)}"


# ══ event_factory：proposal context → 事件 dict（阶段2，从 ontology/api.py 逐字搬入）══
def _early_event(ctx: dict, p: dict, now: str) -> Optional[dict]:
    ref = ctx.get("mo_ref")
    if not ref:
        return None
    ev_id = f"EVT-EARLY-{ref}"
    completeness_pct = ctx.get("completeness_pct", 0)
    risky_count = ctx.get("risky_parts_count", 0)
    customer = ctx.get("customer", "")
    top_names = ctx.get("top_part_names", "")
    primary_part = p.get("partName", "")
    return {
        "id": ev_id,
        "eventId": ev_id,
        "eventCode": ev_id,
        "appId": "material-shortage",
        "appName": "齐套率预警",
        "title": f"工单 {ref} 齐套率 {completeness_pct}%",
        "subtitle": f"{risky_count} 件物料未达交付量,提前采购可避免缺料",
        "businessSummary": (
            f"工单 {ref}{'(' + customer + ')' if customer else ''} 齐套率 {completeness_pct}%,"
            f"{risky_count} 件物料未达交付量,提前采购可避免缺料"
        ),
        "priority": "P1",
        "status": "pending",
        "sourceSystem": "Ontology",
        "sourceObject": f"MO#{ref}",
        "ontologyNode": "obj:ManufacturingOrder",
        "affectedEntity": primary_part or ref,
        "affectedScope": (
            f"工单 {ref} 缺料涉及:{top_names}" if top_names else f"工单 {ref}"
        ),
        "impactSummary": f"齐套率 {completeness_pct}%,提前采购可避免触发缺料事件",
        "businessImpactLevel": "high",  # ≤60% 齐套率均视为 high,确保通过 _is_decision_item 准入
        "timestamp": now,
        "createdAt": now,
        "updatedAt": now,
        "data": {
            "name": primary_part,
            "trigger_mo": ref,
            "customer": customer,
            "completeness_pct": completeness_pct,
            "all_risky_count": risky_count,
            "shortage": risky_count,  # 兼容 _build_decision_items 的 shortage 字段读取
            "top_part_names": top_names,
            "source": "low_completeness_scan",
        },
    }


def _po_overdue_event(ctx: dict, p: dict, now: str) -> Optional[dict]:
    po_id = ctx.get("po_id")
    if not po_id:
        return None
    ev_id = f"EVT-PO-OVERDUE-{po_id}"
    part_name = ctx.get("part_name", "")
    sup_name = ctx.get("supplier_name", "")
    days_overdue = ctx.get("days_overdue", 0)
    expected = ctx.get("expected_arrival", "")
    po_ref = ctx.get("po_reference") or po_id
    qty = ctx.get("qty_ordered", 0)
    return {
        "id": ev_id,
        "eventId": ev_id,
        "eventCode": ev_id,
        "appId": "material-shortage",
        "appName": "采购订单逾期",
        "title": f"{po_ref} 逾期 {days_overdue} 天",
        "subtitle": f"{part_name} × {qty} 件,{sup_name} 应到 {expected}",
        "businessSummary": (
            f"采购订单 {po_ref}({part_name} × {qty})已逾期 {days_overdue} 天,"
            f"供应商 {sup_name} 应到 {expected} 未到货,需决策催单或换供应商"
        ),
        "priority": "P1",
        "status": "pending",
        "sourceSystem": "WMS",
        "sourceObject": f"PurchaseOrder#{po_id}",
        "ontologyNode": "obj:PurchaseOrder",
        "affectedEntity": part_name or po_ref,
        "affectedScope": (
            f"采购订单 {po_ref} 应到 {expected} 已逾 {days_overdue} 天,"
            f"涉及物料 {part_name} × {qty} 件"
        ),
        "impactSummary": f"PO {po_ref} 逾 {days_overdue} 天,影响后续工单齐套",
        "businessImpactLevel": "critical" if days_overdue >= 5 else "high",
        "timestamp": now,
        "createdAt": now,
        "updatedAt": now,
        "data": {
            "name": part_name,
            "po_id": po_id,
            "po_reference": po_ref,
            "supplier_id": ctx.get("supplier_id"),
            "supplier_name": sup_name,
            "supplier_on_time_rate": ctx.get("supplier_on_time_rate"),
            "supplier_risk_flag": ctx.get("supplier_risk_flag"),
            "qty_ordered": qty,
            "qty_received": ctx.get("qty_received", 0),
            "expected_arrival": expected,
            "days_overdue": days_overdue,
            "creation_date": ctx.get("creation_date"),
            "is_po_overdue": True,
            "source": "po_overdue_scan",
        },
    }


def _po_at_risk_event(ctx: dict, p: dict, now: str) -> Optional[dict]:
    po_id = ctx.get("po_id")
    if not po_id:
        return None
    ev_id = f"EVT-PO-ATRISK-{po_id}"
    part_name = ctx.get("part_name", "")
    sup_name = ctx.get("supplier_name", "")
    days_until = ctx.get("days_until_due", 0)
    expected = ctx.get("expected_arrival", "")
    po_ref = ctx.get("po_reference") or po_id
    qty = ctx.get("qty_ordered", 0)
    return {
        "id": ev_id,
        "eventId": ev_id,
        "eventCode": ev_id,
        "appId": "material-shortage",
        "appName": "采购订单逾期风险",
        "title": f"{po_ref} 到货风险(还有 {days_until} 天)",
        "subtitle": f"{part_name} × {qty} 件,{sup_name} 预计 {expected} 到货",
        "businessSummary": (
            f"采购订单 {po_ref}({part_name} × {qty})预计 {expected} 到货(还有 {days_until} 天),"
            f"供应商 {sup_name} 履约偏弱,建议提前确认发货状态"
        ),
        "priority": "P1",
        "status": "pending",
        "sourceSystem": "WMS",
        "sourceObject": f"PurchaseOrder#{po_id}",
        "ontologyNode": "obj:PurchaseOrder",
        "affectedEntity": part_name or po_ref,
        "affectedScope": (
            f"采购订单 {po_ref} 预计 {expected} 到货(还有 {days_until} 天),"
            f"涉及物料 {part_name} × {qty} 件"
        ),
        "impactSummary": f"PO {po_ref} 有逾期风险,提前确认可避免缺料",
        "businessImpactLevel": "high",
        "timestamp": now,
        "createdAt": now,
        "updatedAt": now,
        "data": {
            "name": part_name,
            "po_id": po_id,
            "po_reference": po_ref,
            "supplier_id": ctx.get("supplier_id"),
            "supplier_name": sup_name,
            "supplier_on_time_rate": ctx.get("supplier_on_time_rate"),
            "supplier_risk_flag": ctx.get("supplier_risk_flag"),
            "lead_time_days": ctx.get("lead_time_days"),
            "qty_ordered": qty,
            "qty_received": ctx.get("qty_received", 0),
            "expected_arrival": expected,
            "days_until_due": days_until,
            "risk_score": ctx.get("risk_score"),
            "signals_used": ctx.get("signals_used"),
            "long_lead": ctx.get("long_lead"),
            "creation_date": ctx.get("creation_date"),
            "is_po_at_risk": True,
            "source": "po_at_risk_scan",
        },
    }


def _permission_event(ctx: dict, p: dict, now: str) -> Optional[dict]:
    perm_id = ctx.get("permission_id") or ""
    if not perm_id:
        return None
    ev_id = f"EVT-901-EXPIRE-{perm_id}"
    person = ctx.get("person_name", "")
    building = ctx.get("building_code", "901")
    expire_date = ctx.get("expire_date", "")
    remaining = ctx.get("remaining_days", 0)
    supervisor = ctx.get("supervisor_name", "")
    auth_type = ctx.get("auth_type", "生产区通行")
    return {
        "id": ev_id,
        "eventId": ev_id,
        "eventCode": ev_id,
        "appId": "facility-access",
        "appName": "厂房权限到期",
        "title": f"{person} 进{building}厂房权限将到期",
        "subtitle": f"{auth_type}，{expire_date} 到期（剩 {remaining} 天）",
        "businessSummary": (
            f"{person} 进{building}厂房{auth_type}将于 {expire_date} 到期（剩 {remaining} 天），"
            f"需确认是否续期，如需续期请跳转智能园区系统办理"
        ),
        "priority": "P1",
        "status": "pending",
        "sourceSystem": "SmartPark",
        "sourceObject": f"AccessPermission#{perm_id}",
        "ontologyNode": "obj:AccessPermission",
        "affectedEntity": person,
        "affectedScope": f"生产区通行权限到期，{person} 将无法正常进入{building}厂房参与生产",
        "impactSummary": f"{person} 权限剩 {remaining} 天，影响正常到岗",
        "businessImpactLevel": "critical" if remaining <= 2 else "high",
        "timestamp": now,
        "createdAt": now,
        "updatedAt": now,
        "data": {
            "name": person,
            "permission_id": perm_id,
            "person_name": person,
            "building_code": building,
            "expire_date": expire_date,
            "remaining_days": remaining,
            "auth_type": auth_type,
            "supervisor_name": supervisor,
            "is_permission_expire": True,
            "source": "permission_expire_scan",
        },
    }


def _equipment_event(ctx: dict, p: dict, now: str) -> Optional[dict]:
    eq_id = ctx.get("equipment_id") or ""
    if not eq_id:
        return None
    ev_id = f"EVT-EQUIP-CALIB-{eq_id}"
    name = ctx.get("name", eq_id)
    location = ctx.get("location", "")
    calib_due = ctx.get("calibration_due", "")
    days_overdue = ctx.get("days_overdue", 0)
    return {
        "id": ev_id,
        "eventId": ev_id,
        "eventCode": ev_id,
        "appId": "equipment-calibration",
        "appName": "设备校准超期",
        "title": f"{name} 校准超期 {days_overdue} 天",
        "subtitle": f"原定校准日 {calib_due}，当前位置 {location}",
        "businessSummary": (
            f"{name} 校准已超期 {days_overdue} 天（原定 {calib_due}），"
            f"测量数据合规性存疑，需决策是否立即送检"
        ),
        "priority": "P1",
        "status": "pending",
        "sourceSystem": "MES",
        "sourceObject": f"Equipment#{eq_id}",
        "ontologyNode": "obj:Equipment",
        "affectedEntity": name,
        "affectedScope": f"设备 {name} 校准超期，检测数据可靠性受影响，生产质量存在合规风险",
        "impactSummary": f"{name} 超期 {days_overdue} 天，影响质量检测合规",
        "businessImpactLevel": "critical" if days_overdue >= 14 else "high",
        "timestamp": now,
        "createdAt": now,
        "updatedAt": now,
        "data": {
            "name": name,
            "equipment_id": eq_id,
            "location": location,
            "calibration_due": calib_due,
            "days_overdue": days_overdue,
            "is_equipment_calibration": True,
            "source": "equipment_calibration_scan",
        },
    }


# ══ 回执文案：receipt → 时间轴语义部件（从 _merge_orchestrator_receipts 逐字搬入）══
def _permission_receipt(rctx: dict) -> dict:
    status = rctx["status"]
    tracking_step = rctx["tracking_step"]
    tracking_label = rctx["tracking_label"]
    agent_label = rctx["agent_label"]
    action = None
    if status == "mock_executed":
        action = f"{agent_label}：{tracking_label or '权限续期提醒已发送'}"
    elif status == "tracking_progress" and tracking_label:
        action = f"{agent_label}：{tracking_label}"
    elif status == "rejected":
        action = f"{agent_label}：已暂缓该权限续期"
    stage = {
        "mock_executed": "续期提醒",
        "supervisor_acknowledged": "监督员确认",
        "in_transit": "园区续期中",
        "delivered": "续期闭环",
    }.get(tracking_step) or ("续期提醒" if status == "mock_executed" else (tracking_step or "进行中"))
    return {
        "action": action,
        "trigger": "901 厂房权限续期进度",
        "stage": stage,
        "evidenceLabel": "查看权限详情",
        "evidenceUrl": "/workbench/facility-access",
    }


def _equipment_receipt(rctx: dict) -> dict:
    status = rctx["status"]
    part_name = rctx["part_name"]
    agent_label = rctx["agent_label"]
    event_id = rctx["event_id"]
    equip_name = part_name if part_name != "该物料" else "设备"
    action = None
    if status in ("mock_executed", "approved"):
        action = f"{agent_label}：{equip_name} 送检已安排，校准单已提交"
    elif status == "rejected":
        action = f"{agent_label}：已暂缓 {equip_name} 送检安排"
    stage = "送检安排" if status in ("mock_executed", "approved") else "暂缓送检"
    return {
        "action": action,
        "trigger": f"{equip_name} 校准送检进度",
        "stage": stage,
        "evidenceLabel": "查看设备详情",
        "evidenceUrl": f"/cosmos?focus=Equipment%23{event_id.replace('EVT-EQUIP-CALIB-', '', 1)}",
    }


# ── 默认 primary_action：material-shortage 非 PO 卡 → "查看详情/review" ──────
def _review_action(evt: dict) -> dict:
    return {"label": "查看详情", "type": "review"}


CARD_SCENARIOS: list[CardScenario] = [
    CardScenario(
        key="completeness",
        event_prefix="EVT-EARLY-",
        app_id="material-shortage",
        agent_role="procurement",
        agent_label="采购助手",
        summary=_early_summary,
        urgency=_early_urgency,
        primary_action=_review_action,
        impact_meta=_early_meta,
        meta_chips=_early_chips,
        deep_query=_generic_deep,
        detail_route=_material_shortage_route,
        proposal_category="early_purchase",
        context_key="completeness_context",
        event_factory=_early_event,
    ),
    CardScenario(
        key="warn_replenish",
        event_prefix="EVT-WARN-",
        app_id="material-shortage",
        agent_role="procurement",
        agent_label="采购助手",
        summary=_warn_summary,
        urgency=_warn_urgency,
        primary_action=_review_action,
        impact_meta=_warn_meta,
        meta_chips=_warn_chips,
        deep_query=_generic_deep,
        detail_route=_material_shortage_route,
        matcher=lambda code, data: code.startswith("EVT-WARN-") and bool(data.get("is_warn_replenish")),
    ),
    CardScenario(
        key="po_expedite",
        event_prefix="EVT-PO-OVERDUE-",
        app_id="material-shortage",
        agent_role="procurement",
        agent_label="采购助手",
        summary=_po_overdue_summary,
        urgency=_po_overdue_urgency,
        primary_action=_po_overdue_action,
        impact_meta=_po_overdue_meta,
        meta_chips=_po_overdue_chips,
        deep_query=_po_overdue_deep,
        detail_route=_material_shortage_route,
        proposal_category="po_expedite",
        context_key="po_overdue_context",
        event_factory=_po_overdue_event,
    ),
    CardScenario(
        key="po_at_risk",
        event_prefix="EVT-PO-ATRISK-",
        app_id="material-shortage",
        agent_role="procurement",
        agent_label="采购助手",
        summary=_po_atrisk_summary,
        urgency=_po_atrisk_urgency,
        primary_action=_po_atrisk_action,
        impact_meta=_po_atrisk_meta,
        meta_chips=_po_atrisk_chips,
        deep_query=_po_atrisk_deep,
        detail_route=_material_shortage_route,
        proposal_category="po_at_risk",
        context_key="po_at_risk_context",
        event_factory=_po_at_risk_event,
    ),
    CardScenario(
        key="permission_expire",
        event_prefix="EVT-901-EXPIRE-",
        app_id="facility-access",
        agent_role="workshop_supervisor",
        agent_label="车间主任",
        summary=_permission_summary,
        urgency=_permission_urgency,
        primary_action=_permission_action,
        impact_meta=_permission_meta,
        meta_chips=_permission_chips,
        deep_query=_permission_deep,
        detail_route=_permission_route,
        proposal_category="permission_expire",
        context_key="permission_expire_context",
        event_factory=_permission_event,
        receipt=_permission_receipt,
    ),
    CardScenario(
        key="equipment_calibration",
        event_prefix="EVT-EQUIP-CALIB-",
        app_id="equipment-calibration",
        agent_role="inspector",
        agent_label="设备助手",
        summary=_equip_summary,
        urgency=_equip_urgency,
        primary_action=_equip_action,
        impact_meta=_equip_meta,
        meta_chips=_equip_chips,
        deep_query=_equip_deep,
        detail_route=_equip_route,
        proposal_category="equipment_calibration",
        context_key="equipment_calibration_context",
        event_factory=_equipment_event,
        receipt=_equipment_receipt,
    ),
    CardScenario(
        key="evt_6566e8",
        event_prefix="EVT-EVT_6566E8-",
        app_id="evt_6566e8",
        agent_role="procurement",
        agent_label="采购助手",
        summary=lambda data, part_name: f"{part_name} 设备润滑检查",
        urgency=lambda evt, data: {"label": "设备润滑检查", "level": "medium"},
        primary_action=_review_action,
        impact_meta=lambda data: {},
        meta_chips=lambda item: [],
        deep_query=_generic_deep,
        detail_route=lambda item: None,
    ),
    # __define_insert_here__
]


def scenario_for(event_code: str, data: Optional[dict] = None) -> Optional[CardScenario]:
    """按事件号（必要时结合 data 标识）查描述符；未命中返回 None（走消费函数兜底）。"""
    data = data or {}
    code = str(event_code or "")
    for scn in CARD_SCENARIOS:
        if scn.matcher is not None:
            if scn.matcher(code, data):
                return scn
        elif code.startswith(scn.event_prefix):
            return scn
    return None


def scenario_by_category(category: str) -> Optional[CardScenario]:
    """按 orchestrator proposal category（== 描述符 key）查描述符。"""
    cat = str(category or "")
    for scn in CARD_SCENARIOS:
        if scn.key == cat:
            return scn
    return None


# ══ 周同比事件分类 rollup 表（从 scenario key 映射到显示分组）──
# category 轴的派生视图，非平行真相源。
# _build_weekly_delta 和 trend_baselines.json 的 key 引用此表。

# scenario key → (显示分组 key, 中文标签)
SCENARIO_ROLLUP: dict[str, tuple[str, str]] = {
    "completeness":          ("material_shortage", "缺料事件"),
    "po_expedite":           ("po_overdue",        "采购逾期"),
    "po_at_risk":            ("po_overdue",        "采购逾期"),
    "permission_expire":     ("permission_expire", "权限续期"),
    "equipment_calibration": ("equipment_calibration", "设备校准"),
    "substitution_request":  ("substitution_request", "替代件审批"),
    "process_revision":      ("process_revision", "工艺规程升级"),
}

# 内联构建器事件前缀 → (显示分组 key, 中文标签)
# EVT-MISS/WARN/URG 不在 scenario 体系内，但必须被计入缺料趋势
EVENT_PREFIX_ROLLUP: dict[str, tuple[str, str]] = {
    "EVT-MISS": ("material_shortage", "缺料事件"),
    "EVT-WARN": ("material_shortage", "缺料事件"),
    "EVT-URG":  ("material_shortage", "缺料事件"),
}

