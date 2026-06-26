"""巡检规则声明 · Step 3（4 抽 2 不抽的 3 条对象类阈值-预警规则）

本模块只放"规则长什么样"（EventRule 声明 + 各自的 recommend_fn / extra_context_fn），
不碰 _proposal_store / 落盘 / heal —— 那些状态与 I/O 由 orchestrator 持有。
orchestrator 的 scan 体调 generate_*() 拿到 {proposal_id: entry}，再按既有
去重/自愈/保存语义合并。

低库存（low_stock，driver=inventree_api）的数据不是 all_objects 而是 InvenTree
part 列表：orchestrator 拉到后把每个 part 包成伪节点 {"data": part}，再喂给
同一个解释器——driver 抽象的意义就在这：换数据源不动引擎。

byte-identical 验收：三条规则各自经解释器产出与老硬编码 scan 逐键（含键顺序）一致，
已在迁移时验证（剔除 scanned_at 时间戳噪声）。
"""
from __future__ import annotations

from datetime import datetime, timezone, date

from inspection_rule import EventRule
from inspection_engine import interpret_rule


# ── 常量（与 orchestrator 原 scan 一致）────────────────────────────────────────
_AT_RISK_NEAR_DAYS = 4
_AT_RISK_ONTIME_THRESHOLD = 0.90
_AT_RISK_FLAGS = ("lead_time_risk", "shipment_delay")
_RISK_FLAG_LABELS = {
    "lead_time_risk": "交期不稳定风险",
    "shipment_delay": "发货延迟风险",
}


# ── po_overdue：已下达但 expected_arrival < today 且未到货 → 催单 ────────────────
PO_OVERDUE = EventRule.from_dict({
    "rule_id": "po_overdue",
    "source": {"driver": "mock_objects", "object_prefix": "po:"},
    "filter": [{"field": "data.status", "eq": "Placed"}],
    "trigger": {"field": "data.expected_arrival", "operator": "lt_today"},
    "conditions": [{"field": "data.actual_arrival", "empty": True}],
    "dedup_overlay_field": "expedite_status",
    "dedup_overlay_value": "expedited",
    "context_fields": [
        {"as_key": "po_id", "kind": "id_strip", "field": "po_id", "strip_prefix": "po:"},
        {"as_key": "po_reference", "kind": "self_field", "field": "reference", "fallback_key": "po_id"},
        {"as_key": "supplier_id", "kind": "self_field", "field": "supplier_id", "default": ""},
        {"as_key": "supplier_name", "kind": "linked", "linked_prefix": "supplier:",
         "linked_id_field": "supplier_id", "linked_field": "name"},
        {"as_key": "supplier_on_time_rate", "kind": "linked", "linked_prefix": "supplier:",
         "linked_id_field": "supplier_id", "linked_field": "on_time_rate"},
        {"as_key": "supplier_risk_flag", "kind": "linked", "linked_prefix": "supplier:",
         "linked_id_field": "supplier_id", "linked_field": "risk_flag", "default": "none"},
        {"as_key": "part_name", "kind": "self_field", "field": "part_name", "default": ""},
        {"as_key": "qty_ordered", "kind": "self_field", "field": "qty_ordered", "default": 0},
        {"as_key": "qty_received", "kind": "self_field", "field": "qty_received", "default": 0},
        {"as_key": "expected_arrival", "kind": "self_field", "field": "expected_arrival", "default": ""},
        {"as_key": "days_overdue", "kind": "date_diff", "date_field": "expected_arrival",
         "date_direction": "today_minus"},
        {"as_key": "creation_date", "kind": "self_field", "field": "creation_date"},
    ],
    "emit": {"proposal_id_tpl": "PROP-PO-EXPEDITE-{po_id}", "event_id_tpl": "EVT-PO-OVERDUE-{po_id}",
             "category": "po_expedite", "recommendation_path": "po_expedite", "agent_role": "procurement"},
    "heal": {"dismiss_reason": "PO 已到货或状态变更,逾期提醒自动消除"},
})


