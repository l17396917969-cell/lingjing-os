"""数据完整性测试占位 — P1 补。

P1 计划：
- 901 五对象 schema 完整性（4 对象/5 边/字段对齐建模文档）
- mock 实例外键引用完整（warning_detail.permission_id 指向真实权限记录）
- 派生视图与 schema 一致
"""
import pytest


@pytest.mark.skip(reason="P1 占位，待 P-1 本体对齐完成后补")
def test_placeholder():
    pass
