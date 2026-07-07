"""ConnectorRegistry — external system adapter registry.

Adapted from junliang onto_platform/event/connectors/ pattern.
Products define the interface; each site provides its own ConnectorExecutor subclass.
"""

from abc import ABC, abstractmethod
from typing import Any


class ConnectorExecutor(ABC):
    """Abstract connector — one per external system (Oracle, InvenTree, etc.)."""

    connector_id: str

    @abstractmethod
    async def execute(self, method_id: str, inputs: dict[str, Any]) -> dict[str, Any]:
        """Execute a method on this connector."""
        ...

    @abstractmethod
    async def health_check(self) -> dict[str, Any]:
        """Check connector availability."""
        ...


class MockConnector(ConnectorExecutor):
    """Echo connector for testing — returns inputs as-is."""

    def __init__(self, connector_id: str = "mock"):
        self.connector_id = connector_id

    async def execute(self, method_id: str, inputs: dict[str, Any]) -> dict[str, Any]:
        return {"_connector": self.connector_id, "_method": method_id, **inputs}

    async def health_check(self) -> dict[str, Any]:
        return {"status": "ok", "connector_id": self.connector_id}


class ConnectorRegistry:
    """Runtime registry for connector executors.

    Usage:
        registry = ConnectorRegistry()
        registry.register(MockConnector("oracle"))
        result = await registry.execute("oracle.query_po_status", {"po_id": "X"})
    """

    def __init__(self):
        self._connectors: dict[str, ConnectorExecutor] = {}

    def register(self, executor: ConnectorExecutor) -> None:
        """Register a connector executor."""
        self._connectors[executor.connector_id] = executor

    async def execute(self, ref: str, inputs: dict[str, Any]) -> dict[str, Any]:
        """Execute connector_id.method_id with inputs.

        Args:
            ref: "connector_id.method_id" formatted reference
            inputs: parameters for the method

        Returns:
            Method execution result dict
        """
        if "." in ref:
            cid, mid = ref.split(".", 1)
        else:
            cid, mid = ref, ""

        executor = self._connectors.get(cid)
        if not executor:
            raise KeyError(f"Connector not found: {cid}")

        return await executor.execute(mid, inputs)

    def list_connectors(self) -> list[dict[str, Any]]:
        """List all registered connectors."""
        return [
            {"connector_id": cid, "type": type(exe).__name__}
            for cid, exe in self._connectors.items()
        ]
