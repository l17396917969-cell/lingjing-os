"""
Seed APS/TMS ObjectTypes, LinkDefs, and ActionDefs into Neo4j.
Run on server 43: python3 seed_aps_tms_neo4j.py
"""

import json, os
from neo4j import GraphDatabase

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_AUTH = (os.getenv("NEO4J_USER", "neo4j"), os.getenv("NEO4J_PASS", "ontology_pass_2026"))

driver = None

def get_driver():
    global driver
    if driver is None:
        driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    return driver

# ── APS/TMS Shared Property Types ───────────────────────────────────────────────
APS_TMS_PROPERTY_TYPES = [
    # APS: Machine
    {"rid": "prop:machine:code", "api_name": "machine_code", "display_name": "设备编码", "data_type": "DT_STRING"},
    {"rid": "prop:machine:name", "api_name": "machine_name", "display_name": "设备名称", "data_type": "DT_STRING"},
    {"rid": "prop:machine:type", "api_name": "machine_type", "display_name": "设备类型", "data_type": "DT_STRING"},
    {"rid": "prop:machine:zone", "api_name": "zone", "display_name": "生产区域", "data_type": "DT_STRING"},
    {"rid": "prop:machine:location", "api_name": "location_code", "display_name": "位置编码", "data_type": "DT_STRING"},
    # APS: Employee
    {"rid": "prop:employee:code", "api_name": "employee_code", "display_name": "员工编码", "data_type": "DT_STRING"},
    {"rid": "prop:employee:name", "api_name": "name", "display_name": "姓名", "data_type": "DT_STRING"},
    {"rid": "prop:employee:skill", "api_name": "skill_level", "display_name": "技能等级", "data_type": "DT_STRING"},
    {"rid": "prop:employee:team", "api_name": "team", "display_name": "班组", "data_type": "DT_STRING"},
    # APS: ProductionOrder
    {"rid": "prop:order:no", "api_name": "order_no", "display_name": "订单号", "data_type": "DT_STRING"},
    {"rid": "prop:order:product", "api_name": "product_name", "display_name": "产品名称", "data_type": "DT_STRING"},
    {"rid": "prop:order:qty", "api_name": "qty", "display_name": "数量", "data_type": "DT_INTEGER"},
    {"rid": "prop:order:priority", "api_name": "priority", "display_name": "优先级", "data_type": "DT_INTEGER"},
    # APS: Schedule
    {"rid": "prop:schedule:no", "api_name": "schedule_no", "display_name": "排程编号", "data_type": "DT_STRING"},
    {"rid": "prop:schedule:start", "api_name": "start_time", "display_name": "开始时间", "data_type": "DT_TIMESTAMP"},
    {"rid": "prop:schedule:end", "api_name": "end_time", "display_name": "结束时间", "data_type": "DT_TIMESTAMP"},
    # APS: Operation
    {"rid": "prop:operation:name", "api_name": "operation_name", "display_name": "工序名称", "data_type": "DT_STRING"},
    {"rid": "prop:operation:craft", "api_name": "craft_code", "display_name": "工艺编码", "data_type": "DT_STRING"},
    {"rid": "prop:operation:duration", "api_name": "est_duration", "display_name": "预估工时(分钟)", "data_type": "DT_INTEGER"},
    # TMS: Tool
    {"rid": "prop:tool:serial", "api_name": "serial_number", "display_name": "序列号", "data_type": "DT_STRING"},
    {"rid": "prop:tool:name", "api_name": "name", "display_name": "刀具名称", "data_type": "DT_STRING"},
    {"rid": "prop:tool:type", "api_name": "tool_type", "display_name": "刀具类型", "data_type": "DT_STRING"},
    {"rid": "prop:tool:diameter", "api_name": "diameter_mm", "display_name": "直径(mm)", "data_type": "DT_DOUBLE"},
    {"rid": "prop:tool:blade_count", "api_name": "blade_count", "display_name": "刃数", "data_type": "DT_INTEGER"},
    {"rid": "prop:tool:usage", "api_name": "usage_count", "display_name": "使用次数", "data_type": "DT_INTEGER"},
    {"rid": "prop:tool:wear", "api_name": "wear_threshold_percent", "display_name": "磨损阈值%", "data_type": "DT_DOUBLE"},
    # TMS: AGV
    {"rid": "prop:agv:code", "api_name": "agv_code", "display_name": "AGV编码", "data_type": "DT_STRING"},
    {"rid": "prop:agv:name", "api_name": "agv_name", "display_name": "AGV名称", "data_type": "DT_STRING"},
    {"rid": "prop:agv:type", "api_name": "agv_type", "display_name": "AGV类型", "data_type": "DT_STRING"},
    {"rid": "prop:agv:battery", "api_name": "battery", "display_name": "电池电量%", "data_type": "DT_INTEGER"},
    {"rid": "prop:agv:position", "api_name": "current_position", "display_name": "当前位置", "data_type": "DT_STRING"},
    # TMS: Dispatch
    {"rid": "prop:dispatch:no", "api_name": "dispatch_no", "display_name": "派送单号", "data_type": "DT_STRING"},
    {"rid": "prop:dispatch:task_type", "api_name": "task_type", "display_name": "任务类型", "data_type": "DT_STRING"},
    {"rid": "prop:dispatch:priority", "api_name": "priority", "display_name": "优先级", "data_type": "DT_INTEGER"},
]

