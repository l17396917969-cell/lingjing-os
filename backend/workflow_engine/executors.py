"""声明式动作执行器 — execute(action_type, inputs) → result。

预置动作：echo / noop / build_receipt / call_connector / eval_condition。
真实连接器执行在 connector_registry 接入后路由到 call_connector。
"""

from typing import Any


def execute(action_type: str, inputs: dict[str, Any]) -> dict[str, Any]:
    """Declarative action dispatcher.

    Args:
        action_type: action name (echo/noop/build_receipt/call_connector/eval_condition)
        inputs: resolved parameters from node inputs

    Returns:
        Action result dict
    """
    if action_type == "echo":
        return dict(inputs)

    if action_type == "noop":
        return {"_action": action_type, "status": "ok"}

    if action_type == "build_receipt":
        return {
            "_action": "build_receipt",
            "proposal_id": inputs.get("proposal_id"),
            "supplier_name": inputs.get("supplier_name"),
            "part_name": inputs.get("part_name"),
            "days_overdue": inputs.get("days_overdue"),
        }

    if action_type == "call_connector":
        # Stage 1: deferred to ConnectorRegistry (⚠️-2)
        return {
            "_action": "call_connector",
            "connector_ref": inputs.get("ref", ""),
            **{k: v for k, v in inputs.items() if k != "ref"},
        }

    if action_type == "eval_condition":
        return {
            "_action": "eval_condition",
            "expression": inputs.get("expression", ""),
            "result": True,
        }

    return {"_action": action_type, "status": "ok", **inputs}
