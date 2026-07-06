"""
通用事件解释器 — render_event(template, ctx, now) -> dict

将声明式 event_template 渲染为与旧 factory 语义一致的事件 dict。
支持 {ctx.field} 插值、{a|b} 回退、thresholds (gte/lte)。

P1: calib 纵切。P3: 横向铺开 5 条线。
"""

import re
from typing import Any, Optional


_FALLBACK_RE = re.compile(r"\{(\w+)\|([^}]*)\}")    # {field|default}
_INTERP_RE  = re.compile(r"\{(\w+)\}")              # {field}


def _resolve_field(template_str: str, ctx: dict) -> str:
    """渲染模板字符串：{field} → ctx值，{field|default} → 回退。"""
    # 1) 先处理 {a|b} fallback 语法
    def _fallback(m: re.Match) -> str:
        key = m.group(1)
        default = m.group(2)
        val = ctx.get(key)
        return str(val) if val not in (None, "") else default

    s = _FALLBACK_RE.sub(_fallback, template_str)

    # 2) 再处理普通 {field}
    def _interp(m: re.Match) -> str:
        key = m.group(1)
        val = ctx.get(key)
        return str(val) if val is not None else ""

    return _INTERP_RE.sub(_interp, s)


def _eval_thresholds(thresholds: list[dict], ctx: dict) -> Optional[str]:
    """求值阈值列表，返回第一个命中的 then 值，都不命中返回第一个的 else。"""
    if not thresholds:
        return None
    for th in thresholds:
        field_val = ctx.get(th["field"])
        if field_val is None:
            continue
        try:
            fv = float(field_val)
        except (TypeError, ValueError):
            continue
        if "gte" in th and fv >= th["gte"]:
            return th["then"]
        if "lte" in th and fv <= th["lte"]:
            return th["then"]
    # 都不命中 → 第一个阈值条的 else
    return thresholds[0].get("else")


def render_event(template: dict, ctx: dict, now: str) -> Optional[dict]:
    """
    渲染一条事件 dict。

    参数
    ----
    template: event_template dict (来自 event_templates.json)
    ctx:      上下文字典（旧 factory 的 ctx 参数）
    now:      ISO8601 时间戳

    返回
    ----
    dict 或 None（guard 不满足时）
    """
    # ── guard ──
    guard = template.get("guard")
    if guard:
        # 简单 guard：检查 ctx 中必有字段非空
        for key in re.findall(r"ctx\.(\w+)", guard):
            if not ctx.get(key):
                return None

    # ── event_id ──
    id_tpl = template.get("event_id_tpl", "EVT-{id}")
    ev_id = _resolve_field(id_tpl, {**ctx, "id": ctx.get("id", "unknown")})

    # ── A: 固定字段 ──
    evt: dict[str, Any] = {
        "id": ev_id,
        "eventId": ev_id,
        "eventCode": ev_id,
        "status": "pending",
        "timestamp": now,
        "createdAt": now,
        "updatedAt": now,
    }

    # ── B: 场景常量 ──
    consts = template.get("category_B_constants", {})
    for k, v in consts.items():
        if not k.startswith("_"):
            evt[k] = v

    # ── C: 模板字段 ──
    tmpls = template.get("category_C_templates", {})
    for k, tpl_val in tmpls.items():
        if not k.startswith("_"):
            evt[k] = _resolve_field(tpl_val, ctx)

    # ── 阈值 ──
    thresholds = template.get("thresholds", [])
    if thresholds:
        applied_to = thresholds[0].get("applied_to", "businessImpactLevel")
        level = _eval_thresholds(thresholds, ctx)
        if level:
            evt[applied_to] = level

    # ── D: data 块 ──
    data_spec = template.get("category_D_data", {})
    data: dict[str, Any] = {}
    for key in data_spec.get("data_keys", []):
        data[key] = ctx.get(key)
    # data_key_map: {data_key: ctx_key} — 字段重命名映射
    for dk, ck in data_spec.get("data_key_map", {}).items():
        data[dk] = ctx.get(ck)
    for k, v in data_spec.get("data_const", {}).items():
        data[k] = v
    if data:
        evt["data"] = data

    return evt
