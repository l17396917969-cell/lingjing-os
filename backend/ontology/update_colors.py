with open('/home/ubuntu/ontology/api.py', 'r') as f:
    content = f.read()

old = '''NODE_GROUP_COLORS = {
    "supply_chain": "#22c55e",
    "production": "#3b82f6",
    "default": "#6b7280",
}'''

new = '''NODE_GROUP_COLORS = {
    "supply_chain": "#22c55e",
    "production": "#3b82f6",
    "scheduling": "#3b82f6",   # APS - 高级计划排程 (蓝色)
    "tooling": "#8b5cf6",       # TMS - 刀具管理 (紫色)
    "default": "#6b7280",
}'''

if old in content:
    content = content.replace(old, new)
    print('Updated NODE_GROUP_COLORS')
else:
    print('Pattern not found!')

with open('/home/ubuntu/ontology/api.py', 'w') as f:
    f.write(content)
