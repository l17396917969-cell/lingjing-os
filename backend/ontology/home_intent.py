"""
POST /api/home/intent/expand — 首页结构化入口展开态统一承接

协议版本: v1
支持 intentType（与前端 HomeIntentKey 对齐）:
  focus_today           先看今天最值得关注的事
  handle_high_priority  先处理高优先级异常
  sort_pending_tasks    先梳理待推进任务
  confirm_required      先整理需要确认的事项
  system_suggestions    从系统建议开始
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

logger = logging.getLogger(__name__)

router = APIRouter()

# ── 枚举 ──────────────────────────────────────────────────────────────────────

VALID_INTENT_TYPES = {
    "focus_today",
    "handle_high_priority",
    "sort_pending_tasks",
    "confirm_required",
    "system_suggestions",
}

# ── 请求 / 响应模型 ────────────────────────────────────────────────────────────

class IntentExpandRequest(BaseModel):
    intentType: str
    source: str = "home"
    context: dict[str, Any] = {}


class ResultCard(BaseModel):
    id: str
    title: str
    desc: str
    tags: list[str] = []
    actionText: str | None = None
    actionUrl: str | None = None


class SuggestionCard(BaseModel):
    id: str
    title: str
    desc: str
    actionText: str | None = None
    actionUrl: str | None = None


class ActionItem(BaseModel):
    key: str
    text: str
    type: str          # primary | secondary | ghost
    url: str | None = None


class IntentExpandData(BaseModel):
    intentType: str
    intentTitle: str
    replyText: str
    statusTags: list[str]
    resultCards: list[ResultCard]
    suggestionCards: list[SuggestionCard]
    actions: list[ActionItem]


class IntentExpandResponse(BaseModel):
    code: int
    message: str
    data: IntentExpandData


# ── 公共 actions 工厂 ─────────────────────────────────────────────────────────

def _std_actions(
    *,
    view_all_url: str | None = None,
    enter_url: str | None = None,
    show_refresh: bool = True,
) -> list[ActionItem]:
    items: list[ActionItem] = []
    if view_all_url:
        items.append(ActionItem(key="view_all", text="查看全部", type="primary", url=view_all_url))
    if enter_url:
        items.append(ActionItem(key="open_handle", text="进入处理", type="secondary", url=enter_url))
    if show_refresh:
        items.append(ActionItem(key="refresh_suggestion", text="换一组建议", type="ghost"))
    items.append(ActionItem(key="collapse", text="收起", type="ghost"))
    return items


# ── 各 intentType 构建函数 ────────────────────────────────────────────────────

def _reply_focus_today(high: int, escalating: int, pending: int) -> str:
    parts = []
    if high:
        parts.append(f"{high} 条高优先级事项")
    if escalating:
        parts.append(f"{escalating} 条升级中")
    if pending and not high:
        parts.append(f"{pending} 条待处理")
    summary = "、".join(parts) if parts else "整体态势平稳"
    return f"已按影响范围和处置紧迫性完成整理，当前 {summary}，重点已标记在下方。"


def _reply_handle_high_priority(total_high: int, unresponded: int, escalating: int) -> str:
    if not total_high:
        return "当前没有需要优先处理的高优先级异常，整体态势平稳。"
    parts = []
    if unresponded:
        parts.append(f"{unresponded} 条尚未响应")
    if escalating:
        parts.append(f"{escalating} 条已升级")
    detail = "、".join(parts) if parts else "已全部进入处置流程"
    return f"已筛出当前最值得优先处理的高优先级异常并重排。共 {total_high} 条，其中 {detail}，建议从未响应项开始。"


def _reply_sort_pending(pending: int, processing: int) -> str:
    if not pending:
        return "当前没有积压的待推进任务，推进状态良好。"
    detail = f"已有 {processing} 条进入处理中，" if processing else ""
    return f"已完成一轮梳理，{detail}仍有 {pending} 条停留在待处理阶段，推进链路尚未真正启动。"


def _reply_confirm_required(pending_high: int, escalating: int) -> str:
    if not pending_high and not escalating:
        return "当前没有需要你确认或拍板的事项，可继续关注后续动态。"
    parts = []
    if pending_high:
        parts.append(f"{pending_high} 条高优先级事项等待处置方向确认")
    if escalating:
        parts.append(f"{escalating} 条升级中事件需要你介入判断")
    return "已把需要你拍板的事项先拎出来。" + "，".join(parts) + "，建议先从高优项开始。"


def _reply_system_suggestions(high: int, pending: int, escalating: int) -> str:
    if not high and not pending and not escalating:
        return "系统未检测到需要立即处理的高优先级事项，整体态势平稳，可主动进入业务域巡检。"
    parts = []
    if high:
        parts.append(f"{high} 条高优先级异常")
    if escalating:
        parts.append(f"{escalating} 条升级中事件")
    if pending:
        parts.append(f"{pending} 条待确认事项")
    return f"已根据当前态势整理出最值得先做的方向。当前存在 {'、'.join(parts)}，建议按下方顺序推进。"


def _event_to_card(e: dict, idx: int) -> ResultCard:
    priority = e.get("priority", "")
    status = e.get("status", "")
    app_name = e.get("appName") or e.get("appId") or ""
    title = e.get("title") or e.get("impactSummary") or "未命名事项"
    tags = [t for t in [priority, app_name] if t]
    app_id = e.get("appId") or ""
    event_id = e.get("eventId") or e.get("id") or ""
    action_url = f"/app/{app_id}?eventId={event_id}" if app_id and event_id else "/library"
    return ResultCard(
        id=f"evt-{event_id or idx}",
        title=title,
        desc=e.get("impactSummary") or e.get("advice") or "",
        tags=tags,
        actionText="处理",
        actionUrl=action_url,
    )


def _build_view_today_focus(events: list[dict]) -> IntentExpandData:
    high = [e for e in events if e.get("priority") in ("P1", "P2")]
    escalating = [e for e in events if e.get("status") == "escalating"]
    pending = [e for e in events if e.get("status") == "pending"]

    result_cards: list[ResultCard] = []

    if high:
        sample = high[0]
        result_cards.append(ResultCard(
            id=f"focus-today-high-{sample.get('id', '1')}",
            title=f"高优先级事项已集中到 {sample.get('appName', '关键链路')}",
            desc=f"当前共 {len(high)} 条高优先级事项，其中最值得先看的来自 {sample.get('appName', '?')}：{sample.get('title', '')}",
            tags=["高优先级", f"共 {len(high)} 条"],
            actionText="进入处理",
            actionUrl=f"/library?priority=P1,P2&timeRange=24h",
        ))

    if escalating:
        result_cards.append(ResultCard(
            id="focus-today-escalating",
            title=f"升级中事件需要先明确责任链路（{len(escalating)} 条）",
            desc="已有事件进入升级中状态，优先厘清责任对象和当前阻塞位置更有利于后续分派。",
            tags=["升级中"],
            actionText="查看全部",
            actionUrl="/library?status=escalating",
        ))

    if pending:
        result_cards.append(ResultCard(
            id="focus-today-pending",
            title=f"待处理事项仍压在关键节点前（{len(pending)} 条）",
            desc="多条待处理事项尚未进入响应流程，继续积压会放大后续排产与交付波动。",
            tags=["待处理", "需跟进"],
            actionText="进入处理",
            actionUrl="/library?status=pending&timeRange=24h",
        ))

    if not result_cards:
        result_cards.append(ResultCard(
            id="focus-today-empty",
            title="当前没有需要优先关注的高优先级事项",
            desc="系统未检测到需要立即处理的高优先级异常或升级中事件，整体态势平稳。",
            tags=["态势平稳"],
        ))

    suggestion_cards = [
        SuggestionCard(
            id="focus-today-s1",
            title="先对照重点事件排序",
            desc="先确认排在最前的事项是否仍对应当前最强风险。",
            actionText="进入重点事件",
            actionUrl="/library?priority=P1,P2&timeRange=24h",
        ),
        SuggestionCard(
            id="focus-today-s2",
            title="先查看升级中事项",
            desc="如果需要快速判断风险外溢，先看升级中的事件更直接。",
            actionText="查看升级中",
            actionUrl="/library?status=escalating",
        ),
        SuggestionCard(
            id="focus-today-s3",
            title="再回到待处理任务",
            desc="在确认重点事件后，再判断哪些任务应立即推进。",
            actionText="查看待处理",
            actionUrl="/library?status=pending&timeRange=24h",
        ),
    ]

    return IntentExpandData(
        intentType="focus_today",
        intentTitle="先看今天最值得关注的事",
        replyText=_reply_focus_today(len(high), len(escalating), len(pending)),
        statusTags=["已整理", "已排序", "重点已标记"],
        resultCards=result_cards,
        suggestionCards=suggestion_cards,
        actions=_std_actions(
            view_all_url="/library",
            enter_url="/library?priority=P1,P2&timeRange=24h",
        ),
    )


def _build_handle_high_priority(events: list[dict]) -> IntentExpandData:
    high = [e for e in events if e.get("priority") in ("P1", "P2")]
    unresponded = [e for e in high if e.get("status") == "pending"]
    escalating = [e for e in high if e.get("status") == "escalating"]

    result_cards: list[ResultCard] = []

    if unresponded:
        sample = unresponded[0]
        result_cards.append(ResultCard(
            id=f"high-unresponded-{sample.get('id', '1')}",
            title=f"高优先级异常中有 {len(unresponded)} 条尚未进入响应流程",
            desc=f"这类事项继续停留在待处理，会直接拉高首页的优先处理压力。最新一条：{sample.get('title', '')}",
            tags=["高优先级", "未响应"],
            actionText="进入处理",
            actionUrl="/library?priority=P1,P2&status=pending",
        ))

    if escalating:
        result_cards.append(ResultCard(
            id="high-escalating",
            title=f"升级中的高优异常更适合优先看处置链路（{len(escalating)} 条）",
            desc="若要快速降低风险，可先进入处理页确认责任链路和当前卡点。",
            tags=["升级中", "风险上升"],
            actionText="查看全部",
            actionUrl="/library?priority=P1,P2&status=escalating",
        ))

    processing = [e for e in high if e.get("status") == "processing"]
    if processing:
        result_cards.append(ResultCard(
            id="high-processing",
            title=f"已有 {len(processing)} 条高优异常进入处理中",
            desc="这些事项已启动响应，可作为当前推进节奏的参考，避免重复分派。",
            tags=["处理中"],
            actionText="查看全部",
            actionUrl="/library?priority=P1,P2&status=processing",
        ))

    if not result_cards:
        result_cards.append(ResultCard(
            id="high-empty",
            title="当前没有需要优先处理的高优先级异常",
            desc="系统未检测到 P1/P2 级别的未处理异常，整体高优先级态势平稳。",
            tags=["态势平稳"],
        ))

    suggestion_cards = [
        SuggestionCard(
            id="high-s1",
            title="先从未响应的高优事项开始",
            desc="这类事项最容易继续升级，适合先拉起来。",
            actionText="查看未响应",
            actionUrl="/library?priority=P1,P2&status=pending",
        ),
        SuggestionCard(
            id="high-s2",
            title="再对齐涉及应用范围",
            desc="优先确认异常是否集中在单一应用或单一链路。",
            actionText="按应用分组",
            actionUrl="/library?priority=P1,P2&groupBy=app",
        ),
        SuggestionCard(
            id="high-s3",
            title="最后进入处理页分派",
            desc="确认优先级后直接进入处理，可减少二次判断。",
            actionText="进入处理",
            actionUrl="/library?highPriorityOnly=true",
        ),
    ]

    return IntentExpandData(
        intentType="handle_high_priority",
        intentTitle="先处理高优先级异常",
        replyText=_reply_handle_high_priority(len(high), len(unresponded), len(escalating)),
        statusTags=["已整理", "已排序", "待确认", "建议下一步"],
        resultCards=result_cards,
        suggestionCards=suggestion_cards,
        actions=_std_actions(
            view_all_url="/library?priority=P1,P2&timeRange=24h",
            enter_url="/library?highPriorityOnly=true",
        ),
    )


def _build_sort_pending_tasks(events: list[dict]) -> IntentExpandData:
    pending = [e for e in events if e.get("status") == "pending"]
    processing = [e for e in events if e.get("status") == "processing"]

    result_cards: list[ResultCard] = []

    if pending:
        sample = pending[0]
        result_cards.append(ResultCard(
            id=f"pending-unstarted-{sample.get('id', '1')}",
            title=f"待推进任务主要卡在响应尚未启动（{len(pending)} 条）",
            desc=f"部分事项仍停留在待处理阶段，说明任务推进链路还没有真正开始运转。最新一条：{sample.get('title', '')}",
            tags=["待处理", "任务停滞"],
            actionText="进入处理",
            actionUrl="/library?status=pending&timeRange=24h",
        ))

    prod_pending = [e for e in pending if e.get("appId") == "production-orders"]
    if prod_pending:
        result_cards.append(ResultCard(
            id="pending-production",
            title=f"生产相关任务与调度事项存在并行积压（{len(prod_pending)} 条）",
            desc="这类任务适合先看依赖关系，再判断先推哪一条最能带动整体进度。",
            tags=["生产执行"],
            actionText="查看全部",
            actionUrl="/library?status=pending&appIds=production-orders",
        ))

    if processing:
        result_cards.append(ResultCard(
            id="pending-processing-ref",
            title=f"少量任务已进入处理中，可作为推进参考（{len(processing)} 条）",
            desc="这些已启动任务可以帮助你判断当前推进节奏是否合理，避免全量重新排序。",
            tags=["处理中"],
            actionText="进入处理",
            actionUrl="/library?status=processing",
        ))

    if not result_cards:
        result_cards.append(ResultCard(
            id="pending-empty",
            title="当前没有积压的待推进任务",
            desc="系统未检测到停滞或未响应的待推进任务，当前推进状态良好。",
            tags=["推进正常"],
        ))

    suggestion_cards = [
        SuggestionCard(
            id="pending-s1",
            title="先挑仍未响应的任务",
            desc="先把未真正启动的任务拉起来，最能改善当前推进状态。",
            actionText="查看未响应",
            actionUrl="/library?status=pending&timeRange=24h",
        ),
        SuggestionCard(
            id="pending-s2",
            title="先看供应链保障相关项",
            desc="当前事项集中在供应链链路，这类任务更容易带来链路级连锁反应。",
            actionText="查看供应链事项",
            actionUrl="/library?status=pending&appIds=material-shortage,stock-monitor",
        ),
        SuggestionCard(
            id="pending-s3",
            title="再回到底部工作域",
            desc="若已明确方向，可转入供应链保障工作域继续处理。",
            actionText="进入工作域",
            actionUrl="/app/material-shortage",
        ),
    ]

    return IntentExpandData(
        intentType="sort_pending_tasks",
        intentTitle="先梳理待推进任务",
        replyText=_reply_sort_pending(len(pending), len(processing)),
        statusTags=["已梳理", "已归类", "可继续推进"],
        resultCards=result_cards,
        suggestionCards=suggestion_cards,
        actions=_std_actions(
            view_all_url="/library?status=pending&timeRange=24h",
            enter_url="/library?pendingOnly=true",
        ),
    )


def _build_sort_need_confirmation(events: list[dict]) -> IntentExpandData:
    high = [e for e in events if e.get("priority") in ("P1", "P2")]
    escalating = [e for e in events if e.get("status") == "escalating"]
    pending_high = [e for e in high if e.get("status") == "pending"]

    result_cards: list[ResultCard] = []

    if pending_high:
        sample = pending_high[0]
        result_cards.append(ResultCard(
            id=f"confirm-high-{sample.get('id', '1')}",
            title=f"高优异常中仍有 {len(pending_high)} 条等待处理方向确认",
            desc=f"这类事项已识别但尚未进入响应，需要你确认是否立即处置或升级。最新一条：{sample.get('title', '')}",
            tags=["高优先级", "待确认"],
            actionText="进入确认",
            actionUrl="/library?priority=P1,P2&status=pending",
        ))

    if escalating:
        result_cards.append(ResultCard(
            id="confirm-escalating",
            title=f"升级中事件需要确认是否继续升级或介入处置（{len(escalating)} 条）",
            desc="这类事件已超出初始响应窗口，需要你明确下一步处置路径。",
            tags=["升级中", "需拍板"],
            actionText="查看升级中",
            actionUrl="/library?status=escalating",
        ))

    if not result_cards:
        result_cards.append(ResultCard(
            id="confirm-empty",
            title="当前没有需要你确认的待拍板事项",
            desc="系统未检测到需要立即确认或拍板的高优先级事项，可继续关注后续动态。",
            tags=["暂无待确认"],
        ))

    suggestion_cards = [
        SuggestionCard(
            id="confirm-s1",
            title="先确认高优异常的处置方向",
            desc="高优先级且未响应的事项最需要你先拍板，避免继续升级。",
            actionText="查看高优待确认",
            actionUrl="/library?priority=P1,P2&status=pending",
        ),
        SuggestionCard(
            id="confirm-s2",
            title="再看升级中事件是否需要介入",
            desc="升级中事件通常已超出自动处置范围，需要人工确认下一步。",
            actionText="查看升级中",
            actionUrl="/library?status=escalating",
        ),
    ]

    return IntentExpandData(
        intentType="confirm_required",
        intentTitle="先整理需要确认的事项",
        replyText=_reply_confirm_required(len(pending_high), len(escalating)),
        statusTags=["已筛出", "待确认", "可继续推进"],
        resultCards=result_cards,
        suggestionCards=suggestion_cards,
        actions=_std_actions(
            view_all_url="/library?priority=P1,P2&status=pending",
            enter_url="/library?priority=P1,P2&status=pending&sort=urgency&limit=5",
        ),
    )


def _build_start_from_system_suggestion(events: list[dict]) -> IntentExpandData:
    high = [e for e in events if e.get("priority") in ("P1", "P2")]
    pending = [e for e in events if e.get("status") == "pending"]
    escalating = [e for e in events if e.get("status") == "escalating"]

    # 优先级：升级中 > 高优未响应 > 高优 > 其他待处理，取前5条
    ordered = (
        [e for e in escalating] +
        [e for e in high if e.get("status") == "pending"] +
        [e for e in high if e.get("status") != "pending"] +
        [e for e in pending if e.get("priority") not in ("P1", "P2")]
    )
    seen = set()
    top5: list[dict] = []
    for e in ordered:
        eid = e.get("eventId") or e.get("id")
        if eid not in seen:
            seen.add(eid)
            top5.append(e)
        if len(top5) >= 5:
            break

    result_cards = [_event_to_card(e, i) for i, e in enumerate(top5)]
    if not result_cards:
        result_cards.append(ResultCard(
            id="suggest-stable",
            title="当前无需立即处理的事项",
            desc="系统未检测到高优先级或升级中事件，整体态势平稳。",
            tags=["态势平稳"],
            actionText="查看事件库",
            actionUrl="/library",
        ))

    return IntentExpandData(
        intentType="system_suggestions",
        intentTitle="帮我想今天先做什么",
        replyText=_reply_system_suggestions(len(high), len(pending), len(escalating)),
        statusTags=[f"高优 {len(high)} 条", f"待处理 {len(pending)} 条"] if high or pending else ["态势平稳"],
        resultCards=result_cards,
        suggestionCards=[],
        actions=_std_actions(view_all_url="/library", enter_url="/library?priority=P1,P2", show_refresh=False),
    )


def _build_sort_need_confirmation(events: list[dict]) -> IntentExpandData:
    high = [e for e in events if e.get("priority") in ("P1", "P2")]
    escalating = [e for e in events if e.get("status") == "escalating"]
    pending_high = [e for e in high if e.get("status") == "pending"]

    top5 = (escalating + pending_high)[:5]
    result_cards = [_event_to_card(e, i) for i, e in enumerate(top5)]
    if not result_cards:
        result_cards.append(ResultCard(
            id="confirm-empty",
            title="当前没有需要你确认的事项",
            desc="系统未检测到需要拍板的高优先级或升级中事项。",
            tags=["暂无待确认"],
        ))

    return IntentExpandData(
        intentType="confirm_required",
        intentTitle="有哪些事等我确认",
        replyText=_reply_confirm_required(len(pending_high), len(escalating)),
        statusTags=[f"升级中 {len(escalating)} 条", f"高优待确认 {len(pending_high)} 条"] if escalating or pending_high else ["暂无待确认"],
        resultCards=result_cards,
        suggestionCards=[],
        actions=_std_actions(view_all_url="/library?priority=P1,P2&status=pending", show_refresh=False),
    )


def _build_sort_pending_tasks(events: list[dict]) -> IntentExpandData:
    pending = [e for e in events if e.get("status") == "pending"]

    # 按优先级排序，取前5
    priority_order = {"P1": 0, "P2": 1, "P3": 2}
    sorted_pending = sorted(pending, key=lambda e: priority_order.get(e.get("priority", "P3"), 2))[:5]

    result_cards = [_event_to_card(e, i) for i, e in enumerate(sorted_pending)]
    if not result_cards:
        result_cards.append(ResultCard(
            id="pending-empty",
            title="当前没有积压的待推进任务",
            desc="系统未检测到停滞或未响应的待推进任务，当前推进状态良好。",
            tags=["推进正常"],
        ))

    return IntentExpandData(
        intentType="sort_pending_tasks",
        intentTitle="待推进任务怎么排",
        replyText=_reply_sort_pending(len(pending), 0),
        statusTags=[f"待处理 {len(pending)} 条"] if pending else ["推进正常"],
        resultCards=result_cards,
        suggestionCards=[],
        actions=_std_actions(view_all_url="/library?status=pending", show_refresh=False),
    )


# ── 分发入口 ──────────────────────────────────────────────────────────────────

_BUILDERS = {
    "focus_today": _build_view_today_focus,
    "handle_high_priority": _build_handle_high_priority,
    "sort_pending_tasks": _build_sort_pending_tasks,
    "confirm_required": _build_sort_need_confirmation,
    "system_suggestions": _build_start_from_system_suggestion,
}


def build_intent_expand(intent_type: str, events: list[dict]) -> IntentExpandResponse:
    if intent_type not in VALID_INTENT_TYPES:
        return IntentExpandResponse(
            code=400,
            message=f"不支持的 intentType: {intent_type}，有效值: {sorted(VALID_INTENT_TYPES)}",
            data=IntentExpandData(
                intentType=intent_type,
                intentTitle="未知入口",
                replyText="系统暂不支持该入口类型，请刷新后重试。",
                statusTags=[],
                resultCards=[],
                suggestionCards=[],
                actions=[ActionItem(key="collapse", text="收起", type="ghost")],
            ),
        )

    try:
        data = _BUILDERS[intent_type](events)
        logger.info("intent_expand ok: intentType=%s resultCards=%d", intent_type, len(data.resultCards))
        return IntentExpandResponse(code=0, message="ok", data=data)
    except Exception as exc:
        logger.exception("intent_expand error: intentType=%s", intent_type)
        return IntentExpandResponse(
            code=500,
            message="服务内部错误，请稍后重试",
            data=IntentExpandData(
                intentType=intent_type,
                intentTitle="系统整理中",
                replyText="系统在整理结果时遇到了问题，请稍后重试或直接进入事件库查看。",
                statusTags=["整理失败"],
                resultCards=[],
                suggestionCards=[],
                actions=[
                    ActionItem(key="view_all", text="进入事件库", type="primary", url="/library"),
                    ActionItem(key="collapse", text="收起", type="ghost"),
                ],
            ),
        )
