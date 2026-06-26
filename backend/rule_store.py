"""规则持久化层 —— event_rules.json 的单一读写入口。

scan_engine 每次扫描调 get_rule() / load_rules()，文件改了自然生效（无需重启）。
admin API 调 load_rule_dicts() / save_rule_dicts() 做 CRUD。
"""
from __future__ import annotations

import json
import os

from inspection_rule import EventRule

_RULES_FILE = os.path.join(os.path.dirname(__file__), "event_rules.json")


def load_rule_dicts() -> list[dict]:
    with open(_RULES_FILE, encoding="utf-8") as f:
        return json.load(f).get("rules", [])


def save_rule_dicts(rules: list[dict]) -> None:
    with open(_RULES_FILE, "w", encoding="utf-8") as f:
        json.dump({"rules": rules}, f, ensure_ascii=False, indent=2)


def load_rules() -> list[EventRule]:
    return [EventRule.from_dict(r) for r in load_rule_dicts()]


def get_rule(rule_id: str) -> EventRule:
    for d in load_rule_dicts():
        if d.get("rule_id") == rule_id:
            return EventRule.from_dict(d)
    raise KeyError(f"rule_id '{rule_id}' not found in event_rules.json")
