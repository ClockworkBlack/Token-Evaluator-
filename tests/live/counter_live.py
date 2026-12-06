#!/usr/bin/env python3
"""Counter against real Claude Code sessions: long, subagents, resume, fork, compact.

Each scenario runs real sessions with `claude -p`, then compares what token_counter.py reads from the
session logs with the usage Claude Code itself reports in its `result` events (summed over the runs).

  python3 counter_live.py long|subagents|subagents-many|resume|compact      run one scenario, write counter/<name>.json
"""
import json
import os
import shutil
import sys
import tempfile

import harness as h

ALLOW = ["--permission-mode", "acceptEdits", "--allowedTools", "Bash Read Edit Write Agent"]


def add(a, b):
    return [x + y for x, y in zip(a, b)]


def report(name, runs, session_ids, extra=None, final=None):
    """runs: every run made. final: the runs whose cumulative modelUsage adds up to everything
    (default: all of them; after --resume only the last run of each session chain)."""
    own = [0, 0, 0, 0]
    own_models = {}
    main_only = [0, 0, 0, 0]
    for r in runs:
        main_only = add(main_only, h.turn_usage(r))
    for r in (runs if final is None else final):
        o = h.own_figures(r["result"])
        own = add(own, o["total"])
        for m, v in o["by_model"].items():
            own_models[m] = add(own_models.get(m, [0, 0, 0, 0]), v)
    recs = h.all_records()
    log = [0, 0, 0, 0]
    log_models, requests, efforts = {}, 0, set()
    for sid in session_ids:
        c = h.counter(sid, recs)
        log = add(log, c["total"])
        requests += c["requests"]
        efforts.update(c["efforts"])
        for m, v in c["by_model"].items():
            log_models[m] = add(log_models.get(m, [0, 0, 0, 0]), v)
    out = {"scenario": name, "ran_at": h.now(), "sessions": session_ids, "requests_in_log": requests,
           "claude_code": dict(zip(h.NAMES, own)), "counter": dict(zip(h.NAMES, log)),
           "match": own == log, "claude_code_by_model": own_models, "counter_by_model": log_models,
           "by_model_match": own_models == log_models, "efforts_in_log": sorted(efforts),
           "claude_code_per_turn_usage_main_thread": dict(zip(h.NAMES, main_only)),
           "runs": [h.slim(r) for r in runs]}
    out.update(extra or {})
    os.makedirs(os.path.join(h.HERE, "counter"), exist_ok=True)
    with open(os.path.join(h.HERE, "counter", name + ".json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    print(json.dumps(dict((k, out[k]) for k in ("scenario", "requests_in_log", "claude_code", "counter", "match",
                                                 "claude_code_by_model", "counter_by_model", "by_model_match",
                                                 "efforts_in_log")), indent=1))
    for k, v in (extra or {}).items():
        print(k, json.dumps(v)[:600])
    return 0 if out["match"] and out["by_model_match"] else 1


def log_files(session_id):
    root = os.path.join(h.tc.default_claude_dir(), "projects")
    found = []
    for d, _dirs, names in os.walk(root):
        for n in names:
            if n.endswith(".jsonl") and session_id in os.path.join(d, n):
                found.append(os.path.relpath(os.path.join(d, n), root))
    return sorted(found)


def duplicates(session_ids):
    """How many log rows carry usage, against how many distinct responses: shows what dedup had to remove."""
    root = os.path.join(h.tc.default_claude_dir(), "projects")
    rows, ids = 0, set()
    for d, _dirs, names in os.walk(root):
        for n in names:
            p = os.path.join(d, n)
            if not n.endswith(".jsonl") or not any(s in p for s in session_ids):
                continue
            for line in open(p, encoding="utf-8", errors="replace"):
                if '"usage"' not in line:
                    continue
                try:
                    m = json.loads(line).get("message") or {}
                except ValueError:
                    continue
                if isinstance(m.get("usage"), dict) and m.get("model") != "<synthetic>":
                    rows += 1
                    ids.add(m.get("id"))
    return {"usage_rows_in_logs": rows, "distinct_responses": len(ids)}


