"""规则命中后分级分流（disposition）契约测试。

每条规则的 emit.disposition 决定命中后如何处置：
- decision（默认）→ 产 pending_approval 决策卡（现状，字节兼容）
- notify          → 产 entry 但 status=notified，不进决策队列
- log_only        → 不产 proposal，仅经 log_only_sink 写规则命中日志
"""
from __future__ import annotations

from datetime import date

from inspection_rule import EventRule
from inspection_engine import interpret_rule


TODAY = date(2026, 6, 23)
NOW = "2026-06-23T00:00:00Z"


def _rule(disposition: str | None = None) -> EventRule:
    """一条必命中的合成规则：qty < 100。disposition 省略则用模型默认。"""
    emit = {
        "proposal_id_tpl": "PROP-TEST-{id}",
        "event_id_tpl": "EVT-TEST-{id}",
        "category": "test_cat",
        "recommendation_path": "test_path",
        "agent_role": "",
    }
    if disposition is not None:
        emit["disposition"] = disposition
    return EventRule.from_dict({
        "rule_id": "test_rule",
        "source": {"driver": "mock_objects", "object_prefix": "widget:"},
        "trigger": {"field": "data.qty", "operator": "lt",
                    "threshold": {"kind": "const", "value": 100}},
        "emit": emit,
        "heal": {"dismiss_reason": "已恢复"},
    })


def _objects() -> dict:
    return {"widget:W1": {"data": {"id": "W1", "qty": 5, "part_name": "垫片"}}}


class TestDispositionField:
    def test_default_disposition_is_decision(self):
        assert _rule().emit.disposition == "decision"


class TestInterpretRouting:
    def test_decision_produces_pending_card(self):
        out = interpret_rule(_rule("decision"), _objects(), TODAY, now_zulu=NOW)
        assert "PROP-TEST-W1" in out
        assert out["PROP-TEST-W1"]["status"] == "pending_approval"

    def test_default_matches_decision_behavior(self):
        """省略 disposition 与显式 decision 行为一致（字节兼容锚点）。"""
        out = interpret_rule(_rule(), _objects(), TODAY, now_zulu=NOW)
        assert out["PROP-TEST-W1"]["status"] == "pending_approval"

    def test_notify_produces_notified_entry(self):
        out = interpret_rule(_rule("notify"), _objects(), TODAY, now_zulu=NOW)
        assert "PROP-TEST-W1" in out
        assert out["PROP-TEST-W1"]["status"] == "notified"

    def test_log_only_produces_no_proposal(self):
        out = interpret_rule(_rule("log_only"), _objects(), TODAY, now_zulu=NOW)
        assert out == {}

    def test_log_only_calls_sink_with_record(self):
        captured: list[dict] = []
        interpret_rule(_rule("log_only"), _objects(), TODAY, now_zulu=NOW,
                       log_only_sink=captured.append)
        assert len(captured) == 1
        rec = captured[0]
        assert rec["rule_id"] == "test_rule"
        assert rec["event_id"] == "EVT-TEST-W1"
        assert rec["category"] == "test_cat"

    def test_log_only_no_sink_is_pure(self):
        """未注入 sink 时 log_only 静默丢弃，无 I/O、无异常。"""
        out = interpret_rule(_rule("log_only"), _objects(), TODAY, now_zulu=NOW,
                             log_only_sink=None)
        assert out == {}


class TestRuleHitLog:
    def test_append_and_load_roundtrip(self, tmp_path, monkeypatch):
        import rule_hit_log
        monkeypatch.setattr(rule_hit_log, "_LOG_PATH", tmp_path / "rule_hit_log.json")
        rule_hit_log.append_rule_hit({"rule_id": "r1", "event_id": "E1"})
        rule_hit_log.append_rule_hit({"rule_id": "r2", "event_id": "E2"})
        hits = rule_hit_log.load_rule_hits()
        assert [h["rule_id"] for h in hits] == ["r1", "r2"]
