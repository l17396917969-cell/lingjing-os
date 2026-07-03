"""巡检规则引擎 · EventRule 协议定义（Step 1）

巡检规则引擎：秘书主动巡检（扫对象）→ 按可声明的规则判定 → 生决策卡 → 自愈。
本文件只定义"规则长什么样"的协议（纯数据结构），不含执行逻辑。
执行解释器在 Step 2 落地，本轮先把协议固化下来。

设计依据：
- docs/巡检规则引擎/Step0_槽位映射表.md —— 每个字段对应槽位表的一列。
- 条件子句语法复用 ontology/derived/__init__.py 的 _eval_one_cond
  （{field,in/eq/neq} / {field:has_link,...} / {any:[...]} / {and:...}），不另造。
- 协议同时支持代码内构造与 from_dict 反序列化：声明未来可存 _schema.json
  或外部图库（吴一鸣 Neo4j），换存储不动协议。

本轮适用范围：阈值-预警类（po_overdue / po_at_risk / low_stock / 901）。
不适用：聚合指标类（齐套率）、集合判定类（无供应商）—— 各自机制不同，凑齐 N=2 再扩。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


# ── 数据源驱动（槽位 2.1：数据源 + 遍历前缀）──────────────────────────────────
# driver 抽象让引擎和数据来源解耦：mock 还是 MySQL，引擎一行不改，只换驱动声明。
# 这正是 901"换数据源不动引擎"成立的协议依据。
_DRIVER_MOCK_OBJECTS = "mock_objects"   # _load_all_objects() 读 mock_data/objects
_DRIVER_INVENTREE_API = "inventree_api"  # httpx 拉 InvenTree /api/part
_DRIVER_MYSQL = "mysql"                  # 预留：901 真实接入时的 event_center / Datahub
_KNOWN_DRIVERS = (_DRIVER_MOCK_OBJECTS, _DRIVER_INVENTREE_API, _DRIVER_MYSQL)


@dataclass
class SourceSpec:
    """巡检对象从哪来。对应槽位 2.1 数据源驱动 + 遍历前缀。"""
    driver: str                          # _KNOWN_DRIVERS 之一
    object_prefix: str = ""              # mock_objects: 'po:' / 'mo:' …；api 驱动可空
    fetch_params: dict[str, Any] = field(default_factory=dict)  # api 驱动的查询参数

    def __post_init__(self) -> None:
        if self.driver not in _KNOWN_DRIVERS:
            raise ValueError(f"未知 driver: {self.driver}，应为 {_KNOWN_DRIVERS}")


# ── 阈值来源（槽位 2.2：阈值取自哪里，是 901 跨对象引用的协议落点）──────────────
# 三种来源覆盖了 4 个样本的全部形态：
#   const        —— 常量（po_overdue 的 today、po_at_risk 的 NEAR_DAYS=4）
#   self_field   —— 被扫对象自带字段（low_stock 的 minimum_stock）
#   linked_object —— 关联对象的属性（901 的 WarningThreshold.threshold_value）
_THRESHOLD_CONST = "const"
_THRESHOLD_SELF_FIELD = "self_field"
_THRESHOLD_LINKED_OBJECT = "linked_object"
_THRESHOLD_RATIO = "ratio"  # 基准字段 × 系数（如 data.minimum_stock × 0.8）
_KNOWN_THRESHOLD_KINDS = (_THRESHOLD_CONST, _THRESHOLD_SELF_FIELD, _THRESHOLD_LINKED_OBJECT, _THRESHOLD_RATIO)


@dataclass
class ThresholdSpec:
    """阈值取自哪里。对应槽位 2.2 阈值来源。"""
    kind: str                            # _KNOWN_THRESHOLD_KINDS 之一
    value: Any = None                    # const: 字面值；self_field/linked_object: 字段名
    linked_prefix: str = ""              # linked_object: 关联对象前缀（如 'warning_threshold:'）
    linked_field: str = ""               # linked_object: 取关联对象的哪个字段
    base_field: str = ""                 # ratio: 基准字段路径（如 'data.minimum_stock'）
    factor: float = 1.0                  # ratio: 系数（如 0.8）

    def __post_init__(self) -> None:
        if self.kind not in _KNOWN_THRESHOLD_KINDS:
            raise ValueError(f"未知 threshold kind: {self.kind}")


# ── 触发算子（槽位 2.1：比较字段 + 阈值算子）──────────────────────────────────
# 4 个样本归纳出的算子集合，覆盖日期类与数值类两支。
_OP_LT_TODAY = "lt_today"        # 日期字段 < 今天（po_overdue）
_OP_NEAR_DAYS = "near_days"      # 0 <= 日期字段 - 今天 <= 阈值（po_at_risk）
_OP_LE_DAYS_THRESHOLD = "le_days_threshold"  # 日期字段 - 今天 <= 阈值（901，阈值来自关联对象）
_OP_LT = "lt"                    # 数值字段 < 阈值（low_stock）
_OP_LE = "le"
_KNOWN_OPERATORS = (_OP_LT_TODAY, _OP_NEAR_DAYS, _OP_LE_DAYS_THRESHOLD, _OP_LT, _OP_LE)


@dataclass
class TriggerSpec:
    """什么条件算命中。对应槽位 2.1 比较字段 + 阈值算子 + 2.2 阈值。"""
    field: str                           # 被比较的对象字段（expected_arrival / in_stock / expire_date）
    operator: str                        # _KNOWN_OPERATORS 之一
    threshold: ThresholdSpec | None = None  # lt_today 不需要；其余需要

    def __post_init__(self) -> None:
        if self.operator not in _KNOWN_OPERATORS:
            raise ValueError(f"未知 operator: {self.operator}")


# ── 关联对象取值（槽位 2.3：生卡需要的上下文）─────────────────────────────────
@dataclass
class EnrichSpec:
    """从关联对象取一个值，挂进 context 供生卡用。对应槽位 2.3。"""
    as_key: str                          # 取出后在 context 里的键名
    linked_prefix: str                   # 关联对象前缀（如 '<assoc>:'）
    linked_id_field: str                 # 被扫对象上存关联 id 的字段
    linked_field: str                    # 取关联对象的哪个属性


# ── 上下文字段（槽位 2.3 完整版：生卡 context 的每一个键）──────────────────────
# 读多个 scan 的 *_context 字典，归纳出键的来源只有 4 种形态——全部可声明：
#   self_field   —— 取被扫对象自身字段
#   linked       —— 取关联对象属性 = 老 EnrichSpec 的能力
#   date_diff    —— 两个日期相减得天数（如剩余/超期天数 = 基准日 ∓ 某日期字段）
#   id_strip     —— node_id 去前缀兜底（id 字段缺省时 = node_id 去掉前缀）
# 派生的天数差是 date_diff；加权派生（如打分 / 命中信号列表）这类不在此列——
# 它们随 recommendation 富化逻辑走 per-rule 注入函数，不进内核协议。
_CTX_SELF_FIELD = "self_field"
_CTX_LINKED = "linked"
_CTX_DATE_DIFF = "date_diff"
_CTX_ID_STRIP = "id_strip"
_CTX_COMPUTED = "computed"   # 加权派生（risk_score/signals_used），值由调用方 extra_context_fn 预算
_KNOWN_CTX_KINDS = (_CTX_SELF_FIELD, _CTX_LINKED, _CTX_DATE_DIFF, _CTX_ID_STRIP, _CTX_COMPUTED)


@dataclass
class ContextFieldSpec:
    """context 里一个键怎么算出来。对应槽位 2.3 的逐字段落点。"""
    as_key: str                          # context 里的键名
    kind: str                            # _KNOWN_CTX_KINDS 之一
    field: str = ""                      # self_field: 取哪个 data 字段
    default: Any = None                  # self_field/linked: 取不到时的缺省值
    fallback_key: str = ""               # self_field: 为空时回退到已算出的另一个 context 键
    # linked
    linked_prefix: str = ""
    linked_id_field: str = ""
    linked_field: str = ""
    # date_diff: (anchor - other).days，anchor 默认 today
    date_field: str = ""                 # 被减的日期字段（expected_arrival）
    date_direction: str = "today_minus"  # today_minus: today-date；minus_today: date-today
    # id_strip
    strip_prefix: str = ""               # node_id 去掉的前缀（'po:'）

    def __post_init__(self) -> None:
        if self.kind not in _KNOWN_CTX_KINDS:
            raise ValueError(f"未知 context kind: {self.kind}")


# ── 生卡（槽位 2.4：proposal/event 模板 + category）───────────────────────────
@dataclass
class EmitSpec:
    """命中后生成什么决策卡。对应槽位 2.4。"""
    proposal_id_tpl: str                 # 'PROP-<SCENE>-{id}'，{} 内为对象字段名
    event_id_tpl: str                    # 'EVT-<SCENE>-{id}'
    category: str                        # 卡分类标识（由声明给出，内核不认识具体值）
    recommendation_path: str             # 推荐路径标识（由声明给出）
    agent_role: str = ""                 # 主责角色标识（由声明给出，空=秘书）
    # 命中后处置档位（降噪）：decision=推决策卡(默认,字节兼容)/notify=知会不进决策队列/
    # log_only=只写规则命中日志不产 proposal。内核只认这三值，具体业务含义由声明层给出。
    disposition: str = "decision"


# ── 自愈（槽位 2.5：auto_dismiss）─────────────────────────────────────────────
@dataclass
class HealSpec:
    """情况解除后如何消除卡。对应槽位 2.5。
    复活集合由引擎在本轮扫描中收集（命中的对象 id 集），不在本次集合内且
    status==pending_approval 的同类 proposal → auto_dismiss。"""
    dismiss_reason: str


# ── 顶层规则 ─────────────────────────────────────────────────────────────────
@dataclass
class EventRule:
    """一条巡检规则的完整声明。一行声明 = 一个巡检场景，引擎免写代码。

    字段顺序对应巡检流水：从哪取(source) → 先筛掉谁(filter) → 什么算命中(trigger)
    → 附加条件(conditions) → 取上下文(enrich) → 生什么卡(emit) → 怎么去重(dedup)
    → 怎么自愈(heal)。
    """
    rule_id: str
    source: SourceSpec
    trigger: TriggerSpec
    emit: EmitSpec
    heal: HealSpec
    # filter / conditions 复用 derived._eval_one_cond 的子句语法（list[dict]）
    filter: list[dict] = field(default_factory=list)      # 前置过滤（status==Placed 等）
    conditions: list[dict] = field(default_factory=list)  # 附加条件（关联对象属性阈值等）
    enrich: list[EnrichSpec] = field(default_factory=list)
    context_fields: list[ContextFieldSpec] = field(default_factory=list)  # 槽位 2.3 完整版
    dedup_overlay_field: str = ""        # 对象上的处置态字段名（由声明给出），值 == dedup_overlay_value 时跳过
    dedup_overlay_value: str = ""         # 处置态命中值（由声明给出）；内核只做相等比较，不认识具体业务值
    description: str = ""
    # 事件优先级分级阈值（按 max_pct 升序排列，命中第一个满足条件的级别）
    # 格式: [{"max_pct": 30, "level": "critical", "priority": "P1"}, ...]
    priority_thresholds: list[dict] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "EventRule":
        """从声明字典构造。声明未来可存 _schema.json / 外部图库，换存储不动协议。"""
        return cls(
            rule_id=d["rule_id"],
            source=SourceSpec(**d["source"]),
            trigger=TriggerSpec(
                field=d["trigger"]["field"],
                operator=d["trigger"]["operator"],
                threshold=(ThresholdSpec(**d["trigger"]["threshold"])
                           if d["trigger"].get("threshold") else None),
            ),
            emit=EmitSpec(**d["emit"]),
            heal=HealSpec(**d["heal"]),
            filter=d.get("filter", []),
            conditions=d.get("conditions", []),
            enrich=[EnrichSpec(**e) for e in d.get("enrich", [])],
            context_fields=[ContextFieldSpec(**c) for c in d.get("context_fields", [])],
            dedup_overlay_field=d.get("dedup_overlay_field", ""),
            dedup_overlay_value=d.get("dedup_overlay_value", ""),
            description=d.get("description", ""),
            priority_thresholds=d.get("priority_thresholds", []),
        )
