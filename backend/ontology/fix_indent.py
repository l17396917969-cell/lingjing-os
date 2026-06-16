with open('/home/ubuntu/ontology/api.py', 'r') as f:
    content = f.read()

# Fix: import config is at wrong indentation (should be indented inside function)
content = content.replace('\nimport config\n', '\n    import config\n')

with open('/home/ubuntu/ontology/api.py', 'w') as f:
    f.write(content)

print('Fixed import config indentation')
