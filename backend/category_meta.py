"""
每个 proposal category 的文案 + 角色元数据注册表。

新增引擎驱动场景线：只需在此加一个 dict 条目，含 workflow_id 字段。
flow JSON 声明 ${start.xxx} 字段，引擎自动解析——proposal_action 和 proposal_store 零改动。

条目结构：
  agent_label     str          时间轴显示的 agent 角色名
  agent_role      str          角色标识
  ctx_key         str | None   proposal 里存 context dict 的 key；None 表示用顶层字段
  approve_message(ctx, entry) -> str
  reject_message(ctx, entry)  -> str
  approve_receipt(ctx, entry) -> str
  reject_receipt(ctx, entry)  -> str
  post_approve    Callable | None   approve 后副作用（overlay 写回等）- 已废弃，改用 disposition_meta.json 的 post_approve_effect
  workflow_id     str | None   流程定义 ID（对应 flows/<id>.json）。有此字段即引擎驱动。

铁律：不许在 proposal_action.py 里为单个 category 写 if cat_now == "xxx" 分支。
引擎调用是通用的——_meta.get("workflow_id") → eng.run(workflow_id, {"proposal_id": pid, **_ctx})。
"""

from typing import Callable, Any

_Entry = dict[str, Any]

# P1: load_bindings 函数引用（模块级，允许测试 monkeypatch）
_load_bindings_fn = None


def _get_load_bindings():
    """懒加载 workflow_bindings.load_bindings，返回可调用的函数。"""
    global _load_bindings_fn
    if _load_bindings_fn is None:
        from workflow_bindings import load_bindings
        _load_bindings_fn = load_bindings
    return _load_bindings_fn
_Ctx = dict[str, Any]
_MsgFn = Callable[[_Ctx, _Entry], str]
_PostFn = Callable[[_Ctx, _Entry, str], None]


def _meta(
    agent_label: str,
    agent_role: str,
    ctx_key: str | None,
    approve_message: _MsgFn,
    reject_message: _MsgFn,
    approve_receipt: _MsgFn,
    reject_receipt: _MsgFn,
    workflow_id: str | None = None,
    confirm_label: str = "确认下达",
    reject_label: str = "否决",
    show_alternatives: bool = False,
    show_po_details: bool = False,
) -> dict:
    return dict(
        agent_label=agent_label,
        agent_role=agent_role,
        ctx_key=ctx_key,
        approve_message=approve_message,
        reject_message=reject_message,
        approve_receipt=approve_receipt,
        reject_receipt=reject_receipt,
        workflow_id=workflow_id,
        confirm_label=confirm_label,
        reject_label=reject_label,
        show_alternatives=show_alternatives,
        show_po_details=show_po_details,
    )


def _execute_post_approve_effect(ctx: dict, approved_at: str, category: str) -> None:
    """读取 disposition_meta.json 的 post_approve_effect，通用执行 overlay 写回。"""
    disp = _load_disposition_meta().get(category, {})
    effect = disp.get("post_approve_effect")
    if not effect or effect.get("type") != "overlay":
        return
    node_id = ctx.get(effect["id_field"])
    if not node_id:
        return
    overlay_key = f"{effect['node_prefix']}:{node_id}"
    patch = {}
    for k, v in effect.get("set", {}).items():
        patch[k] = approved_at if v == "{approved_at}" else v
    try:
        import data_helpers
        data_helpers.set_object_overlay(overlay_key, patch)
    except Exception:
        pass