# ── APS/TMS ObjectTypes ─────────────────────────────────────────────────────────
APS_TMS_OBJECT_TYPES = [
    # APS
    {
        "rid": "obj:Machine",
        "api_name": "Machine",
        "display_name": "APS 设备/机台",
        "description": "APS 车间加工设备，包含 PCB 线和航空航天制造设备",
        "group": "scheduling",
        "system": "APS",
        "mcp_tool": "aps_list_machines",
        "mcp_detail_tool": "aps_get_machine",
        "properties": [
            {"rid": "prop:machine:code", "api_name": "machine_code", "display_name": "设备编码", "data_type": "DT_STRING"},
            {"rid": "prop:machine:name", "api_name": "machine_name", "display_name": "设备名称", "data_type": "DT_STRING"},
            {"rid": "prop:machine:type", "api_name": "machine_type", "display_name": "设备类型", "data_type": "DT_STRING"},
            {"rid": "sp:status", "api_name": "status", "display_name": "状态", "data_type": "DT_STRING"},
            {"rid": "prop:machine:zone", "api_name": "zone", "display_name": "生产区域", "data_type": "DT_STRING"},
        ],
    },
    {
        "rid": "obj:APSEmployee",
        "api_name": "APSEmployee",
        "display_name": "APS 员工/操作员",
        "description": "APS 操作员，通过 TMS 同步后可执行刀具管理任务",
        "group": "scheduling",
        "system": "APS",
        "mcp_tool": "aps_list_employees",
        "mcp_detail_tool": None,
        "properties": [
            {"rid": "prop:employee:code", "api_name": "employee_code", "display_name": "员工编码", "data_type": "DT_STRING"},
            {"rid": "prop:employee:name", "api_name": "name", "display_name": "姓名", "data_type": "DT_STRING"},
            {"rid": "prop:employee:skill", "api_name": "skill_level", "display_name": "技能等级", "data_type": "DT_STRING"},
            {"rid": "prop:employee:team", "api_name": "team", "display_name": "班组", "data_type": "DT_STRING"},
        ],
    },
    {
        "rid": "obj:APSProductionOrder",
        "api_name": "APSProductionOrder",
        "display_name": "APS 生产订单",
        "description": "APS 生产计划订单，包含 PCB 和航空航天制造订单",
        "group": "scheduling",
        "system": "APS",
        "mcp_tool": "aps_list_orders",
        "mcp_detail_tool": "aps_get_order",
        "properties": [
            {"rid": "prop:order:no", "api_name": "order_no", "display_name": "订单号", "data_type": "DT_STRING"},
            {"rid": "prop:order:product", "api_name": "product_name", "display_name": "产品名称", "data_type": "DT_STRING"},
            {"rid": "prop:order:qty", "api_name": "qty", "display_name": "数量", "data_type": "DT_INTEGER"},
            {"rid": "prop:order:priority", "api_name": "priority", "display_name": "优先级", "data_type": "DT_INTEGER"},
            {"rid": "sp:status", "api_name": "status", "display_name": "状态", "data_type": "DT_STRING"},
        ],
    },
    {
        "rid": "obj:Schedule",
        "api_name": "Schedule",
        "display_name": "APS 排程计划",
        "description": "APS 排程结果，将生产订单分解为设备级排程",
        "group": "scheduling",
        "system": "APS",
        "mcp_tool": "aps_list_schedules",
        "mcp_detail_tool": None,
        "properties": [
            {"rid": "prop:schedule:no", "api_name": "schedule_no", "display_name": "排程编号", "data_type": "DT_STRING"},
            {"rid": "prop:schedule:start", "api_name": "start_time", "display_name": "开始时间", "data_type": "DT_TIMESTAMP"},
            {"rid": "prop:schedule:end", "api_name": "end_time", "display_name": "结束时间", "data_type": "DT_TIMESTAMP"},
            {"rid": "sp:status", "api_name": "status", "display_name": "状态", "data_type": "DT_STRING"},
        ],
    },
    {
        "rid": "obj:APSOperation",
        "api_name": "APSOperation",
        "display_name": "APS 工序",
        "description": "APS 排程中的具体工序，对应工艺路线中的步骤",
        "group": "scheduling",
        "system": "APS",
        "mcp_tool": "aps_list_operations",
        "mcp_detail_tool": None,
        "properties": [
            {"rid": "prop:operation:name", "api_name": "operation_name", "display_name": "工序名称", "data_type": "DT_STRING"},
            {"rid": "prop:operation:craft", "api_name": "craft_code", "display_name": "工艺编码", "data_type": "DT_STRING"},
            {"rid": "prop:operation:duration", "api_name": "est_duration", "display_name": "预估工时", "data_type": "DT_INTEGER"},
            {"rid": "sp:status", "api_name": "status", "display_name": "状态", "data_type": "DT_STRING"},
        ],
    },
    # TMS
    {
        "rid": "obj:Tool",
        "api_name": "Tool",
        "display_name": "TMS 刀具",
        "description": "TMS 刀具全生命周期记录，包含磨损和使用统计",
        "group": "tooling",
        "system": "TMS",
        "mcp_tool": "tms_list_tools",
        "mcp_detail_tool": None,
        "properties": [
            {"rid": "prop:tool:serial", "api_name": "serial_number", "display_name": "序列号", "data_type": "DT_STRING"},
            {"rid": "prop:tool:name", "api_name": "name", "display_name": "刀具名称", "data_type": "DT_STRING"},
            {"rid": "prop:tool:type", "api_name": "tool_type", "display_name": "刀具类型", "data_type": "DT_STRING"},
            {"rid": "prop:tool:diameter", "api_name": "diameter_mm", "display_name": "直径(mm)", "data_type": "DT_DOUBLE"},
            {"rid": "prop:tool:blade_count", "api_name": "blade_count", "display_name": "刃数", "data_type": "DT_INTEGER"},
            {"rid": "sp:status", "api_name": "current_status", "display_name": "当前状态", "data_type": "DT_STRING"},
            {"rid": "prop:tool:usage", "api_name": "usage_count", "display_name": "使用次数", "data_type": "DT_INTEGER"},
            {"rid": "prop:tool:wear", "api_name": "wear_threshold_percent", "display_name": "磨损阈值%", "data_type": "DT_DOUBLE"},
        ],
    },
    {
        "rid": "obj:AGVVehicle",
        "api_name": "AGVVehicle",
        "display_name": "TMS AGV 车辆",
        "description": "TMS 自动导引运输车 (AGV)，负责刀具派送",
        "group": "tooling",
        "system": "TMS",
        "mcp_tool": "tms_list_agv_vehicles",
        "mcp_detail_tool": None,
        "properties": [
            {"rid": "prop:agv:code", "api_name": "agv_code", "display_name": "AGV编码", "data_type": "DT_STRING"},
            {"rid": "prop:agv:name", "api_name": "agv_name", "display_name": "AGV名称", "data_type": "DT_STRING"},
            {"rid": "prop:agv:type", "api_name": "agv_type", "display_name": "AGV类型", "data_type": "DT_STRING"},
            {"rid": "sp:status", "api_name": "status", "display_name": "状态", "data_type": "DT_STRING"},
            {"rid": "prop:agv:battery", "api_name": "battery", "display_name": "电池电量%", "data_type": "DT_INTEGER"},
            {"rid": "prop:agv:position", "api_name": "current_position", "display_name": "当前位置", "data_type": "DT_STRING"},
        ],
    },
    {
        "rid": "obj:ToolDispatch",
        "api_name": "ToolDispatch",
        "display_name": "TMS 刀具派送",
        "description": "TMS AGV 执行的刀具派送任务",
        "group": "tooling",
        "system": "TMS",
        "mcp_tool": "tms_list_dispatches",
        "mcp_detail_tool": None,
        "properties": [
            {"rid": "prop:dispatch:no", "api_name": "dispatch_no", "display_name": "派送单号", "data_type": "DT_STRING"},
            {"rid": "prop:dispatch:task_type", "api_name": "task_type", "display_name": "任务类型", "data_type": "DT_STRING"},
            {"rid": "prop:agv:code", "api_name": "agv_code", "display_name": "AGV编码", "data_type": "DT_STRING"},
            {"rid": "sp:status", "api_name": "status", "display_name": "状态", "data_type": "DT_STRING"},
            {"rid": "prop:dispatch:priority", "api_name": "priority", "display_name": "优先级", "data_type": "DT_INTEGER"},
        ],
    },
]

