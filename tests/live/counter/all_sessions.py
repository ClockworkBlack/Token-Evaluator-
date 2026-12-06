#!/usr/bin/env python3
"""The counter against Claude Code's own totals, for every finished session on this machine.

When a run ends, Claude Code writes its running totals per model to the session log. They come from the API
responses it received, not from the log rows, so they are an independent figure. For every session log that has
one, this script compares it with what token_counter.py adds up from the request rows of that session
(subagent files included), model by model, on all four token columns:

  exact       the request rows alone equal Claude Code's totals
  short       the rows fall short: Claude Code made requests it did not log as rows (compaction, side requests);
              the counter adds the difference from the totals and marks it "unlogged"
  over        the rows exceed Claude Code's totals. That would be double counting, i.e. a counter bug.
  skipped     forked sessions: their totals include the parent's requests, so there is nothing clean to compare

  python3 all_sessions.py        writes all_sessions.json
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "skill", "token-budget-runner", "scripts"))
sys.path.insert(0, os.path.join(HERE, "..", "limits"))
import token_counter as tc  # noqa: E402
from prices import last_usage  # noqa: E402

KEYS = ("inputTokens", "cacheCreationInputTokens", "cacheReadInputTokens", "outputTokens")


def main():
    stats = tc.new_stats()
    recs = list(tc.read_claude(os.path.join(tc.default_claude_dir(), "projects"), stats).values())
    by = {}
    for r in recs:
        by.setdefault(r["session"], []).append(r)
    out = {"exact": 0, "short": 0, "over": 0, "skipped_forks": 0, "requests": 0, "subagent_requests": 0, "tokens": 0,
           "sessions_with_subagents": 0, "models": {}, "short_sessions": [], "over_sessions": []}
    for path in sorted(glob.glob(os.path.join(tc.default_claude_dir(), "projects", "*", "*.jsonl"))):
        usage = last_usage(path)
        if not usage:
            continue
        sid = os.path.basename(path)[:-len(".jsonl")]
        mine = by.get(sid, [])
        if any(r.get("copied") for r in recs if r["session"] == sid) or any(
                '"requestSessionId"' in line and sid not in line.split('"requestSessionId"')[1][:60]
                for line in open(path, encoding="utf-8", errors="replace")):
            out["skipped_forks"] += 1
            continue
        rows = [r for r in mine if not r.get("unlogged")]
        verdict, detail = "exact", {}
        for model in sorted(set(list(usage) + [r["model"] for r in rows])):
            theirs = [int((usage.get(model) or {}).get(k) or 0) for k in KEYS]
            ours = [sum(r["v"][i] for r in rows if r["model"] == model) for i in range(4)]
            if ours != theirs:
                detail[model] = {"claude_code": theirs, "request_rows": ours}
                if any(o > t for o, t in zip(ours, theirs)):
                    verdict = "over"
                elif verdict != "over":
                    verdict = "short"
            out["models"][model] = out["models"].get(model, 0) + 1
        out[verdict] += 1
        out["requests"] += len(rows)
        subs = sum(1 for r in rows if r.get("subagent"))
        out["subagent_requests"] += subs
        out["sessions_with_subagents"] += 1 if subs else 0
        out["tokens"] += sum(sum(r["v"][:4]) for r in rows)
        if verdict != "exact":
            full = [sum(r["v"][i] for r in mine) for i in range(4)]
            total = [sum(int((u or {}).get(k) or 0) for u in usage.values()) for k in KEYS]
            out[verdict + "_sessions"].append({"session": sid, "difference": detail, "unlogged_rows_added": sum(
                1 for r in mine if r.get("unlogged")), "counter_total_after_adding": full, "claude_code_total": total,
                "equal_after_adding": full == total})
    out["sessions_compared"] = out["exact"] + out["short"] + out["over"]
    with open(os.path.join(HERE, "all_sessions.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    print("%d sessions compared (%d requests, %d from subagents in %d sessions, %s tokens): %d exact, %d short, %d over; "
          "%d forked sessions skipped" % (out["sessions_compared"], out["requests"], out["subagent_requests"],
                                          out["sessions_with_subagents"], format(out["tokens"], ","), out["exact"],
                                          out["short"], out["over"], out["skipped_forks"]))
    for s in out["short_sessions"] + out["over_sessions"]:
        print("  %s: rows differ %s; unlogged rows added %d; equal after adding: %s" % (
            s["session"], json.dumps(s["difference"])[:260], s["unlogged_rows_added"], s["equal_after_adding"]))


if __name__ == "__main__":
    main()
