import json
for p in ['p1','p2','p4']:
    for k in range(1,7):
        d=json.load(open(f'{p}/level{k}.json'))
        if p=='p1': print(p,k,d['n'],d['bits'])
        if p=='p2': print(p,k,d['width'],d['height'],len(d['rects']))
        if p=='p4': print(p,k,d['n'],sum(r.count(0) for r in d['grid']))