# ── APS/TMS LinkDefs ───────────────────────────────────────────────────────────
APS_TMS_LINK_TYPES = [
    {
        "rid": "link:ScheduleAssignedToMachine",
        "api_name": "ScheduleAssignedToMachine",
        "display_name": "排程分配设备",
        "description": "某排程计划分配到某设备上执行",
        "source_object_type_rid": "obj:Schedule",
        "target_object_type_rid": "obj:Machine",
        "cardinality": "N_TO_ONE",
        "system": "APS",
    },
    {
        "rid": "link:ScheduleContainsOperation",
        "api_name": "ScheduleContainsOperation",
        "display_name": "排程包含工序",
        "description": "某排程计划包含哪些工序，带顺序号",
        "source_object_type_rid": "obj:Schedule",
        "target_object_type_rid": "obj:APSOperation",
        "cardinality": "ONE_TO_N",
        "system": "APS",
    },
    {
        "rid": "link:OrderTriggersSchedule",
        "api_name": "OrderTriggersSchedule",
        "display_name": "订单触发排程",
        "description": "APS 生产订单触发生成排程计划",
        "source_object_type_rid": "obj:APSProductionOrder",
        "target_object_type_rid": "obj:Schedule",
        "cardinality": "ONE_TO_N",
        "system": "APS",
    },
    {
        "rid": "link:ToolInstalledOnMachine",
        "api_name": "ToolInstalledOnMachine",
        "display_name": "刀具安装于机台",
        "description": "某刀具当前安装在某机台",
        "source_object_type_rid": "obj:Tool",
        "target_object_type_rid": "obj:Machine",
        "cardinality": "N_TO_ONE",
        "system": "TMS",
    },
    {
        "rid": "link:VehiclePerformsDispatch",
        "api_name": "VehiclePerformsDispatch",
        "display_name": "AGV 执行派送",
        "description": "某 AGV 执行某派送任务",
        "source_object_type_rid": "obj:AGVVehicle",
        "target_object_type_rid": "obj:ToolDispatch",
        "cardinality": "ONE_TO_N",
        "system": "TMS",
    },
    {
        "rid": "link:DispatchDeliversTool",
        "api_name": "DispatchDeliversTool",
        "display_name": "派送运送刀具",
        "description": "某派送任务运送某刀具到机台",
        "source_object_type_rid": "obj:ToolDispatch",
        "target_object_type_rid": "obj:Tool",
        "cardinality": "ONE_TO_N",
        "system": "TMS",
    },
]

