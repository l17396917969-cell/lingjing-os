from neo4j import GraphDatabase

uri = 'bolt://localhost:7687'
auth = ('neo4j', 'ontology_pass_2026')

with GraphDatabase.driver(uri, auth=auth).session() as s:
    # Check existing edges between ObjectType nodes
    r = s.run('''
    MATCH (a)-[r]->(b)
    WHERE a:ObjectType AND b:ObjectType
    RETURN startNode(r).rid as src, type(r) as rel, endNode(r).rid as tgt
    LIMIT 20
    ''')
    print('=== Existing ObjectType -> ObjectType edges ===')
    for row in r:
        print(f"  {row['src']} --[{row['rel']}]--> {row['tgt']}")

    # Check what relationships the ObjectTypeDefinition nodes have
    r2 = s.run('''
    MATCH (n:ObjectTypeDefinition)-[r]->(m)
    RETURN n.rid as frm, type(r) as rel, m.rid as to_, labels(m) as labs
    LIMIT 10
    ''')
    print()
    print('=== ObjectTypeDefinition outgoing rels ===')
    for row in r2:
        print(f"  {row['frm']} --[{row['rel']}]--> {row['to_']} labels={row['labs']}")

    # Count total edges in graph
    r3 = s.run('''
    MATCH ()-[r]->()
    RETURN count(r) as cnt
    ''')
    for row in r3:
        print(f"\nTotal Neo4j relationships: {row['cnt']}")
