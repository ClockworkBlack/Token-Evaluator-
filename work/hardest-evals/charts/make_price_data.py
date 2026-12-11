#!/usr/bin/env python3
"""Average price per output token, per model and effort (MEASURED, list-price dollars).
Sources: tests/eval-mass (tier1 + tier2, all four current models x five efforts) and every tier4 ladder call with a
recorded cost (probes/chain, chain2, shared). Price = sum(cost_usd) / sum(output_tokens), in $ per 1M output tokens;
cost_usd is the whole call (prompt, cache and output), so this is the all-in price of a generated token.
low/high = the cheapest and dearest single call."""
import glob, json, os
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
MODELS = ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5-2"]
EFF = ["low", "medium", "high", "xhigh", "max"]
calls = {}
def add(m, e, cost, out):
    if m in MODELS and e in EFF and cost and out:
        calls.setdefault((m, e), []).append((float(cost), int(out)))
for s in ("tier1", "tier2"):
    for l in open(os.path.join(ROOT, "tests", "eval-mass", s, "runs.jsonl")):
        if l.strip():
            r = json.loads(l); add(r["model"], r["effort"], r.get("cost_usd"), (r.get("usage") or {}).get("output_tokens"))
for p in glob.glob(os.path.join(ROOT, "work/hardest-evals/probes/*/*/*/answers/*/calls/*.json")) + \
         glob.glob(os.path.join(ROOT, "work/hardest-evals/probes/*/*/answers/*/calls/*.json")):
    c = json.load(open(p)); run = p.split("/answers/")[1].split("/")[0]      # tier4-claude-opus-5-5-high-1
    m, e = run[len("tier4-"):].rsplit("-", 2)[0], run.rsplit("-", 2)[1]
    add(c.get("actual_model") or m, e, c.get("cost_usd"), (c.get("usage") or {}).get("output_tokens"))
items = []
for m in MODELS:
    for e in EFF:
        v = calls.get((m, e))
        if not v: continue
        per = [c / o * 1e6 for c, o in v]
        avg = sum(c for c, _ in v) / sum(o for _, o in v) * 1e6
        items.append({"model": m, "effort": e, "value": round(avg, 2), "low": round(min(per), 2), "high": round(max(per), 2), "n": len(v)})
        print("%-18s %-7s n=%3d  $%6.2f per 1M output tokens (single calls %.2f to %.2f)" % (m, e, len(v), avg, min(per), max(per)))
json.dump({"unit": "$ per 1M output tokens", "items": items, "title": "Average price per output token, by model and effort",
           "takeaway": "MEASURED, list prices: total call cost (prompt, cache and output) divided by output tokens, pooled over every call with a recorded cost (easy tasks and ladder tasks); n per setting is in the table."},
          open(os.path.join(HERE, "price_per_token.json"), "w"), indent=1)
