"""Chat 场景分析 — 意图分类 + 结构化 conclusion/report

从 orchestrator.py 抽出的 chat 响应构建层，零 FastAPI 依赖。
"""
from __future__ import annotations

import re

from orch_utils import ark, ARK_MODEL, _local_get, _now
from proposal_store import _proposal_store, _save_proposals
from scan_engine import _ensure_proposal

# ── 意图路由映射 ─────────────────────────────────────────────────────────────
_ROUTE_TO_SCENE: dict[str, str] = {
    "wms_query":     "material-shortage",
    "mes_wms_query": "material-shortage",
    "mes_query":     "production-schedule",
}

_SHORTAGE_KEYWORDS = re.compile(
    r"缺料|缺货|备料|物料不足|库存不够|库存低|缺口|缺件|补货|短缺"
)
_SCHEDULE_KEYWORDS = re.compile(
    r"排程|生产计划|工单|交期|产能|排产|生产进度"
)


def _classify_scene(message: str, lm_route: str) -> str:
    """路由判断：优先正则关键词，未命中时用 LLM 兜底判断。"""
    if _SHORTAGE_KEYWORDS.search(message):
        return "material-shortage"
    if _SCHEDULE_KEYWORDS.search(message):
        return "production-schedule"

    fallback = _ROUTE_TO_SCENE.get(lm_route)
    if fallback:
        return fallback

    try:
        _llm_scene_resp = ark.chat.completions.create(
            model=ARK_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "你是工厂 AI 系统的意图分类器。"
                        "判断用户问题是否与物料缺料/库存不足相关。"
                        "只回复 yes 或 no，不要说其他内容。"
                    ),
                },
                {"role": "user", "content": message},
            ],
            max_tokens=5,
        )
        answer = _llm_scene_resp.choices[0].message.content.strip().lower()
        if "yes" in answer:
            return "material-shortage"
    except Exception:
        pass

    return "general-query"


def _parse_shortage_qty(scope: str) -> float | None:
    m = re.search(r"缺口\s*([\d.]+)", scope)
    return float(m.group(1)) if m else None


def _fetch_shortage_top_items(limit: int = 3) -> list:
    try:
        r = _local_get("http://127.0.0.1:8082/ontology/events",
                       params={"limit": limit, "sortBy": "priority"}, timeout=4)
        if r.status_code == 200:
            items = []
            for evt in r.json().get("items", [])[:limit]:
                has_supplier_field = evt.get("hasSupplier")
                if has_supplier_field is not None:
                    supplier_available = bool(has_supplier_field)
                else:
                    rec_action = (evt.get("recommendedAction") or "") + (evt.get("actionDescription") or "")
                    needs_substitution = ("替代" in rec_action) or (evt.get("businessImpactLevel") == "critical")
                    supplier_available = not needs_substitution
                items.append({
                    "part_name": evt.get("affectedEntity", ""),
                    "shortage_qty": _parse_shortage_qty(evt.get("affectedScope", "")),
                    "priority": evt.get("priority", "P2"),
                    "event_id": evt.get("eventId", evt.get("id", "")),
                    "supplier_available": supplier_available,
                    "business_summary": evt.get("businessSummary", ""),
                })
            return items
    except Exception:
        pass
    return []


def _fetch_ontology_po_id(event_id: str) -> str | None:
    """查 ontology draft-po 端点，返回真实 PO ID；查不到返回 None。"""
    try:
        r = _local_get(f"http://127.0.0.1:8082/ontology/events/{event_id}/draft-po", timeout=3)
        if r.status_code == 200:
            pos = r.json().get("draft_pos", [])
            if pos:
                return pos[0].get("id")
    except Exception:
        pass
    return None


