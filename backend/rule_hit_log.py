"""规则命中日志 — 承接 disposition=log_only 档规则的命中记录。

log_only 档：规则命中但不产决策卡、不知会用户，只留一条审计记录。
单文件 JSON（{"hits": [...]}），append-only。换 DB 时替换本模块即可，
interpret_rule 通过注入的 sink 调用，不直接依赖存储。
DEBT(#rule-hit-log-file): Phase 1 数据层落地后迁 DB。
"""

import json
from datetime import datetime, timezone
from pathlib import Path

_LOG_PATH = Path(__file__).parent / "rule_hit_log.json"


def append_rule_hit(record: dict) -> None:
    """追加一条规则命中记录。自动补 logged_at 时间戳（若未带）。"""
    record.setdefault("logged_at", datetime.now(timezone.utc).isoformat())
    hits = load_rule_hits()
    hits.append(record)
    _LOG_PATH.write_text(
        json.dumps({"hits": hits}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def load_rule_hits() -> list[dict]:
    """读取全部命中记录（文件不存在返回空）。"""
    if not _LOG_PATH.exists():
        return []
    data = json.loads(_LOG_PATH.read_text(encoding="utf-8"))
    return data.get("hits", [])
