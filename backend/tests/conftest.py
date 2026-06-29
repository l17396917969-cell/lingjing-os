"""P0 测试公共夹具（SDD P0，2026-06-23）。

设计原则（见 docs/2026-06-23_任务书_901本体对齐与消费层抽象.md P0.2）：
- schema-aware：对象字段结构从 _schema.json 派生，不直接读 mock_data 实例，
  避免 mock 改一行就随机断测试。
- 验证器锁的是「引擎层 proposal 契约」（interpret_rule 产出的 dict 结构），
  不是前端 5 段决策卡 VM（那是 ontology/api._build_decision_items 的加工产物，
  另一条链路，由 P0.3 之外的测试覆盖）。
"""
from __future__ import annotations

import json
import os
from datetime import date

import pytest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA_PATH = os.path.join(BACKEND_DIR, "mock_data", "_schema.json")
OBJECTS_DIR = os.path.join(BACKEND_DIR, "mock_data", "objects")

# 引擎层 proposal 契约：interpret_rule 产出的每个 dict 必有这些键。
# 来源：实跑 generate_permission_expire 验证（2026-06-23）。
ENGINE_PROPOSAL_KEYS = {
    "status",
    "eventId",
    "category",
    "agentRole",
    "recommendation",
}

# recommendation 子契约
RECOMMENDATION_KEYS = {"path"}


@pytest.fixture(scope="session")
def schema() -> dict:
    """唯一 schema 真值源 _schema.json。"""
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="session")
def object_types(schema) -> dict:
    """{api_name: object_type_def}，过滤下划线元键。"""
    return {
        k: v for k, v in schema.get("_object_types", {}).items()
        if not k.startswith("_")
    }


@pytest.fixture
def schema_fields():
    """schema-aware：按 ObjectType 名返回其声明字段集合（required + optional）。

    测试用它断言「对象该有哪些字段」，而非从 mock 实例反推 —
    mock 实例增减字段不会误伤测试。
    """
    def _fields(object_types: dict, type_name: str) -> set[str]:
        ot = object_types.get(type_name, {})
        req = ot.get("required_fields", []) or []
        opt = ot.get("optional_fields", []) or []
        return set(req) | set(opt)
    return _fields


@pytest.fixture(scope="session")
def all_objects() -> dict:
    """加载 mock objects 为引擎输入格式 {prefixed_id: {"data": record}}。

    引擎（interpret_rule）的输入契约就是这个形状。这里读实例是「喂给引擎跑」，
    不是「断言字段」——断言字段走 schema_fields。

    key 规则：记录的 `id` 字段本身已是带前缀全 key（如 "po:PO-2026-0418"、
    "access_permission:PERM-901-001"），直接用作 key。无 id 的回退到
    文件名前缀 + objuid/eid（兼容 901 三对象）。
    """
    objs: dict = {}
    for fn in os.listdir(OBJECTS_DIR):
        if not fn.endswith(".json"):
            continue
        prefix = fn[:-5]
        with open(os.path.join(OBJECTS_DIR, fn), encoding="utf-8") as f:
            data = json.load(f)
        records = data if isinstance(data, list) else [data]
        for rec in records:
            key = rec.get("id")
            if not key:
                sub = rec.get("objuid") or rec.get("eid")
                if sub is None:
                    continue
                key = f"{prefix}:{sub}"
            objs[key] = {"data": rec}
    return objs


@pytest.fixture(scope="session")
def today() -> date:
    return date(2026, 6, 23)  # 与 now_zulu 对齐，避免日期漂移断测


@pytest.fixture(scope="session")
def now_zulu() -> str:
    return "2026-06-23T00:00:00Z"


@pytest.fixture
def assert_engine_proposal():
    """引擎层 proposal 契约验证器。

    断言一个 interpret_rule 产出的 proposal dict 满足最小契约：
    必有 ENGINE_PROPOSAL_KEYS，recommendation 是 dict 且含 path。
    """
    def _check(proposal: dict, expected_category: str | None = None):
        missing = ENGINE_PROPOSAL_KEYS - set(proposal.keys())
        assert not missing, f"proposal 缺契约键: {missing}"
        rec = proposal.get("recommendation")
        assert isinstance(rec, dict), "recommendation 必须是 dict"
        assert RECOMMENDATION_KEYS <= set(rec.keys()), \
            f"recommendation 缺键: {RECOMMENDATION_KEYS - set(rec.keys())}"
        if expected_category is not None:
            assert proposal["category"] == expected_category, \
                f"category 期望 {expected_category} 实得 {proposal['category']}"
    return _check