def _po_overdue_recommend(node: dict, ctx: dict, _all: dict) -> dict:
    sup_name = ctx["supplier_name"]
    expected = ctx["expected_arrival"]
    risk_flag = ctx["supplier_risk_flag"]
    days_overdue = ctx["days_overdue"]
    path_label = "催单"
    if risk_flag in ("lead_time_risk", "shipment_delay"):
        path_label = "催单(供应商履约风险)"
    confidence = "高" if days_overdue >= 5 else "中"
    reason = f"{sup_name} 应到 {expected} 未到货,建议催单 + 加急条款。"
    return {"path": "po_expedite", "path_label": path_label,
            "confidence": confidence, "reason": reason}


# ── po_at_risk：未逾期但临近 + 供应商履约偏弱 → 提前确认发货 ────────────────────
PO_AT_RISK = EventRule.from_dict({
    "rule_id": "po_at_risk",
    "source": {"driver": "mock_objects", "object_prefix": "po:"},
    "filter": [{"field": "data.status", "eq": "Placed"}],
    "trigger": {"field": "data.expected_arrival", "operator": "near_days",
                "threshold": {"kind": "const", "value": _AT_RISK_NEAR_DAYS}},
    "conditions": [
        {"any": [{"field": "data.qty_received", "eq": 0},
                 {"field": "data.qty_received", "eq": None}]},
        {"field": "data.actual_arrival", "empty": True},
        {"any": [
            {"linked_prefix": "supplier:", "linked_id_field": "supplier_id",
             "linked_field": "on_time_rate", "lt": _AT_RISK_ONTIME_THRESHOLD},
            {"linked_prefix": "supplier:", "linked_id_field": "supplier_id",
             "linked_field": "risk_flag", "in": list(_AT_RISK_FLAGS)},
        ]},
    ],
    "dedup_overlay_field": "expedite_status",
    "dedup_overlay_value": "expedited",
    "context_fields": [
        {"as_key": "po_id", "kind": "id_strip", "field": "po_id", "strip_prefix": "po:"},
        {"as_key": "po_reference", "kind": "self_field", "field": "reference", "fallback_key": "po_id"},
        {"as_key": "supplier_id", "kind": "self_field", "field": "supplier_id", "default": ""},
        {"as_key": "supplier_name", "kind": "linked", "linked_prefix": "supplier:",
         "linked_id_field": "supplier_id", "linked_field": "name"},
        {"as_key": "supplier_on_time_rate", "kind": "linked", "linked_prefix": "supplier:",
         "linked_id_field": "supplier_id", "linked_field": "on_time_rate"},
        {"as_key": "supplier_risk_flag", "kind": "linked", "linked_prefix": "supplier:",
         "linked_id_field": "supplier_id", "linked_field": "risk_flag", "default": "none"},
        {"as_key": "part_name", "kind": "self_field", "field": "part_name", "default": ""},
        {"as_key": "lead_time_days", "kind": "computed", "default": 0},
        {"as_key": "qty_ordered", "kind": "self_field", "field": "qty_ordered", "default": 0},
        {"as_key": "qty_received", "kind": "self_field", "field": "qty_received", "default": 0},
        {"as_key": "expected_arrival", "kind": "self_field", "field": "expected_arrival", "default": ""},
        {"as_key": "days_until_due", "kind": "date_diff", "date_field": "expected_arrival",
         "date_direction": "minus_today"},
        {"as_key": "risk_score", "kind": "computed", "default": 0},
        {"as_key": "signals_used", "kind": "computed", "default": []},
        {"as_key": "long_lead", "kind": "computed", "default": False},
        {"as_key": "creation_date", "kind": "self_field", "field": "creation_date"},
    ],
    "emit": {"proposal_id_tpl": "PROP-PO-ATRISK-{po_id}", "event_id_tpl": "EVT-PO-ATRISK-{po_id}",
             "category": "po_at_risk", "recommendation_path": "po_confirm_shipment",
             "agent_role": "procurement"},
    "heal": {"dismiss_reason": "PO 已到货/已逾期转催单/状态变更,预警自动消除"},
})


