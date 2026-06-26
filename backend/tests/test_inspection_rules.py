"""巡检引擎生成契约测试（SDD P0，2026-06-23）。

锁的是 inspection_rules.generate_* 的确定性产出契约：
给定 mock_data 当前实例，每条规则产出的 proposal 数量、category、
以及引擎层 proposal 骨架。改引擎逻辑导致这些变化时，测试红灯。

数据源：mock_data/objects/*.json（单一真相源，接 InvenTree/Neo4j 后换来源，
proposal 逻辑零改动 — 故此契约同时是「换数据源不破坏行为」的锚点）。
"""
from __future__ import annotations

import inspection_rules as ir


def test_po_overdue_produces_po_expedite(all_objects, today, now_zulu, assert_engine_proposal):
    """Rule: po_overdue / Condition: 已下达 PO 且 expected_arrival < today 未到货
    / Expected: 产出 category=po_expedite 的催单 proposal（rule_id≠category）。"""
    out = ir.generate_po_overdue(all_objects, today, now_zulu=now_zulu)
    assert len(out) == 5, f"po_overdue 期望 5 条（当前 mock），实得 {len(out)}"
    for proposal in out.values():
        assert_engine_proposal(proposal, expected_category="po_expedite")
        assert "po_overdue_context" in proposal


def test_po_at_risk_produces_radar(all_objects, today, now_zulu, assert_engine_proposal):
    """Rule: po_at_risk / Condition: 未逾期但临近交期 + 准时率<0.9 或风险标记
    / Expected: 产出 category=po_at_risk 的雷达预测 proposal。"""
    out = ir.generate_po_at_risk(all_objects, today, now_zulu=now_zulu)
    assert len(out) == 1, f"po_at_risk 期望 1 条（当前 mock），实得 {len(out)}"
    for proposal in out.values():
        assert_engine_proposal(proposal, expected_category="po_at_risk")
        assert "po_at_risk_context" in proposal


def test_permission_expire_produces_901(all_objects, today, now_zulu, assert_engine_proposal):
    """Rule: permission_expire / Condition: 901 权限 state=25 未删除且
    end_date 在 threshold_value 天窗口内 / Expected: 产出 category=permission_expire
    的续期 proposal，agentRole=workshop_supervisor。"""
    out = ir.generate_permission_expire(all_objects, today, now_zulu=now_zulu)
    assert len(out) == 2, f"permission_expire 期望 2 条（李明/陈浩），实得 {len(out)}"
    for proposal in out.values():
        assert_engine_proposal(proposal, expected_category="permission_expire")
        assert proposal["agentRole"] == "workshop_supervisor"
        ctx = proposal["permission_expire_context"]
        assert ctx["remaining_days"] >= 0
        assert ctx["building_code"] == "901"


def test_permission_expire_skeleton(all_objects, today, now_zulu):
    """引擎层 proposal 骨架：context 含决策卡渲染所需核心字段
    （person_name / expire_date / remaining_days），recommendation 含续期路径。"""
    out = ir.generate_permission_expire(all_objects, today, now_zulu=now_zulu)
    assert out, "permission_expire 应至少产出 1 条"
    proposal = next(iter(out.values()))
    ctx = proposal["permission_expire_context"]
    for field in ("permission_id", "person_name", "expire_date", "remaining_days"):
        assert field in ctx, f"context 缺渲染字段 {field}"
    rec = proposal["recommendation"]
    assert rec["path"] == "permission_renew"
    assert rec.get("path_label") == "确认续期"