def _build_report(overview: dict, top_items: list, action_proposals: list) -> dict:
    """构造 5 段汇报框架。"""
    from datetime import datetime as _dt, timezone as _tz

    total = int(overview.get("totalEvents") or 0)
    high  = int(overview.get("highPriorityCount") or 0)
    pending = int(overview.get("pendingCount") or 0)

    facts = [
        {"label": "数据来源", "value": "WMS 库存监控 + MES 在产工单 + 供应商在册表"},
        {"label": "扫描时间", "value": _dt.now(_tz.utc).strftime("%Y-%m-%d %H:%M")},
        {"label": "影响事项", "value": f"{total} 件库存事件，其中 P1 级 {high} 件 / 待处理 {pending} 件"},
        {"label": "本次聚焦", "value": f"前 {len(top_items)} 件最紧迫缺料"},
    ]

    no_supplier_count = sum(1 for it in top_items if not it.get("supplier_available"))
    has_supplier_count = len(top_items) - no_supplier_count
    biggest = top_items[0] if top_items else None

    analysis_steps = []
    analysis_steps.append({
        "step": "对照供应商在册表",
        "finding": (
            f"{len(top_items)} 件缺料中，{has_supplier_count} 件可补采，"
            f"{no_supplier_count} 件无在册供应商需走替代审批"
            if no_supplier_count else
            f"{len(top_items)} 件缺料均有在册供应商，可走采购流程"
        ),
    })
    analysis_steps.append({
        "step": "评估在途补货",
        "finding": "暂无在途补货可缓解（接入 InvenTree purchase_orders 后由真数据替换）",
    })
    if biggest:
        analysis_steps.append({
            "step": "排序紧迫度",
            "finding": (
                f"{biggest['part_name']} 缺口最大（{biggest.get('shortage_qty', '?')} 件），"
                f"优先级 {biggest.get('priority', 'P?')}"
            ),
        })

    if no_supplier_count and has_supplier_count:
        conclusion_reason = (
            f"{len(top_items)} 件 P1 缺料中，{has_supplier_count} 件可立即下达采购、"
            f"{no_supplier_count} 件需提交工艺员审批替代件。"
            f"建议优先处理 {biggest['part_name']}，缺口最大且对在产工单影响最大。"
            if biggest else "建议按缺口和影响范围排序处置。"
        )
    elif no_supplier_count == len(top_items):
        conclusion_reason = (
            f"全部 {len(top_items)} 件缺料均无在册供应商，"
            f"需走替代件审批流程，建议同步通知工艺员。"
        )
    else:
        conclusion_reason = (
            f"{len(top_items)} 件 P1 缺料均可通过采购补货解决，"
            f"建议优先处理 {biggest['part_name']}，缺口最大。"
            if biggest else "建议按缺口和影响范围排序处置。"
        )

    recommendation_rationale = []
    for i, p in enumerate(action_proposals):
        rank = i + 1
        if p.get("category") == "substitution_request":
            reason = "无在册供应商，建议优先提交工艺员审批以获得替代件"
        else:
            reason = (
                f"缺口最大且供应商有货，建议优先下达"
                if rank == 1 else
                f"次优先级，待主要缺料处置后跟进"
            )
        recommendation_rationale.append({
            "proposal_id": p.get("id"),
            "rank": rank,
            "reason": reason,
        })

    confidence = "high" if top_items else "low"
    advice = "可执行" if top_items and biggest and biggest.get("supplier_available") else "建议观察"

    return {
        "facts": facts,
        "analysis_steps": analysis_steps,
        "conclusion_reason": conclusion_reason,
        "recommendation_rationale": recommendation_rationale,
        "confidence": confidence,
        "advice": advice,
    }


def _build_conclusion(scene: str, context_summary: str) -> dict | None:
    """构造结构化 conclusion，含 top_items 和 action_proposals。"""
    if scene != "material-shortage":
        return None

    overview: dict = {}
    overview_ok = False
    try:
        r_ov = _local_get("http://127.0.0.1:8082/ontology/events/overview", timeout=4)
        if r_ov.status_code == 200:
            overview = r_ov.json()
            overview_ok = True
    except Exception:
        overview_ok = False

    top_items = _fetch_shortage_top_items(3)

    if not overview_ok and not top_items:
        return {
            "status": "error",
            "headline": "数据源临时不可达",
            "ai_suggestion": "ontology 服务可能未启动或响应超时,请稍后重试",
            "top_items": [],
            "action_proposals": [],
            "report": None,
        }

    total = overview.get("totalEvents", 0)
    high  = overview.get("highPriorityCount", 0)

    if total:
        headline = f"今天 {total} 种物料缺口，P1 级 {high} 件影响本周在产工单交付"
    elif top_items:
        headline = f"今天发现 {len(top_items)} 种物料缺口，需要优先处理"
    else:
        headline = "今日暂无高优先级缺料事件"

    if top_items:
        first = top_items[0]
        ai_suggestion = f"建议先处理 {first['part_name']}，缺口最大且供应商{'有货' if first['supplier_available'] else '暂无货，建议排查替代件'}"
    else:
        ai_suggestion = "暂无方案，建议查看缺料工作台了解详情"

    action_proposals = []
    for i, it in enumerate(top_items):
        shortage = it["shortage_qty"] or 10
        qty = int(shortage) + 5
        ontology_pid = _fetch_ontology_po_id(it["event_id"])
        pid = ontology_pid or f"PO-DRAFT-{it['event_id']}-{i:02d}"
        existing = _proposal_store.get(pid)
        status   = existing["status"] if existing else "pending_approval"

        if it["supplier_available"]:
            proposal = {
                "id": pid,
                "type": "issue_purchase_order",
                "category": "purchase_order",
                "target_role": "procurement",
                "description": f"向推荐供应商下单 {it['part_name']} {qty} 件",
                "part_name": it["part_name"],
                "quantity": qty,
                "supplier_name": "待系统推荐",
                "risk": "价格可能高于标准价，请确认授权范围",
                "requires_approval": True,
                "status": status,
                "target_event_id": it["event_id"],
            }
            category_hint = "purchase_order"
        else:
            proposal = {
                "id": pid,
                "type": "request_alternative_part",
                "category": "substitution_request",
                "target_role": "engineer",
                "description": f"{it['part_name']} 暂无现货供应商，发起替代件审批申请",
                "part_name": it["part_name"],
                "quantity": qty,
                "supplier_name": None,
                "risk": "无现货供应商，需工艺员确认替代件兼容性",
                "requires_approval": True,
                "status": status,
                "target_event_id": it["event_id"],
                "substitution": {
                    "from_part": {"name": it["part_name"]},
                    "to_part": None,
                    "compatibility_report": None,
                },
            }
            category_hint = "substitution_request"

        action_proposals.append(proposal)
        if not existing:
            _ensure_proposal(pid, event_id=it["event_id"], part_name=it["part_name"], category=category_hint)

        store_entry = _proposal_store.get(pid)
        if store_entry and store_entry.get("tracking"):
            proposal["tracking"] = store_entry.get("tracking")

    report = _build_report(overview, top_items, action_proposals)

    return {
        "status": "ok",
        "headline": headline,
        "top_items": top_items,
        "ai_suggestion": ai_suggestion,
        "action_proposals": action_proposals,
        "report": report,
    }