def _po_at_risk_extra(node: dict, all_objs: dict) -> dict:
    data = node.get("data") or {}
    expected_date = datetime.strptime(data["expected_arrival"], "%Y-%m-%d").date()
    days_until = (expected_date - datetime.now(timezone.utc).date()).days
    sup_data = (all_objs.get(f"supplier:{data.get('supplier_id','')}") or {}).get("data") or {}
    on_time_rate = sup_data.get("on_time_rate")
    risk_flag = str(sup_data.get("risk_flag", "none")).strip()
    part_data = (all_objs.get(f"part:{data.get('part_name','')}") or {}).get("data") or {}
    lead_time_days = part_data.get("lead_time_days") or 0
    long_lead = lead_time_days >= 30
    low_ontime = isinstance(on_time_rate, (int, float)) and on_time_rate < _AT_RISK_ONTIME_THRESHOLD
    flagged = risk_flag in _AT_RISK_FLAGS
    signals_used = []
    risk_score = (_AT_RISK_NEAR_DAYS + 1 - days_until) * 10
    signals_used.append(f"near_due:{days_until}d")
    if low_ontime:
        risk_score += int(round((_AT_RISK_ONTIME_THRESHOLD - on_time_rate) * 100))
        signals_used.append(f"low_ontime:{on_time_rate}")
    if flagged:
        risk_score += 30
        signals_used.append(f"risk_flag:{risk_flag}")
    if long_lead:
        risk_score += 15
        signals_used.append(f"long_lead:{lead_time_days}d")
    return {"lead_time_days": lead_time_days, "risk_score": risk_score,
            "signals_used": signals_used, "long_lead": long_lead}


def _po_at_risk_recommend(node: dict, ctx: dict, _all: dict) -> dict:
    sup_name = ctx["supplier_name"]
    expected = ctx["expected_arrival"]
    days_until = ctx["days_until_due"]
    on_time_rate = ctx["supplier_on_time_rate"]
    risk_flag = ctx["supplier_risk_flag"]
    long_lead = ctx["long_lead"]
    lead_time_days = ctx["lead_time_days"]
    flagged = risk_flag in _AT_RISK_FLAGS
    on_time_pct = int(round(on_time_rate * 100)) if isinstance(on_time_rate, (int, float)) else None
    risk_label = _RISK_FLAG_LABELS.get(risk_flag, "履约偏弱")
    reason_bits = [f"{sup_name} 预计 {expected} 到货(还有 {days_until} 天)"]
    if on_time_pct is not None:
        reason_bits.append(f"准时率 {on_time_pct}%")
    if flagged:
        reason_bits.append(f"标记{risk_label}")
    if long_lead:
        reason_bits.append(f"该料计划交期 {lead_time_days} 天、缺了补不回来")
    reason = ";".join(reason_bits) + "。建议提前确认发货状态,必要时预备催单。"
    return {"path": "po_confirm_shipment", "path_label": "确认发货状态",
            "confidence": "中", "reason": reason}


# ── low_stock：InvenTree 库存逼近安全线 → 提前补货 ─────────────────────────────
LOW_STOCK = EventRule.from_dict({
    "rule_id": "warn",
    "source": {"driver": "inventree_api"},
    "filter": [],
    "trigger": {"field": "data.in_stock", "operator": "lt",
                "threshold": {"kind": "self_field", "value": "data.minimum_stock"}},
    "conditions": [
        {"field": "data.in_stock", "gt": 0},
        {"field": "data.minimum_stock", "gt": 0},
    ],
    "context_fields": [
        {"as_key": "part_id", "kind": "self_field", "field": "pk", "default": 0},
        {"as_key": "in_stock", "kind": "self_field", "field": "in_stock", "default": 0},
        {"as_key": "safety_stock", "kind": "self_field", "field": "minimum_stock", "default": 0},
        {"as_key": "shortage_to_safety", "kind": "computed", "default": 0},
        {"as_key": "ratio_to_safety_pct", "kind": "computed", "default": 0},
    ],
    "emit": {"proposal_id_tpl": "PROP-EARLY-WARN-{pk}", "event_id_tpl": "EVT-WARN-{pk}",
             "category": "early_purchase", "recommendation_path": "early_purchase", "agent_role": ""},
    "heal": {"dismiss_reason": "库存已回升或被其他 proposal 覆盖,提醒自动消除"},
})


