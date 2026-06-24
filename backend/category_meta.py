"""
每个 proposal category 的文案 + 角色元数据注册表。

新增场景线：在此加一个 dict 条目，orchestrator 零改动。
仅适用于"纯文案类"category——有副作用（overlay 写回、外部 API）的 category
（po_expedite / po_at_risk）仍由 orchestrator elif 处理副作用，但从此处读文案。

条目结构：
  agent_label   str          时间轴显示的 agent 角色名
  ctx_key       str | None   proposal 里存 context dict 的 key；None 表示用顶层字段
  approve_message(ctx, entry) -> str
  reject_message(ctx, entry)  -> str
  approve_receipt(ctx, entry) -> str
  reject_receipt(ctx, entry)  -> str
  ctx: proposal[ctx_key] or {}; entry: 完整 proposal dict
"""

from typing import Callable, Any

_Entry = dict[str, Any]
_Ctx = dict[str, Any]
_MsgFn = Callable[[_Ctx, _Entry], str]


def _meta(
    agent_label: str,
    agent_role: str,
    ctx_key: str | None,
    approve_message: _MsgFn,
    reject_message: _MsgFn,
    approve_receipt: _MsgFn,
    reject_receipt: _MsgFn,
) -> dict:
    return dict(
        agent_label=agent_label,
        agent_role=agent_role,
        ctx_key=ctx_key,
        approve_message=approve_message,
        reject_message=reject_message,
        approve_receipt=approve_receipt,
        reject_receipt=reject_receipt,
    )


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
    ),
    # 下一条场景线在此追加，不改 orchestrator：
    # "quality_alert": _meta(...)
}


# 未注册的 category（purchase_order / early_purchase / po_expedite / po_at_risk 等）
# 回落采购助手——这些是采购线默认角色，与 orchestrator else 兜底一致。
_DEFAULT_AGENT_LABEL = "采购助手"
_DEFAULT_AGENT_ROLE = "procurement"


def agent_label_for(category: str | None) -> str:
    meta = CATEGORY_META.get(category or "")
    return meta["agent_label"] if meta else _DEFAULT_AGENT_LABEL


def agent_role_for(category: str | None) -> str:
    meta = CATEGORY_META.get(category or "")
    return meta["agent_role"] if meta else _DEFAULT_AGENT_ROLE
