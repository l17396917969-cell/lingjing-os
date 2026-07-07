"""仪表盘描述符注册表。

每个角色声明卡片组合，不加 if role == 分支代码。
加新角色 = 加一条 DASHBOARD_PROFILES 条目 + role_registry.py 一行。
Agent 身份从 role_registry.AGENT_ROLES 派生，dashboard_profile 不存 agentLabel。
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
import role_registry as _role_reg


# ── DataKey 常量 —— 前后端各引同一套值，消除字符串约定漂移 ──
class DataKey:
    PENDING_DECISIONS = "pending_decisions"
    PENDING_REVIEWS = "pending_reviews"
    SUPPLIER_RISK = "supplier_risk"
    MATERIAL_GAPS = "material_gaps"
    WEEKLY_TREND = "weekly_trend"
    REJECTION_PATTERN = "rejection_pattern"
    PATTERN_CANDIDATES = "pattern_candidates"


@dataclass
class CardDescriptor:
    id: str
    type: str           # 前端组件类型
    data_key: str       # 引用 DataKey 常量值
    title: str          # 卡片标题


@dataclass
class DashboardProfile:
    role: str           # role ID，值来自 role_registry.ROLE_REGISTRY
    cards: list[CardDescriptor]
    briefing_template: str


DASHBOARD_PROFILES: dict[str, DashboardProfile] = {
    "procurement": DashboardProfile(
        role="procurement",
        cards=[
            CardDescriptor("supplier",  "supplier_risk",     DataKey.SUPPLIER_RISK,     "供应商风险"),
            CardDescriptor("material",  "material_gap",      DataKey.MATERIAL_GAPS,     "物料缺口"),
            CardDescriptor("trend",     "trend_indicators",  DataKey.WEEKLY_TREND,      "本周变化"),
        ],
        briefing_template=(
            "缺料问题{trend_direction}，{top_risk_supplier}是当前最大风险点，"
            "建议优先处置其{overdue_count}张逾期PO。"
        ),
    ),
    "engineer": DashboardProfile(
        role="engineer",
        cards=[
            CardDescriptor("pending",   "metric_big_number", DataKey.PENDING_REVIEWS,    "待审批"),
            CardDescriptor("rejection", "rejection_pattern", DataKey.REJECTION_PATTERN,  "驳回模式"),
            CardDescriptor("candidate", "pattern_candidates",DataKey.PATTERN_CANDIDATES, "等待固化"),
            CardDescriptor("trend",     "trend_indicators",  DataKey.WEEKLY_TREND,       "本周变化"),
        ],
        briefing_template=(
            "本周工艺规程{trend_direction}，驳回主要集中在{top_rejection_part}，"
            "建议评估是否固化进对应规程。"
        ),
    ),
}


# ── RoleId 从 role_registry 派生（不手写 Literal）──
_ROLE_IDS = {r["id"] for r in _role_reg.ROLE_REGISTRY}
assert set(DASHBOARD_PROFILES.keys()) <= _ROLE_IDS, \
    f"DASHBOARD_PROFILES roles {set(DASHBOARD_PROFILES.keys()) - _ROLE_IDS} not in role_registry"

# ── Agent 身份从 role_registry.AGENT_ROLES 取（dashboard_profile 不存 agentLabel）──