def scenario_long(work):
    r = h.run("Run these 30 shell commands one at a time, each as its own separate Bash tool call, waiting for each "
              "result before the next; never combine two in one call or one turn: for N from 1 to 30, "
              "`echo N >> count.txt`. Then read count.txt and reply with its line count only.",
              work, "haiku", args=ALLOW, note="counter long", save=os.path.join(h.HERE, "counter", "raw", "long.jsonl"))
    lines = len(open(os.path.join(work, "count.txt")).read().split()) if os.path.exists(os.path.join(work, "count.txt")) else None
    sid = r["session_id"]
    return report("long", [r], [sid], {"count_txt_lines": lines, "log_files": log_files(sid), "dedup": duplicates([sid])})


def scenario_subagents(work):
    r = h.run("Start exactly two subagents with the Agent tool, both in one turn. Subagent 1: subagent_type "
              "general-purpose, model sonnet; its task: run `echo alpha > a.txt` with Bash, then read a.txt, and reply "
              "with the file's content. Subagent 2: subagent_type general-purpose, model haiku; its task: run "
              "`echo beta > b.txt` with Bash, then read b.txt, and reply with the file's content. When both have "
              "finished, reply with the two contents on one line.",
              work, "haiku", args=ALLOW, note="counter subagents",
              save=os.path.join(h.HERE, "counter", "raw", "subagents.jsonl"))
    sid = r["session_id"]
    recs = h.all_records()
    sub = [x for x in recs.values() if x["session"] == sid and x.get("subagent")]
    extra = {"log_files": log_files(sid), "dedup": duplicates([sid]),
             "subagent_requests_in_log": len(sub), "subagent_models_in_log": sorted(set(x["model"] for x in sub)),
             "subagent_stats": (r["result"] or {}).get("subagent_stats", {}).get("by_type")}
    return report("subagents", [r], [sid], extra)


def scenario_subagents_many(work):
    """Three models in parallel, each subagent making about ten requests, then a fourth subagent on its own, then
    the session is resumed and starts a fifth: the shapes where a counter could double count or drop a file."""
    task = lambda name, n: ("run these %d shell commands one at a time, each as its own separate Bash call: for N from 1 "
                            "to %d, `echo N >> %s.txt`; then read %s.txt and reply with its line count only" % (n, n, name, name))
    r1 = h.run("Start exactly three subagents with the Agent tool, all three in one turn, each with subagent_type "
               "general-purpose. Subagent 1, model haiku: " + task("h", 10) + ". Subagent 2, model sonnet: " + task("s", 8) +
               ". Subagent 3, model opus: " + task("o", 6) + ". When all three have finished, start one more subagent, "
               "model haiku: " + task("h2", 5) + ". Then reply with the four line counts on one line.",
               work, "sonnet", "low", args=ALLOW, note="counter subagents-many",
               save=os.path.join(h.HERE, "counter", "raw", "subagents-many-1.jsonl"), timeout=1500)
    sid = r1["session_id"]
    r2 = h.run("Start one more subagent with the Agent tool, subagent_type general-purpose, model haiku: " + task("h3", 4) +
               ". Reply with its line count only.", work, "sonnet", "low", args=ALLOW + ["--resume", sid],
               note="counter subagents-many", save=os.path.join(h.HERE, "counter", "raw", "subagents-many-2.jsonl"), timeout=900)
    recs = h.all_records()
    sub = [x for x in recs.values() if x["session"] == sid and x.get("subagent")]
    by = {}
    for x in sub:
        by[x["model"]] = by.get(x["model"], 0) + 1
    lines = dict((n, len(open(os.path.join(work, n + ".txt")).read().split()) if os.path.exists(os.path.join(work, n + ".txt")) else None)
                 for n in ("h", "s", "o", "h2", "h3"))
    extra = {"log_files": log_files(sid), "dedup": duplicates([sid]), "subagent_requests_in_log": len(sub),
             "subagent_requests_by_model": by, "lines_written_by_each_subagent": lines,
             "subagent_efforts_in_log": sorted(set(str(x.get("effort")) for x in sub))}
    return report("subagents-many", [r1, r2], [sid], extra, final=[r2])


