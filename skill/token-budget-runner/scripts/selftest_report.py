#!/usr/bin/env python3
"""Offline tests for report.py (whatif, summary, tips, credits, eta, audit) with synthetic logs."""
import contextlib
import io
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import report  # noqa: E402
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
        os.chdir(HERE)
    n, ok = len(RESULTS), sum(RESULTS)
    print("%d checks, %d passed, %d failed" % (n, ok, n - ok))
    return 0 if ok == n else 1


if __name__ == "__main__":
    sys.exit(main())