def _low_stock_extra(node: dict, _all: dict) -> dict:
    p = node["data"]
    in_stock = p.get("in_stock", 0)
    minimum = p.get("minimum_stock", 0)
    ratio = in_stock / minimum if minimum else 1.0
    return {"shortage_to_safety": round(minimum - in_stock),
            "ratio_to_safety_pct": int(ratio * 100)}


def _low_stock_recommend(node: dict, ctx: dict, _all: dict) -> dict:
    p = node["data"]
    in_stock = p.get("in_stock", 0)
    minimum = p.get("minimum_stock", 0)
    ratio = in_stock / minimum if minimum else 1.0
    shortage_to_safety = round(minimum - in_stock)
    return {"path": "early_purchase", "path_label": "提前补货",
            "confidence": "中" if ratio > 0.7 else "高",
            "reason": (f"当前库存 {in_stock:.0f},安全线 {minimum:.0f},"
                       f"逼近至 {ratio*100:.0f}%,建议提前补 {shortage_to_safety} 件避免缺料")}


# ── 生成器：orchestrator 调这几个，拿 {proposal_id: entry} ─────────────────────
def generate_po_overdue(all_objects: dict, today: date, now_zulu: str) -> dict[str, dict]:
    return interpret_rule(PO_OVERDUE, all_objects, today, now_zulu=now_zulu,
                          recommend_fn=_po_overdue_recommend)


def generate_po_at_risk(all_objects: dict, today: date, now_zulu: str) -> dict[str, dict]:
    return interpret_rule(PO_AT_RISK, all_objects, today, now_zulu=now_zulu,
                          recommend_fn=_po_at_risk_recommend, extra_context_fn=_po_at_risk_extra)


def generate_low_stock(parts: list[dict], today: date, now_zulu: str) -> dict[str, dict]:
    """parts 为 InvenTree /api/part 列表；包成伪节点喂解释器（driver 抽象兑现）。
    partName 来自 part['name']：包进 data.part_name 让骨架取到。"""
    pseudo = {f"warn:{p.get('pk') or p.get('id') or 0}": {"data": {**p, "part_name": p.get("name", "")}}
              for p in parts}
    return interpret_rule(LOW_STOCK, pseudo, today, now_zulu=now_zulu,
                          recommend_fn=_low_stock_recommend, extra_context_fn=_low_stock_extra)


# ── permission_expire（901）：厂房权限到期前预警，纯声明新场景 ───────────────────
# Step 4 验收点：本场景内核（inspection_rule/inspection_engine）零改动，只加这条声明 +
# recommend_fn，即把"事件3 进901厂房权限超期"接进巡检引擎。
# 槽位映射（见 docs/巡检规则引擎/Step0_槽位映射表.md 第 901 列）：
#   - 前置过滤：state=="25"（审批完成）/ delete_flag=="0"（未删）/ del_authorize_state!="1"（未到期删）
#   - 触发：end_date − today ≤ threshold，阈值来自【关联对象】WarningThreshold.threshold_value
#     → ThresholdSpec(kind="linked_object")，印证 po_at_risk 的"关联取值"非孤例（N=2）
#   - 上下文：remaining_days(date_diff minus_today) / supervisor(linked) / permission_id(id_strip)
PERMISSION_EXPIRE = EventRule.from_dict({
    "rule_id": "permission_expire",
    "source": {"driver": "mock_objects", "object_prefix": "access_permission:"},
    "filter": [
        {"field": "data.state", "eq": "25"},
        {"field": "data.delete_flag", "eq": "0"},
        {"field": "data.del_authorize_state", "neq": "1"},
    ],
    "trigger": {"field": "data.end_date", "operator": "le_days_threshold",
                "threshold": {"kind": "linked_object",
                              "linked_prefix": "warning_threshold:",
                              "linked_field": "threshold_value"}},
    "conditions": [{"field": "data.end_date", "empty": False}],
    "context_fields": [
        {"as_key": "permission_id", "kind": "id_strip", "field": "objuid",
         "strip_prefix": "access_permission:"},
        {"as_key": "eid", "kind": "self_field", "field": "eid", "default": ""},
        {"as_key": "person_name", "kind": "self_field", "field": "name", "default": ""},
        {"as_key": "expire_date", "kind": "self_field", "field": "end_date", "default": ""},
        {"as_key": "auth_type", "kind": "self_field", "field": "type", "default": ""},
        {"as_key": "building_code", "kind": "self_field", "field": "building_code", "default": "901"},
        {"as_key": "remaining_days", "kind": "date_diff", "date_field": "end_date",
         "date_direction": "minus_today"},
        {"as_key": "supervisor_name", "kind": "linked", "linked_prefix": "workshop_supervisor:",
         "linked_id_field": "building_code", "linked_field": "supervisor_name", "default": ""},
    ],
    "emit": {"proposal_id_tpl": "PROP-901-EXPIRE-{objuid}", "event_id_tpl": "EVT-901-EXPIRE-{objuid}",
             "category": "permission_expire", "recommendation_path": "permission_renew",
             "agent_role": "workshop_supervisor"},
    "heal": {"dismiss_reason": "权限已续期或已处理,到期预警自动消除"},
})


