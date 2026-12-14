import json
for i in range(1, 7):
    d = json.load(open(f'p1/level{i}.json'))
    print('p1', i, 'n=', d['n'], 'bits=', d['bits'], 'target=', d['target'])
for i in range(1, 7):
    d = json.load(open(f'p2/level{i}.json'))
    print('p2', i, d['width'], d['height'], len(d['rects']), d['rects'])
for i in range(1, 7):
    d = json.load(open(f'p3/level{i}.json'))
    print('p3', i, d)
for i in range(1, 7):
    d = json.load(open(f'p4/level{i}.json'))
    g = d['grid']
    print('p4', i, d['n'], sum(1 for r in g for v in r if v == 0), 'empty of', d['n'] ** 2)