CATEGORY_META: dict[str, dict] = {
    "substitution_request": _meta(
        agent_label="工艺助手",
        agent_role="engineer",
        ctx_key=None,
        approve_message=lambda ctx, e: "替代件申请已提交工艺员审批",
        reject_message=lambda ctx, e: "已驳回该替代件申请",
        approve_receipt=lambda ctx, e: f"已提交工艺员审批 {e.get('partName', '物料')} 替代件申请",
        reject_receipt=lambda ctx, e: "已驳回该替代件申请",
    ),
    "permission_expire": _meta(
        agent_label="安全助手",
        agent_role="security",
        ctx_key="permission_expire_context",
        approve_message=lambda ctx, e: f"{ctx.get('person_name', '相关人员')} 权限续期已确认，申请已提交",
        reject_message=lambda ctx, e: f"已暂缓 {ctx.get('person_name', '相关人员')} 权限续期申请",
        approve_receipt=lambda ctx, e: f"已提交 {ctx.get('person_name', '相关人员')} 权限续期申请",
        reject_receipt=lambda ctx, e: f"已暂缓 {ctx.get('person_name', '相关人员')} 权限续期",
        confirm_label="确认续期",
        reject_label="否决续期",
    ),
    "po_expedite": _meta(
        agent_label="采购助手",
        agent_role="procurement",
        ctx_key="po_overdue_context",
        approve_message=lambda ctx, e: f"催单函已发出,{ctx.get('supplier_name', '供应商')} 已收到加急要求",
        reject_message=lambda ctx, e: "已暂缓催单",
        approve_receipt=lambda ctx, e: f"已发催单函给 {ctx.get('supplier_name', '供应商')},跟进 {ctx.get('po_reference') or ctx.get('po_id', '')} 加急到货",
        reject_receipt=lambda ctx, e: f"已暂缓催单 {ctx.get('po_reference') or ctx.get('po_id', '')}",
        confirm_label="发送催单",
        reject_label="暂不处理",
        show_alternatives=True,
        show_po_details=True,
    ),
    "po_at_risk": _meta(
        agent_label="采购助手",
        agent_role="procurement",
        ctx_key="po_at_risk_context",
        approve_message=lambda ctx, e: f"已向 {ctx.get('supplier_name', '供应商')} 确认 {ctx.get('po_reference') or ctx.get('po_id', '')} 发货状态",
        reject_message=lambda ctx, e: "已暂缓确认",
        approve_receipt=lambda ctx, e: f"已向 {ctx.get('supplier_name', '供应商')} 发确认函,跟进 {ctx.get('po_reference') or ctx.get('po_id', '')} 发货状态",
        reject_receipt=lambda ctx, e: f"已暂缓确认 {ctx.get('po_reference') or ctx.get('po_id', '')}",
        show_alternatives=True,
        show_po_details=True,
    ),
    "equipment_calibration": _meta(
        agent_label="设备助手",
        agent_role="inspector",
        ctx_key="equipment_calibration_context",
        approve_message=lambda ctx, e: f"{ctx.get('name', '设备')} 送检已安排，校准单已提交",
        reject_message=lambda ctx, e: f"已暂缓 {ctx.get('name', '设备')} 送检安排",
        approve_receipt=lambda ctx, e: (
            f"已安排 {ctx.get('name', '设备')} 送检"
            f"（超期 {ctx.get('days_overdue', 0)} 天，原定 {ctx.get('calibration_due', '')}）"
        ),
        reject_receipt=lambda ctx, e: f"已暂缓 {ctx.get('name', '设备')} 送检安排",
        confirm_label="安排送检",
        reject_label="暂缓送检",
    ),
    "process_revision": _meta(
        agent_label="工艺助手",
        agent_role="engineer",
        ctx_key="process_revision_context",
        approve_message=lambda ctx, e: f"{ctx.get('route_name', '工艺路线')} 升版处置已执行",
        reject_message=lambda ctx, e: f"已暂缓 {ctx.get('route_name', '工艺路线')} 升版处置",
        approve_receipt=lambda ctx, e: f"已处理 {ctx.get('route_name', '工艺路线')} 升版至 {ctx.get('new_version', '')}",
        reject_receipt=lambda ctx, e: f"已暂缓 {ctx.get('route_name', '工艺路线')} 升版处置",
        confirm_label="确认执行",
        reject_label="暂不执行",
    ),
    "early_purchase": _meta(
        agent_label="采购助手",
        agent_role="procurement",
        ctx_key="completeness_context",
        approve_message=lambda ctx, e: f"提前采购单已生成，{ctx.get('part_name', '物料')} 已进入加急通道",
        reject_message=lambda ctx, e: "已暂缓提前采购",
        approve_receipt=lambda ctx, e: f"已生成 {ctx.get('part_name', '物料')} 提前采购单",
        reject_receipt=lambda ctx, e: "已暂缓提前采购",
    ),
    "evt_6566e8": _meta(
        agent_label="待配置",
        agent_role="procurement",
        ctx_key=None,
        approve_message=lambda ctx, e: "已确认 设备润滑检查",
        reject_message=lambda ctx, e: "已暂缓 设备润滑检查",
        approve_receipt=lambda ctx, e: "已确认 设备润滑检查",
        reject_receipt=lambda ctx, e: "已暂缓 设备润滑检查",
    ),
    # 下一条场景线在此追加，proposal_action 零改动：
}


