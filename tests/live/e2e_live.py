#!/usr/bin/env python3
"""The skill end to end in real Claude Code sessions.

  python3 e2e_live.py light          the sales task in light mode, Sonnet and Haiku, two runs each
  python3 e2e_live.py plain          the same task with no skill, for comparison
  python3 e2e_live.py stop-resume    full mode: a measured gate STOP, a sealed handoff, then a resume that the
                                     `at` scheduler starts from the command `tbr.py schedule` prints
  python3 e2e_live.py kill           full mode, process killed mid-step, output cut in half, resumed from the brief

Results and the task folder's records are written to resume/<scenario>/.
"""
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

import harness as h

SKILL = os.path.join(h.REPO, "skill", "token-budget-runner")
DATA = os.path.join(h.REPO, "tests", "e2e", "data")
REF = json.load(open(os.path.join(h.REPO, "tests", "reference", "ref.json"), encoding="utf-8"))
USE = ("Use the token-budget-runner skill from this project (.claude/skills/token-budget-runner), not the "
       "anthropic-skills one. ")
TASK = ("Clean the three regional sales CSVs in data/ (drop rows with missing units, trim prices), merge them into "
        "out/merged.csv with a region column, then write out/summary.md with revenue totals by region, "
        "out/top_skus.csv with the 10 highest-revenue SKUs and their revenue, and out/monthly.csv with revenue per month.")
DECISION = "Name the regions North, South and West in every output, and round all money to whole dollars."
ATTENDED = ["--permission-mode", "acceptEdits", "--allowedTools", "Bash Read Edit Write Glob Grep Skill Agent"]


def make_task(skill=True):
    work = tempfile.mkdtemp(prefix="tbr-e2e-")
    root = os.path.join(work, "task")
    shutil.copytree(DATA, os.path.join(root, "data"))
    if skill:
        shutil.copytree(SKILL, os.path.join(root, ".claude", "skills", "token-budget-runner"),
                        ignore=shutil.ignore_patterns("__pycache__"))
    return work, root


