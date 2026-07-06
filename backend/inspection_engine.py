"""巡检规则引擎 · 解释器（Step 2）

吃一条 EventRule 声明，产出与硬编码 scan 等价的 proposal 字典。
本模块只负责"按规则巡检并生卡"，不落盘、不碰 orchestrator 全局状态——
依赖（加载对象、today、proposal 写入回调）全部注入，便于隔离测试 diff。

验收（Step 2）：让本解释器跑 po_overdue 声明，与 orchestrator._scan_po_overdue_proposals
产出逐键比对（剔除 scanned_at 时间戳噪声），要求一致 → 证明声明能无损表达已有行为。
"""
from __future__ import annotations

from datetime import datetime, date, timezone
from typing import Any, Callable

from inspection_rule import EventRule, ThresholdSpec


# ── 条件子句求值（复用 derived._eval_one_cond 的语法：{field,in/eq/neq}）──────────
def _get_node_field(node: dict, path: str) -> Any:
    """字段路径解析：'data.status' → node['data']['status']；'id' → node['id']。"""
    if path.startswith("data."):
        return (node.get("data") or {}).get(path[len("data."):])
    return node.get(path)


def _eval_cond(cond: dict, node: dict, all_objects: dict | None = None) -> bool:
    """对单个 filter/condition 子句求值。语法与 derived._eval_one_cond 对齐。

    扩展（po_at_risk / 901 共需，N=2）：
    - linked 取值：{linked_prefix, linked_id_field, linked_field} 先解析到关联对象属性，
      再按 in/eq/neq/lt/le 比较。覆盖关联对象属性阈值这类跨对象条件。
    - 数值比较：lt / le（库存、准时率）。
    """
    if "any" in cond:
        return any(_eval_cond(c, node, all_objects) for c in cond["any"])
    if "and" in cond:
        first = {k: v for k, v in cond.items() if k != "and"}
        if not _eval_cond(first, node, all_objects):
            return False
        return _eval_cond(cond["and"], node, all_objects)
    # 取值：优先 linked（跨对象），否则本对象字段
    if cond.get("linked_prefix"):
        data = node.get("data") or {}
        link_id = data.get(cond.get("linked_id_field", ""), "")
        linked = (all_objects or {}).get(f"{cond['linked_prefix']}{link_id}") or {}
        val = (linked.get("data") or {}).get(cond.get("linked_field", ""))
    else:
        field_path = cond.get("field")
        if not field_path:
            return True
        val = _get_node_field(node, field_path)
    if "in" in cond:
        return val in cond["in"]
    if "eq" in cond:
        return val == cond["eq"]
    if "neq" in cond:
        return val != cond["neq"]
    if "lt" in cond:
        return isinstance(val, (int, float)) and val < cond["lt"]
    if "le" in cond:
        return isinstance(val, (int, float)) and val <= cond["le"]
    if "gt" in cond:
        return isinstance(val, (int, float)) and val > cond["gt"]
    if "ge" in cond:
        return isinstance(val, (int, float)) and val >= cond["ge"]
    if "empty" in cond:
        # empty=True：val 为假值（None/""/0/缺失）才通过；empty=False：val 为真值才通过。
        # 覆盖两个 PO scan 的 `if actual_arrival: continue`（N=2）。
        return (not val) if cond["empty"] else bool(val)
    return True


