"""
Fix APS/TMS graph: Create actual Neo4j relationships between ObjectTypes,
and remove standalone LinkTypeDefinition/ActionTypeDefinition nodes from visualization.
Run on server 43: python3 fix_aps_tms_graph.py
"""
from neo4j import GraphDatabase

uri = 'bolt://localhost:7687'
auth = ('neo4j', 'ontology_pass_2026')

# Relationships to create between APS/TMS ObjectTypes
APS_TMS_RELATIONSHIPS = [
    # APS: Schedule -> Machine
    ("obj:Schedule", "SCHEDULE_ASSIGNED_TO", "obj:Machine"),
    # APS: Schedule -> APSOperation
    ("obj:Schedule", "SCHEDULE_CONTAINS", "obj:APSOperation"),
    # APS: APSProductionOrder -> Schedule
    ("obj:APSProductionOrder", "ORDER_TRIGGERS", "obj:Schedule"),
    # APS: APSProductionOrder -> Machine (direct)
    ("obj:APSProductionOrder", "REQUIRES_MACHINE", "obj:Machine"),
    # TMS: Tool -> Machine (tool installed on)
    ("obj:Tool", "TOOL_INSTALLED_ON", "obj:Machine"),
    # TMS: AGVVehicle -> ToolDispatch
    ("obj:AGVVehicle", "VEHICLE_PERFORMS", "obj:ToolDispatch"),
    # TMS: ToolDispatch -> Tool
    ("obj:ToolDispatch", "DISPATCH_DELIVERS", "obj:Tool"),
    # TMS: ToolDispatch -> Machine (delivered to)
    ("obj:ToolDispatch", "DISPATCH_TARGETS_MACHINE", "obj:Machine"),
]

# Also create cross-system links
CROSS_SYSTEM_RELATIONSHIPS = [
    # APS: APSProductionOrder uses Tool via schedule
    ("obj:APSProductionOrder", "ORDER_ASSIGNS_TOOL", "obj:Tool"),
    # APS: APSOperation references AGV dispatch
    ("obj:APSOperation", "OPERATION_SCHEDULES_DISPATCH", "obj:ToolDispatch"),
]


def run_query(driver, cypher, params=None):
    with driver.session() as s:
        result = s.run(cypher, params or {})
        return list(result)


def main():
    driver = GraphDatabase.driver(uri, auth=auth)
    print("=== Fixing APS/TMS graph ===")

    # Step 1: Create actual relationships between ObjectTypes
    all_rels = APS_TMS_RELATIONSHIPS + CROSS_SYSTEM_RELATIONSHIPS
    print(f"\n1. Creating {len(all_rels)} relationships...")
    for src, rel, tgt in all_rels:
        cypher = f"""
            MATCH (a:ObjectTypeDefinition {{rid: $src}})
            MATCH (b:ObjectTypeDefinition {{rid: $tgt}})
            MERGE (a)-[r:{rel}]->(b)
            RETURN a.rid as from_, type(r) as rel, b.rid as to_
        """
        result = run_query(driver, cypher, {"src": src, "tgt": tgt})
        if result:
            print(f"  {result[0]['from_']} --[{result[0]['rel']}]--> {result[0]['to_']}")
        else:
            print(f"  SKIP (node not found): {src} --{rel}--> {tgt}")

    # Step 2: Remove ObjectType/LinkType/ActionType labels from LinkTypeDefinition/ActionTypeDefinition
    # (so they don't show as separate nodes in the graph)
    print("\n2. Removing duplicate labels from definition nodes...")
    result = run_query(driver, """
        MATCH (n:LinkTypeDefinition)
        WHERE n:LinkType
        REMOVE n:LinkType
        RETURN count(n) as cnt
    """)
    print(f"  Removed LinkType label from {result[0]['cnt']} nodes")

    result2 = run_query(driver, """
        MATCH (n:ActionTypeDefinition)
        WHERE n:ActionType
        REMOVE n:ActionType
        RETURN count(n) as cnt
    """)
    print(f"  Removed ActionType label from {result2[0]['cnt']} nodes")

    # Step 3: Also make sure all ObjectType definitions have ObjectType label
    print("\n3. Ensuring ObjectType label on all ObjectTypeDefinition nodes...")
    result3 = run_query(driver, """
        MATCH (n:ObjectTypeDefinition)
        WHERE NOT n:ObjectType
        SET n:ObjectType
        RETURN count(n) as cnt
    """)
    print(f"  Added ObjectType label to {result3[0]['cnt']} nodes")

    # Verify edges
    print("\n4. Verifying APS/TMS ObjectType -> ObjectType edges...")
    result4 = run_query(driver, """
        MATCH (a:ObjectType)-[r]->(b:ObjectType)
        RETURN startNode(r).rid as src, type(r) as rel, endNode(r).rid as tgt
        LIMIT 30
    """)
    print(f"  Found {len(list(result4))} edges (should be > 0)")
    for row in result4:
        print(f"  {row['src']} --[{row['rel']}]--> {row['tgt']}")

    driver.close()
    print("\nDone!")


if __name__ == "__main__":
    main()
