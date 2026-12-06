#!/usr/bin/env python3
"""Check token_counter.py's price table (RATES) against Claude Code's own cost figures.

Claude Code writes its running totals to a session's log when a run ends: per model, the token counts and the
cost in USD it computed at list price. This script takes the last such row of every session log on this
machine, prices the same token counts with token_counter.list_usd, and reports the largest difference per model.

  python3 prices.py        writes prices.json
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "skill", "token-budget-runner", "scripts"))
import token_counter as tc  # noqa: E402


def last_usage(path):
    last = None
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if "modelUsage" not in line:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            mu = d.get("modelUsage") or (d.get("costState") or {}).get("modelUsage") or (d.get("state") or {}).get("modelUsage")
            if isinstance(mu, dict) and mu:
                last = mu
    return last


def main():
    per = {}
    for path in glob.glob(os.path.join(tc.default_claude_dir(), "projects", "*", "*.jsonl")):
        for model, u in (last_usage(path) or {}).items():
            if not u.get("costUSD"):
                continue
            w5, w1 = u.get("cacheCreationEphemeral5mInputTokens"), u.get("cacheCreationEphemeral1hInputTokens")
            cw = int(u.get("cacheCreationInputTokens") or 0)
            if w5 is None and w1 is None:
                w5, w1 = cw, 0
            v = [int(u.get("inputTokens") or 0), cw, int(u.get("cacheReadInputTokens") or 0), int(u.get("outputTokens") or 0),
                 int(w5 or 0), int(w1 or 0)]
            mine = tc.list_usd(v, model)
            row = per.setdefault(model, {"sessions": 0, "claude_code_usd": 0.0, "table_usd": 0.0, "largest_difference_usd": 0.0,
                                         "with_cache_reads": 0, "with_5m_writes": 0, "with_1h_writes": 0, "priced": mine is not None})
            row["sessions"] += 1
            row["claude_code_usd"] += float(u["costUSD"])
            row["with_cache_reads"] += 1 if v[2] else 0
            row["with_5m_writes"] += 1 if v[4] else 0
            row["with_1h_writes"] += 1 if v[5] else 0
            if mine is not None:
                row["table_usd"] += mine
                row["largest_difference_usd"] = max(row["largest_difference_usd"], abs(mine - float(u["costUSD"])))
    for row in per.values():
        for k in ("claude_code_usd", "table_usd"):
            row[k] = round(row[k], 6)
        row["largest_difference_usd"] = float("%.2g" % row["largest_difference_usd"])
    out = {"table": [{"model_prefix": p, "cache_read_weight": r, "usd_per_million_input": usd} for p, r, usd in tc.RATES],
           "other_weights": {"cache_write_5m": 1.25, "cache_write_1h": 2.0, "output": 5.0}, "checked": per}
    with open(os.path.join(HERE, "prices.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, sort_keys=True)
    for model, row in sorted(per.items()):
        print("%-20s %4d sessions  Claude Code $%.4f  table $%.4f  largest difference $%.2g  (cache reads in %d, 5m writes in %d, 1h writes in %d)" % (
            model, row["sessions"], row["claude_code_usd"], row["table_usd"], row["largest_difference_usd"],
            row["with_cache_reads"], row["with_5m_writes"], row["with_1h_writes"]))


if __name__ == "__main__":
    main()
