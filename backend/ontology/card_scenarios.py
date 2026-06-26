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
    eid = item.get("sourceEventId") or ""
    equip_id = eid.replace("EVT-EQUIP-CALIB-", "", 1) if eid else ""
    return f"/cosmos?focus=Equipment%23{equip_id}"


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
    ),
    CardScenario(
        key="po_confirm_shipment",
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
    ),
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

