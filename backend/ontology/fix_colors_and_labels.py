from neo4j import GraphDatabase

uri = 'bolt://localhost:7687'
auth = ('neo4j', 'ontology_pass_2026')

driver = GraphDatabase.driver(uri, auth=auth)

with driver.session() as s:
    # Add group_name for APS (scheduling)
    r1 = s.run("""
        MATCH (n:ObjectTypeDefinition)
        WHERE n.system = 'APS'
        SET n.group_name = 'scheduling'
        RETURN count(n) as cnt
    """)
    for row in r1:
        print(f"APS group_name=scheduling: {row['cnt']} nodes")

    # Add group_name for TMS (tooling)
    r2 = s.run("""
        MATCH (n:ObjectTypeDefinition)
        WHERE n.system = 'TMS'
        SET n.group_name = 'tooling'
        RETURN count(n) as cnt
    """)
    for row in r2:
        print(f"TMS group_name=tooling: {row['cnt']} nodes")

    # Restore ActionType label on ActionTypeDefinition nodes
    r3 = s.run("""
        MATCH (n:ActionTypeDefinition)
        WHERE n.system IN ['APS', 'TMS']
        SET n:ActionType
        RETURN count(n) as cnt
    """)
    for row in r3:
        print(f"ActionType labels restored: {row['cnt']} nodes")

    # Restore LinkType label on LinkTypeDefinition nodes
    r4 = s.run("""
        MATCH (n:LinkTypeDefinition)
        WHERE n.system IN ['APS', 'TMS']
        SET n:LinkType
        RETURN count(n) as cnt
    """)
    for row in r4:
        print(f"LinkType labels restored: {row['cnt']} nodes")

    # Verify ActionTypes
    r5 = s.run("""
        MATCH (n:ActionType)
        WHERE n.system IN ['APS', 'TMS']
        RETURN n.rid as rid, n.display_name as name
    """)
    print("\nAPS/TMS ActionTypes:")
    for row in r5:
        print(f"  {row['rid']} - {row['name']}")

    # Check Machine color info
    r6 = s.run("""
        MATCH (n:ObjectTypeDefinition {rid: 'obj:Machine'})
        RETURN n.group_name as gn, n.group as g
    """)
    for row in r6:
        print(f"\nMachine group_name={row['gn']}, group={row['g']}")

driver.close()
print("\nDone!")