def _permission_expire_recommend(node: dict, ctx: dict, _all: dict) -> dict:
    person = ctx["person_name"]
    remaining = ctx["remaining_days"]
    expire = ctx["expire_date"]
    building = ctx["building_code"]
    confidence = "高" if remaining <= 2 else "中"
    reason = (f"{person} 进{building}厂房权限将于 {expire} 到期(剩 {remaining} 天),"
              f"建议确认是否续期,需续期则跳转智能园区系统办理。")
    return {"path": "permission_renew", "path_label": "确认续期",
            "confidence": confidence, "reason": reason}


def generate_permission_expire(all_objects: dict, today: date, now_zulu: str) -> dict[str, dict]:
    return interpret_rule(PERMISSION_EXPIRE, all_objects, today, now_zulu=now_zulu,
                          recommend_fn=_permission_expire_recommend)


# ── equipment_calibration：校准已超期且非维护中的设备 → 安排送检 ─────────────────────
EQUIPMENT_CALIBRATION = EventRule.from_dict({
    "rule_id": "equipment_calibration",
    "source": {"driver": "mock_objects", "object_prefix": "equipment:"},
    "filter": [
        {"field": "data.status", "neq": "maintenance"},
    ],
    "trigger": {"field": "data.calibration_due", "operator": "lt_today"},
    "conditions": [{"field": "data.calibration_due", "empty": False}],
    "context_fields": [
        {"as_key": "equipment_id", "kind": "self_field", "field": "equipment_id", "default": ""},
        {"as_key": "name", "kind": "self_field", "field": "name", "default": ""},
        {"as_key": "location", "kind": "self_field", "field": "location", "default": ""},
        {"as_key": "calibration_due", "kind": "self_field", "field": "calibration_due", "default": ""},
        {"as_key": "days_overdue", "kind": "date_diff", "date_field": "calibration_due",
         "date_direction": "today_minus"},
    ],
    "emit": {
        "proposal_id_tpl": "PROP-EQUIP-CALIB-{equipment_id}",
        "event_id_tpl": "EVT-EQUIP-CALIB-{equipment_id}",
        "category": "equipment_calibration",
        "recommendation_path": "equipment_calibration_schedule",
        "agent_role": "workshop_supervisor",
    },
    "heal": {"dismiss_reason": "设备校准已完成或已送检，预警自动消除"},
})


def _equipment_calibration_recommend(node: dict, ctx: dict, _all: dict) -> dict:
    name = ctx["name"]
    days = ctx["days_overdue"]
    due = ctx["calibration_due"]
    confidence = "高" if days >= 7 else "中"
    reason = (f"{name} 校准已超期 {days} 天（原定 {due}），"
              f"建议立即安排送检，避免检测数据合规性存疑。")
    return {"path": "equipment_calibration_schedule", "path_label": "安排送检",
            "confidence": confidence, "reason": reason}


def generate_equipment_calibration(all_objects: dict, today: date, now_zulu: str) -> dict[str, dict]:
    return interpret_rule(EQUIPMENT_CALIBRATION, all_objects, today, now_zulu=now_zulu,
                          recommend_fn=_equipment_calibration_recommend)