# ── APS/TMS ActionDefs ─────────────────────────────────────────────────────────
APS_TMS_ACTION_TYPES = [
    {
        "rid": "action:ListMachines",
        "api_name": "ListMachines",
        "display_name": "查询 APS 设备列表",
        "description": "列出所有 APS 设备/机台，含状态和区域信息",
        "mcp_tool": "aps_list_machines",
        "target_object_type_rid": "obj:Machine",
        "system": "APS",
    },
    {
        "rid": "action:ListEmployees",
        "api_name": "ListEmployees",
        "display_name": "查询 APS 员工列表",
        "description": "列出所有 APS 员工/操作员",
        "mcp_tool": "aps_list_employees",
        "target_object_type_rid": "obj:APSEmployee",
        "system": "APS",
    },
    {
        "rid": "action:ListOrders",
        "api_name": "ListOrders",
        "display_name": "查询 APS 生产订单",
        "description": "列出 APS 生产订单，可按状态/优先级过滤",
        "mcp_tool": "aps_list_orders",
        "target_object_type_rid": "obj:APSProductionOrder",
        "system": "APS",
    },
    {
        "rid": "action:GetSchedule",
        "api_name": "GetSchedule",
        "display_name": "获取 APS 排程",
        "description": "获取 APS 排程计划，含甘特图数据",
        "mcp_tool": "aps_list_schedules",
        "target_object_type_rid": "obj:Schedule",
        "system": "APS",
    },
    {
        "rid": "action:ListOperations",
        "api_name": "ListOperations",
        "display_name": "查询 APS 工序列表",
        "description": "列出 APS 工序，可按机台或排程过滤",
        "mcp_tool": "aps_list_operations",
        "target_object_type_rid": "obj:APSOperation",
        "system": "APS",
    },
    {
        "rid": "action:ListTools",
        "api_name": "ListTools",
        "display_name": "查询 TMS 刀具列表",
        "description": "列出所有 TMS 刀具，含磨损和使用统计",
        "mcp_tool": "tms_list_tools",
        "target_object_type_rid": "obj:Tool",
        "system": "TMS",
    },
    {
        "rid": "action:ListAGVVehicles",
        "api_name": "ListAGVVehicles",
        "display_name": "查询 AGV 车辆",
        "description": "列出所有 AGV 车辆状态，含电量和位置",
        "mcp_tool": "tms_list_agv_vehicles",
        "target_object_type_rid": "obj:AGVVehicle",
        "system": "TMS",
    },
    {
        "rid": "action:ListDispatches",
        "api_name": "ListDispatches",
        "display_name": "查询 AGV 派送任务",
        "description": "列出 AGV 刀具派送任务，含状态和路径",
        "mcp_tool": "tms_list_dispatches",
        "target_object_type_rid": "obj:ToolDispatch",
        "system": "TMS",
    },
    {
        "rid": "action:GetTMSDashboard",
        "api_name": "GetTMSDashboard",
        "display_name": "获取 TMS 仪表盘",
        "description": "获取 TMS 仪表盘汇总，含刀具/AGV/派送统计",
        "mcp_tool": "tms_get_dashboard",
        "target_object_type_rid": None,
        "system": "TMS",
    },
]


