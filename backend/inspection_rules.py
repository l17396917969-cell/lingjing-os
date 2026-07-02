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

from inspection_engine import interpret_rule
from rule_store import get_rule
from rule_hit_log import append_rule_hit


# ── 常量（函数闭包引用，不序列化进 JSON）────────────────────────────────────────
_AT_RISK_NEAR_DAYS = 4
_AT_RISK_ONTIME_THRESHOLD = 0.90
_AT_RISK_FLAGS = ("lead_time_risk", "shipment_delay")
_RISK_FLAG_LABELS = {
    "lead_time_risk": "交期不稳定风险",
    "shipment_delay": "发货延迟风险",
}


# ── po_overdue：已下达但 expected_arrival < today 且未到货 → 催单 ────────────────

def _po_overdue_recommend(node: dict, ctx: dict, _all: dict) -> dict:
    sup_name = ctx["supplier_name"]
    expected = ctx["expected_arrival"]
    risk_flag = ctx["supplier_risk_flag"]
    days_overdue = ctx["days_overdue"]
    path_label = "催单"
    confidence = "高" if days_overdue >= 5 else "中"
    reason = f"{sup_name} 应到 {expected} 未到货,建议催单 + 加急条款。"
    return {"path": "po_expedite", "path_label": path_label,
            "confidence": confidence, "reason": reason}


# ── po_at_risk：未逾期但临近 + 供应商履约偏弱 → 提前确认发货 ────────────────────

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
    return interpret_rule(get_rule("po_overdue"), all_objects, today, now_zulu=now_zulu,
                          recommend_fn=_po_overdue_recommend, log_only_sink=append_rule_hit)


def generate_po_at_risk(all_objects: dict, today: date, now_zulu: str) -> dict[str, dict]:
    return interpret_rule(get_rule("po_at_risk"), all_objects, today, now_zulu=now_zulu,
                          recommend_fn=_po_at_risk_recommend, extra_context_fn=_po_at_risk_extra,
                          log_only_sink=append_rule_hit)


def generate_low_stock(parts: list[dict], today: date, now_zulu: str) -> dict[str, dict]:
    """parts 为 InvenTree /api/part 列表；包成伪节点喂解释器（driver 抽象兑现）。
    partName 来自 part['name']：包进 data.part_name 让骨架取到。"""
    pseudo = {f"warn:{p.get('pk') or p.get('id') or 0}": {"data": {**p, "part_name": p.get("name", "")}}
              for p in parts}
    return interpret_rule(get_rule("warn"), pseudo, today, now_zulu=now_zulu,
                          recommend_fn=_low_stock_recommend, extra_context_fn=_low_stock_extra,
                          log_only_sink=append_rule_hit)


# ── permission_expire（901）：厂房权限到期前预警 ──────────────────────────────────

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
    return interpret_rule(get_rule("permission_expire"), all_objects, today, now_zulu=now_zulu,
                          recommend_fn=_permission_expire_recommend, log_only_sink=append_rule_hit)


# ── equipment_calibration：校准已超期且非维护中的设备 → 安排送检 ─────────────────────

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
    return interpret_rule(get_rule("equipment_calibration"), all_objects, today, now_zulu=now_zulu,
                          recommend_fn=_equipment_calibration_recommend, log_only_sink=append_rule_hit)