def scenario_resume(work):
    save = lambda n: os.path.join(h.HERE, "counter", "raw", "resume-%s.jsonl" % n)
    r1 = h.run("Run `echo one > one.txt` with Bash, then read one.txt, then reply DONE1.", work, "haiku", args=ALLOW,
               note="counter resume 1", save=save(1))
    sid = r1["session_id"]
    r2 = h.run("Run `echo two > two.txt` with Bash, then read two.txt, then reply DONE2.", work, "haiku",
               args=ALLOW + ["--resume", sid], note="counter resume 2", save=save(2))
    r3 = h.run("Run `echo three > three.txt` with Bash, then read three.txt, then reply DONE3.", work, "haiku",
               args=ALLOW + ["--resume", sid, "--fork-session"], note="counter resume 3 (fork)", save=save(3))
    sids = sorted(set(x["session_id"] for x in (r1, r2, r3)))
    recs = h.all_records()
    per = {"original": {"claude_code_after_run_2": h.own_figures(r2["result"])["total"],
                        "counter": h.counter(r1["session_id"], recs)["total"]},
           "fork": {"claude_code_run_3_minus_run_2": [a - b for a, b in zip(h.own_figures(r3["result"])["total"],
                                                                             h.own_figures(r2["result"])["total"])],
                    "counter": h.counter(r3["session_id"], recs)["total"]}}
    per["match"] = (per["original"]["claude_code_after_run_2"] == per["original"]["counter"]
                    and per["fork"]["claude_code_run_3_minus_run_2"] == per["fork"]["counter"])
    extra = {"session_ids": {"first": r1["session_id"], "resumed": r2["session_id"], "forked": r3["session_id"]},
             "per_session": per, "per_run_cumulative": [h.own_figures(x["result"])["total"] for x in (r1, r2, r3)],
             "log_files": sorted(set(sum((log_files(s) for s in sids), []))), "dedup": duplicates(sids)}
    code = report("resume", [r1, r2, r3], sids, extra, final=[r3])
    return code if per["match"] else 1


def scenario_compact(work):
    save = lambda n: os.path.join(h.HERE, "counter", "raw", "compact-%s.jsonl" % n)
    r1 = h.run("Run `seq 1 400` with Bash, then `seq 401 800` with Bash in a second call, then reply DONE1.", work,
               "haiku", args=ALLOW, note="counter compact 1", save=save(1))
    sid = r1["session_id"]
    r2 = h.run("/compact", work, "haiku", args=ALLOW + ["--resume", sid], note="counter compact 2", save=save(2))
    r3 = h.run("Run `echo after > after.txt` with Bash, then reply DONE3.", work, "haiku",
               args=ALLOW + ["--resume", sid], note="counter compact 3", save=save(3))
    sids = sorted(set(x["session_id"] for x in (r1, r2, r3) if x["session_id"]))
    extra = {"session_ids": [x["session_id"] for x in (r1, r2, r3)],
             "log_files": sorted(set(sum((log_files(s) for s in sids), []))), "dedup": duplicates(sids)}
    extra["per_run_cumulative"] = [h.own_figures(x["result"])["total"] for x in (r1, r2, r3)]
    return report("compact", [r1, r2, r3], sids, extra, final=[r3])


if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else ""
    fn = {"long": scenario_long, "subagents": scenario_subagents, "subagents-many": scenario_subagents_many, "resume": scenario_resume,
          "compact": scenario_compact}.get(name)
    if not fn:
        sys.exit(__doc__)
    work = tempfile.mkdtemp(prefix="tbr-counter-%s-" % name)
    try:
        sys.exit(fn(work))
    finally:
        shutil.rmtree(work, ignore_errors=True)
