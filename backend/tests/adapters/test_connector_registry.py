"""ConnectorRegistry tests."""

import pytest
from adapters.connector_registry import (
    ConnectorRegistry,
    MockConnector,
)


@pytest.fixture
def registry():
    reg = ConnectorRegistry()
    reg.register(MockConnector("oracle"))
    reg.register(MockConnector("webhook"))
    return reg


class TestConnectorRegistry:
    """注册 → execute(ref) → 正确路由。"""

    @pytest.mark.asyncio
    async def test_register_and_execute(self, registry):
        result = await registry.execute("oracle.query_po_status", {"po_id": "X"})
        assert result["_connector"] == "oracle"
        assert result["_method"] == "query_po_status"
        assert result["po_id"] == "X"

    @pytest.mark.asyncio
    async def test_execute_missing_connector_raises(self, registry):
        with pytest.raises(KeyError):
            await registry.execute("nonexistent.method", {})

    @pytest.mark.asyncio
    async def test_execute_no_method_ok(self, registry):
        result = await registry.execute("oracle", {"x": 1})
        assert result["_connector"] == "oracle"
        assert result["_method"] == ""

    def test_list_connectors(self, registry):
        connectors = registry.list_connectors()
        ids = [c["connector_id"] for c in connectors]
        assert "oracle" in ids
        assert "webhook" in ids
