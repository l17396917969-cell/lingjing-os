"""阈值 ratio 形态测试。

ratio = 基准字段值 × 系数。验证：
- 正常计算：base_field=100, factor=0.8 → 80
- 基准字段缺失 → None（不误触发）
- 基准字段非数值 → None（不崩溃）
"""
from __future__ import annotations

from inspection_rule import ThresholdSpec
from inspection_engine import _resolve_threshold, _get_node_field


class TestThresholdRatio:
    def test_ratio_returns_base_times_factor(self):
        spec = ThresholdSpec(kind="ratio", base_field="data.minimum_stock", factor=0.8)
        node = {"data": {"minimum_stock": 100}}
        result = _resolve_threshold(spec, node, {})
        assert result == 80.0

    def test_ratio_missing_base_field_returns_none(self):
        spec = ThresholdSpec(kind="ratio", base_field="data.minimum_stock", factor=0.8)
        node = {"data": {}}  # no minimum_stock
        result = _resolve_threshold(spec, node, {})
        assert result is None

    def test_ratio_non_numeric_base_returns_none(self):
        spec = ThresholdSpec(kind="ratio", base_field="data.minimum_stock", factor=0.8)
        node = {"data": {"minimum_stock": "N/A"}}
        result = _resolve_threshold(spec, node, {})
        assert result is None

    def test_ratio_factor_gt_1(self):
        spec = ThresholdSpec(kind="ratio", base_field="data.in_stock", factor=1.5)
        node = {"data": {"in_stock": 200}}
        result = _resolve_threshold(spec, node, {})
        assert result == 300.0

    def test_ratio_nested_data_field(self):
        spec = ThresholdSpec(kind="ratio", base_field="data.completeness", factor=0.6)
        node = {"data": {"completeness": 50}}
        result = _resolve_threshold(spec, node, {})
        assert result == 30.0
