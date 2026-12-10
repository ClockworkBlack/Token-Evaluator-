import json, os
HERE = os.path.dirname(os.path.abspath(__file__))
q = json.load(open(os.path.join(HERE, 'out', 'quarantine.json')))
by = {}
for k, v in q.items():
    by.setdefault(v, []).append(k)
for rule in sorted(by):
    keys = sorted(by[rule], key=lambda k: (k.split(':')[0], int(k.split(':')[1])))
    print(rule, len(keys))
    for k in keys[:8]:
        f, ln = k.split(':')
        lines = open(os.path.join(HERE, 'exports', f), 'rb').read().decode('utf-8').split('\n')
        print('   ', k, repr(lines[int(ln) - 1])[:90])
