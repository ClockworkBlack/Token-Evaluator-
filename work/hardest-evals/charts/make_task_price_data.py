#!/usr/bin/env python3
"""Adds task_price (MEASURED $ per 1M tokens per task per model) and list_price to page_data.json,
then rebuilds failures-and-prices.html. Run from the repo root."""
import json, glob, os, re, collections
P = 'work/hardest-evals/probes'
C = 'work/hardest-evals/charts/'
acc = collections.defaultdict(lambda: [0.0, 0, 0, 0, 0])  # cost, all tokens, output tokens, calls, fails
KEYS = ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens', 'output_tokens')
def add(task, model, cost, u, ok):
    if cost is None or not u or not u.get('output_tokens'):
        return
    a = acc[(task, model)]
    a[0] += cost; a[1] += sum((u.get(k) or 0) for k in KEYS); a[2] += u['output_tokens']; a[3] += 1; a[4] += 0 if ok else 1
for g in glob.glob(P + '/**/grade.txt', recursive=True):
    d = os.path.dirname(g)
    m = re.match(r'tier4-claude-(haiku|sonnet|opus|fable)-', os.path.basename(d))
    mt = re.search(r'^TASKS (\{.*\})', open(g).read(), re.M)
    if not m or not mt:
        continue
    for tid, sc in json.loads(mt.group(1)).items():
        cf = os.path.join(d, 'calls', tid + '.json')
        if os.path.exists(cf):
            c = json.load(open(cf))
            add(tid.split('-')[0].upper(), m.group(1), c.get('cost_usd'), c.get('usage'), sc >= 1)
for s, name in (('tier1', 'EASY tier 1'), ('tier2', 'EASY tier 2')):
    for l in open('tests/eval-mass/%s/runs.jsonl' % s):
        r = json.loads(l)
        if r['model'] in ('claude-haiku-5-5', 'claude-sonnet-5-5', 'claude-opus-5-5', 'claude-fable-5-2'):
            add(name, r['model'].split('-')[1], r['cost_usd'], r['usage'], r['pass'] == r['total'])
for f in glob.glob(P + '/p3-tools-*/runs.jsonl'):
    for l in open(f):
        r = json.loads(l)
        add('TOOLS suite', r['model'].split('-')[1], r['cost_usd'], r['usage'], r['pass'] == r['total'])
rows = [{'task': t, 'model': m, 'per_all': round(a[0] / a[1] * 1e6, 3), 'per_out': round(a[0] / a[2] * 1e6, 2),
         'calls': a[3], 'fails': a[4], 'cost': round(a[0], 2), 'all_tokens': a[1], 'out_tokens': a[2]} for (t, m), a in acc.items()]
lp = {'haiku': {'input': 0.1, 'cache write (5 min)': 0.125, 'cache read': 0.01, 'output': 0.5},
      'sonnet': {'input': 2, 'cache write (5 min)': 2.5, 'cache read': 0.1, 'output': 10},
      'opus': {'input': 4, 'cache write (5 min)': 5, 'cache read': 0.2, 'output': 20},
      'fable': {'input': 8, 'cache write (5 min)': 10, 'cache read': 0.2, 'output': 40}}  # models.json price_per_mtok
pd = json.load(open(C + 'page_data.json')); pd['task_price'] = rows; pd['list_price'] = lp
json.dump(pd, open(C + 'page_data.json', 'w'))
open(C + 'failures-and-prices.html', 'w').write(open(C + 'failures_template.html').read().replace('__DATA__', json.dumps(pd)))
print(len(rows), 'rows')