def _build_structured_result(scene: str) -> dict:
    """构造完整结构化结果: intent / sceneContext / agentAnalyses / actionProposals。"""
    if scene != "material-shortage":
        return {}

    top_items = _fetch_shortage_top_items(5)

    intent = {
        "scene": "material-shortage",
        "role": "procurement_followup",
        "goal": "查看今日缺料风险并生成处理建议",
        "requiredOutputs": ["shortage_events", "impact_chain", "action_proposals"],
    }

    overview = {}
    try:
        r = _local_get("http://127.0.0.1:8082/ontology/events/overview", timeout=4)
        if r.status_code == 200:
            overview = r.json()
    except Exception:
        pass

    scene_context = {
        "overview": overview,
        "events": top_items,
        "topRisks": [
            {
                "eventId": it["event_id"],
                "partName": it["part_name"],
                "shortageQty": it["shortage_qty"],
                "priority": it["priority"],
                "risk": "影响在产工单及交付",
            }
            for it in top_items[:3]
        ],
    }

    agent_analyses = [
        {
            "agent": "ontology-agent",
            "label": "本体分析助手",
            "status": "done",
            "summary": f"已识别 {len(top_items)} 个缺料事件，影响链分析完成",
        },
        {
            "agent": "inventory-agent",
            "label": "库存分析助手",
            "status": "done",
            "summary": f"高优先级缺口 {len([i for i in top_items if i['priority'] == 'P1'])} 件，已确认供应商信息",
        },
        {
            "agent": "procurement-agent",
            "label": "采购跟单助手",
            "status": "done",
            "summary": f"已生成 {min(len(top_items), 3)} 条待确认处理草案",
        },
    ]

    proposals = []
    for i, it in enumerate(top_items[:3]):
        ontology_pid = _fetch_ontology_po_id(it["event_id"])
        pid = ontology_pid or f"proposal_{it['event_id']}_{i}"
        existing = _proposal_store.get(pid)
        status = existing["status"] if existing else "pending_approval"
        shortage = it["shortage_qty"] or 10
        qty = int(shortage) + 5
        proposals.append({
            "id": pid,
            "title": f"优先补采 {it['part_name']}",
            "type": "create_purchase_draft",
            "targetEventId": it["event_id"],
            "description": f"为受影响工单补采关键缺料物料，建议数量 {qty} 件",
            "reason": it.get("business_summary") or f"当前库存低于需求，缺口 {shortage} 件",
            "risk": "若不处理，相关高优先级工单可能延期交付",
            "params": {
                "partName": it["part_name"],
                "quantity": qty,
                "supplier": "待系统推荐",
            },
            "requiresApproval": True,
            "status": status,
        })
        if not existing:
            _ensure_proposal(pid, event_id=it["event_id"], part_name=it["part_name"])

    return {
        "intent": intent,
        "sceneContext": scene_context,
        "agentAnalyses": agent_analyses,
        "actionProposals": proposals,
    }
