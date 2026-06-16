with open('/home/ubuntu/ontology/api.py', 'r') as f:
    content = f.read()

# Fix: APS_TMS_MCP_URL calls should use client.post, not client.get
lines = content.split('\n')
fixed = []
count = 0
for line in lines:
    if 'config.APS_TMS_MCP_URL' in line and 'client.get' in line:
        line = line.replace('client.get', 'client.post')
        count += 1
    fixed.append(line)

with open('/home/ubuntu/ontology/api.py', 'w') as f:
    f.write('\n'.join(fixed))

print(f'Fixed {count} lines to use POST')