def _parse_date(s: Any) -> date | None:
    if not s:
        return None
    try:
        return datetime.strptime(str(s).strip(), "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


# ── 阈值求值 ─────────────────────────────────────────────────────────────────
def _resolve_threshold(spec: ThresholdSpec | None, node: dict,
                       all_objects: dict) -> Any:
    if spec is None:
        return None
    if spec.kind == "const":
        return spec.value
    if spec.kind == "self_field":
        return _get_node_field(node, spec.value)
    if spec.kind == "linked_object":
        # 关联对象前缀 + 被扫对象上的 id 字段 → 取关联对象的 linked_field
        # 901: warning_threshold 通常全局唯一/按 building 取，这里取前缀下第一个匹配。
        for oid, onode in all_objects.items():
            if oid.startswith(spec.linked_prefix):
                return (onode.get("data") or {}).get(spec.linked_field)
    if spec.kind == "ratio":
        # 基准字段值 × 系数：如 data.minimum_stock × 0.8
        base = _get_node_field(node, spec.base_field)
        if base is None:
            return None
        try:
            return float(base) * spec.factor
        except (ValueError, TypeError):
            return None
    return None


def _eval_trigger(trigger, node: dict, today: date, all_objects: dict) -> bool:
    field_val = _get_node_field(node, trigger.field)
    op = trigger.operator
    if op == "lt_today":
        d = _parse_date(field_val)
        return d is not None and d < today
    if op == "near_days":
        d = _parse_date(field_val)
        if d is None:
            return False
        thr = _resolve_threshold(trigger.threshold, node, all_objects)
        days = (d - today).days
        return 0 <= days <= (thr or 0)
    if op == "le_days_threshold":
        d = _parse_date(field_val)
        if d is None:
            return False
        thr = _resolve_threshold(trigger.threshold, node, all_objects)
        try:
            return (d - today).days <= int(thr)
        except (TypeError, ValueError):
            return False
    if op in ("lt", "le"):
        thr = _resolve_threshold(trigger.threshold, node, all_objects)
        try:
            fv = float(field_val)
            tv = float(thr)
        except (TypeError, ValueError):
            return False
        return fv < tv if op == "lt" else fv <= tv
    return False


def _fmt_template(tpl: str, node: dict) -> str:
    """proposal_id / event_id 模板填充：{field} 取 node['data'][field]，缺省回退 node。"""
    data = node.get("data") or {}
    out = tpl
    import re
    for m in re.findall(r"\{(\w+)\}", tpl):
        val = data.get(m)
        if val is None:
            val = node.get(m, "")
        out = out.replace("{" + m + "}", str(val))
    return out


def _resolve_context_field(spec, node: dict, node_id: str, today: date,
                           all_objects: dict, context: dict) -> Any:
    """按 ContextFieldSpec 算出 context 里一个键的值。四种形态见协议注释。"""
    data = node.get("data") or {}
    if spec.kind == "self_field":
        val = data.get(spec.field)
        if val is None and spec.fallback_key:
            val = context.get(spec.fallback_key)
        if val is None:
            val = spec.default
        return val
    if spec.kind == "linked":
        link_id = data.get(spec.linked_id_field, "")
        linked = all_objects.get(f"{spec.linked_prefix}{link_id}") or {}
        val = (linked.get("data") or {}).get(spec.linked_field)
        return spec.default if val is None else val
    if spec.kind == "date_diff":
        d = _parse_date(data.get(spec.date_field))
        if d is None:
            return spec.default
        return (today - d).days if spec.date_direction == "today_minus" else (d - today).days
    if spec.kind == "id_strip":
        base = data.get(spec.field) if spec.field else None
        return base or node_id.replace(spec.strip_prefix, "", 1)
    return spec.default


# ── 主解释器 ─────────────────────────────────────────────────────────────────
def interpret_rule(
    rule: EventRule,
    all_objects: dict,
    today: date,
    *,
    now_zulu: str,
    recommend_fn: Callable[[dict, dict, dict], dict] | None = None,
    extra_context_fn: Callable[[dict, dict], dict] | None = None,
    log_only_sink: Callable[[dict], None] | None = None,
) -> dict[str, dict]:
    """按规则巡检 all_objects，返回 {proposal_id: proposal_dict}。

    骨架 + 完整 context 由声明驱动（context_fields 逐字段算出）。
    recommendation 富化逻辑跨 4 个 scan 不同形（po_overdue 简单模板 / po_at_risk
    risk_score 加权），无共同文法——故不进内核协议，由调用方按 rule 注入
    recommend_fn(node, context, all_objects) -> recommendation_dict。
    未注入时退回 {"path": emit.recommendation_path} 骨架。

    extra_context_fn(node, all_objects) -> dict：加权派生（risk_score / signals_used）
    这类 N=1 计算不进内核，由调用方先算好；在 context_fields 里以 kind="computed"
    按声明位置取出，保证键顺序与老 scan 一致。
    去重/自愈/落盘由调用方按 rule.dedup/heal 处理——本函数纯生成。
    """
    out: dict[str, dict] = {}
    prefix = rule.source.object_prefix

    for node_id, node in all_objects.items():
        if prefix and not node_id.startswith(prefix):
            continue
        data = node.get("data") or {}

        # 处置态去重字段（overlay）：字段值 == 声明给的命中值则跳过。
        # 内核只做相等比较，命中值由 rule.dedup_overlay_value 声明给出（不认识具体业务词）。
        if rule.dedup_overlay_field:
            if str(data.get(rule.dedup_overlay_field, "")).strip() == rule.dedup_overlay_value:
                continue

        # 前置过滤
        if not all(_eval_cond(c, node, all_objects) for c in rule.filter):
            continue
        # 触发判定
        if not _eval_trigger(rule.trigger, node, today, all_objects):
            continue
        # 附加条件（关联对象属性阈值等：linked_prefix 可跨对象取值，N=2 已落内核）
        if not all(_eval_cond(c, node, all_objects) for c in rule.conditions):
            continue

        # 加权派生（risk_score/signals_used 等 N=1 计算）由调用方先算好，
        # 再在 context_fields 里以 kind="computed" 按声明位置取出——保证键顺序与老 scan 一致。
        computed = extra_context_fn(node, all_objects) if extra_context_fn is not None else {}

        # context：优先用 context_fields 逐字段算（声明顺序即 JSON 键顺序），
        # 否则退回老 enrich 形态（向后兼容）。
        context: dict[str, Any] = {}
        if rule.context_fields:
            for spec in rule.context_fields:
                if spec.kind == "computed":
                    context[spec.as_key] = computed.get(spec.as_key, spec.default)
                else:
                    context[spec.as_key] = _resolve_context_field(
                        spec, node, node_id, today, all_objects, context)
        else:
            for e in rule.enrich:
                link_id = data.get(e.linked_id_field, "")
                linked = all_objects.get(f"{e.linked_prefix}{link_id}") or {}
                context[e.as_key] = (linked.get("data") or {}).get(e.linked_field)
        context["scanned_at"] = now_zulu  # 永远最后

        proposal_id = _fmt_template(rule.emit.proposal_id_tpl, node)
        event_id = _fmt_template(rule.emit.event_id_tpl, node)

        # 处置档位分流（降噪）：log_only 不产 proposal，仅经注入的 sink 落审计日志。
        disposition = getattr(rule.emit, "disposition", "decision")
        if disposition == "log_only":
            if log_only_sink is not None:
                log_only_sink({
                    "rule_id": rule.rule_id,
                    "proposal_id": proposal_id,
                    "event_id": event_id,
                    "part_name": data.get("part_name", ""),
                    "category": rule.emit.category,
                    "scanned_at": now_zulu,
                })
            continue

        if recommend_fn is not None:
            recommendation = recommend_fn(node, context, all_objects)
        else:
            recommendation = {
                "path": rule.emit.recommendation_path,
                "path_label": rule.description or rule.emit.recommendation_path or rule.emit.category,
                "confidence": 0.5,
                "reason": rule.description or "",
            }

        # notify=知会（不进决策队列，status=notified）；decision=推决策卡（默认）。
        status = "notified" if disposition == "notify" else "pending_approval"
        entry: dict[str, Any] = {
            "status": status,
            "eventId": event_id,
            "partName": data.get("part_name", ""),
            "category": rule.emit.category,
            "rule_id": rule.rule_id,  # P4 C1: 通用回退通过它找到 {rule_id}_context
        }
        if rule.emit.agent_role:
            entry["agentRole"] = rule.emit.agent_role
        entry["approved_at"] = None
        entry["tracking"] = None
        entry["recommendation"] = recommendation
        entry[f"{rule.rule_id}_context"] = context
        out[proposal_id] = entry

    return out
