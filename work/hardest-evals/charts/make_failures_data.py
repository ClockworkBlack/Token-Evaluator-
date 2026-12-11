#!/usr/bin/env python3
"""Every attempt in every run (tier4 probes and chains, the shared run, the 11 easy tasks, the tools suite) with pass or
fail, a reason (the grader's words where it gives them, else INFERRED from what is recorded), cost and output tokens.
Writes failures_data.json for failures-and-prices.html. All costs list price; MEASURED unless marked."""
import glob, json, os, re, collections
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
P = os.path.join(ROOT, "work", "hardest-evals", "probes")
WHY = {  # INFERRED: what a wrong answer on this kind of task usually means
 "trace": "lost count in a long hand-run of the loop", "count": "a slip in exact big-number counting",
 "slide": "an illegal or extra move in the puzzle search", "order": "named the wrong statement of the cycle",
 "logic": "a wrong deduction in the grid", "join": "missed a log rule (time zone, void or recount)",
 "spec": "a rule translated wrongly into code", "induce": "a pipeline that does not reproduce the hidden rule",
 "unlock": "an input that fails one of the checks", "game": "a move that is not winning (look-ahead error)"}
TOOLS = {"P1": "SUBSET", "P2": "PACK", "P3": "FACTOR", "P4": "LATIN"}
att = []
for g in glob.glob(os.path.join(P, "**", "grade.txt"), recursive=True):
    d = os.path.dirname(g); run = os.path.basename(d)
    m = re.match(r"tier4-claude-(haiku|sonnet|opus|fable)-5-[25]-(low|medium|high|xhigh|max)-(\d+)", run)
    if not m: continue
    txt = open(g).read(); mt = re.search(r"^TASKS (\{.*\})", txt, re.M)
    if not mt: continue
    reasons = dict(re.findall(r"^([a-z]+-L\d+): (.+)$", txt, re.M))
    src = os.path.relpath(d, P).split(os.sep)[0]
    for tid, sc in json.loads(mt.group(1)).items():
        cf = os.path.join(d, "calls", tid + ".json"); c = json.load(open(cf)) if os.path.exists(cf) else {}
        u = c.get("usage") or {}; out = u.get("output_tokens"); cost = c.get("cost_usd")
        ok = sc >= 1
        if ok: why, kind = "", "passed"
        elif not c: why, kind = "not called (stop rule)", "skipped"
        elif cost is None or not out:
            kind = "timeout"; why = "no answer within the 20-minute limit"
        else:
            r = reasons.get(tid, ""); kind = "wrong"
            if "budget" in r.lower() or "spend" in r.lower(): kind = "cut off"
            why = (r + " - " if r else "") + "INFERRED: " + WHY[tid.split("-")[0]]
        if kind == "skipped": continue
        att.append({"src": src, "model": m.group(1), "effort": m.group(2), "rep": int(m.group(3)), "task": tid.split("-")[0].upper() + " L" + tid.split("-L")[1],
                    "family": tid.split("-")[0].upper(), "passed": ok, "kind": kind, "why": why,
                    "cost": cost, "tokens": out})
# Fable JOIN L8 in the first chain: cut off by the per-call spending limit (RESULTS.md section 14)
for a in att:
    if a["model"] == "fable" and a["effort"] == "high" and a["task"] == "JOIN L8" and not a["passed"]:
        a["kind"], a["why"] = "cut off", "stopped by the per-call spending limit at 926 s (prompt about 211k tokens)"
# easy tasks: one call per suite; per-task pass from the regrade (tasks_easy.json)
easy = json.load(open(os.path.join(HERE, "tasks_easy.json")))
for t in easy["tasks"]:
    for k, v in t["results"].items():
        mod, eff = k.split(" "); model = mod.split("-")[0]
        att.append({"src": "eval-mass " + t["suite"], "model": model, "effort": eff, "rep": 1, "task": t["id"] + " " + t["title"],
                    "family": "EASY", "passed": v["passed"], "kind": "passed" if v["passed"] else "wrong",
                    "why": "" if v["passed"] else (v["note"] + " - INFERRED: " + ("a near-miss in the calculation" if "answered" in v["note"] else "broke a rule of the task")),
                    "cost": None, "tokens": None})
# tools suite: per-task pass from runs.jsonl
for f in glob.glob(os.path.join(P, "p3-tools-*", "runs.jsonl")):
    for l in open(f):
        r = json.loads(l); model = r["model"].split("-")[1]
        for tid, sc in (r.get("tasks") or {}).items():
            att.append({"src": os.path.basename(os.path.dirname(f)), "model": model, "effort": r["effort"], "rep": r.get("rep", 1),
                        "task": "%s %s (tools)" % (TOOLS[tid[:2]], tid[3:]), "family": "TOOLS", "passed": sc >= 1,
                        "kind": "passed" if sc >= 1 else "wrong",
                        "why": "" if sc >= 1 else "INFERRED: no valid certificate before the run ended (a larger search than the time left)",
                        "cost": None, "tokens": None})
fails = [a for a in att if not a["passed"]]
by = collections.Counter((a["model"], a["effort"], a["kind"]) for a in fails)
print("attempts", len(att), "failures", len(fails), dict(collections.Counter(a["kind"] for a in fails)))
json.dump({"attempts": att}, open(os.path.join(HERE, "failures_data.json"), "w"))