def run_query(cypher, params=None):
    with get_driver().session() as session:
        result = session.run(cypher, params or {})
        return list(result)


def seed_property_types():
    print(f"Seeding {len(APS_TMS_PROPERTY_TYPES)} APS/TMS property types...")
    for pt in APS_TMS_PROPERTY_TYPES:
        cypher = """
        MERGE (p:PropertyTypeDefinition {rid: $rid})
        SET p.api_name = $api_name,
            p.display_name = $display_name,
            p.data_type = $data_type,
            p.description = $rid,
            p.category = 'SHARED_PROPERTY_TYPE'
        RETURN p.rid as rid
        """
        run_query(cypher, pt)
    print("  Done.")


def seed_object_types():
    print(f"Seeding {len(APS_TMS_OBJECT_TYPES)} APS/TMS object types...")
    for obj in APS_TMS_OBJECT_TYPES:
        cypher = """
        MERGE (o:ObjectTypeDefinition {rid: $rid})
        SET o.api_name = $api_name,
            o.display_name = $display_name,
            o.description = $description,
            o.group = $group,
            o.system = $system,
            o.mcp_tool = $mcp_tool,
            o.mcp_detail_tool = $mcp_detail_tool
        RETURN o.rid as rid
        """
        run_query(cypher, {
            "rid": obj["rid"],
            "api_name": obj["api_name"],
            "display_name": obj["display_name"],
            "description": obj["description"],
            "group": obj["group"],
            "system": obj["system"],
            "mcp_tool": obj["mcp_tool"],
            "mcp_detail_tool": obj.get("mcp_detail_tool"),
        })

        # Add properties
        for prop in obj.get("properties", []):
            pc = """
            MATCH (o:ObjectTypeDefinition {rid: $obj_rid})
            MERGE (p:PropertyTypeDefinition {rid: $rid})
            ON CREATE SET p.api_name = $api_name, p.display_name = $display_name,
                          p.data_type = $data_type, p.category = 'SHARED_PROPERTY_TYPE'
            MERGE (o)-[:has_property]->(p)
            """
            run_query(pc, {
                "obj_rid": obj["rid"],
                "rid": prop["rid"],
                "api_name": prop["api_name"],
                "display_name": prop["display_name"],
                "data_type": prop["data_type"],
            })
    print("  Done.")


