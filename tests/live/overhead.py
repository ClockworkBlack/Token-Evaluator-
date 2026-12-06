#!/usr/bin/env python3
"""What the skill's procedure costs on one task, from the stored results of the real runs.

Every run did the same job (three regional sales CSVs cleaned, merged and summarised) and was graded against
the true figures. This script only adds up what the result files in resume/ already hold for each session:
requests in the log, tokens, weighted tokens and list-price dollars, all read from Claude Code's session logs
by token_counter.py when the run finished.

  python3 overhead.py        prints the table and writes resume/overhead.json
"""
import json
import os

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resume")


def load(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return json.load(f)


def one(s):
    """One session's stored figures."""
    return {"requests": s["requests_in_log"], "tokens": sum(s["tokens"]), "weighted": s["weighted"],
            "usd": round(s["usd"], 4), "passed": None}


def total(sessions, passed):
    out = {"sessions": len(sessions)}
    for k in ("requests", "tokens", "weighted"):
        out[k] = sum(s[k] for s in sessions)
    out["usd"] = round(sum(s["usd"] for s in sessions), 4)
    out["passed"] = passed
    return out


def simple(name, model):
    rows = []
    for s in load(name)["runs"]:
        if s["model"] == model:
            row = total([one(s)], s["grade"]["passed"])
            row["plan_written"] = s.get("plan_written")
            rows.append(row)
    return rows


def last_message(first):
    """A session driven by several messages stores cumulative figures on each; take the last."""
    keys = sorted(k for k in first if k.startswith("message_"))
    return first[keys[-1]] if keys else first


def main():
    out = {}
    for model in ("sonnet", "haiku"):
        out["plain, no skill (%s)" % model] = simple("plain.json", model)
        n = 1
        while os.path.exists(os.path.join(HERE, "light-run%d.json" % n)):
            out["light, run %d (%s)" % (n, model)] = simple("light-run%d.json" % n, model)
            n += 1
    d = load("full-no-stop/summary.json")
    out["full, no stop (sonnet)"] = [total([one(last_message(d["first_session"]))], d["grade"]["passed"])]
    d = load("stop-resume/summary.json")
    parts = [one(last_message(d["first_session"]))] + [one(x["run"]) for x in d["scheduled"]]
    out["full, two stops and two scheduled resumes (sonnet)"] = [total(parts, d["grade"]["passed"])]
    out["  of which per session"] = [total([p], None) for p in parts]
    for name in ("kill-run1", "kill"):
        d = load(name + "/summary.json")
        parts = [one(d["first_session"]), one(d["resumed_session"])]
        out["full, killed mid-step and resumed (%s, sonnet)" % name] = [total(parts, d["grade"]["passed"])]
    with open(os.path.join(HERE, "overhead.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    print("%-58s %8s %9s %10s %9s %8s  %s" % ("how it was run", "sessions", "requests", "tokens", "weighted", "list $", "graded"))
    for label, rows in out.items():
        for r in rows:
            note = "" if r["passed"] is None else ("correct" if r["passed"] else "WRONG")
            if r.get("plan_written"):
                note += ", chose full mode"
            print("%-58s %8d %9d %10s %9s %8.4f  %s" % (label, r["sessions"], r["requests"], format(r["tokens"], ","),
                                                         format(r["weighted"], ","), r["usd"], note))


if __name__ == "__main__":
    main()
