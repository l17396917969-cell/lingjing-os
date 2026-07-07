"""巡检引擎 — 确保提案 + 推荐路径 + 8 类 scan 函数

从 orchestrator.py 抽出的业务扫描层，零 FastAPI 依赖。
调用方（orchestrator）在 startup 时依次调 _scan_* 后调 _ensure_proposal 补全。
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any

import httpx

from orch_utils import _to_zulu, _local_get, INVENTREE_URL
from proposal_store import (
    _proposal_store,
    _save_proposals,
    _normalize_tracking,
    _SUBSTITUTION_STEPS,
)

# ── 常量 ────────────────────────────────────────────────────────────────────
SCENARIO_KNOWLEDGE_FILE = os.path.join(os.path.dirname(__file__), "scenario_knowledge.json")
PATTERNS_FILE           = os.path.join(os.path.dirname(__file__), "patterns.json")

_PREDICTION_LOG_PATH    = os.path.join(os.path.dirname(__file__), ".data", "prediction_log.jsonl")
_AT_RISK_NEAR_DAYS      = 4
_AT_RISK_ONTIME_THRESHOLD = 0.90
_AT_RISK_FLAGS          = ("lead_time_risk", "shipment_delay")
_RISK_FLAG_LABELS       = {
    "lead_time_risk": "交期不稳定风险",
    "shipment_delay": "发货延迟风险",
}

# ── 知会留存期清理 ─────────────────────────────────────────────────────────────
def _cleanup_expired_notifications() -> int:
    """清理超过留存期的 notified 条目。返回清理条数。"""
    from proposal_store import _proposal_store, _save_proposals, NOTIFIED_RETENTION_DAYS
    from datetime import timedelta
    cutoff = datetime.now(timezone.utc) - timedelta(days=NOTIFIED_RETENTION_DAYS)
    removed = 0
    for pid in list(_proposal_store.keys()):
        entry = _proposal_store[pid]
        if entry.get("status") != "notified":
            continue
        # scanned_at 可能在顶层（老 scan 产出）或在 {rule_id}_context 里（interpret_rule 产出）
        scanned = entry.get("scanned_at") or entry.get("created_at") or ""
        if not scanned:
            for key in entry:
                if key.endswith("_context") and isinstance(entry[key], dict):
                    scanned = entry[key].get("scanned_at") or ""
                    if scanned:
                        break
        if not scanned:
            continue
        try:
            t = datetime.fromisoformat(scanned.replace("Z", "+00:00"))
        except (ValueError, TypeError):
            continue
        if t < cutoff:
            del _proposal_store[pid]
            removed += 1
    if removed:
        _save_proposals()
    return removed


# ── 启停用：检查 event_rules.json 中 rule_id 的 enabled 字段 ──

def _is_rule_disabled(rule_id: str) -> bool:
    """读 event_rules.json，rule_id 的 enabled 显式为 false 时返回 True。"""
    try:
        rules = load_rule_dicts()
        for r in rules:
            if r.get("rule_id") == rule_id:
                return r.get("enabled") is False
    except Exception:
        pass
    return False


# ── 通用扫描入口（遍历 event_rules.json 中新规则）────────────────────────────────
# 既有 8 个 scan 函数覆盖的 rule_id 列表。通用扫描入口跳过这些，只扫新规则。
_LEGACY_SCAN_RULE_IDS = frozenset({
    "po_overdue", "po_at_risk", "warn",
    "permission_expire", "equipment_calibration",
})

def _scan_generic_rules() -> int:
    """遍历 event_rules.json 中未被既有 scan 函数覆盖的规则，产出 proposal。

    配合 AdminRulesPage 页面配置：用户在页面上新增一条规则并保存后，
    重启 orchestrator 即被此函数扫描到（与既有 8 条线同样的启动扫描机制）。
    既有 8 条线不受影响。
    返回新产出的 proposal 条数（含消解）。
    """
    import logging
    from rule_store import load_rule_dicts
    from inspection_engine import interpret_rule
    from inspection_rule import EventRule
    from rule_hit_log import append_rule_hit

    logger = logging.getLogger("scan_engine.generic")
    today = datetime.now(timezone.utc).date()
    now_zulu = _to_zulu(datetime.now(timezone.utc))
    rules = load_rule_dicts()
    generated_count = 0

    # 收集本轮命中的所有 proposal_id（按规则前缀分组，用于后续 auto-dismiss）
    active_proposal_ids: dict[str, set] = {}  # prefix → set of active proposal_ids

    for rule_dict in rules:
        rule_id = rule_dict.get("rule_id", "")
        if rule_id in _LEGACY_SCAN_RULE_IDS:
            continue
        
        # 启停用：enabled 显式为 false 时跳过
        if rule_dict.get("enabled") is False:
            continue

        trigger = rule_dict.get("trigger", {})
        if not trigger or not trigger.get("field"):
            continue

        source = rule_dict.get("source", {})
        driver = source.get("driver", "")

        # 只支持 mock_objects，inventree_api 等由既有 warn 线独占
        if driver != "mock_objects":
            logger.warning("skip rule %s: unsupported driver %s", rule_id, driver)
            continue

        try:
            rule = EventRule.from_dict(rule_dict)
        except Exception:
            continue

        # 加载对象
        try:
            import data_helpers as _dh
            all_objects = _dh._load_all_objects()
        except Exception:
            continue

        try:
            generated = interpret_rule(
                rule, all_objects, today,
                now_zulu=now_zulu,
                log_only_sink=append_rule_hit,
            )
        except Exception:
            continue

        # 推导 proposal_id 前缀（从 proposal_id_tpl 去掉 {…} 占位）
        raw_tpl = rule_dict.get("emit", {}).get("proposal_id_tpl", "")
        prefix = raw_tpl.split("{")[0] if "{" in raw_tpl else raw_tpl
        if not prefix:
            continue  # 空 tpl 无前缀，防 pid.startswith("") 误扫全库
        if prefix not in active_proposal_ids:
            active_proposal_ids[prefix] = set()

        for proposal_id, entry in generated.items():
            active_proposal_ids[prefix].add(proposal_id)
            existing = _proposal_store.get(proposal_id)
            if existing and existing.get("status") in ("mock_executed", "rejected", "approved", "notified"):
                continue
            _proposal_store[proposal_id] = entry
            generated_count += 1

    # ── 自动消解：prefix 下本轮未再命中的 proposal → auto_dismiss ──
    # 收集每条规则配置的 heal.dismiss_reason，消解时用配置文案而非硬编码
    dismiss_reasons: dict[str, str] = {}  # prefix → reason
    for prefix, active_ids in active_proposal_ids.items():
        for pid, entry in list(_proposal_store.items()):
            if not pid.startswith(prefix):
                continue
            if pid in active_ids:
                continue
            if entry.get("status") in ("pending_approval", "notified"):
                entry["status"] = "auto_dismissed"
                entry["dismissed_at"] = _to_zulu(datetime.now(timezone.utc))
                entry["dismiss_reason"] = (_GENERIC_DISMISS.get(prefix)
                                           or "触发条件已消除，提醒自动消除")
                generated_count += 1  # 计入以便后续 save

    if generated_count:
        _save_proposals()
    return generated_count


# 通用扫描入口的 dismiss 文案（按前缀匹配），未来规则多了可扩展为配置
_GENERIC_DISMISS: dict[str, str] = {}


# ── 确保提案（ensure / resolve） ─────────────────────────────────────────────

def _resolve_proposal_meta(proposal_id: str) -> tuple[str, str]:
    try:
        resp = _local_get("http://127.0.0.1:8082/ontology/events", params={"limit": 50}, timeout=4)
        if resp.status_code != 200:
            return "", ""
        for item in resp.json().get("items", []):
            event_id = str(item.get("eventId") or item.get("id") or "")
            if not event_id:
                continue
            po_resp = _local_get(f"http://127.0.0.1:8082/ontology/events/{event_id}/draft-po", timeout=4)
            if po_resp.status_code != 200:
                continue
            for po in po_resp.json().get("draft_pos", []):
                if str(po.get("id")) == proposal_id:
                    return event_id, str(po.get("part_name") or item.get("affectedEntity") or "")
    except Exception:
        return "", ""
    return "", ""


def _ensure_proposal(
    proposal_id: str,
    *,
    event_id: str = "",
    part_name: str = "该物料",
    category: str | None = None,
) -> dict:
    inferred_event_id = event_id
    inferred_part_name = part_name
    # 优先从已存储的 entry 拿 eventId/partName，避免 startup 时调用 8082 阻塞
    existing = _proposal_store.get(proposal_id, {})
    if not inferred_event_id and existing.get("eventId"):
        inferred_event_id = str(existing["eventId"])
    if inferred_part_name == "该物料" and existing.get("partName"):
        inferred_part_name = str(existing["partName"])
    if not inferred_event_id or inferred_part_name == "该物料":
        resolved_event_id, resolved_part_name = _resolve_proposal_meta(proposal_id)
        inferred_event_id = inferred_event_id or resolved_event_id
        if inferred_part_name == "该物料" and resolved_part_name:
            inferred_part_name = resolved_part_name

    entry = _proposal_store.get(proposal_id, {})
    resolved_category = entry.get("category") or category or "purchase_order"
    normalized = {
        "status": str(entry.get("status") or "pending_approval"),
        "eventId": str(entry.get("eventId") or inferred_event_id),
        "partName": str(entry.get("partName") or inferred_part_name),
        "category": resolved_category,
        "approved_at": entry.get("approved_at") if entry.get("approved_at") else None,
        "tracking": None,
    }
    normalized["tracking"] = _normalize_tracking(entry.get("tracking"), normalized["approved_at"], resolved_category)
    # 首次创建时生成 AI 推荐，已有推荐则保留
    if not entry.get("recommendation"):
        normalized["recommendation"] = _recommend_resolution(
            normalized["eventId"], normalized["partName"]
        )
    else:
        normalized["recommendation"] = entry["recommendation"]
    # 透传所有 *_context 字段
    for _k, _v in entry.items():
        if _k.endswith("_context") and _v is not None:
            normalized[_k] = _v
    if entry.get("agentRole"):
        normalized["agentRole"] = entry["agentRole"]
    if entry.get("substitution"):
        normalized["substitution"] = entry["substitution"]
    if entry.get("approval_context"):
        normalized["approval_context"] = entry["approval_context"]
    if entry.get("execution_receipt"):
        normalized["execution_receipt"] = entry["execution_receipt"]
    # 注入 workflow_id（前端 DAG 展示用）
    cat = entry.get("category", "")
    if cat:
        from category_meta import resolve_category_meta
        wid = resolve_category_meta(cat).get("workflow_id")
        if wid:
            normalized["workflow_id"] = wid
    _proposal_store[proposal_id] = normalized
    return normalized


# ── 推荐路径 ─────────────────────────────────────────────────────────────────

def _load_part_categories() -> dict:
    """从 mock_data/objects/materials.json 读 part → category 映射。"""
    try:
        materials_path = os.path.join(os.path.dirname(__file__), "mock_data", "objects", "materials.json")
        if not os.path.exists(materials_path):
            return {}
        with open(materials_path, encoding="utf-8") as f:
            items = json.load(f) or []
        return {it.get("part_name"): it.get("category", "") for it in items if it.get("part_name")}
    except Exception:
        return {}


_PARTS_WITHOUT_SUPPLIER_CACHE: set | None = None


def _derive_parts_without_supplier() -> set:
    """从 mock_data 派生"无在册供应商"物料集合。进程内缓存。"""
    global _PARTS_WITHOUT_SUPPLIER_CACHE
    if _PARTS_WITHOUT_SUPPLIER_CACHE is not None:
        return _PARTS_WITHOUT_SUPPLIER_CACHE

    base = os.path.dirname(os.path.abspath(__file__))
    materials_path = os.path.join(base, "mock_data", "objects", "materials.json")
    links_path = os.path.join(base, "mock_data", "links", "part_supplier_links.json")
    try:
        with open(materials_path, encoding="utf-8") as f:
            materials = json.load(f) or []
        with open(links_path, encoding="utf-8") as f:
            links = json.load(f) or []
    except Exception:
        _PARTS_WITHOUT_SUPPLIER_CACHE = set()
        return _PARTS_WITHOUT_SUPPLIER_CACHE

    supplied_part_ids = {lk.get("target", "") for lk in links if lk.get("link_type") == "SUPPLIES"}
    supplied_names = {pid[len("part:"):] for pid in supplied_part_ids if pid.startswith("part:")}
    all_names = {m.get("part_name", "") for m in materials if m.get("part_name")}
    _PARTS_WITHOUT_SUPPLIER_CACHE = all_names - supplied_names
    return _PARTS_WITHOUT_SUPPLIER_CACHE


def _recommend_resolution(event_id: str, part_name: str) -> dict:
    """规则引擎 + 飞轮第二层 patterns: 根据物料特征推荐解决路径。"""
    _PARTS_WITHOUT_SUPPLIER = _derive_parts_without_supplier()
    has_supplier = part_name not in _PARTS_WITHOUT_SUPPLIER

    patterns = _load_patterns()
    part_pattern = (patterns.get("by_part") or {}).get(part_name) or {}
    history_count = part_pattern.get("total", 0)
    sample_level = part_pattern.get("sample_level", "sparse")
    rejection_rate = part_pattern.get("rejection_rate_pct", 0)
    primary_path = part_pattern.get("primary_path")
    primary_path_pct = part_pattern.get("primary_path_pct", 0)
    avg_dur_normal = part_pattern.get("avg_duration_minutes_normal")
    rejection_codes = part_pattern.get("rejection_codes") or {}

    def _format_duration(minutes):
        if not minutes:
            return ""
        if minutes < 60:
            return f"{minutes} 分钟"
        return f"{minutes // 60} 小时"

    # ── L3 同类经验回退 ──────────────────────────────────────────────────────
    if not part_pattern:
        cat = _load_part_categories().get(part_name)
        cat_pattern = ((patterns.get("by_category") or {}).get(cat) or {}) if cat else {}
        cat_total = cat_pattern.get("total", 0)
        if cat_total > 0:
            cat_level = cat_pattern.get("sample_level", "sparse")
            cat_primary = cat_pattern.get("primary_path")
            cat_rej_rate = cat_pattern.get("rejection_rate_pct", 0)
            cat_rej_code = cat_pattern.get("primary_rejection_code")
            conf = "中" if cat_level == "rich" else "低"
            if cat_rej_rate >= 50 and cat_rej_code:
                reason = f"该物料无自身历史;同类({cat})共 {cat_total} 次处置、替代件驳回率 {cat_rej_rate}%(主因 {cat_rej_code}),建议直采避开驳回"
                path, label = "direct_purchase", "直采补货"
            elif cat_primary == "substitution_request" and has_supplier:
                reason = f"该物料无自身历史;同类({cat}){cat_total} 次处置参考,本件有在册供应商,建议直采"
                path, label = "direct_purchase", "直采补货"
            elif not has_supplier:
                reason = f"该物料无自身历史且无在册供应商;同类({cat}){cat_total} 次处置经验,需触发替代件审批"
                path, label = "substitution_request", "申请替代件"
            else:
                reason = f"该物料无自身历史;参考同类({cat}){cat_total} 次处置(样本{'充足' if cat_level=='rich' else '有限'}),建议直采"
                path, label = "direct_purchase", "直采补货"
            return {"path": path, "path_label": label, "confidence": conf, "reason": reason}

    had_rejection_history = rejection_rate > 0 if part_pattern else False

    if had_rejection_history:
        primary_code = max(rejection_codes.items(), key=lambda x: x[1])[0] if rejection_codes else None
        rate_text = f"{rejection_rate}%" if rejection_rate else ""
        if sample_level == "rich":
            reason = f"基于 {history_count} 条历史:替代件驳回率 {rate_text}(主因 {primary_code}),推荐直采避开驳回成本"
        elif sample_level == "moderate":
            reason = f"历史 {history_count} 条:替代件曾被驳回({primary_code}),本次推荐直采"
        else:
            reason = f"历史样本少({history_count} 条),曾出现替代件驳回,稳妥起见走直采"
        return {
            "path": "direct_purchase",
            "path_label": "直采补货",
            "confidence": "高" if sample_level == "rich" else "中",
            "reason": reason,
        }

    if not has_supplier:
        if sample_level == "rich":
            reason = f"该件无在册供应商;过去 {history_count} 次替代件均成功(平均 {_format_duration(avg_dur_normal)}),工艺规程认可"
        elif sample_level == "moderate":
            reason = f"该件无在册供应商;历史 {history_count} 次替代件均成功"
        else:
            reason = "该件无在册供应商,需触发替代件审批"
        return {
            "path": "substitution_request",
            "path_label": "申请替代件",
            "confidence": "高" if sample_level == "rich" else "中",
            "reason": reason,
        }

    supplier_lead_time_text = ""
    try:
        import sys as _sys
        _sys.path.insert(0, os.path.dirname(__file__))
        from data_helpers import get_neighbors_by_link
        sups = get_neighbors_by_link(f"part:{part_name}", "SUPPLIES", direction="in")
        if sups:
            best = min(sups, key=lambda s: (s.get("link") or {}).get("lead_time_days", 999))
            best_sup = best.get("node", {}).get("data", {}) or {}
            sup_name = best_sup.get("name") or best_sup.get("ref") or "在册供应商"
            lead = (best.get("link") or {}).get("lead_time_days")
            if lead:
                supplier_lead_time_text = f"{sup_name} 标准 {lead} 天到"
            else:
                supplier_lead_time_text = f"{sup_name} 可供"
    except Exception:
        pass

    if sample_level == "rich":
        history_note = f";过去 {history_count} 次同类直采均按时到货(平均 {_format_duration(avg_dur_normal)})"
    elif sample_level == "moderate":
        history_note = f";历史 {history_count} 次直采按时到货"
    else:
        history_note = ""
    reason = (supplier_lead_time_text or "备选供应商可用") + history_note

    return {
        "path": "direct_purchase",
        "path_label": "直采补货",
        "confidence": "高" if sample_level == "rich" else "中",
        "reason": reason,
    }


# ── 场景知识 & 飞轮 ──────────────────────────────────────────────────────────

def _emit_scenario_knowledge(proposal_id: str, entry: dict):
    """场景完成时提炼结构化知识记录，写入 scenario_knowledge.json。"""
    try:
        tracking = entry.get("tracking") or {}
        steps = tracking.get("steps") or []
        category = entry.get("category", "")

        decision_chain = []
        rejection_ctx = entry.get("rejection_context")
        if rejection_ctx:
            original_id = rejection_ctx.get("original_proposal_id")
            original = _proposal_store.get(original_id, {}) if original_id else {}
            original_tracking = original.get("tracking") or {}
            original_submitted = next((s for s in (original_tracking.get("steps") or []) if s["key"] == "mock_executed"), None)
            if original_submitted:
                decision_chain.append({
                    "role": "procurement",
                    "action": "request_substitution",
                    "timestamp": original_submitted.get("completed_at"),
                    "rationale": "无在册供应商，触发替代件审批",
                })
            decision_chain.append({
                "role": "engineer",
                "action": "reject",
                "timestamp": rejection_ctx.get("rejected_at"),
                "rationale": rejection_ctx.get("rejection_reason"),
                "rejection_code": rejection_ctx.get("rejection_code"),
            })

        submitted_step = next((s for s in steps if s["key"] == "mock_executed"), None)
        if submitted_step:
            action = "switch_to_direct_purchase" if rejection_ctx else "submit"
            rationale = "工艺员驳回替代件后改走直采" if rejection_ctx else (
                "无在册供应商，触发替代件审批" if category == "substitution_request" else "AI 推荐直采"
            )
            decision_chain.append({
                "role": "procurement",
                "action": action,
                "timestamp": submitted_step.get("completed_at"),
                "rationale": rationale,
            })

        eng_step = next((s for s in steps if s["key"] == "engineering_approved"), None)
        if eng_step and eng_step.get("completed_at"):
            sub = entry.get("substitution", {})
            decision = sub.get("decision", {})
            decision_chain.append({
                "role": "engineer",
                "action": "approve",
                "timestamp": eng_step.get("completed_at"),
                "rationale": decision.get("rationale") or "兼容性分析通过",
                "to_part": (sub.get("to_part") or {}).get("name"),
            })

        start_ts = (submitted_step or {}).get("completed_at")
        end_ts = next((s.get("completed_at") for s in steps if s["key"] in ("event_resolved", "delivered")), None)

        if rejection_ctx:
            lesson = f"该件首选替代件被驳回（{rejection_ctx.get('rejection_code') or 'unknown'}），最终通过{category}解决"
        else:
            lesson = f"通过{category}路径解决，无驳回"

        record = {
            "scenario_id": f"{proposal_id}-{_to_zulu(datetime.now(timezone.utc))[:10]}",
            "proposal_id": proposal_id,
            "event_id": entry.get("eventId", ""),
            "part_name": entry.get("partName", ""),
            "shortage_pattern": {
                "category": category,
                "supplier_count": None,
                "lead_time_days": None,
            },
            "resolution_path": category,
            "had_rejection": bool(rejection_ctx),
            "decision_chain": decision_chain,
            "outcome": "event_resolved",
            "lesson": lesson,
            "started_at": start_ts,
            "resolved_at": end_ts,
        }

        existing: list = []
        if os.path.exists(SCENARIO_KNOWLEDGE_FILE):
            with open(SCENARIO_KNOWLEDGE_FILE, encoding="utf-8") as f:
                existing = json.load(f)
        existing.append(record)
        with open(SCENARIO_KNOWLEDGE_FILE, "w", encoding="utf-8") as f:
            json.dump(existing, f, indent=2, ensure_ascii=False)
    except Exception:
        pass

    try:
        _consolidate_patterns()
    except Exception:
        pass


def _consolidate_patterns() -> dict:
    """飞轮第二层: 把 scenario_knowledge 归纳成元规律，写 patterns.json。"""
    try:
        if not os.path.exists(SCENARIO_KNOWLEDGE_FILE):
            return {}
        with open(SCENARIO_KNOWLEDGE_FILE, encoding="utf-8") as f:
            records = json.load(f) or []
    except Exception:
        return {}

    if not records:
        return {}

    part_categories = _load_part_categories()

    by_part: dict = {}
    by_category: dict = {}
    by_rejection_code: dict = {}

    from datetime import datetime as _dt

    def _parse_iso(s: str):
        if not s:
            return None
        try:
            return _dt.fromisoformat(s.replace("Z", "+00:00"))
        except Exception:
            return None

    def _duration_minutes(rec: dict):
        t1 = _parse_iso(rec.get("started_at", ""))
        t2 = _parse_iso(rec.get("resolved_at", ""))
        if t1 and t2:
            return int((t2 - t1).total_seconds() / 60)
        return None

    for rec in records:
        part = rec.get("part_name", "")
        if not part:
            continue
        bucket = by_part.setdefault(part, {
            "total": 0,
            "path_distribution": {},
            "rejection_count": 0,
            "rejection_codes": {},
            "duration_normal": [],
            "duration_rejected": [],
            "category": part_categories.get(part, "Unknown"),
        })
        bucket["total"] += 1
        path = rec.get("resolution_path") or "unknown"
        bucket["path_distribution"][path] = bucket["path_distribution"].get(path, 0) + 1

        had_rej = bool(rec.get("had_rejection"))
        dur = _duration_minutes(rec)
        if had_rej:
            bucket["rejection_count"] += 1
            for step in (rec.get("decision_chain") or []):
                if step.get("action") == "reject" and step.get("rejection_code"):
                    code = step["rejection_code"]
                    bucket["rejection_codes"][code] = bucket["rejection_codes"].get(code, 0) + 1
            if dur is not None:
                bucket["duration_rejected"].append(dur)
        else:
            if dur is not None:
                bucket["duration_normal"].append(dur)

    for part, bucket in by_part.items():
        total = bucket["total"]
        path_dist = bucket["path_distribution"]
        bucket["primary_path"] = max(path_dist.items(), key=lambda x: x[1])[0] if path_dist else None
        bucket["primary_path_pct"] = round(path_dist.get(bucket["primary_path"], 0) / total * 100) if total else 0
        bucket["rejection_rate_pct"] = round(bucket["rejection_count"] / total * 100, 1) if total else 0

        norm = bucket.pop("duration_normal", [])
        rej = bucket.pop("duration_rejected", [])
        bucket["avg_duration_minutes_normal"] = round(sum(norm) / len(norm)) if norm else None
        bucket["avg_duration_minutes_rejected"] = round(sum(rej) / len(rej)) if rej else None
        if bucket["avg_duration_minutes_normal"] and bucket["avg_duration_minutes_rejected"]:
            bucket["rejection_time_cost_pct"] = round(
                (bucket["avg_duration_minutes_rejected"] - bucket["avg_duration_minutes_normal"])
                / bucket["avg_duration_minutes_normal"] * 100
            )
        else:
            bucket["rejection_time_cost_pct"] = None

        if total >= 5:
            bucket["sample_level"] = "rich"
        elif total >= 2:
            bucket["sample_level"] = "moderate"
        else:
            bucket["sample_level"] = "sparse"

    cat_buckets: dict = {}
    for part, bucket in by_part.items():
        cat = bucket.get("category") or "Unknown"
        cb = cat_buckets.setdefault(cat, {
            "total": 0,
            "rejection_count": 0,
            "rejection_codes": {},
            "path_distribution": {},
            "parts": [],
        })
        cb["total"] += bucket["total"]
        cb["rejection_count"] += bucket["rejection_count"]
        for code, cnt in bucket["rejection_codes"].items():
            cb["rejection_codes"][code] = cb["rejection_codes"].get(code, 0) + cnt
        for path, cnt in (bucket.get("path_distribution") or {}).items():
            cb["path_distribution"][path] = cb["path_distribution"].get(path, 0) + cnt
        cb["parts"].append(part)

    for cat, cb in cat_buckets.items():
        total = cb["total"]
        cb["rejection_rate_pct"] = round(cb["rejection_count"] / total * 100, 1) if total else 0
        pd = cb["path_distribution"]
        cb["primary_path"] = max(pd.items(), key=lambda x: x[1])[0] if pd else None
        cb["primary_path_pct"] = round(pd.get(cb["primary_path"], 0) / total * 100) if (total and cb["primary_path"]) else 0
        cb["sample_level"] = "rich" if total >= 5 else "moderate" if total >= 2 else "sparse"
        codes = cb["rejection_codes"]
        if codes:
            primary_code = max(codes.items(), key=lambda x: x[1])[0]
            cb["primary_rejection_code"] = primary_code
            cb["primary_rejection_pct"] = round(codes[primary_code] / cb["rejection_count"] * 100) if cb["rejection_count"] else 0
        else:
            cb["primary_rejection_code"] = None
            cb["primary_rejection_pct"] = 0

        if cb["rejection_rate_pct"] >= 50 and cb.get("primary_rejection_code"):
            cb["lesson"] = (
                f"{cat} 类件历史 {cb['rejection_rate_pct']}% 提案被驳回,"
                f"主因 {cb['primary_rejection_code']},建议提案前置该维度评估"
            )
        else:
            cb["lesson"] = None

    by_category = cat_buckets

    for part, bucket in by_part.items():
        for code, cnt in bucket["rejection_codes"].items():
            cb = by_rejection_code.setdefault(code, {"occurrences": 0, "parts_affected": [], "categories_affected": set()})
            cb["occurrences"] += cnt
            cb["parts_affected"].append(part)
            cat = bucket.get("category")
            if cat:
                cb["categories_affected"].add(cat)
    for code, cb in by_rejection_code.items():
        cb["categories_affected"] = sorted(cb["categories_affected"])

    patterns = {
        "by_part": by_part,
        "by_category": by_category,
        "by_rejection_code": by_rejection_code,
        "metadata": {
            "consolidated_at": _dt.utcnow().isoformat() + "Z",
            "source_count": len(records),
        },
    }

    try:
        with open(PATTERNS_FILE, "w", encoding="utf-8") as f:
            json.dump(patterns, f, indent=2, ensure_ascii=False)
    except Exception:
        pass

    return patterns


def _load_patterns() -> dict:
    """读 patterns.json，失败时返回空字典。"""
    try:
        if not os.path.exists(PATTERNS_FILE):
            return {}
        with open(PATTERNS_FILE, encoding="utf-8") as f:
            return json.load(f) or {}
    except Exception:
        return {}


# ── 预测日志 ─────────────────────────────────────────────────────────────────

def _append_prediction_log(entry: dict) -> None:
    """预警卡预测日志（规则自生数据底座）。"""
    try:
        os.makedirs(os.path.dirname(_PREDICTION_LOG_PATH), exist_ok=True)
        with open(_PREDICTION_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass


# ── 8 类 scan 函数 ───────────────────────────────────────────────────────────

def _scan_low_completeness_proposals() -> int:
    """秘书巡检: 扫所有活跃 MO，齐套率 ≤60% 且 ≥2 件物料缺料 → PROP-EARLY-{ref}。"""
    if _is_rule_disabled("completeness"):
        return 0
    
    try:
        import sys as _sys
        _sys.path.insert(0, os.path.dirname(__file__))
        import data_helpers as _dh
    except Exception:
        return 0

    objects = _dh._load_all_objects()
    all_mos = [v for k, v in objects.items() if k.startswith("mo:")]

    active_refs: set = set()

    for mo_node in all_mos:
        mo_data = mo_node.get("data", {}) or {}
        ref = mo_data.get("ref")
        if not ref:
            continue
        status = (mo_data.get("status") or "").lower()
        if status in ("completed", "cancelled", "closed"):
            continue

        try:
            parts = _dh.get_critical_parts(ref)
        except Exception:
            continue
        if not parts:
            continue

        total_req = sum(p.get("qty_required", 0) or 0 for p in parts)
        total_short = sum(p.get("shortage", 0) or 0 for p in parts)
        if total_req == 0:
            continue
        completeness_pct = round((1 - total_short / total_req) * 100)
        if completeness_pct > 60:
            continue

        risky_parts = [p for p in parts if (p.get("shortage", 0) or 0) > 0]
        if len(risky_parts) <= 1:
            continue

        active_refs.add(ref)

        proposal_id = f"PROP-EARLY-{ref}"
        existing = _proposal_store.get(proposal_id)
        if existing and existing.get("status") in ("mock_executed", "rejected", "notified"):
            continue

        risky_parts.sort(key=lambda p: (p.get("shortage", 0) or 0) / max(p.get("qty_required", 1), 1), reverse=True)
        top_parts = risky_parts[:3]
        top_names = "、".join(p["part_name"] for p in top_parts)

        customer = ""
        try:
            so_node = next(iter(_dh.get_neighbors_by_link(mo_node["id"], "FULFILLED_BY", direction="in")), None)
            if so_node:
                customer = (so_node.get("node", {}).get("data", {}) or {}).get("customer_name", "")
        except Exception:
            pass

        primary_part = top_parts[0]["part_name"] if top_parts else ""
        event_id = f"EVT-EARLY-{ref}"

        _proposal_store[proposal_id] = {
            "status": "pending_approval",
            "eventId": event_id,
            "partName": primary_part,
            "category": "early_purchase",
            "approved_at": None,
            "tracking": None,
            "recommendation": {
                "path": "early_purchase",
                "path_label": "提前采购",
                "confidence": "高" if completeness_pct <= 40 else "中",
                "reason": f"工单 {ref}{'(' + customer + ')' if customer else ''} 齐套率 {completeness_pct}%,{len(risky_parts)} 件物料未达交付量,提前采购可避免缺料",
            },
            "completeness_context": {
                "mo_ref": ref,
                "customer": customer,
                "completeness_pct": completeness_pct,
                "risky_parts_count": len(risky_parts),
                "top_part_names": top_names,
                "material_id": ref,
                "scanned_at": _to_zulu(datetime.now(timezone.utc)),
            },
        }

    for pid, entry in list(_proposal_store.items()):
        if not pid.startswith("PROP-EARLY-"):
            continue
        ref = pid.replace("PROP-EARLY-", "", 1)
        if ref in active_refs:
            continue
        if entry.get("status") in ("pending_approval", "notified"):
            entry["status"] = "auto_dismissed"
            entry["dismissed_at"] = _to_zulu(datetime.now(timezone.utc))
            entry["dismiss_reason"] = "齐套率已回升,提醒自动消除"

    _save_proposals()
    return len([p for p in _proposal_store.values()
                if (p.get("status") == "pending_approval"
                    and p.get("category") == "early_purchase")])


def _scan_process_revision_proposals() -> int:
    """飞轮第二层 → 工艺规程升级: 扫 patterns.by_category → PROP-PROCESS-{category}。"""
    if _is_rule_disabled("process_revision"):
        return 0
    
    patterns = _load_patterns()
    by_category = patterns.get("by_category") or {}
    if not by_category:
        return 0

    applied = set()
    for item in (patterns.get("metadata") or {}).get("applied_lessons", []):
        cat = item.get("category")
        code = item.get("code")
        if cat and code:
            applied.add(f"{cat}:{code}")

    active_categories: set = set()

    for cat, cb in by_category.items():
        total = cb.get("total", 0)
        rate = cb.get("rejection_rate_pct", 0)
        lesson = cb.get("lesson")
        primary_code = cb.get("primary_rejection_code")
        if total < 3:
            continue
        if rate < 50:
            continue
        if not lesson or not primary_code:
            continue
        if f"{cat}:{primary_code}" in applied:
            continue

        active_categories.add(cat)

        proposal_id = f"PROP-PROCESS-{cat}"
        existing = _proposal_store.get(proposal_id)
        if existing and existing.get("status") in ("mock_executed", "rejected", "approved", "notified"):
            continue

        applicable_route_hint = "ROUTE-AS001"
        primary_part_in_cat = (cb.get("parts") or ["该类件"])[0]
        primary_rejection_pct = cb.get("primary_rejection_pct", 0)

        _proposal_store[proposal_id] = {
            "status": "pending_approval",
            "eventId": f"EVT-PROCESS-{cat}",
            "partName": primary_part_in_cat,
            "category": "process_revision",
            "agentRole": "engineer",
            "approved_at": None,
            "tracking": None,
            "recommendation": {
                "path": "process_revision",
                "path_label": "固化进规程 v2",
                "confidence": "高" if total >= 5 else "中",
                "reason": lesson,
            },
            "process_revision_context": {
                "category": cat,
                "primary_rejection_code": primary_code,
                "primary_rejection_pct": primary_rejection_pct,
                "rejection_rate_pct": rate,
                "total_samples": total,
                "applicable_route_hint": applicable_route_hint,
                "route_id": cat,
                "lesson_text": lesson,
                "scanned_at": _to_zulu(datetime.now(timezone.utc)),
            },
        }

    for pid, entry in list(_proposal_store.items()):
        if not pid.startswith("PROP-PROCESS-"):
            continue
        cat = pid.replace("PROP-PROCESS-", "", 1)
        if cat in active_categories:
            continue
        if entry.get("status") in ("pending_approval", "notified"):
            entry["status"] = "auto_dismissed"
            entry["dismissed_at"] = _to_zulu(datetime.now(timezone.utc))
            entry["dismiss_reason"] = "驳回率已回落或 lesson 已固化,建议自动消除"

    _save_proposals()
    return len([p for p in _proposal_store.values()
                if (p.get("status") == "pending_approval"
                    and p.get("category") == "process_revision")])


def _scan_low_stock_replenish_proposals() -> int:
    """秘书巡检: 库存逼近安全线 → PROP-EARLY-WARN-{partId} 提前补货 proposal。"""
    if _is_rule_disabled("warn"):
        return 0
    
    try:
        from config import DATA_SOURCE
        if DATA_SOURCE == "mock":
            from data_helpers import mock_low_stock, reset_cache
            reset_cache()
            raw = mock_low_stock()
            # mock items 用 node id（"part:IC ATmega328P"）没有 InvenTree pk；
            # 将 id 别名为 pk，让 generate_low_stock 的 {pk} 模板能填充，
            # 使 PROP/EVT-WARN-{pk} 与 _build_events_and_summary 产出的 id 一致。
            parts = [{**p, "pk": p["id"]} for p in raw]
        else:
            resp = httpx.get(
                f"{INVENTREE_URL}/api/part/",
                params={"limit": 100, "active": True, "low_stock": True},
                timeout=5,
                trust_env=False,
            )
            resp.raise_for_status()
            data = resp.json()
            parts = data if isinstance(data, list) else data.get("results", [])
    except Exception:
        return 0

    covered_parts = set()
    for pid, entry in _proposal_store.items():
        cat = entry.get("category")
        status = entry.get("status", "")
        if status not in ("pending_approval", "mock_executed"):
            continue
        if cat == "substitution_request":
            covered_parts.add(entry.get("partName", ""))
        elif cat == "purchase_order":
            covered_parts.add(entry.get("partName", ""))
        elif cat == "early_purchase":
            ctx = entry.get("completeness_context") or {}
            top = ctx.get("top_part_names", "")
            for p in top.split("、"):
                if p.strip():
                    covered_parts.add(p.strip())
            covered_parts.add(entry.get("partName", ""))

    eligible = [p for p in parts if p.get("name") and p.get("name") not in covered_parts]

    from inspection_rules import generate_low_stock
    today = datetime.now(timezone.utc).date()
    generated = generate_low_stock(eligible, today, _to_zulu(datetime.now(timezone.utc)))

    active_warn_parts: set = set()
    for proposal_id, entry in generated.items():
        active_warn_parts.add(entry.get("partName", ""))
        existing = _proposal_store.get(proposal_id)
        if existing and existing.get("status") in ("mock_executed", "rejected", "notified"):
            continue
        _proposal_store[proposal_id] = entry

    for pid, entry in list(_proposal_store.items()):
        if not pid.startswith("PROP-EARLY-WARN-"):
            continue
        if entry.get("partName") in active_warn_parts:
            continue
        if entry.get("status") in ("pending_approval", "notified"):
            entry["status"] = "auto_dismissed"
            entry["dismissed_at"] = _to_zulu(datetime.now(timezone.utc))
            entry["dismiss_reason"] = "库存已回升或被其他 proposal 覆盖,提醒自动消除"

    _save_proposals()
    return len([p for p in _proposal_store.values()
                if p.get("status") == "pending_approval" and str(p.get("category")) == "early_purchase"
                and any(pid.startswith("PROP-EARLY-WARN-") for pid, e in _proposal_store.items() if e is p)])


def _scan_po_overdue_proposals() -> int:
    """秘书巡检: 已下达但逾期未到货的 PO → PROP-PO-EXPEDITE-{po_id}。"""
    if _is_rule_disabled("po_overdue"):
        return 0
    
    try:
        from data_helpers import _load_all_objects, get_neighbors_by_link, reset_cache
        reset_cache()
        all_objects = _load_all_objects()
    except Exception:
        return 0

    today = datetime.now(timezone.utc).date()
    active_po_ids: set = set()

    from inspection_rules import generate_po_overdue
    now_zulu = _to_zulu(datetime.now(timezone.utc))
    generated = generate_po_overdue(all_objects, today, now_zulu)
    for proposal_id, entry in generated.items():
        po_id = proposal_id.replace("PROP-PO-EXPEDITE-", "", 1)
        active_po_ids.add(po_id)
        existing = _proposal_store.get(proposal_id)
        if existing and existing.get("status") in ("mock_executed", "rejected", "approved", "notified"):
            continue
        _proposal_store[proposal_id] = entry

    for pid, entry in list(_proposal_store.items()):
        if not pid.startswith("PROP-PO-EXPEDITE-"):
            continue
        po_id = pid.replace("PROP-PO-EXPEDITE-", "", 1)
        if po_id in active_po_ids:
            continue
        if entry.get("status") in ("pending_approval", "notified"):
            entry["status"] = "auto_dismissed"
            entry["dismissed_at"] = _to_zulu(datetime.now(timezone.utc))
            entry["dismiss_reason"] = "PO 已到货或状态变更,逾期提醒自动消除"

    _save_proposals()
    return len([p for p in _proposal_store.values()
                if p.get("status") == "pending_approval" and str(p.get("category")) == "po_expedite"])


def _scan_po_at_risk_proposals() -> int:
    """秘书巡检(雷达): 未逾期但有逾期风险的在途 PO → PROP-PO-ATRISK-{po_id}。"""
    if _is_rule_disabled("po_at_risk"):
        return 0
    
    try:
        from data_helpers import _load_all_objects, reset_cache
        reset_cache()
        all_objects = _load_all_objects()
    except Exception:
        return 0

    today = datetime.now(timezone.utc).date()
    active_po_ids: set = set()

    from inspection_rules import generate_po_at_risk
    generated = generate_po_at_risk(all_objects, today, _to_zulu(datetime.now(timezone.utc)))
    for proposal_id, entry in generated.items():
        po_id = proposal_id.replace("PROP-PO-ATRISK-", "", 1)
        active_po_ids.add(po_id)
        existing = _proposal_store.get(proposal_id)
        if existing and existing.get("status") in ("mock_executed", "rejected", "approved", "pending_approval", "notified"):
            continue
        _proposal_store[proposal_id] = entry
        ctx = entry.get("po_at_risk_context") or {}
        _append_prediction_log({
            "po_id": po_id,
            "part_name": ctx.get("part_name", ""),
            "supplier_id": ctx.get("supplier_id", ""),
            "predicted_at": ctx.get("scanned_at"),
            "expected_arrival": ctx.get("expected_arrival", ""),
            "risk_score": ctx.get("risk_score"),
            "signals_used": ctx.get("signals_used"),
            "predicted_outcome": "at_risk_overdue",
            "actual_outcome": None,
        })

    for pid, entry in list(_proposal_store.items()):
        if not pid.startswith("PROP-PO-ATRISK-"):
            continue
        po_id = pid.replace("PROP-PO-ATRISK-", "", 1)
        if po_id in active_po_ids:
            continue
        if entry.get("status") in ("pending_approval", "notified"):
            entry["status"] = "auto_dismissed"
            entry["dismissed_at"] = _to_zulu(datetime.now(timezone.utc))
            entry["dismiss_reason"] = "PO 已到货/已逾期转催单/状态变更,预警自动消除"

    _save_proposals()
    return len([p for p in _proposal_store.values()
                if p.get("status") == "pending_approval" and str(p.get("category")) == "po_at_risk"])


def _scan_permission_expire_proposals() -> int:
    """秘书巡检: 901 厂房权限将到期 → PROP-901-EXPIRE-{perm_id} 续期提醒。"""
    if _is_rule_disabled("permission_expire"):
        return 0
    
    try:
        from data_helpers import _load_all_objects, reset_cache
        reset_cache()
        all_objects = _load_all_objects()
    except Exception:
        return 0

    today = datetime.now(timezone.utc).date()
    active_perm_ids: set = set()

    from inspection_rules import generate_permission_expire
    now_zulu = _to_zulu(datetime.now(timezone.utc))
    generated = generate_permission_expire(all_objects, today, now_zulu)
    for proposal_id, entry in generated.items():
        perm_id = proposal_id.split("access_permission:", 1)[-1]
        active_perm_ids.add(perm_id)
        existing = _proposal_store.get(proposal_id)
        if existing and existing.get("status") in ("mock_executed", "rejected", "approved", "notified"):
            continue
        _proposal_store[proposal_id] = entry

    for pid, entry in list(_proposal_store.items()):
        if not pid.startswith("PROP-901-EXPIRE-"):
            continue
        perm_id = pid.split("access_permission:", 1)[-1]
        if perm_id in active_perm_ids:
            continue
        if entry.get("status") in ("pending_approval", "notified"):
            entry["status"] = "auto_dismissed"
            entry["dismissed_at"] = _to_zulu(datetime.now(timezone.utc))
            entry["dismiss_reason"] = "权限已续期或已处理,到期预警自动消除"

    _save_proposals()
    return len([p for p in _proposal_store.values()
                if p.get("status") == "pending_approval" and str(p.get("category")) == "permission_expire"])


def _scan_equipment_calibration_proposals() -> int:
    """秘书巡检: 校准超期设备 → PROP-EQUIP-CALIB-{equipment_id} 送检 proposal。"""
    if _is_rule_disabled("equipment_calibration"):
        return 0
    
    try:
        from data_helpers import _load_all_objects, reset_cache
        reset_cache()
        all_objects = _load_all_objects()
    except Exception:
        return 0

    today = datetime.now(timezone.utc).date()
    active_equipment_ids: set = set()

    from inspection_rules import generate_equipment_calibration
    now_zulu = _to_zulu(datetime.now(timezone.utc))
    generated = generate_equipment_calibration(all_objects, today, now_zulu)
    for proposal_id, entry in generated.items():
        eq_id = proposal_id.replace("PROP-EQUIP-CALIB-", "", 1)
        active_equipment_ids.add(eq_id)
        existing = _proposal_store.get(proposal_id)
        if existing and existing.get("status") in ("mock_executed", "rejected", "approved", "notified"):
            continue
        if not entry.get("partName"):
            ctx = entry.get("equipment_calibration_context") or {}
            entry["partName"] = ctx.get("name") or eq_id
        _proposal_store[proposal_id] = entry

    for pid, entry in list(_proposal_store.items()):
        if not pid.startswith("PROP-EQUIP-CALIB-"):
            continue
        eq_id = pid.replace("PROP-EQUIP-CALIB-", "", 1)
        if eq_id in active_equipment_ids:
            continue
        if entry.get("status") in ("pending_approval", "notified"):
            entry["status"] = "auto_dismissed"
            entry["dismissed_at"] = _to_zulu(datetime.now(timezone.utc))
            entry["dismiss_reason"] = "设备校准已完成或已送检，预警自动消除"

    _save_proposals()
    return len([p for p in _proposal_store.values()
                if p.get("status") == "pending_approval"
                and str(p.get("category")) == "equipment_calibration"])


def _scan_no_supplier_substitution_proposals() -> int:
    """秘书巡检: 无在册供应商的物料 → 自动生成 substitution_request proposal。"""
    if _is_rule_disabled("substitution_request"):
        return 0
    
    parts_without_supplier = _derive_parts_without_supplier()

    materials_path = os.path.join(os.path.dirname(__file__), "mock_data", "objects", "materials.json")
    try:
        with open(materials_path, encoding="utf-8") as f:
            materials = json.load(f) or []
    except Exception:
        return 0

    active_subs_parts = set()
    for pid, entry in _proposal_store.items():
        if entry.get("category") != "substitution_request":
            continue
        if entry.get("status") not in ("pending_approval", "mock_executed"):
            continue
        part = entry.get("partName", "")
        if part:
            active_subs_parts.add(part)

    generated = 0
    for mat in materials:
        part_name = mat.get("part_name", "")
        if not part_name or part_name not in parts_without_supplier:
            continue
        if part_name in active_subs_parts:
            continue

        inv_id = mat.get("inventree_id") or mat.get("id") or ""
        event_id = f"EVT-MISS-{inv_id}" if inv_id else f"EVT-MISS-{part_name.replace(' ', '_')}"

        safe_part = part_name.replace(" ", "_").replace("/", "_")
        proposal_id = f"PROP-SUB-{safe_part}"
        if _proposal_store.get(proposal_id, {}).get("status") in ("rejected", "mock_executed"):
            continue

        now_zulu = _to_zulu(datetime.now(timezone.utc))
        _proposal_store[proposal_id] = {
            "status": "mock_executed",
            "eventId": event_id,
            "partName": part_name,
            "category": "substitution_request",
            "approved_at": now_zulu,
            "tracking": {
                "current_step": "mock_executed",
                "steps": [
                    {**step, "completed_at": now_zulu if step["key"] == "mock_executed" else None}
                    for step in _SUBSTITUTION_STEPS
                ],
            },
            "recommendation": {
                "path": "substitution_request",
                "path_label": "申请替代件",
                "confidence": "高",
                "reason": "该件无在册供应商,需触发替代件审批",
            },
        }
        active_subs_parts.add(part_name)
        generated += 1

    if generated:
        _save_proposals()
    return generated