def seed_link_types():
    print(f"Seeding {len(APS_TMS_LINK_TYPES)} APS/TMS link types...")
    for link in APS_TMS_LINK_TYPES:
        cypher = """
        MERGE (l:LinkTypeDefinition {rid: $rid})
        SET l.api_name = $api_name,
            l.display_name = $display_name,
            l.description = $description,
            l.source_object_type_rid = $source_rid,
            l.target_object_type_rid = $target_rid,
            l.cardinality = $cardinality,
            l.system = $system
        """
        run_query(cypher, {
            "rid": link["rid"],
            "api_name": link["api_name"],
            "display_name": link["display_name"],
            "description": link["description"],
            "source_rid": link["source_object_type_rid"],
            "target_rid": link["target_object_type_rid"],
            "cardinality": link["cardinality"],
            "system": link["system"],
        })
    print("  Done.")


def seed_action_types():
    print(f"Seeding {len(APS_TMS_ACTION_TYPES)} APS/TMS action types...")
    for action in APS_TMS_ACTION_TYPES:
        cypher = """
        MERGE (a:ActionTypeDefinition {rid: $rid})
        SET a.api_name = $api_name,
            a.display_name = $display_name,
            a.description = $description,
            a.mcp_tool = $mcp_tool,
            a.target_object_type_rid = $target_rid,
            a.system = $system
        """
        run_query(cypher, {
            "rid": action["rid"],
            "api_name": action["api_name"],
            "display_name": action["display_name"],
            "description": action["description"],
            "mcp_tool": action["mcp_tool"],
            "target_rid": action.get("target_object_type_rid"),
            "system": action["system"],
        })
    print("  Done.")


def main():
    print("=== Seeding APS/TMS into Neo4j ===")
    print(f"URI: {NEO4J_URI}")

    # Check connectivity
    try:
        with get_driver().session() as session:
            result = session.run("RETURN 1 as n")
            print(f"Neo4j connection: OK")
    except Exception as e:
        print(f"Neo4j connection failed: {e}")
        return

    seed_property_types()
    seed_object_types()
    seed_link_types()
    seed_action_types()

    # Verify
    result = run_query("MATCH (o:ObjectTypeDefinition) WHERE o.system IN ['APS','TMS'] RETURN count(o) as cnt")
    print(f"\nTotal APS/TMS ObjectTypes in Neo4j: {result[0]['cnt']}")

    result2 = run_query("MATCH (l:LinkTypeDefinition) WHERE l.system IN ['APS','TMS'] RETURN count(l) as cnt")
    print(f"Total APS/TMS LinkTypes in Neo4j: {result2[0]['cnt']}")

    result3 = run_query("MATCH (a:ActionTypeDefinition) WHERE a.system IN ['APS','TMS'] RETURN count(a) as cnt")
    print(f"Total APS/TMS ActionTypes in Neo4j: {result3[0]['cnt']}")

    driver.close()
    print("\nDone!")


if __name__ == "__main__":
    main()
