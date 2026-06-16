"""
Patch script: Add APS/TMS MCP tool support to ontology api.py
Run on server 43: python3 add_aps_tms_tools.py
"""

import re

PATCH_CODE = '''
        # ── APS Tools ──────────────────────────────────────────────────────────
        elif tool_name == "aps_list_machines":
            resp = client.post(f"{config.APS_TMS_MCP_URL}/tools/call", json={"name": "aps_list_machines", "arguments": {}}, timeout=30)
            resp.raise_for_status()
            return resp.json().get("result", [])

        elif tool_name == "aps_get_machine":
            mid = params.get("machine_id")
            if not mid:
                raise ValueError("machine_id required")
            resp = client.get(f"{config.APS_TMS_MCP_URL}/tools/call", json={"name": "aps_get_machine", "arguments": {"machine_id": mid}}, timeout=30)
            resp.raise_for_status()
            return resp.json().get("result", {})

        elif tool_name == "aps_list_employees":
            dept = params.get("department")
            args = {"department": dept} if dept else {}
            resp = client.get(f"{config.APS_TMS_MCP_URL}/tools/call", json={"name": "aps_list_employees", "arguments": args}, timeout=30)
            resp.raise_for_status()
            return resp.json().get("result", [])

        elif tool_name == "aps_list_orders":
            status = params.get("status")
            priority = params.get("priority")
            args = {}
            if status: args["status"] = status
            if priority: args["priority"] = priority
            resp = client.get(f"{config.APS_TMS_MCP_URL}/tools/call", json={"name": "aps_list_orders", "arguments": args}, timeout=30)
            resp.raise_for_status()
            return resp.json().get("result", [])

        elif tool_name == "aps_get_order":
            oid = params.get("order_id")
            if not oid:
                raise ValueError("order_id required")
            resp = client.get(f"{config.APS_TMS_MCP_URL}/tools/call", json={"name": "aps_get_order", "arguments": {"order_id": oid}}, timeout=30)
            resp.raise_for_status()
            return resp.json().get("result", {})

        elif tool_name == "aps_list_schedules":
            oid = params.get("order_id")
            args = {"order_id": oid} if oid else {}
            resp = client.get(f"{config.APS_TMS_MCP_URL}/tools/call", json={"name": "aps_list_schedules", "arguments": args}, timeout=30)
            resp.raise_for_status()
            return resp.json().get("result", [])

        elif tool_name == "aps_list_operations":
            mid = params.get("machine_id")
            sid = params.get("schedule_id")
            args = {}
            if mid: args["machine_id"] = mid
            if sid: args["schedule_id"] = sid
            resp = client.get(f"{config.APS_TMS_MCP_URL}/tools/call", json={"name": "aps_list_operations", "arguments": args}, timeout=30)
            resp.raise_for_status()
            return resp.json().get("result", [])

        # ── TMS Tools ──────────────────────────────────────────────────────────
        elif tool_name == "tms_list_tools":
            status = params.get("status")
            args = {"status": status} if status else {}
            resp = client.get(f"{config.APS_TMS_MCP_URL}/tools/call", json={"name": "tms_list_tools", "arguments": args}, timeout=30)
            resp.raise_for_status()
            return resp.json().get("result", [])

        elif tool_name == "tms_list_agv_vehicles":
            status = params.get("status")
            args = {"status": status} if status else {}
            resp = client.get(f"{config.APS_TMS_MCP_URL}/tools/call", json={"name": "tms_list_agv_vehicles", "arguments": args}, timeout=30)
            resp.raise_for_status()
            return resp.json().get("result", [])

        elif tool_name == "tms_list_dispatches":
            status = params.get("status")
            agv_id = params.get("agv_id")
            args = {}
            if status: args["status"] = status
            if agv_id: args["agv_id"] = agv_id
            resp = client.get(f"{config.APS_TMS_MCP_URL}/tools/call", json={"name": "tms_list_dispatches", "arguments": args}, timeout=30)
            resp.raise_for_status()
            return resp.json().get("result", [])

        elif tool_name == "tms_get_dashboard":
            resp = client.get(f"{config.APS_TMS_MCP_URL}/tools/call", json={"name": "tms_get_dashboard", "arguments": {}}, timeout=30)
            resp.raise_for_status()
            return resp.json().get("result", {})

'''

if __name__ == "__main__":
    import sys
    api_path = "/home/ubuntu/ontology/api.py"

    with open(api_path, "r") as f:
        content = f.read()

    # Add config import if not present
    if "import config" not in content and "from config import" not in content:
        content = content.replace(
            "from config import INVENTREE_URL",
            "from config import INVENTREE_URL, APS_TMS_MCP_URL\nimport config"
        )
    elif "from config import" in content and "APS_TMS_MCP_URL" not in content:
        content = content.replace(
            "from config import INVENTREE_URL, INVENTREE_TOKEN, DOLIBARR_URL, DOLIBARR_API_KEY",
            "from config import INVENTREE_URL, INVENTREE_TOKEN, DOLIBARR_URL, DOLIBARR_API_KEY, APS_TMS_MCP_URL\nimport config"
        )

    # Find the last elif branch in _call_mcp_tool
    # We want to add our APS/TMS branches before the final `else: raise ValueError`
    marker = "        else:\n            raise ValueError(f\"Unknown MCP tool: {tool_name}\")"

    if "aps_list_machines" not in content:
        new_marker = PATCH_CODE + marker
        content = content.replace(marker, new_marker)
        print("Patched APS/TMS tools into api.py")
    else:
        print("APS/TMS tools already present, skipping")

    with open(api_path, "w") as f:
        f.write(content)

    print("Done!")
