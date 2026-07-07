"""Workflow node models — adapted from junliang onto_platform/event/models.py."""

from enum import StrEnum
from typing import Any, Literal
from pydantic import BaseModel, Field


# ── Node types ──

class NodeType(StrEnum):
    START = "start"
    END = "end"
    CONNECTOR = "connector"
    ACTION = "action"
    SET_VARIABLE = "set_variable"
    SUB_FLOW = "sub_flow"  # activated: calls another workflow as sub-flow


class ParamDef(BaseModel):
    """Parameter definition for node inputs/outputs."""
    name: str
    type: Literal["text", "number", "date", "boolean", "object_array"] = "text"
    source: str | None = None  # ${node_id.field}
    default: Any = None


class GlobalVarDef(BaseModel):
    """Workflow-level global variable declaration."""
    name: str
    type: Literal["text", "number", "date", "boolean", "object_array"] = "text"
    default: Any = None


class EdgeDefinition(BaseModel):
    """Edge between two nodes. condition on edge (not on node) — dynamic routing."""
    from_node: str = Field(alias="from")
    to_node: str = Field(alias="to")
    condition: str | None = None  # e.g. "days_overdue > 0"
    label: str | None = None      # human-readable, for canvas rendering
    order: int = 0                # edge ordering for first-hit matching


class NodeDefinition(BaseModel):
    """Base node in a workflow. extra='allow' permits connector_config et al."""
    model_config = {"extra": "allow"}

    id: str
    type: str
    name: str = ""
    action: str | None = None              # action nodes
    ref: str | None = None                 # connector nodes (registry key)
    inputs: list[ParamDef] | dict[str, Any] = Field(default_factory=list)
    target_workflow_id: str | None = None  # sub_flow nodes
    connector_config: dict[str, Any] | None = None  # connector nodes (no secrets)

    @property
    def node_id(self) -> str:
        return self.id

    @property
    def input_params(self) -> list[ParamDef]:
        if isinstance(self.inputs, dict):
            return [ParamDef(name=k, source=v) for k, v in self.inputs.items()]
        return self.inputs


class WorkflowDefinition(BaseModel):
    """Complete workflow definition."""
    workflow_id: str
    version: int = 2
    name: str = ""
    category: str = ""
    status: Literal["draft", "published"] = "published"
    nodes: list[NodeDefinition] = Field(default_factory=list)
    edges: list[EdgeDefinition] = Field(default_factory=list)
    globals: list[GlobalVarDef] = Field(default_factory=list)

    def get_node(self, node_id: str) -> NodeDefinition | None:
        for n in self.nodes:
            if n.id == node_id:
                return n
        return None
