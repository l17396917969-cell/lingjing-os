"""
P1 特征测试 — render_event vs golden fixtures (deep-equal)

测试策略：对 5 个 factory 各自的确定性 ctx，用 render_event 渲染后
与 golden fixtures 中的旧 factory 输出做 json.loads 后递归比对。
key 顺序不影响语义。
"""

import json
import os
import sys
import pytest

# Ensure backend is on path
sys.path.insert(0, os.path.dirname(__file__))

from event_renderer import render_event


def _load_json(relpath: str) -> dict:
    path = os.path.join(os.path.dirname(__file__), relpath)
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def golden() -> dict:
    return _load_json("fixtures/event_factory_golden.json")


@pytest.fixture(scope="module")
def templates() -> dict:
    return _load_json("../event_templates.json")


# ── 逐 factory 对比 ──

def _deep_equal(a, b, path: str = "") -> list[str]:
    """递归比对两个 dict，返回差异列表。"""
    diffs = []
    if type(a) != type(b):
        diffs.append(f"{path}: type mismatch {type(a).__name__} != {type(b).__name__}")
        return diffs
    if isinstance(a, dict):
        all_keys = set(a.keys()) | set(b.keys())
        for k in sorted(all_keys):
            if k not in a:
                diffs.append(f"{path}.{k}: missing in rendered")
            elif k not in b:
                diffs.append(f"{path}.{k}: missing in golden")
            else:
                diffs.extend(_deep_equal(a[k], b[k], f"{path}.{k}"))
    elif isinstance(a, list):
        if len(a) != len(b):
            diffs.append(f"{path}: list length {len(a)} != {len(b)}")
        else:
            for i, (va, vb) in enumerate(zip(a, b)):
                diffs.extend(_deep_equal(va, vb, f"{path}[{i}]"))
    elif a != b:
        diffs.append(f"{path}: {a!r} != {b!r}")
    return diffs


class TestRenderEventGolden:
    """逐 factory 用确定性 ctx 渲染，与 golden 做 deep-equal 比对。"""

    def test_equipment_calibration(self, golden, templates):
        entry = golden["equipment_calibration"]
        tpl = templates.get("equipment_calibration")
        assert tpl, "equipment_calibration template not found"
        rendered = render_event(tpl, entry["ctx"], "2026-07-01T00:00:00Z")
        assert rendered is not None, "render_event returned None"
        diffs = _deep_equal(entry["output"], rendered)
        assert not diffs, f"differences:\n" + "\n".join(diffs)

    def test_permission_expire(self, golden, templates):
        entry = golden["permission_expire"]
        tpl = templates.get("permission_expire")
        # 权限模板尚未迁移 → 跳过（P3 铺开时补）
        if not tpl:
            pytest.skip("permission_expire template not yet declared")
        rendered = render_event(tpl, entry["ctx"], "2026-07-01T00:00:00Z")
        assert rendered is not None
        diffs = _deep_equal(entry["output"], rendered)
        assert not diffs, f"differences:\n" + "\n".join(diffs)

    def test_po_overdue(self, golden, templates):
        entry = golden["po_overdue"]
        tpl = templates.get("po_expedite")
        if not tpl:
            pytest.skip("po_expedite template not yet declared")
        rendered = render_event(tpl, entry["ctx"], "2026-07-01T00:00:00Z")
        assert rendered is not None
        diffs = _deep_equal(entry["output"], rendered)
        assert not diffs, f"differences:\n" + "\n".join(diffs)

    def test_po_at_risk(self, golden, templates):
        entry = golden["po_at_risk"]
        tpl = templates.get("po_at_risk")
        if not tpl:
            pytest.skip("po_at_risk template not yet declared")
        rendered = render_event(tpl, entry["ctx"], "2026-07-01T00:00:00Z")
        assert rendered is not None
        diffs = _deep_equal(entry["output"], rendered)
        assert not diffs, f"differences:\n" + "\n".join(diffs)

    def test_early_purchase(self, golden, templates):
        entry = golden["early_purchase"]
        tpl = templates.get("early_purchase")
        if not tpl:
            pytest.skip("early_purchase template not yet declared")
        rendered = render_event(tpl, entry["ctx"], "2026-07-01T00:00:00Z")
        assert rendered is not None
        diffs = _deep_equal(entry["output"], rendered)
        assert not diffs, f"differences:\n" + "\n".join(diffs)


class TestTemplateLoading:
    """确认 event_templates.json 可正常加载。"""

    def test_load_templates(self, templates):
        assert isinstance(templates, dict)
        assert "_meta" in templates
        assert "equipment_calibration" in templates

    def test_calib_template_has_all_sections(self, templates):
        tpl = templates["equipment_calibration"]
        assert "event_id_tpl" in tpl
        assert "category_B_constants" in tpl
        assert "category_C_templates" in tpl
        assert "thresholds" in tpl
        assert "category_D_data" in tpl