# 未注册的 category 回落采购助手——这些是采购线默认角色，与 orchestrator else 兜底一致。
_DEFAULT_AGENT_LABEL = "采购助手"
_DEFAULT_AGENT_ROLE = "procurement"


def agent_label_for(category: str | None) -> str:
    meta = resolve_category_meta(category)
    return meta.get("agent_label", _DEFAULT_AGENT_LABEL) if meta else _DEFAULT_AGENT_LABEL


def agent_role_for(category: str | None) -> str:
    meta = resolve_category_meta(category)
    return meta.get("agent_role", _DEFAULT_AGENT_ROLE) if meta else _DEFAULT_AGENT_ROLE


# ── P1: 单一真相源合并 —— resolve_category_meta ──

_DISPOSITION_META_CACHE: dict | None = None
"""disposition_meta.json 内存缓存。"""


def _load_disposition_meta() -> dict:
    """加载 disposition_meta.json，首次访问时缓存。"""
    global _DISPOSITION_META_CACHE
    if _DISPOSITION_META_CACHE is None:
        import json, os
        _path = os.path.join(os.path.dirname(__file__), "disposition_meta.json")
        try:
            with open(_path, "r", encoding="utf-8") as fh:
                _DISPOSITION_META_CACHE = json.load(fh)
        except Exception:
            _DISPOSITION_META_CACHE = {}
    return _DISPOSITION_META_CACHE


def resolve_category_meta(category: str | None) -> dict:
    """返回 category 的合并后完整 meta。

    分层优先级（高→低）：
      1. disposition_meta.json   — 处置文案/按钮/回执模板（P1 声明化）
      2. workflow_bindings.json  — workflow_id（E3 声明化）
      3. CATEGORY_META           — Python 基线（agent_label/role 等）

    返回值始终为 dict（未注册 category 返回空 {}）。
    这是整个系统里唯一允许合并 CATEGORY_META 的函数。

    ⚠️ agent_role 仅用于前端标签展示和降级判断，不得用于解析真实 worker。
       真 worker 仍只认 backend/agents/ 目录，查不到就 worker=null 降级。
    """
    cat = category or ""
    base = dict(CATEGORY_META.get(cat, {}))

    # Layer 2: workflow_bindings → workflow_id
    # P4 L2: 仅当 flow 文件实际存在时才注入，防止通用 category 被意外绑定到
    # 不存在的 flow 导致 eng.run 抛异常。不影响既有线（po_expedite 等有 flow 文件）。
    try:
        load_bindings = _get_load_bindings()
        wf_id = load_bindings().get(cat)
        if wf_id:
            import os as _os
            _flow_path = _os.path.join(
                _os.path.dirname(__file__), "workflow_engine", "flows",
                f"{wf_id}.json",
            )
            if _os.path.isfile(_flow_path):
                base["workflow_id"] = wf_id
    except Exception:
        pass

    # Layer 1: disposition_meta → disposition 字段（P1）
    disp = _load_disposition_meta().get(cat, {})
    if isinstance(disp, dict) and not cat.startswith("_"):
        for k, v in disp.items():
            if not k.startswith("_"):
                base[k] = v

    # P4 G2a: 编译 disposition_meta.json 的字符串模板为 callable
    # 仅当 CATEGORY_META 未提供 callable 版本时才编译（Python 基线优先）
    # K4: lambda 签名 (ctx, e=None) 兼容 proposal_action 传 2 参 + category-meta 端点传空
    # K5: 编译后删除保留键（str 版），只留 callable
    _TPL_COMPILE_MAP = {
        "approve_message_tpl": "approve_message",
        "reject_message_tpl": "reject_message",
        "approve_receipt_tpl": "approve_receipt",
        "reject_receipt_tpl": "reject_receipt",
    }
    for tpl_key, fn_key in _TPL_COMPILE_MAP.items():
        tpl_val = base.get(tpl_key)
        if tpl_val and isinstance(tpl_val, str):
            # K5: 始终删除 tpl 保留键。若 CATEGORY_META 已有 callable 则保留它，
            # 否则编译 disposition_meta 的字符串模板
            if fn_key not in base or not callable(base[fn_key]):
                from event_renderer import _resolve_field as _render_tpl
                base[fn_key] = lambda ctx, e=None, _t=tpl_val: _render_tpl(_t, ctx)
            del base[tpl_key]

    # 未注册 category: 补默认 ctx_key
    if "ctx_key" not in base:
        base["ctx_key"] = f"{cat}_context"

    return base
