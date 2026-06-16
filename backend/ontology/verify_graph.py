import json, sys, urllib.request

resp = urllib.request.urlopen("http://localhost:8082/ontology/graph", timeout=5)
d = json.loads(resp.read())

nodes = d.get("nodes", [])
edges = d.get("edges", [])
aps_tms_ids = {"Machine", "Employee", "Order", "Schedule", "Operation", "Tool", "AGV", "Dispatch"}

aps_nodes = [n for n in nodes if any(x in n["id"] for x in aps_tms_ids)]
aps_edges = [e for e in edges if any(x in e["source"]+e["target"] for x in aps_tms_ids)]

print(f"Total nodes: {len(nodes)}, Total edges: {len(edges)}")
print(f"APS/TMS nodes: {len(aps_nodes)}")
print(f"APS/TMS edges: {len(aps_edges)}")
print()
print("=== APS/TMS Nodes ===")
for n in aps_nodes:
    print(f"  {n['id']} ({n['data'].get('nodeType','?')}) fill={n['fill']}")
print()
print("=== APS/TMS Edges ===")
for e in aps_edges:
    print(f"  {e['source']} --[{e['label']}]--> {e['target']}")
