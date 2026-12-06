#!/usr/bin/env python3
"""How much local usage one percent of the plan's weekly window was, measured.

Every harness run logs the plan reading Claude Code reports at the start of a response (plan_readings.jsonl,
whole percents). A tick is the moment the reading goes up by one. For each pair of consecutive ticks this
script adds up, from this machine's Claude Code logs, every request that finished between them: tokens,
weighted tokens and list-price dollars, per model.

Each tick is known only to within the gap between the last reading at the old value and the first at the new
one, so every figure is given as a range: requests certainly inside the interval, and requests possibly inside.

  python3 per_percent.py        writes per_percent.json
"""
import json
import os
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "skill", "token-budget-runner", "scripts"))
import token_counter as tc  # noqa: E402

WINDOW = "seven_day"


def ts(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def ticks():
    """[(level reached, last reading below it, first reading at it)], in order."""
    rows = [json.loads(x) for x in open(os.path.join(HERE, "plan_readings.jsonl"), encoding="utf-8")]
    seen = sorted((ts(r["ts"]), r["windows"][WINDOW]) for r in rows if (r.get("windows") or {}).get(WINDOW) is not None)
    levels = sorted(set(v for _t, v in seen))
    out = []
    for lo, hi in zip(levels, levels[1:]):
        out.append((hi, max(t for t, v in seen if v == lo), min(t for t, v in seen if v == hi)))
    return out, len(seen)


def open_compactions():
    """[(time, tokens read at least, session)] of compaction requests that no Claude Code total covers yet.

    Claude Code does not log the request that compacts a conversation as a row. The counter adds it from the
    totals written when a run ends; for a session still running there is no such total, so the request is
    missing from the local figures."""
    import glob
    out = []
    for path in glob.glob(os.path.join(tc.default_claude_dir(), "projects", "*", "*.jsonl")):
        pending = []
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if "compact_boundary" in line:
                    try:
                        d = json.loads(line)
                    except ValueError:
                        continue
                    if d.get("subtype") == "compact_boundary" and d.get("timestamp"):
                        pending.append((ts(d["timestamp"]), int((d.get("compactMetadata") or {}).get("preTokens") or 0),
                                        os.path.basename(path)[:-6]))
                elif "modelUsage" in line and '"cost-state"' in line:
                    pending = []
        out += pending
    return out


def usage(recs, start, end):
    per = {}
    for r in recs:
        if r["tool"] != "claude" or not (start < r["ts"] <= end):
            continue
        m = per.setdefault(r["model"], {"requests": 0, "tokens": 0, "weighted": 0.0, "usd": 0.0})
        m["requests"] += 1
        m["tokens"] += sum(r["v"][:4])
        m["weighted"] += tc.effective(r["v"], r["model"])
        m["usd"] += tc.list_usd(r["v"], r["model"]) or 0.0
    for m in per.values():
        m["weighted"], m["usd"] = round(m["weighted"]), round(m["usd"], 4)
    total = dict((k, round(sum(m[k] for m in per.values()), 4)) for k in ("requests", "tokens", "weighted", "usd"))
    return {"by_model": per, "total": total}


def main():
    found, n = ticks()
    recs = list(tc.read_claude(os.path.join(tc.default_claude_dir(), "projects"), tc.new_stats()).values())
    out = {"window": WINDOW, "readings": n, "ticks": [
        {"reached_percent": round(v * 100), "last_reading_below": a.isoformat(), "first_reading_at": b.isoformat(),
         "known_to_seconds": round((b - a).total_seconds(), 1)} for v, a, b in found], "intervals": []}
    missing = open_compactions()
    for (v1, a1, b1), (v2, a2, b2) in zip(found, found[1:]):
        if round((v2 - v1) * 100) != 1:
            continue
        inner, outer = usage(recs, b1, a2), usage(recs, a1, b2)
        gone = [{"at": t.isoformat(), "tokens_read_at_least": n, "session": sid} for t, n, sid in missing if a1 < t <= b2]
        out["intervals"].append({"from_percent": round(v1 * 100), "to_percent": round(v2 * 100),
                                 "minutes": round((a2 - b1).total_seconds() / 60.0, 1),
                                 "certainly_inside": inner, "possibly_inside": outer,
                                 "compaction_requests_not_in_these_figures": gone})
        print("%d%% -> %d%% (%.1f min): $%.2f to $%.2f at list price; %s to %s weighted tokens; %s to %s tokens" % (
            round(v1 * 100), round(v2 * 100), (a2 - b1).total_seconds() / 60.0, inner["total"]["usd"], outer["total"]["usd"],
            format(int(inner["total"]["weighted"]), ","), format(int(outer["total"]["weighted"]), ","),
            format(int(inner["total"]["tokens"]), ","), format(int(outer["total"]["tokens"]), ",")))
        for g in gone:
            print("    not included: a compaction request at %s that read at least %s tokens (logged only when its run ends)" % (
                g["at"][11:19], format(g["tokens_read_at_least"], ",")))
        for model, m in sorted(inner["by_model"].items()):
            print("    %-20s %5d requests  %12s tokens  %11s weighted  $%.4f" % (
                model, m["requests"], format(m["tokens"], ","), format(m["weighted"], ","), m["usd"]))
    with open(os.path.join(HERE, "per_percent.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
