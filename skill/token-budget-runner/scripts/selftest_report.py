#!/usr/bin/env python3
"""Offline tests for report.py (whatif, summary, tips, credits, eta, audit) with synthetic logs."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import report  # noqa: E402
import stats  # noqa: E402
import prefs  # noqa: E402
import units  # noqa: E402

RESULTS = []


def check(name, cond):
    RESULTS.append(bool(cond))
    if not cond:
        print("FAIL:", name)


def run(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        try:
            code = report.main(list(argv))
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 2
    return code, buf.getvalue()


def iso(t):
    return t.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def write_log(claude, proj, sid, rows):
    d = os.path.join(claude, "projects", "p-" + os.path.basename(proj))
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, sid + ".jsonl"), "a") as f:
        for i, (t, model, inp, cw, cr, out_, mid) in enumerate(rows):
            u = {"input_tokens": inp, "cache_creation_input_tokens": cw, "cache_read_input_tokens": cr, "output_tokens": out_}
            f.write(json.dumps({"timestamp": iso(t), "cwd": proj, "sessionId": sid,
                                "message": {"id": mid or "m-%s-%d" % (sid, i), "model": model, "usage": u}}) + "\n")


def make_runs(home):
    d = os.path.join(home, "evals", "run1")
    os.makedirs(d)
    with open(os.path.join(d, "runs.jsonl"), "w") as f:
        for rep in range(3):
            for model, eff, out_, ms in (("claude-sonnet-5-5", "medium", 1000, 20000), ("claude-opus-5-5", "high", 2000, 60000),
                                         ("claude-haiku-5-5", "low", 500, 4000)):
                f.write(json.dumps({"model": model, "effort": eff, "suite": "tier1", "rep": rep, "error": None,
                                    "usage": {"input_tokens": 100, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0,
                                              "output_tokens": out_}, "duration_ms": ms}) + "\n")
        f.write("not json\n")
    return d


def make_task(root, t0):
    h = os.path.join(root, "handoff")
    os.makedirs(os.path.join(h, "checks"))
    with open(os.path.join(h, "ROOT"), "w") as f:
        f.write("%s\nDemo task\n%s\n" % (root, t0.isoformat()))
    with open(os.path.join(h, "PLAN.md"), "w") as f:
        f.write("# | step | tier | model/effort | est high | done when\n0 | setup | - | - | 2 requests | saved\n"
                "1 | clean data | A | opus/high | 400,000 | merged ok\n2 | report | B | sonnet/medium | 300,000 | totals match\n"
                "TOTAL 700,000 | FITS yes\n")
    with open(os.path.join(h, "LEDGER.md"), "w") as f:
        f.write("step | status | spend | files | time\n"
                "1 | done | MEASURED (test) 100,000 (150,000-50,000) | out/a.csv | %s\n"
                "2 | done | MEASURED 80,000 tokens | out/b.md | %s\n" % ((t0 + timedelta(minutes=30)).isoformat(), (t0 + timedelta(minutes=75)).isoformat()))
    with open(os.path.join(h, "checks", "step-1.txt"), "w") as f:
        f.write("$ test -f out/a.csv\n[exit 0] x\n\n")
    with open(os.path.join(h, "COMPLETE"), "w") as f:
        f.write((t0 + timedelta(minutes=80)).isoformat() + "\n")


def write_runs(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        for model, effort, k, n in rows:
            f.write(json.dumps({"model": model, "effort": effort, "suite": "custom", "rep": 0, "pass": k, "total": n, "error": None,
                                "cost_usd": 0.01, "usage": {"output_tokens": 100}, "duration_ms": 1000}) + "\n")
        f.write(json.dumps({"model": "claude-haiku-5-5", "effort": "low", "pass": None, "total": None, "error": "timeout after 5s"}) + "\n")


def test_gaps(tmp, home):
    ev = os.path.join(tmp, "gev")
    write_runs(os.path.join(ev, "r1", "runs.jsonl"), [("claude-sonnet-5-5", "medium", 6, 6), ("claude-sonnet-5-5", "medium", 5, 6),
                                                       ("claude-sonnet-5-5", "medium", 6, 6), ("claude-haiku-5-5", "low", 4, 6),
                                                       ("claude-haiku-5-5", "low", 6, 6)])
    code, o = run("gaps", "--evals", ev, "--json")
    j = json.loads(o)
    src = {s["id"]: s for s in j["sources"]}
    tf = src["task_failures"]
    check("gaps counts misses", code == 0 and tf["errors"] == 3 and tf["sample_size"] == 30 and abs(tf["rate"] - 0.1) < 1e-9)
    lo, hi = stats.wilson(3, 30)
    check("gaps overall wilson range", abs(tf["ci95"][0] - lo) < 1e-9 and abs(tf["ci95"][1] - hi) < 1e-9)
    hk = [c for c in tf["configs"] if c["model"] == "claude-haiku-5-5"][0]
    hlo, hhi = stats.wilson(2, 12)
    check("gaps per-config rate and range", hk["misses"] == 2 and hk["tasks"] == 12 and abs(hk["ci95"][1] - hhi) < 1e-9 and abs(hk["ci95"][0] - hlo) < 1e-9)
    check("gaps counts unscored run apart", tf["runs_not_scored"] == 1 and tf["runs_not_scored"] + 5 == j["inputs"]["runs"]["records"])
    check("gaps ways name model and effort", any("claude-fable-5-2 at xhigh" in w["name"] for w in tf["ways"])
          and all(w["buys"] and w["costs"] for w in tf["ways"]))
    check("gaps power table present", all(x["tasks_per_setting"] for x in src["uncertainty"]["needed"]) and src["uncertainty"]["rule_of_three"]["applies_overall"] is False)
    check("gaps energy not closable", src["energy"]["closable_by_measurement"] is False)
    code, o = run("gaps", "--evals", ev)
    check("gaps plain text", code == 0 and "3 of 30 tasks missed = 10%" in o and "Ways to close it, most effective first" in o and "Buys:" in o
          and "Costs:" in o and "approximate" in o and "cannot be proven by testing" in o)
    check("gaps names what was not found", "Not found:" in o and "no task folder" in o and "no evaluator history" in o)
    check("gaps save line", "prefs.py set x.gaps.after_task on --scope project" in o and "--scope alltime" in o and "All Time" in o and "this project" in o)
    code, o = run("gaps", "--evals", ev, "--less")
    check("gaps less is short", code == 0 and len(o.strip().splitlines()) <= 9 and "Save:" in o)
    code, o = run("gaps", "--evals", ev, "--advanced")
    check("gaps advanced lists all settings and more ways", "claude-sonnet-5-5 / medium" in o and "Record every miss" in o)
    check("never claims 0 percent", "true miss rate is 0" not in o and "proven 0" not in o)
    # all pass: rule of three
    ev2 = os.path.join(tmp, "gev2")
    write_runs(os.path.join(ev2, "runs.jsonl"), [("claude-sonnet-5-5", "medium", 6, 6), ("claude-sonnet-5-5", "medium", 6, 6)])
    code, o = run("gaps", "--evals", ev2)
    check("gaps all pass rule of three", code == 0 and "0 misses in 12 tasks" in o and "3/12 = 25%" in o and "Rule of three" in o)
    code, o = run("gaps", "--evals", os.path.join(tmp, "nothing-here"))
    check("gaps without runs says so", code == 0 and "no evaluation runs found" in o)
    # task folder: estimate vs actual
    root = os.path.join(tmp, "gtask")
    os.makedirs(os.path.join(root, "handoff"))
    m = [{"event": "init", "session": "s1", "spent_tokens": 0, "plan_pct": {"seven_day": 20.0}},
         {"event": "gate", "step": "1", "unit": "tokens", "session": "s1", "spent_tokens": 0, "est_expected_tokens": 10000, "est_high": 15000},
         {"event": "log", "step": "1", "status": "done", "session": "s1", "spent_tokens": 12000, "plan_pct": {"seven_day": 23.0}},
         {"event": "gate", "step": "2", "unit": "tokens", "session": "s1", "spent_tokens": 12000, "est_expected_tokens": 10000, "est_high": 12000},
         {"event": "log", "step": "2", "status": "done", "session": "s1", "spent_tokens": 18000, "plan_pct": {"seven_day": 24.0}}]
    with open(os.path.join(root, "handoff", "metrics.jsonl"), "w") as f:
        f.write("\n".join(json.dumps(x) for x in m) + "\n")
    code, o = run("gaps", "--evals", ev2, "--root", root, "--json")
    es = {s["id"]: s for s in json.loads(o)["sources"]}
    e = es["estimate_error"]["this_task"]
    check("gaps estimate error numbers", e["steps"] == 2 and abs(e["mean_abs_relative_error"] - 0.3) < 1e-9 and abs(e["worst_relative_error"] + 0.4) < 1e-9
          and abs(e["mean_signed_relative_error"] + 0.1) < 1e-9)
    check("gaps plan percent points", es["plan_percent"]["task_points"] == 4.0 and abs(es["plan_percent"]["worst_rounding_error"] - 0.25) < 1e-9)
    code, o = run("gaps", "--evals", ev2, "--root", root)
    check("gaps estimate text", "mean error 30%" in o and "worst -40%" in o and "moved the plan by 4 points" in o)
    # saved choice shows
    prefs.set_("x.gaps.after_task", "on", "alltime")
    code, o = run("gaps", "--evals", ev2)
    check("gaps reads saved choice", "x.gaps.after_task = on" in o)
    prefs.reset("x.gaps.after_task", "alltime")
    # scaffold
    kit = os.path.join(tmp, "kit")
    code, o = run("gaps", "--scaffold", kit)
    want = ["README.md", "cases.jsonl", "check_golden.py", "human_review.md", os.path.join(".github", "workflows", "golden.yml")]
    check("scaffold writes all files", code == 0 and all(os.path.isfile(os.path.join(kit, w)) for w in want))
    cg = open(os.path.join(kit, "check_golden.py")).read()
    check("scaffold fills evaluate path", 'DEFAULT_EVALUATE = %r' % os.path.join(HERE, "evaluate.py") in cg)
    check("scaffold cases and ci notes", len(open(os.path.join(kit, "cases.jsonl")).read().strip().splitlines()) == 2
          and "must be enabled" in open(os.path.join(kit, ".github", "workflows", "golden.yml")).read().replace("DOES NOTHING UNTIL YOU ENABLE IT", "must be enabled")
          and "double-scor" in open(os.path.join(kit, "human_review.md")).read().lower()
          and "Disagreement log" in open(os.path.join(kit, "human_review.md")).read())
    code, o = run("gaps", "--scaffold", kit)
    check("scaffold refuses non-empty dir", code != 0 and "not empty" in o)
    code, o = run("gaps", "--scaffold", kit, "--force")
    check("scaffold --force overwrites", code == 0)
    empty = os.path.join(tmp, "kit-empty")
    os.makedirs(empty)
    code, o = run("gaps", "--scaffold", empty)
    check("scaffold accepts empty dir", code == 0 and os.path.isfile(os.path.join(empty, "cases.jsonl")))
    p = subprocess.run([sys.executable, os.path.join(kit, "check_golden.py"), "--help"], capture_output=True, text=True)
    check("check_golden --help runs", p.returncode == 0 and "--cases" in p.stdout and "rule" in p.stdout.lower())
    p = subprocess.run([sys.executable, os.path.join(kit, "check_golden.py"), "--validate"], capture_output=True, text=True)
    check("check_golden --validate on example cases", p.returncode == 0 and "2 case(s)" in p.stdout)
    # check_golden against a stub evaluate.py: one miss -> exit 1, all pass -> rule of three
    stub = os.path.join(tmp, "stub_evaluate.py")
    with open(stub, "w") as f:
        f.write("import sys, os, json\na = sys.argv\nout = a[a.index('--out') + 1]\nos.makedirs(out, exist_ok=True)\n"
                "task = a[a.index('--task') + 1]\nok = 'France' in task or os.environ.get('STUB_ALL') == '1'\n"
                "open(os.path.join(out, 'runs.jsonl'), 'w').write(json.dumps({'model': a[a.index('--models') + 1], 'effort': a[a.index('--efforts') + 1],"
                " 'rep': 1, 'pass': 1 if ok else 0, 'total': 1, 'error': None}) + '\\n')\n")
    base = [sys.executable, os.path.join(kit, "check_golden.py"), "--evaluate", stub]
    p = subprocess.run(base + ["--out", os.path.join(tmp, "res1")], capture_output=True, text=True)
    check("check_golden exits 1 on a miss", p.returncode == 1 and "MISS: case sum-17-25" in p.stdout and "1 of 2 passed (50%" in p.stdout)
    env = dict(os.environ, STUB_ALL="1")
    p = subprocess.run(base + ["--out", os.path.join(tmp, "res2")], capture_output=True, text=True, env=env)
    check("check_golden all pass gives rule of three", p.returncode == 0 and "Rule of three" in p.stdout and "3/2" in p.stdout)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        home, claude, root, cwd = (os.path.join(tmp, n) for n in ("home", "claude", "task", "cwd"))
        for d in (home, claude, root, cwd):
            os.makedirs(d)
        os.environ["TBR_HOME"] = home
        os.environ["CLAUDE_CONFIG_DIR"] = claude
        os.environ["CODEX_HOME"] = os.path.join(tmp, "nocodex")
        os.chdir(cwd)
        make_runs(home)
        U = '{"input":1000,"cacheRead":500000,"output":20000}'

        # ---- whatif
        code, o = run("whatif", "--usage-json", U, "--model", "sonnet", "--effort", "medium",
                      "--compare", "opus:high,haiku:low,claude-fable-5-2:max", "--duration-ms", "40000")
        check("whatif ok", code == 0 and "sonnet-5-5:medium" in o and "this run" in o)
        check("whatif no-data label", "no test data for this model/effort yet" in o and "fable-5-2:max" in o)
        code, o = run("whatif", "--usage-json", U, "--model", "sonnet", "--effort", "medium",
                      "--compare", "opus:high,haiku:low,claude-fable-5-2:max", "--duration-ms", "40000", "--json")
        rows = {(r["model"], r["effort"]): r for r in json.loads(o)["rows"]}
        op = rows[("claude-opus-5-5", "high")]
        check("opus output x2 from eval data", abs(op["output_ratio"] - 2.0) < 1e-9 and op["output_tokens"] == 40000)
        check("opus time scales with duration per token", abs(op["seconds"] - 40 * 2 * 1.5) < 1e-6)
        hk = rows[("claude-haiku-5-5", "low")]
        check("haiku output half", hk["output_tokens"] == 10000 and abs(hk["seconds"] - 40 * 0.5 * 0.4) < 1e-6)
        fb = rows[("claude-fable-5-2", "max")]
        check("fallback keeps output, price only", fb["output_ratio"] == 1.0 and not fb["has_data"] and fb["seconds"] is None)
        want = units.cost_usd({"input": 1000, "cacheRead": 500000, "output": 40000}, "claude-opus-5-5")
        check("credits match price", abs(op["usd"] - want) < 1e-9)
        check("energy present", op["energy_wh"] and abs(op["energy_wh"] - 1.2 * 40) < 1e-6)
        check("json labels energy rough", "rough estimate" in json.loads(o)["energy_note"])
        code, o2 = run("whatif", "--usage-json", U, "--model", "sonnet", "--effort", "medium")
        check("energy hidden by default", "Wh" not in o2 and "energy (rough)" not in o2 and "Energy is off" in o2)
        code, o2 = run("whatif", "--usage-json", U, "--model", "sonnet", "--effort", "medium", "--advanced")
        check("energy shown with --advanced, labelled rough", "energy (rough)" in o2 and "Wh (rough)" in o2 and "rough estimate" in o2)
        prefs.set_("display.energy", "on", "alltime")
        code, o2 = run("whatif", "--usage-json", U, "--model", "sonnet", "--effort", "medium")
        check("energy shown when display.energy is on", "Wh (rough)" in o2)
        prefs.set_("display.energy", "off", "alltime")
        code, o = run("whatif", "--usage-json", U, "--model", "sonnet", "--effort", "medium")
        check("default compare from prefs", "haiku-5-5:low" in o and "opus-5-5:high" in o)
        code, o = run("whatif", "--usage-json", "{bad", "--model", "x", "--effort", "low")
        check("bad json rejected", code != 0)

        # ---- credits / eta
        code, o = run("credits", "--estimate-tokens", "3M", "--model", "sonnet")
        check("credits no calibration", code == 0 and "Credits to buy" in o and "$" in o)
        units.add_reading(10, "5h", 1e6)
        code, o = run("credits", "--estimate-tokens", "3M", "--model", "sonnet", "--remaining-percent", "20", "--json")
        j = json.loads(o)
        check("credits plan covers part", 0 < j["credits_to_buy"] < j["list_cost_usd"])
        code, o = run("eta", "--turns", "10", "--model", "sonnet", "--effort", "medium")
        check("eta from eval durations", code == 0 and "3m" in o and "test runs" in o)
        code, o = run("eta", "--turns", "10")
        check("eta without any data says so", code == 1 and "No time data" in o)

        # ---- logs: sessions, duplicates, cache rewrite, mismatch, plan jump
        t0 = datetime.now(timezone.utc) - timedelta(hours=3)
        proj_a, proj_b = os.path.join(tmp, "projA"), os.path.join(tmp, "projB")
        for i in range(6):  # six normal sessions of 4 requests
            rows_ = [(t0 + timedelta(minutes=10 * i + k), "claude-sonnet-5-5", 100, 1000, 20000, 500, None) for k in range(4)]
            write_log(claude, proj_a, "s%d" % i, rows_)
        write_log(claude, proj_b, "big", [(t0 + timedelta(minutes=k), "claude-sonnet-5-5", 100, 5000, 900000, 9000, None) for k in range(4)])
        dupt = t0 + timedelta(minutes=1)
        write_log(claude, proj_a, "s0", [(dupt, "claude-sonnet-5-5", 100, 1000, 20000, 500, "m-s0-0")] * 2)
        write_log(claude, proj_b, "rw", [(t0, "claude-opus-5-5", 10, 50, 100, 10, None),
                                         (t0 + timedelta(minutes=30), "claude-opus-5-5", 10, 40000, 100, 10, None)])
        sl = os.path.join(claude, "token-budget-runner")
        os.makedirs(sl)
        with open(os.path.join(sl, "statusline.jsonl"), "w") as f:
            for i, (pct, mins) in enumerate([(1, 0), (2, 8), (3, 18), (4, 28), (5, 38), (6, 48), (20, 49)]):
                f.write(json.dumps({"ts": iso(t0 + timedelta(minutes=mins)), "five_hour_pct": pct, "five_hour_resets_at": 1,
                                    "session_id": "s0", "model": "claude-opus-5-5"}) + "\n")
        code, o = run("audit", "--since", "1d", "--claude-dir", claude)
        check("audit lists projects", code == 0 and "projA" in o and "projB" in o)
        code, o = run("audit", "--since", "1d", "--claude-dir", claude, "--json")
        d = json.loads(o)
        kinds = [f["check"] for f in d["findings"]]
        check("audit duplicate rows counted", d["dropped_duplicate_rows"] == 2 and "duplicate_rows" in kinds)
        check("audit odd tokens/request session", "tokens_per_request" in kinds and any("big" in f["text"] for f in d["findings"]))
        check("audit plan jump outlier", "plan_jump" in kinds)
        check("audit model mismatch", "model_mismatch" in kinds)
        check("audit cache rewrite", "cache_rewrite" in kinds)
        check("every finding has a tip", all(f["tip"] and f["text"] for f in d["findings"]))
        code, o = run("audit", "--since", "1d", "--claude-dir", os.path.join(tmp, "empty"))
        check("audit with no logs does not crash", code == 0 and "No usage found" in o)

        # ---- tips
        code, o = run("tips", "--since", "1d", "--claude-dir", claude)
        check("tips cache rewrite + mismatch", code == 0 and "prompt cache" in o and "asked for" in o)

        # ---- summary
        start = datetime.now(timezone.utc) - timedelta(hours=2)
        make_task(root, start)
        write_log(claude, root, "t1", [(start + timedelta(minutes=2 * k), "claude-sonnet-5-5", 200, 3000, 40000, 800, None) for k in range(5)])
        code, o = run("summary", "--root", root, "--claude-dir", claude, "--no-record")
        check("summary sections", code == 0 and "Task summary: Demo task" in o and "Spend:" in o and "What if" in o and "Tips" in o)
        check("summary tier tip", "Step 1" in o and "first try" in o)
        check("summary estimate ratio", "26%" in o or "of plan" in o)
        check("summary before-skill line present", "Before this skill" in o)
        code, o = run("summary", "--root", root, "--claude-dir", claude, "--no-record", "--less")
        check("summary less is at most 5 lines", code == 0 and 1 <= len(o.strip().splitlines()) <= 5)
        code, o = run("summary", "--root", root, "--claude-dir", claude, "--no-record", "--json")
        j = json.loads(o)
        check("summary json", j["steps_done"] == 2 and j["measured"] and j["estimate_total"] == 700000)
        code, o = run("summary", "--root", root, "--claude-dir", claude, "--no-record", "--advanced")
        check("summary advanced", "weights" in o and "step 1" in o)
        code, o = run("summary", "--root", os.path.join(tmp, "nothing"))
        check("summary missing folder", code != 0)
        # before-skill comparison with history 10 days earlier
        old = datetime.now(timezone.utc) - timedelta(days=10)
        for i in range(4):
            write_log(claude, os.path.join(tmp, "old"), "old%d" % i, [(old + timedelta(hours=i, minutes=k), "claude-sonnet-5-5", 100, 1000, 10000, 300, None) for k in range(3)])
        with open(os.path.join(home, "history.jsonl"), "w") as f:
            f.write(json.dumps({"root": "/elsewhere", "started": iso(old + timedelta(days=5))}) + "\n")
        code, o = run("summary", "--root", root, "--claude-dir", claude, "--no-record")
        check("before-skill average shown", "Before this skill you used about" in o)
        code, o = run("summary", "--root", root, "--claude-dir", claude)
        check("history recorded once", sum(1 for l in open(os.path.join(home, "history.jsonl"))) == 2)
        os.makedirs(os.path.join(tmp, "tests", "baselines", "b1"))
        code, o = run("summary", "--root", root, "--claude-dir", claude, "--no-record", "--baselines", os.path.join(tmp, "tests", "baselines"))
        check("baselines noted", "baselines" in o.lower())
        test_gaps(tmp, home)
        os.chdir(HERE)
    n, ok = len(RESULTS), sum(RESULTS)
    print("%d checks, %d passed, %d failed" % (n, ok, n - ok))
    return 0 if ok == n else 1


if __name__ == "__main__":
    sys.exit(main())