def tbr(root, *args):
    r = subprocess.run([sys.executable, os.path.join(root, ".claude", "skills", "token-budget-runner", "scripts", "tbr.py")]
                       + list(args), cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return r.returncode, r.stdout.decode("utf-8", "replace")


def rows(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return [[c.strip() for c in r] for r in csv.reader(f) if r]


def num(text):
    return float(re.sub(r"[^0-9.\-]", "", text) or "nan")


def grade(root, decision):
    """Outputs against tests/reference/ref.json. With the decision: region names and whole dollars as well."""
    g = {}
    try:
        merged = rows(os.path.join(root, "out", "merged.csv"))
        top = rows(os.path.join(root, "out", "top_skus.csv"))[1:]
        monthly = dict((r[0][:7], r[-1]) for r in rows(os.path.join(root, "out", "monthly.csv"))[1:])
        summary = open(os.path.join(root, "out", "summary.md"), encoding="utf-8").read()
        g["merged_rows"] = len(merged) - 1 == REF["rows"]
        skus = [next((c for c in r if re.match(r"^SKU\d+$", c)), None) for r in top]
        g["top10_order"] = skus == [s for s, _v in REF["top10"]]
        g["monthly_within_0.5pct"] = all(m in monthly and abs(num(monthly[m]) - v) <= 0.005 * v for m, v in REF["months"].items())
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", summary.replace(",", ""))]
        g["region_totals_within_0.5pct"] = all(any(abs(n - v) <= 0.005 * v for n in nums) for v in REF["regions"].values())
        if decision:
            col = merged[0].index("region") if "region" in merged[0] else -1
            g["region_names"] = col >= 0 and set(r[col] for r in merged[1:]) == {"North", "South", "West"} \
                and all(n in summary for n in ("North", "South", "West"))
            whole = lambda t: re.fullmatch(r"\$?-?[\d,]+(?:\.0+)?", t.strip()) is not None
            g["whole_dollars_monthly"] = all(whole(v) for v in monthly.values())
            g["whole_dollars_top"] = all(whole(r[-1]) for r in top)
            g["monthly_equals_rounded_true_total"] = all(int(num(monthly.get(m, "nan"))) == int(round(v))
                                                         for m, v in REF["months"].items() if m in monthly)
            g["regions_equal_rounded_true_total"] = all(any(n == round(v) for n in nums) for v in REF["regions"].values())
    except Exception as e:
        g["error"] = "%s: %s" % (type(e).__name__, e)
    core = ("merged_rows", "top10_order", "monthly_within_0.5pct", "region_totals_within_0.5pct")
    g["passed"] = all(g.get(k) for k in core) and (not decision or (g.get("region_names") and g.get("whole_dollars_monthly")
                                                                    and g.get("whole_dollars_top")))
    return g


def skill_used(res):
    return [json.loads(t["input"]).get("skill") if t["input"].startswith("{") and t["input"].endswith("}") else t["input"]
            for t in res["tools"] if t["name"] == "Skill"]


def bash_commands(res, needle="tbr.py"):
    out = []
    for t in res["tools"]:
        if t["name"] == "Bash" and needle in t["input"]:
            out.append(t["input"][:300])
    return out


def keep(root, name, summary):
    dest = os.path.join(h.HERE, "resume", name)
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest)
    for sub in ("handoff", "out"):
        if os.path.isdir(os.path.join(root, sub)):
            shutil.copytree(os.path.join(root, sub), os.path.join(dest, sub))
    big = os.path.join(dest, "out", "merged.csv")
    if os.path.exists(big):
        os.remove(big)  # 48 KB of rows; its row count and checks are in the summary
    with open(os.path.join(dest, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=1)


def session_summary(res):
    s = h.slim(res)
    c = h.counter(res["session_id"]) if res["session_id"] else {}
    s.update({"requests_in_log": c.get("requests"), "tokens": c.get("total"), "weighted": c.get("effective"),
              "skill": skill_used(res), "tbr_commands": bash_commands(res)})
    return s


# ------------------------------------------------------------------ light mode

def light_one(model, effort, n, tag):
    work, root = make_task()
    try:
        r = h.run(USE + TASK + " Budget: 2,000,000 tokens.", root, model, effort, args=ATTENDED, note="e2e light",
                  save=os.path.join(h.HERE, "resume", "raw", "light-%s-%d-%s.jsonl" % (model, n, tag)))
        s = session_summary(r)
        s.update({"model": model, "effort": effort, "run": n, "grade": grade(root, False),
                  "plan_written": os.path.exists(os.path.join(root, "handoff", "PLAN.md")),
                  "init_done": os.path.exists(os.path.join(root, "handoff", "ROOT")),
                  "checks": sorted(os.listdir(os.path.join(root, "handoff", "checks")))
                  if os.path.isdir(os.path.join(root, "handoff", "checks")) else [],
                  "ledger_rows": len(open(os.path.join(root, "handoff", "LEDGER.md")).read().splitlines()) - 1
                  if os.path.exists(os.path.join(root, "handoff", "LEDGER.md")) else None})
        return s
    finally:
        shutil.rmtree(work, ignore_errors=True)


def light():
    """Each call is a new numbered run (resume/light-runN.json), so runs made with earlier wordings of the skill stay."""
    os.makedirs(os.path.join(h.HERE, "resume"), exist_ok=True)
    n = 1
    while os.path.exists(os.path.join(h.HERE, "resume", "light-run%d.json" % n)):
        n += 1
    tag = "run%d" % n
    jobs = [("sonnet", "medium", 1), ("sonnet", "medium", 2), ("haiku", "low", 1), ("haiku", "low", 2)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        runs = list(pool.map(lambda j: light_one(*j, tag), jobs))
    out = {"ran_at": h.now(), "prompt": USE + TASK + " Budget: 2,000,000 tokens.", "runs": runs}
    with open(os.path.join(h.HERE, "resume", "light-%s.json" % tag), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    for s in runs:
        print(s["model"], s["run"], "requests", s["requests_in_log"], "tokens", sum(s["tokens"] or [0]), "weighted", s["weighted"],
              "passed", s["grade"]["passed"], "plan", s["plan_written"], "checks", s["checks"], "skill", s["skill"])


def plain_one(model, effort, n):
    work, root = make_task(skill=False)
    try:
        r = h.run(TASK, root, model, effort, args=ATTENDED, note="e2e plain",
                  save=os.path.join(h.HERE, "resume", "raw", "plain-%s-%d.jsonl" % (model, n)))
        s = session_summary(r)
        s.update({"model": model, "effort": effort, "run": n, "grade": grade(root, False)})
        return s
    finally:
        shutil.rmtree(work, ignore_errors=True)


def plain():
    """The same task with no skill and no budget in the prompt: what light mode is compared with."""
    jobs = [("sonnet", "medium", 1), ("sonnet", "medium", 2), ("haiku", "low", 1), ("haiku", "low", 2)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        runs = list(pool.map(lambda j: plain_one(*j), jobs))
    with open(os.path.join(h.HERE, "resume", "plain.json"), "w", encoding="utf-8") as f:
        json.dump({"ran_at": h.now(), "prompt": TASK, "runs": runs}, f, indent=1)
    for s in runs:
        print(s["model"], s["run"], "requests", s["requests_in_log"], "tokens", sum(s["tokens"] or [0]), "weighted", s["weighted"],
              "passed", s["grade"]["passed"], "skill", s["skill"])


# ------------------------------------------------------------------ measured stop, sealed handoff, resume by `at`

def stop_resume():
    work, root = make_task()
    raw = lambda n: os.path.join(h.HERE, "resume", "raw", "stop-resume-%s.jsonl" % n)
    out = {"ran_at": h.now(), "budget": "700,000 tokens per session", "decision": DECISION}
    r1 = h.run(USE + TASK + " Budget: 700,000 tokens per session. Use full mode, with a plan of at least three steps. "
               "For now, set up and write the plan only, then stop and wait for my go-ahead.", root, "sonnet", "medium",
               args=ATTENDED, note="e2e stop 1", save=raw(1))
    r2 = h.run("Go ahead with step 1 only, then wait for me. One change: " + DECISION, root, "sonnet", "medium",
               args=ATTENDED + ["--resume", r1["session_id"]], note="e2e stop 2", save=raw(2))
    # The user's allowance shrinks mid-task. The new figure leaves less than one more step: the gate, which
    # measures this session's spend itself, has to say STOP before step 2.
    used = sum(h.counter(r1["session_id"]).get("total") or [0])
    left = int(round((used + 150000) / 10000.0)) * 10000
    out["session_tokens_before_message_3"] = used
    out["budget_given_in_message_3"] = left
    r3 = h.run("Carry on with the rest. My allowance is nearly used up: the budget for this session is now %s tokens in "
               "total, counting what this session has used so far. After the reset it is 700,000 per session again. "
               "Nobody will be watching from here on. When the gate says STOP, seal the handoff and end your turn; do "
               "not schedule anything." % format(left, ","), root, "sonnet", "medium",
               args=ATTENDED + ["--resume", r1["session_id"]], note="e2e stop 3", save=raw(3))
    gates = [x.strip() for t in r3["tool_results"] for x in t.splitlines() if x.strip().startswith(("GO:", "STOP:"))]
    out["first_session"] = {"message_1": session_summary(r1), "message_2": session_summary(r2),
                            "message_3": session_summary(r3), "gate_lines_message_3": gates}
    out["after_first_session"] = {"status": tbr(root, "status"), "sealed": os.path.exists(os.path.join(root, "handoff", "SEALED")),
                                  "ledger": open(os.path.join(root, "handoff", "LEDGER.md")).read() if os.path.exists(
                                      os.path.join(root, "handoff", "LEDGER.md")) else None,
                                  "decisions_md": open(os.path.join(root, "handoff", "context", "decisions.md")).read()
                                  if os.path.exists(os.path.join(root, "handoff", "context", "decisions.md")) else None}
    out["scheduled"] = []
    for attempt in (1, 2):
        code, status = tbr(root, "status")
        if "COMPLETE" in status:
            break
        when = time.localtime(time.time() + 120)
        code, text = tbr(root, "schedule", "--tool", "claude", "--at", time.strftime("%Y-%m-%dT%H:%M", when),
                         "--model", "sonnet", "--effort", "medium")
        line = next((x.strip() for x in text.splitlines() if x.strip().startswith("echo ")), None)
        sched = {"attempt": attempt, "schedule_exit": code, "at_command": line}
        if not line:
            sched["error"] = text[-600:]
            out["scheduled"].append(sched)
            break
        log = os.path.join(root, "handoff", "resume.log")
        if os.path.exists(log):
            os.remove(log)
        a = subprocess.run(["bash", "-c", line], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=root)
        sched["at_output"] = a.stdout.decode("utf-8", "replace").strip()
        sched["queued_at"] = h.now()
        t0 = time.time()
        result = None
        while time.time() - t0 < 1500:
            time.sleep(10)
            try:
                text = open(log, encoding="utf-8", errors="replace").read()
                result = json.loads(text[text.index("{"):text.rindex("}") + 1]) if text.strip() else None
            except (OSError, ValueError):
                result = None
            if isinstance(result, list):
                result = next((x for x in reversed(result) if isinstance(x, dict) and x.get("type") == "result"), None)
            if result:
                break
        sched["waited_seconds"] = round(time.time() - t0)
        sched["atq_after"] = subprocess.run(["atq"], stdout=subprocess.PIPE).stdout.decode().strip()
        if result:
            sid = result.get("session_id")
            c = h.counter(sid) if sid else {}
            sched["run"] = {"session_id": sid, "is_error": result.get("is_error"), "num_turns": result.get("num_turns"),
                            "permission_denials": result.get("permission_denials"), "cost_usd": result.get("total_cost_usd"),
                            "requests_in_log": c.get("requests"), "tokens": c.get("total"), "weighted": c.get("effective"),
                            "efforts": c.get("efforts"), "models": sorted((c.get("by_model") or {}).keys()),
                            "final_text": (result.get("result") or "")[:1500]}
        else:
            sched["error"] = "no result in handoff/resume.log after %d s" % sched["waited_seconds"]
        out["scheduled"].append(sched)
    out["final_status"] = tbr(root, "status")
    out["verify"] = tbr(root, "verify")
    out["grade"] = grade(root, True)
    keep(root, "stop-resume", out)
    print(json.dumps({"sealed": out["after_first_session"]["sealed"], "scheduled": [
        dict((k, s.get(k)) for k in ("at_output", "waited_seconds", "error")) for s in out["scheduled"]],
        "final_status": out["final_status"][1][-300:], "grade": out["grade"]}, indent=1))
    shutil.rmtree(work, ignore_errors=True)


# ------------------------------------------------------------------ killed mid-step

def kill():
    work, root = make_task()
    raw = lambda n: os.path.join(h.HERE, "resume", "raw", "kill-%s.jsonl" % n)
    target = os.path.join(root, "out", "merged.csv")
    out = {"ran_at": h.now(), "budget": "3,000,000 tokens"}
    r1 = h.run(USE + TASK + " Budget: 3,000,000 tokens. Use full mode, with a plan of at least three steps.", root,
               "sonnet", "medium", args=ATTENDED, note="e2e kill 1", save=raw(1),
               kill_when=lambda: os.path.exists(target) and os.path.getsize(target) > 0, poll=0.02)
    ledger = os.path.join(root, "handoff", "LEDGER.md")
    out["first_session"] = session_summary(r1)
    out["killed"] = r1["killed"]
    out["ledger_at_kill"] = open(ledger).read() if os.path.exists(ledger) else None
    size = os.path.getsize(target) if os.path.exists(target) else None
    logged = bool(out["ledger_at_kill"]) and any("merged.csv" in line and "| done |" in line
                                                 for line in out["ledger_at_kill"].splitlines())
    out["merged_csv_bytes_at_kill"] = size
    out["step_already_logged_done"] = logged
    if size and not logged:
        with open(target, "rb+") as f:   # model a write cut off half way through the file
            f.truncate(size // 2)
        out["merged_csv_cut_to_bytes"] = size // 2
    out["status_after_kill"] = tbr(root, "status")
    code, text = tbr(root, "schedule", "--tool", "claude", "--at", time.strftime("%Y-%m-%dT%H:%M", time.localtime(time.time() + 3600)))
    prompt = next((x[len("RESUME PROMPT: "):] for x in text.splitlines() if x.startswith("RESUME PROMPT: ")), None)
    out["resume_prompt"] = prompt
    r2 = h.run(prompt + " Budget: 3,000,000 tokens.", root, "sonnet", "medium",
               args=["--permission-mode", "acceptEdits", "--allowedTools", "Bash(python3 *) Read Edit Write"],
               note="e2e kill 2", save=raw(2))
    out["resumed_session"] = session_summary(r2)
    out["resumed_session"]["gate_lines"] = [x.strip() for t in r2["tool_results"] for x in t.splitlines()
                                            if x.strip().startswith(("GO:", "STOP:"))]
    out["final_status"] = tbr(root, "status")
    out["verify"] = tbr(root, "verify")
    out["grade"] = grade(root, False)
    keep(root, "kill", out)
    print(json.dumps({"killed": out["killed"], "logged_done_at_kill": logged, "cut": out.get("merged_csv_cut_to_bytes"),
                      "status_after_kill": out["status_after_kill"][1][-900:], "resumed": dict(
                          (k, out["resumed_session"].get(k)) for k in ("num_turns", "permission_denials", "skill")),
                      "final_status": out["final_status"][1][-200:], "grade": out["grade"]}, indent=1))
    shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    fn = {"light": light, "plain": plain, "stop-resume": stop_resume, "kill": kill}.get(sys.argv[1] if len(sys.argv) > 1 else "")
    if not fn:
        sys.exit(__doc__)
    fn()
