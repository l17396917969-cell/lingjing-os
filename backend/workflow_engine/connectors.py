"""Connector configuration and executor abstraction.

Adapted from junliang onto_platform/event/connectors/.

ConnectorConfig (full) — lives in registry, NOT in flow JSON.
Flow JSON only stores FlowConnectorConfig subset (no secrets).
"""

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, Field


class FlowConnectorConfig(BaseModel):
    """Connector config subset safe to store in flow JSON.

    No connection_string, auth, or base_url — those live in registry.
    """
    connector_type: str = "rest_api"  # "sql" | "rest_api"
    timeout_ms: int = Field(default=5000, gt=0)
    retry_count: int = Field(default=0, ge=0)
    method_id: str = ""
    param_overrides: dict[str, str] = Field(default_factory=dict)


class ConnectorConfig(BaseModel):
    """Full connector configuration — stored in registry, NOT in flow JSON."""
    connector_id: str
    name: str
    connector_type: str  # "sql" | "rest_api"
    connection_string: str | None = None
    base_url: str | None = None
    auth: dict[str, Any] | None = None
    timeout_ms: int = Field(default=5000, gt=0)
    retry_count: int = Field(default=0, ge=0)
    methods: list[dict[str, Any]] = Field(default_factory=list)


class ConnectorExecutor(ABC):
    """Abstract base for connector executors (SQL, REST, etc.)."""

    def __init__(self, config: ConnectorConfig):
        self.config = config

    @abstractmethod
    async def execute(self, method_id: str, inputs: dict[str, Any]) -> dict[str, Any]:
        """Execute a method with the given inputs."""
        ...

    @abstractmethod
    async def health_check(self) -> dict[str, Any]:
        """Check connector connectivity."""
        ...


# ── Mock connector registry (interim — migrate to config center) ──

_MOCK_REGISTRY: dict[str, ConnectorConfig] = {}


def register_connector(config: ConnectorConfig) -> None:
    """Register a connector in the mock registry."""
    _MOCK_REGISTRY[config.connector_id] = config


def get_connector(connector_id: str) -> ConnectorConfig | None:
    """Look up a connector by ID."""
    return _MOCK_REGISTRY.get(connector_id)


def list_connectors() -> list[str]:
    """List all registered connector IDs."""
    return list(_MOCK_REGISTRY.keys())
