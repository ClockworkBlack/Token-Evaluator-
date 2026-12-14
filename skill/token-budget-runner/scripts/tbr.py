#!/usr/bin/env python3
"""Budget, checkpoint and handoff helper for the token-budget-runner skill.

Each command finds the task folder by walking up from the current folder to
the nearest one holding handoff/ROOT, or takes --root. Exit codes: 0 ok,
1 a check failed, 2 usage error, 3 the gate says STOP.

  tbr.py mode [interactive|go]       [--clear]       the default mode, or the question to ask (explained the first time)
  tbr.py init "<task name>" < request.txt      save the request verbatim, create handoff/
  tbr.py decision < note.txt                   append a user decision verbatim
  tbr.py check N -- <command ...>              run a done-when check, keep its output as evidence
  tbr.py check N --sh "<shell command>"        the same, through the shell
  tbr.py log N <status> "<MEASURED|ESTIMATED ...>" [file ...]
  tbr.py gate --budget B --spent S|auto (--next H | --turns T) [--step N] [--reserve R] [--unit tokens|weighted]
  tbr.py estimate --turns T (--context C | --from claude|codex | --usage SNAP [--usage SNAP2])
                  [--growth G --output O --factor F]
  tbr.py plan                                  check handoff/PLAN.md (gate G1)
  tbr.py seal                                  check HANDOFF.md against the plan and ledger, then seal it
  tbr.py verify                                check every recorded file against the last checkpoint
  tbr.py status                                the resume brief: request, decisions, each step's state,
                                               the next step, and any file that changed since the checkpoint
  tbr.py complete                              mark the task finished
  tbr.py schedule --tool claude|codex [--at <time>|auto] [--model M --effort E]
                                               resume prompt + scheduler commands
  tbr.py report [--verdict accepted|partial|rejected] [--note TEXT] [--probe]
                                               estimates against measured spend, per step and in total, checks
                                               passed and plan % used; filed in the evaluator's history
  tbr.py standards [--set key=value ...] [--project]
                                               the defaults Make It Go mode runs by
  tbr.py permissions [--apply] [--project DIR | --user] [--readonly]
                                               allow rules so the skill's own commands never ask for approval

Every command that changes the task folder's records also rewrites handoff/MANIFEST.sha256 (a
checkpoint), so `verify` and `status` work after a stop at any moment, not only after `seal`.

Python 3.8+, standard library only.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
HEADINGS = ["Original request", "Decisions and constraints", "Done", "In progress", "Remaining steps",
            "Next action", "Open questions", "Budget", "Resume prompt"]
MANIFEST = "MANIFEST.sha256"
RESUME_LOG = "resume.log"
SKIP_DIRS = ("handoff", "node_modules", "__pycache__", "venv")


def die(msg, code=2):
    sys.stderr.write(msg.rstrip() + "\n")
    sys.exit(code)


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def find_root(given):
    if given:
        root = os.path.abspath(given)
        if not os.path.isfile(os.path.join(root, "handoff", "ROOT")):
            die("No handoff/ROOT in %s. Run `tbr.py init` there first." % root)
        return root
    d = os.getcwd()
    while True:
        if os.path.isfile(os.path.join(d, "handoff", "ROOT")):
            return d
        up = os.path.dirname(d)
        if up == d:
            die("No handoff/ folder here or above. Run `tbr.py init` in the task folder, or pass --root.")
        d = up


def hp(root, *parts):
    return os.path.join(root, "handoff", *parts)


def rel(root, path):
    """Path as recorded: relative to the task folder with / separators, or absolute if outside it."""
    a = os.path.abspath(path)
    r = os.path.relpath(a, root)
    if r == os.pardir or r.startswith(os.pardir + os.sep):
        return a.replace(os.sep, "/")
    return r.replace(os.sep, "/")


def resolve(root, recorded):
    return recorded if os.path.isabs(recorded) else os.path.join(root, *recorded.split("/"))


def read_lines(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return [line.rstrip("\r\n") for line in f]
    except OSError:
        return []


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# ------------------------------------------------------------------ init / decision

MODES = ("interactive", "go")
# Older names, kept so saved choices and old commands still work: Interactive Project is now part of
# Interactive, and Skip is now part of Make It Go.
MODE_ALIASES = {"project": "interactive", "skip": "go"}
MODE_CHOICES = MODES + tuple(MODE_ALIASES)
MODE_NAMES = {"interactive": "Interactive", "go": "Make It Go"}
MODE_INIT = {
    "interactive": "Interactive: estimate and plan first, show them, and wait for the user's go-ahead before step 1. "
                   "Every build decision is asked as a card whose options come from the evaluation "
                   "(`evaluate.py route`, defaults/routing.json, `report.py whatif`), each naming a model and an "
                   "effort, recommended option first. Steps that need a different tier run in child sessions opened "
                   "automatically at that model and effort and named with `orchestrate.py name`. After the task, "
                   "`tbr.py report` and `report.py summary --root R` are mandatory (usage, time, weekly and "
                   "5-hour plan %).",
    "go": "Make It Go: run without stopping to ask. The best default model and effort for each step comes from "
          "defaults/routing.json (`evaluate.py route`); evaluations run where useful without asking; every "
          "question gets the recommended option, recorded with `tbr.py decision`; child sessions open and switch "
          "automatically, and this orchestrator session may read and message all of them. After the task, "
          "`tbr.py report` is shown unless the standards say never.",
}


def norm_mode(m):
    m = (m or "").strip().lower()
    m = MODE_ALIASES.get(m, m)
    return m if m in MODES else ""


def project_root_of(path):
    """The git root that holds path, else path itself."""
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=path, capture_output=True, text=True, timeout=10)
        if out.returncode == 0 and out.stdout.strip():
            return os.path.abspath(out.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return path


def apply_go_setup(root):
    """Make It Go setup for a task: allow rules for the skill's scripts and session tools, and the prompt hook."""
    try:
        import io
        import contextlib
        proj = project_root_of(root)  # Claude Code reads .claude/settings.json at the project (git) root
        with contextlib.redirect_stdout(io.StringIO()):
            cmd_permissions(argparse.Namespace(apply=True, project=proj, user=False, readonly=False, sessions="all"))
        hk = subprocess.run([sys.executable, os.path.join(HERE, "handover.py"), "hook", "--apply"], capture_output=True,
                            text=True, cwd=proj, timeout=30)
        if hk.returncode == 0:
            print(hk.stdout.strip())
        print("Permission rules for the skill's own scripts (tbr.py, token_counter.py, evaluator.py) and for the "
              "session tools (list, read, open, name, tag and message sessions, send later) were added to %s." %
              os.path.join(proj, ".claude", "settings.json"))
    except BaseException as e:
        print("Could not add the permission rules for the skill's scripts (%s); run `tbr.py permissions --apply`." % e)
    print("Important: this skill cannot change Claude Code's own permission mode. For prompts outside the skill's "
          "own scripts you must choose it yourself, for example auto-accept or bypass permissions in Claude "
          "Code's mode switcher, or the `--permission-mode` flag. It has not approved everything for you.")


def setup_init_notes():
    """Reminders printed by init when the cards were skipped: first task, or a later task with no saved mode."""
    try:
        due, _why = setup_due()
        if due:
            print("WARNING: the setup cards were not recorded as asked in this session. Run `tbr.py setup`, ask them as cards, "
                  "then `tbr.py setup --done` (or `--apply`). The mode below was not chosen by the user through a card.")
        else:
            sid = current_session_id()
            merged, _src = standards()
            if sid and int(setup_marker().get(sid, {}).get("tasks", 0)) >= 1 and merged.get("mode_default") not in MODES:
                print("NOTE: this session has already started a task. If this is a different task and the user was not asked, "
                      "run `tbr.py setup --new-task` and ask its two cards (mode, keep).")
        setup_mark(tasks_delta=1, asked=False)
    except Exception:
        pass


def cmd_init(a):
    setup_init_notes()
    root = os.path.abspath(a.root or os.getcwd())
    req = hp(root, "context", "request.md")
    if os.path.exists(req) and not a.force:
        die("handoff/context/request.md already exists. This task was started before: run `tbr.py status`, "
            "or pass --force to start over.")
    data = sys.stdin.buffer.read()
    if not data.strip():
        die("The request is empty. Pipe the user's request in verbatim: tbr.py init \"name\" < request.txt")
    for sub in ("context", "checks"):
        os.makedirs(hp(root, sub), exist_ok=True)
    with open(req, "wb") as f:
        f.write(data)
    with open(hp(root, "ROOT"), "w", encoding="utf-8") as f:
        f.write("%s\n%s\n%s\n" % (root, a.name, now_iso()))
    if not os.path.exists(hp(root, "LEDGER.md")):
        with open(hp(root, "LEDGER.md"), "w", encoding="utf-8") as f:
            f.write("step | status | spend | files | time\n")
    open(hp(root, "ARTIFACTS.txt"), "a").close()
    if getattr(a, "auto_archive", None):
        with open(hp(root, "session-choices.json"), "w", encoding="utf-8") as f:
            json.dump({"handover.auto_archive": a.auto_archive}, f)
            f.write("\n")
    for stale in ("SEALED", "COMPLETE"):
        if os.path.exists(hp(root, stale)):
            os.remove(hp(root, stale))
    mode = norm_mode(a.mode) or norm_mode(standards()[0].get("mode_default")) or "interactive"
    with open(hp(root, "MODE"), "w", encoding="utf-8") as f:
        f.write(mode + "\n")
    start = {"event": "init", "plan_pct": plan_reading(probe=a.probe)}
    start.update(quiet_measure())
    metric(root, start)
    checkpoint(root)
    print("Started '%s' in %s; request saved verbatim (%d bytes). Mode: %s." % (a.name, root, len(data), mode))
    print(MODE_INIT[mode])
    if mode == "go":
        apply_go_setup(root)
    return 0


def cmd_decision(a):
    root = find_root(a.root)
    data = sys.stdin.buffer.read()
    if not data.strip():
        die("Nothing to record. Pipe the user's words in verbatim.")
    with open(hp(root, "context", "decisions.md"), "ab") as f:
        f.write(("\n--- %s ---\n" % now_iso()).encode("utf-8") + data + (b"" if data.endswith(b"\n") else b"\n"))
    checkpoint(root)
    print("Decision recorded verbatim (%d bytes) in handoff/context/decisions.md." % len(data))
    return 0


# ------------------------------------------------------------------ check / log

def cmd_check(a, extra):
    root = find_root(a.root)
    if a.sh:
        shown, run = a.sh, dict(args=a.sh, shell=True)
    elif extra:
        shown, run = " ".join(extra), dict(args=extra, shell=False)
    else:
        die("Give the check command after -- or with --sh.")
    try:
        r = subprocess.run(cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **run)
        output, code = r.stdout.decode("utf-8", "replace"), r.returncode
    except OSError as e:
        output, code = "could not run: %s\n" % e, 127
    path = hp(root, "checks", "step-%s.txt" % a.step)
    with open(path, "a", encoding="utf-8") as f:
        f.write("$ %s\n%s%s[exit %d] %s\n\n" % (shown, output, "" if output.endswith("\n") or not output else "\n",
                                             code, now_iso()))
    lines = output.splitlines()
    if len(lines) > 30:
        print("... (%d more lines in handoff/checks/step-%s.txt)" % (len(lines) - 30, a.step))
    print("\n".join(lines[-30:]))
    checkpoint(root)
    print("[exit %d] evidence: handoff/checks/step-%s.txt" % (code, a.step))
    return code


def cmd_log(a):
    root = find_root(a.root)
    if not re.match(r"^(MEASURED|ESTIMATED)\b", a.spend.strip()):
        die("Spend must start with MEASURED or ESTIMATED, e.g. \"MEASURED 41,200 tokens (token_counter session)\".")
    recorded = []
    for p in a.files:
        cand = [os.path.abspath(p), os.path.join(root, p)]
        hit = next((c for c in cand if os.path.exists(c)), None)
        if hit is None:
            die("File not found: %s. Log only files that exist." % p)
        recorded.append(rel(root, hit))
    if any("\n" in r for r in recorded):
        die("File names with line breaks cannot be recorded.")
    ledger_add(root, a.step, a.status, a.spend.strip(), ", ".join(recorded) or "-")
    row = {"event": "log", "step": str(a.step), "status": a.status}
    row.update(quiet_measure())
    metric(root, row)
    known = set(read_lines(hp(root, "ARTIFACTS.txt")))
    with open(hp(root, "ARTIFACTS.txt"), "a", encoding="utf-8") as f:
        for r in recorded:
            if r not in known:
                f.write(r + "\n")
                known.add(r)
    n = checkpoint(root)
    print("Logged step %s (%s); %d file(s) recorded; checkpoint covers %d files." % (
        a.step, a.status, len(recorded), n))
    return 0


# ------------------------------------------------------------------ gate / estimate

def amount(text):
    m = re.match(r"^\s*\$?\s*([0-9][0-9,_]*(?:\.[0-9]+)?)\s*([kKmM]?)\s*%?\s*$", str(text))
    if not m:
        die("Not a number: %s (use e.g. 120000, 120k, 1.5M, 35%%, $2.50)" % text)
    return float(m.group(1).replace(",", "").replace("_", "")) * {"": 1, "k": 1e3, "m": 1e6}[m.group(2).lower()]


def fmt(x):
    return format(int(round(x)), ",") if abs(x) >= 100 else ("%.2f" % x).rstrip("0").rstrip(".")


def ledger_add(root, step, status, spend, files):
    with open(hp(root, "LEDGER.md"), "a", encoding="utf-8") as f:
        f.write(" | ".join([str(step), status, spend, files, now_iso()]) + "\n")


def measured_session(session=None, quiet=False):
    """This session's figures from the Claude Code log (token_counter.py), or exit with what to do."""
    sys.path.insert(0, HERE)
    import token_counter as tc
    ns = argparse.Namespace(tool="claude", claude_dir=tc.default_claude_dir(), codex_dir=tc.default_codex_dir())
    try:
        recs = tc.load(ns, tc.new_stats(), {})
        sid, sel = tc.pick_session(recs, "claude", session)
    except SystemExit:
        sel = None
    if not sel:
        if quiet:
            raise SystemExit(1)
        die("No Claude Code session log found, so spend cannot be measured here. Pass --spent with a number.")
    return sid, tc.session_stats(sel)


def cmd_gate(a):
    if a.budget is None:
        # the task's budget, as set with `tbr.py budget`
        try:
            with open(hp(find_root(a.root), "BUDGET.json"), encoding="utf-8") as f:
                b = json.load(f)
        except (OSError, ValueError):
            die("No --budget, and no budget set for this task. Run `tbr.py budget` and ask the user as a card, then "
                "`tbr.py budget \"<amount>\"`, or pass --budget.")
        a.budget = str(b["amount"])
        if a.unit is None or a.unit == b["unit"]:
            a.unit, a.window = b["unit"], a.window or b.get("window")
        elif a.unit == "usd" and b.get("usd") is not None:
            a.budget = str(b["usd"])     # the task's budget, as converted to dollars when it was set
        else:
            die("This task's budget is %s; leave out --unit to gate in that unit, or pass --budget." % b["given"])
        print("BUDGET %s (set for this task)" % b["given"])
    a.unit = a.unit or "tokens"
    weighted = a.unit == "weighted"
    dollars = a.unit in ("usd", "points")
    budget = amount(a.budget)
    if a.unit == "points":
        # A plan-percent budget, gated in dollars through the calibration model.
        _w, per, note = point_dollars(a.window)
        print("CALIBRATED %s; budget %s points = $%.2f" % (note, fmt(budget), budget * per))
        budget = budget * per
        if a.reserve is not None:
            a.reserve = str(amount(a.reserve) * per)
    stats, est, est_raw = None, None, None
    if str(a.spent).lower() == "auto" or a.turns is not None:
        sid, stats = measured_session(a.session)
    unit_name = "dollars at list price" if dollars else ("weighted tokens" if weighted else "tokens")
    if str(a.spent).lower() == "auto":
        if dollars and stats.get("spent_usd") is None:
            die("This session uses a model with no price on file; `token_counter.py rates --save` learns it.")
        key = "spent_usd" if dollars else ("spent_effective" if weighted else "spent_tokens")
        spent = float(stats[key])
        print("MEASURED spend of session %s: %s %s over %d requests" % (
            sid, fmt(spent), unit_name, stats["requests"]))
        # A task begun partway through a session counts only what the session spent after the task's init.
        try:
            start = next((r for r in metrics(find_root(a.root)) if r.get("event") == "init"), None)
        except SystemExit:
            start = None
        mkey = "spent_weighted" if key == "spent_effective" else key
        if start and start.get("session") == sid and start.get(mkey) is not None and not a.whole_session:
            spent -= float(start[mkey])
            print("MEASURED spend of this task (since its init, when the session had spent %s): %s %s" % (
                fmt(float(start[mkey])), fmt(spent), unit_name))
    else:
        spent = amount(a.spent)
    if a.next is not None:
        nxt = amount(a.next)
    elif a.turns is not None:
        t = int(a.turns)
        if t < 1:
            die("--turns must be at least 1 (tool calls + 1).")
        growth = stats["growth_per_request"] if a.growth is None else amount(a.growth)
        output = stats["output_per_request"] if a.output is None else amount(a.output)
        raw, wtd = estimate_cost(stats["context_now"], growth, output, t, read_weight=stats.get("read_weight", 0.1),
                                 long_prompt=stats.get("long_prompt"))
        factor, why = learned_factor() if not a.no_learned else (1.0, None)
        est_raw = (raw, wtd)
        raw, wtd = raw * factor, wtd * factor
        est = (raw, wtd)
        if dollars:
            sys.path.insert(0, HERE)
            import token_counter as tc
            price = tc.rate(stats.get("main_model"))[1]
            if price is None:
                die("No price on file for %s; `token_counter.py rates --save` learns it." % stats.get("main_model"))
            nxt = wtd * 2.0 * price / 1e6
        else:
            nxt = wtd * 2.0 if weighted else raw * 1.5
        print("ESTIMATED next step, %d requests: high %s %s (context %s, growth %s, output %s per request, MEASURED%s)" % (
            t, fmt(nxt), unit_name, fmt(stats["context_now"]), fmt(growth), fmt(output),
            "; corrected " + why if why else ""))
    else:
        die("Give --next <the step's high estimate> or --turns <requests the step will take>.")
    reserve = amount(a.reserve) if a.reserve is not None else 0.10 * budget
    need, limit = spent + nxt, budget - reserve
    word = "GO" if need <= limit else "STOP"
    print("%s: spent %s + next step (high) %s = %s %s budget %s - reserve %s = %s" % (
        word, fmt(spent), fmt(nxt), fmt(need), "<=" if word == "GO" else ">", fmt(budget), fmt(reserve), fmt(limit)))
    if word == "GO":
        high = plan_above_stop()
        if high:
            word = "STOP"
            print("STOP: plan usage %s is at or above stop_at_plan_pct (%s, `tbr.py standards`)." % (high[0], high[1]))
    if word == "STOP":
        print("Do not start the step. Write the handoff, then `tbr.py seal`.")
    elif a.step is not None:
        root = find_root(a.root)
        ledger_add(root, a.step, "started", "-", "-")
        row = {"event": "gate", "step": str(a.step), "unit": a.unit, "est_high": nxt, "turns": a.turns,
               "est_uncorrected_tokens": est_raw[0] if est else None, "est_uncorrected_weighted": est_raw[1] if est else None,
               "est_expected_tokens": est[0] if est else None, "est_expected_weighted": est[1] if est else None}
        if stats is not None:
            row.update(measure_row(sid, stats))
        else:
            row["spent_given"] = spent
        metric(root, row)
        checkpoint(root)
    return 0 if word == "GO" else 3


# ------------------------------------------------------------------ budget: explain it, take any amount

WINDOW_NAMES = {"seven_day": "weekly", "five_hour": "5-hour", "seven_day_opus": "weekly Opus", "seven_day_sonnet": "weekly Sonnet"}

BUDGET_TEXT = """The budget is a cap on how much of your plan this task may use before I stop and leave a handoff.
You can give it in three units:

  - Percent of your %(window_name)s limit%(reading)s.
  - Dollars at list price, which is how the skill measures spend.
  - Tokens.

Any amount works, for example %(examples)s. A percent here is how many points of the limit
this task may use, not the level to stop at: every task already stops when the plan reaches %(stop)s%%.

Or say "use the estimate": the budget is then what this task is estimated to need (the plan's high
total, plus the reserve so it fits), the normal amount a task like this runs to."""


def parse_budget(text, window=None):
    """(amount, unit, window) from text such as 3%, 3 points, $20, 20 usd, 500k, 1.5M tokens, 800k weighted."""
    t = str(text).strip().lower().replace(" ", "")
    for word in ("ofweekly", "weekly", "ofthe5-hour", "5-hour", "of5-hour", "5hour"):
        if t.endswith(word):
            window = window or ("five_hour" if "5" in word else "seven_day")
            t = t[:-len(word)]
    if t.endswith("%") or re.search(r"(points?|pts?|pct|percent)$", t):
        unit = "points"
    elif t.startswith("$") or re.search(r"(usd|dollars?)$", t):
        unit = "usd"
    elif t.endswith("weighted"):
        unit = "weighted"
    else:
        unit = "tokens"
    num = re.sub(r"(points?|pts?|pct|percent|usd|dollars?|weighted|tokens?|%|\$)", "", t)
    if not re.fullmatch(r"[0-9][0-9,_]*(\.[0-9]+)?[km]?", num):
        die("Not an amount: %r. Give it with its unit, e.g. 3%%, $20, 500k tokens." % text)
    return amount(num), unit, window


def binding_window(ws):
    """The plan window a task fills first: the calibrated window whose point buys the fewest dollars (lowest
    usd_per_point_low). Measured on a Pro plan (7 Dec 2026): the 5-hour window, about 12 points an agent against
    about 2 weekly points, so the 5-hour window stopped the work long before the weekly one. With one calibrated
    window it is that window; with none, None."""
    best = None
    for name, e in (ws or {}).items():
        try:
            v = float(e["usd_per_point_low"])
        except (KeyError, TypeError, ValueError):
            continue
        if best is None or v < best[0]:
            best = (v, name)
    return best[1] if best else None


def budget_figures(value, unit, window):
    """The budget in all three units, labelled. Percent <-> dollars at the lowest measured dollars per point (a task
    then stops early rather than late); tokens <-> dollars at this session's measured dollars per token."""
    m = calibration_model() or {}
    ws = m.get("windows") or {}
    w = window or binding_window(ws) or ("seven_day" if "seven_day" in ws or not ws else sorted(ws)[0])
    e = ws.get(w)
    low = float(e["usd_per_point_low"]) if e else None
    me = quiet_measure()
    per_token = (me["spent_usd"] / me["spent_tokens"]) if me.get("spent_usd") and me.get("spent_tokens") else None
    usd = {"usd": value, "points": value * low if low else None,
           "tokens": value * per_token if per_token else None}.get(unit)
    out = {"window": w, "usd": usd, "usd_per_point_low": low, "usd_per_token": per_token,
           "lower_bound": bool(e and e.get("lower_bound"))}
    out["points"] = value if unit == "points" else (usd / low if usd is not None and low else None)
    out["tokens"] = value if unit == "tokens" else (usd / per_token if usd is not None and per_token else None)
    return out


NORMAL_WORDS = ("estimate", "the estimate", "normal", "usual", "auto", "plan", "use the estimate", "normal amount")


def normal_budget(root, reserve_text):
    """(amount, unit, note): what this task is estimated to need, so it fits with the reserve left over: the plan's
    high total, else the median of past tasks' measured cost (tasks.jsonl)."""
    try:
        r = amount(reserve_text)
    except SystemExit:
        r = 10.0
    frac = r / 100.0 if "%" in str(reserve_text) else 0.10
    frac = min(max(frac, 0.0), 0.5)
    if root and os.path.exists(hp(root, "PLAN.md")):
        est = plan_estimates(root)
        cells = [st["fields"] for st in plan_steps(root)]
        if est:
            total = sum(est.values())
            dollars = any("$" in c for f in cells for c in f)
            unit = "usd" if dollars else "tokens"
            return (total / (1.0 - frac), unit,
                    "the plan's high total, %s for %d step%s, plus the %s reserve" % (
                        ("$%.2f" % total) if dollars else fmt(total) + " tokens", len(est), "" if len(est) == 1 else "s",
                        reserve_text))
    sys.path.insert(0, HERE)
    try:
        import evaluator as ev
        rows = [r for r in ev.read_jsonl(ev.hpath("tasks.jsonl")) if (r.get("total") or {}).get("usd")]
    except Exception:
        rows = []
    if rows:
        xs = sorted(r["total"]["usd"] for r in rows)
        med = xs[len(xs) // 2] if len(xs) % 2 else (xs[len(xs) // 2 - 1] + xs[len(xs) // 2]) / 2.0
        return (med / (1.0 - frac), "usd", "the median measured cost of your %d past task%s, $%.2f, plus the %s reserve; "
                "ESTIMATED: write the plan for a figure from this task" % (len(xs), "" if len(xs) == 1 else "s", med, reserve_text))
    die("Nothing to base the normal amount on yet: write the plan (handoff/PLAN.md, with an 'est high' column) first, "
        "or give an amount.")


def saved_budget_default(root, merged):
    """The budget saved with prefs.py (key budget.default, this project or All Time), if it can be used
    right now: '' means ask. 'normal' needs a written plan, so without one the user is asked."""
    try:
        import prefs
        value = str(prefs.get("budget.default", root) or "").strip()
    except Exception:
        return ""
    if not value or value.lower() == "ask":
        return ""
    if value.lower().strip('"\'') in NORMAL_WORDS:
        try:
            normal_budget(root, merged.get("reserve", "10%"))
        except SystemExit:
            return ""
    print("Using your saved default budget: %s (change it with `prefs.py set budget.default ...`)." % value)
    return value


def cmd_budget(a):
    try:
        root = find_root(a.root)
    except SystemExit:
        root = None
    merged = standards()[0]
    reading = plan_reading(a.probe)
    reading.pop("_read_at", None)
    a.amount = " ".join(a.amount or [])
    if not a.amount and not a.ask and not (root and os.path.exists(hp(root, "BUDGET.json"))):
        a.amount = saved_budget_default(root, merged)
    if not a.amount:
        saved = None
        if root and os.path.exists(hp(root, "BUDGET.json")) and not a.ask:
            with open(hp(root, "BUDGET.json"), encoding="utf-8") as f:
                saved = json.load(f)
            print("BUDGET %s (set %s). The gate uses it when --budget is left out." % (saved["given"], saved["ts"][:16]))
            return 0
        w = a.window or ("seven_day" if "seven_day" in reading or not reading else sorted(reading)[0])
        f = budget_figures(1, "points", w)
        name = WINDOW_NAMES.get(w, w)
        print("ASK the user as a card (AskUserQuestion, recommended option first, Other for a typed amount), showing this:\n")
        print(BUDGET_TEXT % {
            "window_name": name,
            "reading": " (your plan reading is at %g%% now)" % reading[w] if w in reading else "",
            "examples": "3%, $20 or 500k tokens",
            "stop": merged.get("stop_at_plan_pct", 90)})
        if f["usd_per_point_low"]:
            print("\nOn this account one %s point has been worth at least $%.2f%s, so a 3%% budget is $%.2f." % (
                name, f["usd_per_point_low"], " (a lower bound: other usage on the account was not all recorded)"
                if f["lower_bound"] else "", 3 * f["usd_per_point_low"]))
        else:
            print("\nNo plan point is calibrated yet, so a percent cannot be converted to spend; give dollars or tokens, "
                  "or calibrate first (`evaluator.py percent --save`, or `evaluator.py calibration add`).")
        try:
            nv, nu, nnote = normal_budget(root, merged.get("reserve", "10%"))
            print("The estimate here: %s (%s)." % ("$%.2f" % nv if nu == "usd" else fmt(nv) + " tokens", nnote))
        except SystemExit:
            print("The estimate is not known until the plan is written (`tbr.py budget estimate` then reads it).")
        print("With no answer, the standards' budget applies: %s." % merged.get("budget"))
        print("\nThen run `tbr.py budget \"<their amount>\"` (add --default to keep it for later tasks).")
        return 0
    normal = None
    if a.amount.strip().lower().strip('"\'') in NORMAL_WORDS:
        value, unit, normal = normal_budget(root, merged.get("reserve", "10%"))
        window = a.window
    else:
        value, unit, window = parse_budget(a.amount, a.window)
    if value <= 0:
        die("A budget must be more than zero.")
    f = budget_figures(value, unit, window)
    if unit == "points" and not f["usd_per_point_low"]:
        die("No calibrated plan point for %s, so a percent cannot be gated yet. Run `evaluator.py percent --save` or "
            "`evaluator.py calibration add --window %s --usd-per-point X`, or give the budget in dollars or tokens." % (f["window"], f["window"]))
    name = WINDOW_NAMES.get(f["window"], f["window"])
    shown = {"points": "%s%% of the %s limit" % (fmt(value), name), "usd": "$%.2f" % value,
             "tokens": "%s tokens" % fmt(value), "weighted": "%s weighted tokens" % fmt(value)}[unit]
    print("BUDGET %s%s" % (shown, " (the estimate: %s)" % normal if normal else ""))
    if unit != "weighted":
        if unit != "usd" and f["usd"] is not None:
            print("  = $%.2f at list price (%s)" % (f["usd"], "ESTIMATED at the lowest measured $%.2f a point%s" % (
                f["usd_per_point_low"], ", a lower bound" if f["lower_bound"] else "") if unit == "points"
                else "ESTIMATED at this session's measured $%.2f per million tokens" % (f["usd_per_token"] * 1e6)))
        if unit != "points" and f["points"] is not None:
            print("  = %.2f points of the %s limit (ESTIMATED at the lowest measured $%.2f a point)" % (
                f["points"], name, f["usd_per_point_low"]))
        if unit != "tokens" and f["tokens"] is not None:
            print("  = about %s tokens (ESTIMATED at this session's measured $%.2f per million tokens; the mix of "
                  "models and cache reads moves this a lot)" % (fmt(f["tokens"]), f["usd_per_token"] * 1e6))
    if f["window"] in reading and unit == "points":
        start = reading[f["window"]]
        print("  The %s reading is %g%% now; this budget ends at about %g%%%s." % (
            name, start, start + value, " (the standards stop every task at %s%%)" % merged.get("stop_at_plan_pct")
            if start + value >= float(merged.get("stop_at_plan_pct") or 100) else ""))
    row = {"given": shown + (" (the estimate)" if normal else ""), "amount": value, "unit": unit, "window": f["window"] if unit == "points" else None,
           "usd": f["usd"], "ts": now_iso()}
    if root:
        with open(hp(root, "BUDGET.json"), "w", encoding="utf-8") as fh:
            json.dump(row, fh, indent=1, sort_keys=True)
        checkpoint(root)
        print("Saved for this task: `tbr.py gate` without --budget uses it (--unit %s%s)." % (
            unit, " --window %s" % f["window"] if unit == "points" else ""))
    if a.default:
        user, _p = standards_paths()
        target = os.path.join(os.getcwd(), ".claude", "tbr-standards.json") if a.project else user
        try:
            with open(target, encoding="utf-8") as fh:
                cur = json.load(fh)
        except (OSError, ValueError):
            cur = {}
        if normal:
            die("The estimate is this task's own figure; keep a fixed amount as the default instead.")
        cur["budget"] = a.amount
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as fh:
            json.dump(cur, fh, indent=1, sort_keys=True)
        print("Default budget for later tasks: %s (%s)." % (a.amount, target))
    return 0


def usage_point(text, read_weight=0.1):
    """A usage snapshot: JSON text or a file holding it, {"requests": N, "tokens": {input, cacheWrite, cacheRead, output}}."""
    raw = text
    if os.path.isfile(text):
        with open(text, "r", encoding="utf-8") as f:
            raw = f.read()
    try:
        d = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
        t = d["tokens"]
        n = int(d["requests"])
        inp, cw, cr, out = (float(t.get(k, 0)) for k in ("input", "cacheWrite", "cacheRead", "output"))
    except (ValueError, KeyError, TypeError):
        die("Not a usage snapshot: expected JSON with \"requests\" and \"tokens\" (input, cacheWrite, cacheRead, output).")
    return {"n": n, "ctx": inp + cw + cr, "out": out, "eff": inp + 2.0 * cw + read_weight * cr + 5.0 * out}


def from_usage(snaps):
    """Context of the latest request, growth and output per request, and the weighted/raw ratio."""
    b = snaps[-1]
    if b["n"] < 1:
        die("The usage snapshot has no requests yet.")
    if len(snaps) == 1:
        return b["ctx"] / b["n"], None, b["out"] / b["n"], b["eff"] / max(1.0, b["ctx"] + b["out"]), b["n"]
    a = snaps[0]
    n2 = b["n"] - a["n"]
    if n2 < 1 or a["n"] < 1:
        die("Give the earlier snapshot first; the second must have more requests.")
    avg1, avg2 = a["ctx"] / a["n"], (b["ctx"] - a["ctx"]) / n2
    growth = max(0.0, (avg2 - avg1) / ((a["n"] + n2) / 2.0))
    raw = (b["ctx"] - a["ctx"]) + (b["out"] - a["out"])
    return avg2 + growth * (n2 - 1) / 2.0, growth, (b["out"] - a["out"]) / n2, (b["eff"] - a["eff"]) / max(1.0, raw), n2


def estimate_cost(context, growth, output, turns, write_weight=2.0, read_weight=0.1, long_prompt=None):
    """(raw tokens, weighted tokens) for the next `turns` requests.

    Each request re-reads the context so far from the cache (weight `read_weight`: 0.1 for Haiku 5.5, 0.05 for
    Sonnet 5.5 and Opus 5.5, 0.025 for Fable 5.2), adds `growth` new tokens that are written to the cache
    (weight `write_weight`), and produces `output` tokens (weight 5). `long_prompt` is (tokens, multiplier) on a
    model that charges more for a request whose prompt is over that size (Haiku 5.5: 100,000 tokens, x5 on every
    token kind of that request)."""
    t = turns
    ctx = t * context + growth * t * (t + 1) / 2.0
    raw = ctx + t * output
    if not long_prompt:
        return raw, read_weight * (ctx - growth * t) + write_weight * growth * t + 5.0 * output * t
    weighted = 0.0
    for i in range(int(t)):
        one = read_weight * (context + growth * i) + write_weight * growth + 5.0 * output
        weighted += one * (long_prompt[1] if context + growth * (i + 1) > long_prompt[0] else 1.0)
    return raw, weighted


def cmd_estimate(a):
    context, ratio, long_prompt = None, None, None
    growth = None if a.growth is None else float(amount(a.growth))     # given figures replace measured ones
    output = None if a.output is None else float(amount(a.output))
    read_weight = None if a.read_weight is None else float(a.read_weight)
    if a.usage:
        if len(a.usage) > 2:
            die("Give one or two --usage snapshots.")
        context, g, o, ratio, n = from_usage([usage_point(u, 0.1 if read_weight is None else read_weight) for u in a.usage])
        growth = g if growth is None else growth
        output = o if output is None else output
        print("MEASURED from %d usage snapshot%s (last %d requests): context %s, growth %s/request, output %s/request" % (
            len(a.usage), "" if len(a.usage) == 1 else "s", n, fmt(context),
            "unknown (default used; give two snapshots)" if growth is None else fmt(growth), fmt(output)))
    elif a.context is not None:
        context = amount(a.context)
    elif a.context_chars is not None or a.context_file:
        # No logs (the Claude apps, a new project): the context from its text, at the measured characters per INPUT
        # token (2.2; the 2.78 reply-text rate undercounts input, Update 1b corrections item 10).
        sys.path.insert(0, HERE)
        import token_counter as tc
        cpt = (calibration_model() or {}).get("chars_per_token") or {}
        if not cpt.get("input"):        # no measurement on file yet, or one filed before input was measured
            cpt = tc.chars_per_token()
        chars = 0.0
        if a.context_chars is not None:
            chars += amount(a.context_chars)
        for path in a.context_file or []:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                chars += len(f.read())
        # Text in the context is input: converted at the characters per INPUT token (reply text packs differently).
        per, src = tc.input_rate(cpt, getattr(a, "model", None))
        long_prompt = tc.model_extras(a.model).get("long_prompt") if getattr(a, "model", None) else None
        if read_weight is None and getattr(a, "model", None) and tc.table_id(a.model):
            read_weight = tc.rate(a.model)[0]         # the named model's own cache-read weight
        context = chars / per
        print("ESTIMATED context from %s characters at %.2f characters per input token (%s): %s tokens. "
              "`token_counter.py count FILE --model ID --exact` gives the exact count of a file (it sends the file to Anthropic)." % (fmt(chars), per, src, fmt(context)))
    elif a.source:
        sys.path.insert(0, HERE)
        import token_counter as tc
        ns = argparse.Namespace(tool=a.source, claude_dir=tc.default_claude_dir(), codex_dir=tc.default_codex_dir())
        recs = tc.load(ns, tc.new_stats(), {})
        sid, sel = tc.pick_session(recs, a.source, a.session)
        if not sel:
            die("No %s session log found. Pass --context with a measured or estimated context size." % a.source)
        s = tc.session_stats(sel)
        context = s["context_now"]
        growth = s["growth_per_request"] if growth is None else growth
        output = s["output_per_request"] if output is None else output
        ratio = s["effective_per_token"]
        read_weight = s.get("read_weight", 0.1) if read_weight is None else read_weight
        long_prompt = s.get("long_prompt")
        print("MEASURED from %s session %s: context %s, growth %s/request, output %s/request" % (
            a.source, sid, fmt(context), fmt(growth), fmt(output)))
    else:
        die("Give --context (tokens re-read per request), --context-chars / --context-file (text), --from claude|codex, "
            "or --usage <snapshot>.")
    growth = 1500.0 if growth is None else (growth if isinstance(growth, float) else amount(growth))
    output = 500.0 if output is None else (output if isinstance(output, float) else amount(output))
    t = int(a.turns)
    if t < 1:
        die("--turns must be at least 1 (tool calls + 1).")
    read_weight = 0.1 if read_weight is None else read_weight
    raw, weighted = estimate_cost(context, growth, output, t, float(a.write_weight), read_weight, long_prompt)
    factor = float(a.factor)
    if a.factor == "1.0" and not a.no_learned:
        lf, why = learned_factor()
        if why:
            factor = lf
            print("CORRECTED %s" % why)
    expected, weighted = raw * factor, weighted * factor
    print("ESTIMATED %d requests: expected %s tokens, high %s" % (t, fmt(expected), fmt(expected * 1.5)))
    print("  weighted (cache reads x%s, new context x%s, output x5): expected %s, high %s" % (
        ("%g" % read_weight), a.write_weight, fmt(weighted), fmt(weighted * 2.0)))
    print("  one re-write of the cached context would add about %s weighted; keep at least that in reserve "
          "when the budget is plan %% or weighted." % fmt(float(a.write_weight) * (context + growth * t)))
    if long_prompt and context + growth * t > long_prompt[0]:
        over = sum(1 for i in range(t) if context + growth * (i + 1) > long_prompt[0])
        print("  includes this model's long-prompt price: %d of the %d requests send over %s tokens and cost x%g on "
              "every token kind. A fresh, smaller context avoids it." % (over, t, fmt(long_prompt[0]), long_prompt[1]))
    return 0


# ------------------------------------------------------------------ plan (gate G1)

def plan_steps(root):
    steps = []
    for line in read_lines(hp(root, "PLAN.md")):
        if re.match(r"^\s*\|?\s*[1-9]\d*\s*\|", line):
            f = [x.strip() for x in line.strip().strip("|").split("|")]
            steps.append({"n": f[0], "fields": f})
    return steps


def ledger_rows(root):
    rows = []
    for line in read_lines(hp(root, "LEDGER.md"))[1:]:
        f = line.split(" | ")
        if len(f) >= 5:
            rows.append({"step": f[0].strip(), "status": f[1].strip(), "spend": " | ".join(f[2:-2]).strip(),
                         "files": f[-2].strip(), "time": f[-1].strip()})
    return rows


def step_states(root):
    """Latest ledger status of each step: 'done', 'started' (by `gate --step`), or whatever was logged."""
    return dict((r["step"], r["status"]) for r in ledger_rows(root))


def cmd_plan(a):
    root = find_root(a.root)
    lines = read_lines(hp(root, "PLAN.md"))
    if not lines:
        print("NOT OK: handoff/PLAN.md is missing or empty.")
        return 1
    text = "\n".join(lines)
    problems = []
    if not re.search(r"^\s*BUDGET\b.*\S", text, re.M):
        problems.append("no BUDGET line")
    if not re.search(r"^\s*SESSION\b.*\bNEEDS\b\s*\S", text, re.M):
        problems.append("no 'SESSION ... NEEDS <tier>' line")
    steps = plan_steps(root)
    if not steps:
        problems.append("no step rows (# | step | tier | model/effort | est high | done when)")
    seen = set()
    for st in steps:
        f = st["fields"]
        if f[0] in seen:
            problems.append("step %s appears twice" % f[0])
        seen.add(f[0])
        if len(f) < 6 or not all(f[:6]):
            problems.append("step %s: fill all 6 columns" % f[0])
            continue
        if f[2].upper() not in ("A", "B", "C", "D"):
            problems.append("step %s: tier must be A, B, C or D" % f[0])
        if "/" not in f[3]:
            problems.append("step %s: model/effort must look like sonnet/medium" % f[0])
    if not re.search(r"^\s*TOTAL\b.*\bFITS\b", text, re.M):
        problems.append("no 'TOTAL ... FITS' line")
    if problems:
        print("PLAN NOT OK:\n  - " + "\n  - ".join(problems))
        return 1
    checkpoint(root)
    print("PLAN OK: %d steps." % len(steps))
    return 0


# ------------------------------------------------------------------ checkpoint / seal / verify

def sections(text):
    found, current = {}, None
    for line in text.splitlines():
        m = re.match(r"^##\s+(.*?)\s*$", line)
        if m and not line.startswith("###"):
            current = m.group(1)
            found.setdefault(current, [])
        elif current is not None:
            found[current].append(line)
    return found


def section_text(found, heading):
    key = next((k for k in found if k.lower().startswith(heading.lower())), None)
    return None if key is None else "\n".join(found[key]).strip()


def is_none(text):
    return re.sub(r"[^a-z]", "", (text or "").lower()) in ("", "none", "nothing", "na", "no", "nothinghalfdone",
                                                            "nonehalfdone", "nothinginprogress")


def step_mentions(text):
    """Step numbers a section names: 'Step 2', 'steps 2-4', or a line that starts '2 |', '2.', '2:' or '2)'."""
    found = set()
    for m in re.finditer(r"(?im)^\s*(?:[-*+]\s*)?(?:\|\s*)?(?:step\s*)?(\d+)\s*(?:[|:.)\]]|[-–—]\s)", text or ""):
        found.add(m.group(1))
    for m in re.finditer(r"(?i)\bsteps?\s+((?:\d+\s*(?:,|and\b|&|to\b|-|–)?\s*)+)", text or ""):
        found.update(re.findall(r"\d+", m.group(1)))
        for lo, hi in re.findall(r"(\d+)\s*(?:to|-|–)\s*(\d+)", m.group(1)):
            if int(lo) < int(hi) <= int(lo) + 500:
                found.update(str(i) for i in range(int(lo), int(hi) + 1))
    return found


def handoff_problems(root):
    """What `seal` refuses: a missing part, or a HANDOFF.md that disagrees with the plan, ledger or decisions."""
    problems = []
    req = hp(root, "context", "request.md")
    if not os.path.isfile(req) or os.path.getsize(req) == 0:
        problems.append("handoff/context/request.md is missing or empty")
    path = hp(root, "HANDOFF.md")
    if not os.path.isfile(path):
        return problems + ["handoff/HANDOFF.md does not exist"]
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    if not text.lstrip().startswith("# HANDOFF"):
        problems.append("HANDOFF.md must start with '# HANDOFF'")
    found = sections(text)
    for h in HEADINGS:
        body = section_text(found, h)
        if body is None:
            problems.append("missing section '## %s'" % h)
        elif not body:
            problems.append("section '## %s' is empty (write 'none' if there is nothing)" % h)
    for r in read_lines(hp(root, "ARTIFACTS.txt")):
        if r.strip() and not os.path.exists(resolve(root, r.strip())):
            problems.append("recorded file is missing: %s" % r.strip())
    if problems:
        return problems
    steps, state = plan_steps(root), step_states(root)
    progress = section_text(found, "In progress")
    done = step_mentions(section_text(found, "Done"))
    rest = step_mentions(section_text(found, "Remaining steps")) | step_mentions(progress)
    if not steps:
        problems.append("handoff/PLAN.md has no step rows, so the handoff cannot be checked against the plan "
                        "(write the plan, run `tbr.py plan`)")
    for st in steps:
        n = st["n"]
        if state.get(n) == "done":
            if n not in done:
                problems.append("step %s is logged done but '## Done' does not name it (write 'Step %s: ...')" % (n, n))
        elif n not in rest:
            problems.append("step %s is not logged done but neither '## Remaining steps' nor '## In progress' names "
                            "it (copy its plan row)" % n)
    for n in sorted(k for k, v in state.items() if v == "started"):
        if is_none(progress) or n not in step_mentions(progress):
            problems.append("step %s was started and not logged done: give its exact state under '## In progress' "
                            "(write 'Step %s: ...')" % (n, n))
    dec = hp(root, "context", "decisions.md")
    if os.path.isfile(dec) and os.path.getsize(dec) > 0 and \
            "decisions.md" not in section_text(found, "Decisions and constraints"):
        problems.append("the user gave decisions, but '## Decisions and constraints' does not point to "
                        "handoff/context/decisions.md")
    if is_none(section_text(found, "Next action")):
        problems.append("'## Next action' must give one concrete action")
    if not re.search(r"\b(MEASURED|ESTIMATED)\b", section_text(found, "Budget")):
        problems.append("'## Budget' must label the spend MEASURED or ESTIMATED")
    prompt = " ".join(section_text(found, "Resume prompt").split())
    # The task folder: its absolute path, or the same folder relative to the project (git) root, so a public repo's
    # handoff need not carry a home folder, account or organisation ID.
    rel_root = os.path.relpath(root, project_root_of(root)).replace(os.sep, "/")
    if root not in prompt and not (rel_root != "." and re.search(r"(?<![\w./-])(?:\./)?%s(?![\w-])" % re.escape(rel_root), prompt)):
        problems.append("'## Resume prompt' must contain the task folder: %s (or, relative to the project, %s)" % (root, rel_root))
    # tbr.py: an absolute path, a project-relative one (skill/token-budget-runner/scripts/tbr.py), or ${CLAUDE_SKILL_DIR}/scripts/tbr.py.
    # The portable forms exist because an installed skill's real path can hold an organisation or account ID that must not be
    # written into a public repository.
    if not re.search(r"(?:/|[A-Za-z]:[\\/]|\$\{?CLAUDE_SKILL_DIR\}?/|\b[\w.-]+/)\S*?scripts/tbr\.py|(?:/|[A-Za-z]:[\\/])\S*tbr\.py", prompt):
        problems.append("'## Resume prompt' must give the path of tbr.py: the absolute path %s, a project-relative one such as "
                        "skill/token-budget-runner/scripts/tbr.py, or ${CLAUDE_SKILL_DIR}/scripts/tbr.py (use a relative or "
                        "${CLAUDE_SKILL_DIR} form in a public repository, where the real path may hold an organisation ID)"
                        % os.path.join(HERE, "tbr.py"))
    return problems


def manifest_files(root):
    files = set(r.strip() for r in read_lines(hp(root, "ARTIFACTS.txt")) if r.strip())
    skip = tuple(os.path.abspath(hp(root, n)) for n in (MANIFEST, MANIFEST + ".tmp", RESUME_LOG))
    for d, _dirs, names in os.walk(hp(root)):
        for n in names:
            full = os.path.join(d, n)
            if os.path.abspath(full) not in skip:
                files.add(rel(root, full))
    return sorted(f for f in files if os.path.isfile(resolve(root, f)))


def checkpoint(root):
    """Record the hash of every handoff file and every recorded output. The manifest is replaced in one
    step, so a stop while it is being written leaves the previous one intact."""
    files = manifest_files(root)
    if any("\n" in f for f in files):
        die("A file name contains a line break; rename it.", 1)
    tmp = hp(root, MANIFEST + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        for r in files:
            f.write("%s  %s\n" % (sha256(resolve(root, r)), r))
    os.replace(tmp, hp(root, MANIFEST))
    return len(files)


def verify(root):
    lines = read_lines(hp(root, MANIFEST))
    if not lines:
        return None, ["handoff/%s is missing or empty" % MANIFEST]
    bad, n = [], 0
    for line in lines:
        m = re.match(r"^([0-9a-f]{64}) [ *](.+)$", line)
        if not m:
            bad.append("unreadable manifest line: %s" % line[:80])
            continue
        n += 1
        path = resolve(root, m.group(2))
        if not os.path.isfile(path):
            bad.append("MISSING  %s" % m.group(2))
        elif sha256(path) != m.group(1):
            bad.append("CHANGED  %s" % m.group(2))
    return n, bad


def advice(root, bad):
    """One line per problem, saying which step to redo."""
    rows, out = ledger_rows(root), []
    for b in bad:
        name = b.split(None, 1)[1] if b.startswith(("MISSING", "CHANGED")) else None
        if name is None:
            out.append(b)
            continue
        owner = next((r["step"] for r in reversed(rows) if name in [x.strip() for x in r["files"].split(", ")]), None)
        if owner is not None:
            out.append("%s  -> recorded by step %s: redo step %s, then log it again" % (b, owner, owner))
        elif name.startswith("handoff/"):
            out.append("%s  -> a record changed outside tbr.py; check it against the ledger before going on" % b)
        else:
            out.append("%s  -> rebuild it with the step that made it" % b)
    return out


def last_mark(root):
    """Epoch time of the last ledger row (a step started or logged), else of `init`."""
    rows = ledger_rows(root)
    stamp = rows[-1]["time"] if rows else (read_lines(hp(root, "ROOT")) + ["", "", ""])[2]
    try:
        return datetime.fromisoformat(stamp).timestamp()
    except ValueError:
        return None


def loose_files(root, limit=20):
    """Files in the task folder that no step recorded and that changed since the last ledger row:
    what an interrupted step may have left half-written."""
    since = last_mark(root)
    if since is None:
        return [], 0
    known = set(r.strip() for r in read_lines(hp(root, "ARTIFACTS.txt")) if r.strip())
    hits, seen = [], 0
    for d, dirs, names in os.walk(root):
        dirs[:] = sorted(x for x in dirs if not x.startswith(".") and x not in SKIP_DIRS[1:]
                         and not (d == root and x == SKIP_DIRS[0]))
        for n in names:
            seen += 1
            if seen > 50000:
                break
            full = os.path.join(d, n)
            r = rel(root, full)
            try:
                st = os.stat(full)
            except OSError:
                continue
            if r not in known and st.st_mtime >= since:
                hits.append((r, st.st_size))
    hits.sort()
    return hits[:limit], len(hits)


def sealed_info(root):
    """(time sealed, still current?) or None. Current means no step was logged and HANDOFF.md was not edited since."""
    try:
        with open(hp(root, "SEALED"), "r", encoding="utf-8") as f:
            d = json.load(f)
        current = d.get("ledger_rows") == len(ledger_rows(root)) and d.get("handoff_sha256") == sha256(hp(root, "HANDOFF.md"))
        return d.get("time"), current
    except (OSError, ValueError):
        return None


def cmd_seal(a):
    root = find_root(a.root)
    problems = handoff_problems(root)
    if problems:
        if os.path.exists(hp(root, "SEALED")):
            os.remove(hp(root, "SEALED"))
            checkpoint(root)
        print("NOT SEALED. Fix these, then run seal again:")
        for p in problems:
            print("  - " + p)
        return 1
    with open(hp(root, "SEALED"), "w", encoding="utf-8") as f:
        json.dump({"time": now_iso(), "ledger_rows": len(ledger_rows(root)),
                   "handoff_sha256": sha256(hp(root, "HANDOFF.md"))}, f)
    checkpoint(root)
    n, bad = verify(root)
    if bad:
        print("Manifest written but does not verify:\n  " + "\n  ".join(bad))
        return 1
    print("SEALED: %d files recorded in handoff/%s and verified. HANDOFF.md agrees with the plan and ledger." % (n, MANIFEST))
    try:
        with open(hp(root, "HANDOFF.md"), encoding="utf-8", errors="replace") as f:
            if re.search(r"skills/synced/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", f.read()):
                print("NOTE: HANDOFF.md holds an installed-skill path with an account or organisation ID in it. If this repository is public, "
                      "replace it with ${CLAUDE_SKILL_DIR}/scripts/tbr.py (or skill/token-budget-runner/scripts/tbr.py) and seal again; "
                      "the seal accepts both.")
    except OSError:
        pass
    return 0


def cmd_verify(a):
    root = find_root(a.root)
    n, bad = verify(root)
    if bad:
        print("VERIFY FAILED (%d problem%s). Resolve these before any new work:" % (len(bad), "" if len(bad) == 1 else "s"))
        for b in advice(root, bad):
            print("  " + b)
        return 1
    print("VERIFIED: %d files match the last checkpoint." % n)
    return 0


# ------------------------------------------------------------------ status / complete

def show(label, path, limit=3000):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            text = f.read().strip()
    except OSError:
        text = ""
    if not text:
        print("%s: none" % label)
        return
    print("%s:" % label)
    for line in text[:limit].splitlines():
        print("  " + line)
    if len(text) > limit:
        print("  ... (%d more characters in the file: read it)" % (len(text) - limit))


def last_unattended(root):
    """One line about the last scheduled run (handoff/resume.log, written by the scheduled command), or None."""
    try:
        with open(hp(root, RESUME_LOG), "r", encoding="utf-8", errors="replace") as f:
            raw = f.read()
        d = json.loads(raw[raw.index("{"):raw.rindex("}") + 1]) if "{" in raw else None
    except (OSError, ValueError):
        return None
    if isinstance(d, list):
        d = next((x for x in reversed(d) if isinstance(x, dict) and x.get("type") == "result"), None)
    if not isinstance(d, dict):
        return "Last unattended run: no result in handoff/%s (it may still be running, or it failed to start)." % RESUME_LOG
    refused = d.get("permission_denials") or []
    what = sorted(set(json.dumps((x.get("tool_input") or {}).get("command") or x.get("tool_name"))[:80] for x in refused
                      if isinstance(x, dict)))
    line = "Last unattended run: %s, %s requests" % ("ended with an error" if d.get("is_error") else "finished", d.get("num_turns", "?"))
    if refused:
        line += "; %d command(s) REFUSED for lack of permission: %s. Allow them, or do that work another way." % (
            len(refused), "; ".join(what[:5]))
    return line + "."


def cmd_status(a):
    """The resume brief. Everything in it comes from files the scripts wrote, not from HANDOFF.md."""
    root = find_root(a.root)
    info = read_lines(hp(root, "ROOT"))
    print("Task: %s" % (info[1] if len(info) > 1 else "?"))
    print("Folder: %s" % root)
    print("Mode: %s" % task_mode(root))
    if os.path.exists(hp(root, "COMPLETE")):
        print("State: COMPLETE (%s). Nothing to resume." % (read_lines(hp(root, "COMPLETE")) or ["?"])[0])
        return 0
    show("Request (verbatim, handoff/context/request.md)", hp(root, "context", "request.md"))
    show("Decisions (verbatim, handoff/context/decisions.md)", hp(root, "context", "decisions.md"))
    steps, state, ledger = plan_steps(root), step_states(root), ledger_rows(root)
    words = {"done": "done", "started": "STARTED, NOT FINISHED", None: "not started"}
    if steps:
        print("Plan (handoff/PLAN.md) against the ledger:")
        for st in steps:
            v = state.get(st["n"])
            print("  %s | %s | %s" % (st["n"], words.get(v, v), " | ".join(st["fields"][1:2] if v == "done" else st["fields"][1:])))
        nxt = next((st["n"] for st in steps if state.get(st["n"]) != "done"), None)
        if nxt is None:
            print("Next step: none left. Run the final checks, then `tbr.py complete`.")
        elif state.get(nxt) == "started":
            print("Next step: %s. It was started and not logged done: redo it from its start." % nxt)
        else:
            print("Next step: %s." % nxt)
    else:
        print("Plan: none saved (handoff/PLAN.md).")
    extra = [r for r in ledger if r["step"] not in set(st["n"] for st in steps)]
    if extra:
        print("Ledger rows outside the plan:")
        for r in extra:
            print("  %s | %s | %s | %s" % (r["step"], r["status"], r["spend"], r["files"]))
    n, bad = verify(root)
    if n is None:
        print("Checkpoint: none (%s)." % bad[0])
        bad = []
    elif bad:
        print("Checkpoint: %d of %d recorded files DO NOT VERIFY. Resolve these before any new work:" % (len(bad), n))
        for b in advice(root, bad):
            print("  " + b)
    else:
        print("Checkpoint: %d recorded files verify." % n)
    loose, total = loose_files(root)
    if loose:
        print("Not recorded, and changed since the last ledger row (an interrupted step may have left them "
              "half-written: rebuild them, or pass that step's check, before relying on them):")
        for r, size in loose:
            print("  %s (%s bytes)" % (r, format(size, ",")))
        if total > len(loose):
            print("  ... and %d more" % (total - len(loose)))
    unattended = last_unattended(root)
    if unattended:
        print(unattended)
    sealed = sealed_info(root)
    if sealed is None:
        print("Handoff: none sealed. Continue from the plan and ledger above.")
    elif sealed[1]:
        print("Handoff: sealed %s and current. Read handoff/HANDOFF.md, then continue from its Next action." % sealed[0])
    else:
        print("Handoff: sealed %s, but a step was logged or HANDOFF.md was edited after it. Where they differ, "
              "trust the plan and ledger above." % sealed[0])
    return 1 if bad else 0


def cmd_complete(a):
    root = find_root(a.root)
    state = step_states(root)
    left = [st["n"] for st in plan_steps(root) if state.get(st["n"]) != "done"]
    if left and not a.force:
        print("NOT COMPLETE: step%s %s not logged done. Finish and log them, or pass --force if the plan changed."
              % ("" if len(left) == 1 else "s", ", ".join(left)))
        return 1
    with open(hp(root, "COMPLETE"), "w", encoding="utf-8") as f:
        f.write(now_iso() + "\n")
    checkpoint(root)
    print("Marked complete. Cancel any scheduled resume for this task.")
    mode = task_mode(root)
    if mode == "interactive":
        print("Interactive mode: run `tbr.py report` and `report.py summary --root %s` now and show them "
              "(mandatory). Do not ask." % root)
    else:
        merged, src = standards()
        rule = merged.get("report_after_go", "ask")
        if src.get("report_after_go") == "default":
            rule = "always"   # every task gets its report unless the user saved "never" or "ask"
        name = MODE_NAMES.get(mode, "Make It Go")
        print({"always": "%s mode: run `tbr.py report` and show it (standards: always)." % name,
               "never": "%s mode: no report (standards: never); `tbr.py report` still works if asked." % name}.get(
            rule, "%s mode: ask the user as a card (AskUserQuestion) whether they want the evaluation report (`tbr.py report`)." % name))
    return 0


# ------------------------------------------------------------------ metrics, report

def metric(root, row):
    row = dict(row)
    row.setdefault("ts", now_iso())
    with open(hp(root, "metrics.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(row, sort_keys=True) + "\n")


def metrics(root):
    out = []
    for line in read_lines(hp(root, "metrics.jsonl")):
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def calibration_model():
    """evaluator.py's calibration model (refreshed by every calibration, percent --save, external snapshot and
    report), or None."""
    sys.path.insert(0, HERE)
    import token_counter as tc
    try:
        with open(os.path.join(tc.data_dir(), "calibration_model.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def learned_factor():
    """(factor, note): how far this account's step estimates have been off, applied automatically once 3 or more
    steps were measured, bounded to 0.5 to 3 so one odd task cannot swing it far."""
    m = calibration_model() or {}
    b = m.get("estimate_bias")
    if not b or not b.get("applied"):
        return 1.0, None
    f = min(3.0, max(0.5, float(b["median_actual_over_expected"])))
    return f, "x%.2f, learned from %d measured steps (evaluator.py model)" % (f, b["steps"])


def point_dollars(window=None):
    """(window, dollars per point to budget with, note) from the calibration model. The budget uses the lowest
    measured dollars per point: if a point really buys more, the task stops early rather than late."""
    m = calibration_model() or {}
    ws = m.get("windows") or {}
    if not ws:
        die("No calibrated plan points yet. Run `evaluator.py percent --save` (free, from readings you have), "
            "`evaluator.py calibrate`, or enter one: `evaluator.py calibration add --window seven_day --usd-per-point X`.")
    w = window or binding_window(ws) or ("seven_day" if "seven_day" in ws else sorted(ws)[0])
    if w not in ws:
        die("No calibration for window %s (have: %s)." % (w, ", ".join(sorted(ws))))
    e = ws[w]
    note = "one %s point = $%.2f to $%.2f (median $%.2f of %d measured)%s" % (
        w, e["usd_per_point_low"], e["usd_per_point_high"], e["usd_per_point_median"], e["points_used"],
        "; a lower bound" if e.get("lower_bound") else "")
    return w, float(e["usd_per_point_low"]), note


def measure_row(sid, stats):
    return {"session": sid, "spent_tokens": stats["spent_tokens"], "spent_weighted": stats.get("spent_effective"),
            "spent_usd": stats.get("spent_usd"), "requests": stats["requests"]}


def quiet_measure():
    """This session's measured spend, or {} where there is no Claude Code log (other tools, the Claude apps)."""
    try:
        sid, stats = measured_session(None, quiet=True)
    except SystemExit:
        return {}
    return measure_row(sid, stats) if stats else {}


def plan_reading(probe=False):
    sys.path.insert(0, HERE)
    import token_counter as tc
    if probe:
        try:
            tc.probe(tc.default_claude_dir())
        except SystemExit:
            pass
    try:
        lim = tc.read_limits(tc.default_claude_dir(), tc.default_codex_dir())["claude"]
    except Exception:
        return {}
    out = dict((w["window"], w["used_pct"]) for w in (lim or {}).get("windows", []) if w["used_pct"] is not None)
    if out and lim.get("read_at"):
        out["_read_at"] = lim["read_at"]
    return out


def plan_above_stop(max_age_hours=6.0):
    """(description, limit) when the last plan reading, if recent and its window not yet reset, is at or above the
    standards' stop_at_plan_pct; else None. No reading, or an old one, stops nothing."""
    try:
        limit = float(standards()[0].get("stop_at_plan_pct") or 0)
    except (TypeError, ValueError):
        return None
    if limit <= 0:
        return None
    sys.path.insert(0, HERE)
    import token_counter as tc
    try:
        lim = tc.read_limits(tc.default_claude_dir(), tc.default_codex_dir())["claude"] or {}
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(lim["read_at"])).total_seconds() / 3600.0
    except Exception:
        return None
    if age > max_age_hours:
        return None
    hits = ["%s %g%%" % (w["window"], w["used_pct"]) for w in lim.get("windows", [])
            if w.get("used_pct") is not None and not w.get("reset_passed") and w["used_pct"] >= limit]
    return (", ".join(hits), "%g%%" % limit) if hits else None


def task_mode(root):
    m = read_lines(hp(root, "MODE"))
    return (norm_mode(m[0]) if m else "") or "interactive"


def plan_estimates(root):
    """{step: high estimate in tokens} from the plan's 'est high' column, where it is a number."""
    head = next((ln for ln in read_lines(hp(root, "PLAN.md")) if re.match(r"^\s*\|?\s*#\s*\|", ln)), None)
    col = None
    if head:
        names = [x.strip().lower() for x in head.strip().strip("|").split("|")]
        col = next((i for i, n in enumerate(names) if "est" in n), None)
    out = {}
    for st in plan_steps(root):
        f = st["fields"]
        if col is None or col >= len(f):
            continue
        m = re.match(r"^\s*~?\$?([0-9][0-9,.]*)\s*([kKmM]?)\b(?!\s*request)", f[col])
        if m and "request" not in f[col]:
            try:
                out[st["n"]] = float(m.group(1).replace(",", "")) * {"": 1, "k": 1e3, "m": 1e6}[m.group(2).lower()]
            except ValueError:
                pass
    return out


def check_result(root, step):
    codes = re.findall(r"^\[exit (\d+)\]", "\n".join(read_lines(hp(root, "checks", "step-%s.txt" % step))), re.M)
    return None if not codes else int(codes[-1]) == 0


def pct_err(est, actual):
    return None if not est or actual is None else (actual - est) / est


def parse_minutes(text):
    """Minutes in a plan time cell such as '2 min', '45s', '1h 30m', '1.5 hours'; None when it holds no time."""
    total, found = 0.0, False
    for num, unit in re.findall(r"([0-9]+(?:\.[0-9]+)?)\s*(hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)\b", text or "", re.I):
        found = True
        u = unit.lower()
        total += float(num) * (60.0 if u[0] == "h" else 1.0 if u.startswith("m") else 1.0 / 60.0)
    return total if found else None


def fmt_dur(seconds):
    s = int(round(seconds))
    if s < 90:
        return "%d s" % s
    if s < 5400:
        return "%d min" % round(s / 60.0)
    h, m = divmod(int(round(s / 60.0)), 60)
    return "%d h %02d min" % (h, m)


def plan_time_minutes(root):
    """Sum of the plan's time column (the column named 'time'), or None when the plan has none."""
    head = next((ln for ln in read_lines(hp(root, "PLAN.md")) if re.match(r"^\s*\|?\s*#\s*\|", ln)), None)
    if not head:
        return None
    names = [x.strip().lower() for x in head.strip().strip("|").split("|")]
    col = next((i for i, n in enumerate(names) if n == "time" or n.startswith("time ")), None)
    if col is None:
        return None
    vals = [parse_minutes(st["fields"][col]) for st in plan_steps(root) if col < len(st["fields"])]
    vals = [v for v in vals if v is not None]
    return sum(vals) if vals else None


def estimated_time(root, steps):
    """(seconds or None, where it came from): the plan's time column, else report.py eta, else nothing."""
    mins = plan_time_minutes(root)
    if mins is not None:
        return mins * 60.0, "the plan's time column"
    turns = 0
    for s_ in steps:
        try:
            turns += int(str(s_.get("planned_turns")).strip())
        except (TypeError, ValueError):
            pass
    if turns:
        try:
            r = subprocess.run([sys.executable, os.path.join(HERE, "report.py"), "eta", "--turns", str(turns), "--json"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
            d = json.loads(r.stdout.decode("utf-8", "replace"))
            return float(d["seconds"]), "report.py eta (%s)" % d.get("source", "measured pace")
        except Exception:
            pass
    return None, None


def elapsed_seconds(root, rows):
    """Seconds from init to complete, or to now when the task is not complete."""
    start = None
    root_lines = read_lines(hp(root, "ROOT"))
    for cand in ([root_lines[2]] if len(root_lines) > 2 else []) + [r.get("ts") for r in rows if r.get("event") == "init"]:
        try:
            start = datetime.fromisoformat(str(cand).replace("Z", "+00:00"))
            if start.tzinfo is None:
                start = start.replace(tzinfo=timezone.utc)
            break
        except (TypeError, ValueError):
            continue
    if start is None:
        return None, False
    end, done = datetime.now(timezone.utc), False
    comp = read_lines(hp(root, "COMPLETE"))
    if comp:
        try:
            end = datetime.fromisoformat(comp[0].strip().replace("Z", "+00:00"))
            if end.tzinfo is None:
                end = end.replace(tzinfo=timezone.utc)
            done = True
        except ValueError:
            pass
    return max(0.0, (end - start).total_seconds()), done


def usage_in_user_unit(total):
    """Readable total in the user's display unit (units.py when importable), else tokens."""
    base = "%s tokens (%s weighted)" % (fmt(total["tokens"]), fmt(total["weighted"]))
    try:
        sys.path.insert(0, HERE)
        import units
        import prefs
        unit = str(prefs.load().get("display.unit", "usage_percent"))
        if unit in ("credits", "dollars"):
            return unit, units.show(total["usd"], "usd")
        return unit, units.show(total["weighted"], "tokens")
    except Exception:
        return "tokens", base


def plan_usage_lines(before, after):
    """(lines, data): weekly and 5-hour percent before, after and the change."""
    lines, data = [], {}
    for key, label in (("seven_day", "Weekly"), ("five_hour", "5-hour")):
        b, af = before.get(key), after.get(key)
        data[key] = {"before": b, "after": af, "change": None if b is None or af is None else round(af - b, 2)}
        if b is None and af is None:
            if key == "five_hour":
                lines.append("5-hour: not reported by this account")
            else:
                lines.append("Weekly: not reported by this account")
        elif b is not None and af is not None:
            lines.append("%s: %g%% before, %g%% after, change %+g points" % (label, b, af, af - b))
        elif b is not None:
            lines.append("%s: %g%% before; no reading after (take one with `tbr.py report --probe`)" % (label, b))
        else:
            lines.append("%s: no reading before; %g%% after" % (label, af))
    return lines, data


def cmd_report(a):
    root = find_root(a.root)
    rows = metrics(root)
    plan = plan_steps(root)
    plan_est = plan_estimates(root)
    state = step_states(root)
    gates, logs = {}, {}
    for r in rows:
        if r.get("event") == "gate":
            gates[r["step"]] = r
        elif r.get("event") == "log" and r.get("status") == "done":
            logs[r["step"]] = r
    names = [st["n"] for st in plan] or sorted(set(gates) | set(logs), key=lambda x: (len(x), x))
    steps = []
    for n in names:
        g, lg = gates.get(n), logs.get(n)
        act = {}
        if g and lg and g.get("session") and g.get("session") == lg.get("session"):
            for k in ("spent_tokens", "spent_weighted", "spent_usd", "requests"):
                if g.get(k) is not None and lg.get(k) is not None:
                    act[k] = lg[k] - g[k]
        exp = exp_raw = None
        if g:
            exp = g.get("est_expected_weighted") if g.get("unit") == "weighted" else g.get("est_expected_tokens")
            exp_raw = g.get("est_uncorrected_weighted") if g.get("unit") == "weighted" else g.get("est_uncorrected_tokens")
        actual = act.get("spent_weighted") if g and g.get("unit") == "weighted" else act.get("spent_tokens")
        steps.append({"step": n, "state": state.get(n, "not started"), "plan_high": plan_est.get(n),
                      "gate_expected": exp, "gate_expected_uncorrected": exp_raw if exp_raw is not None else exp, "gate_high": g.get("est_high") if g else None, "unit": (g or {}).get("unit", "tokens"),
                      "actual": actual, "actual_usd": act.get("spent_usd"), "actual_requests": act.get("requests"),
                      "planned_turns": (g or {}).get("turns"), "check_passed": check_result(root, n)})
    # Task total: per session, the last measurement minus the first (requests before the first are not counted).
    per_session = defaultdict(list)
    for r in rows:
        if r.get("session") and r.get("spent_tokens") is not None:
            per_session[r["session"]].append(r)
    now_m = quiet_measure()
    now_m["ts"] = now_iso()
    if now_m.get("session") in per_session:
        per_session[now_m["session"]].append(now_m)
    total = {"tokens": 0, "weighted": 0, "usd": 0.0, "requests": 0, "sessions": len(per_session)}
    for rs in per_session.values():
        rs.sort(key=lambda r: r.get("ts") or "")
        for k, key in (("tokens", "spent_tokens"), ("weighted", "spent_weighted"), ("usd", "spent_usd"), ("requests", "requests")):
            if rs[-1].get(key) is not None and rs[0].get(key) is not None:
                total[k] += rs[-1][key] - rs[0][key]
    start = next((r for r in rows if r.get("event") == "init"), {})
    before, after = dict(start.get("plan_pct") or {}), plan_reading(a.probe)
    t0, t1 = before.pop("_read_at", None), after.pop("_read_at", None)
    moved = dict((w, round(after[w] - before[w], 2)) for w in after if w in before)
    per_point = calibrated_point()
    est_pct = None
    if per_point and total["usd"]:
        est_pct = dict((w, total["usd"] / v) for w, v in per_point.items())
    measured = [s for s in steps if s["actual"] is not None and s["gate_expected"]]
    errs = [abs(pct_err(s["gate_expected"], s["actual"])) for s in measured]
    covered = [s for s in measured if s["gate_high"] is not None and s["actual"] <= s["gate_high"]]
    plan_pairs = [s for s in steps if s["plan_high"] and s["actual"] is not None and s["unit"] == "tokens"]
    checks = [s["check_passed"] for s in steps if s["check_passed"] is not None]
    lines = ["# Evaluation report: %s" % (read_lines(hp(root, "ROOT"))[1:2] or ["task"])[0],
             "", "Mode: %s. Written %s." % (task_mode(root), now_iso()), "",
             "| step | state | plan est high | gate expected | gate high | actual | actual / expected | within high | requests (planned) | check |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for s in steps:
        ratio = None if s["actual"] is None or not s["gate_expected"] else s["actual"] / s["gate_expected"]
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            s["step"], s["state"], fmt(s["plan_high"]) if s["plan_high"] else "-",
            fmt(s["gate_expected"]) if s["gate_expected"] else "-", fmt(s["gate_high"]) if s["gate_high"] else "-",
            fmt(s["actual"]) if s["actual"] is not None else "not measured",
            "%.2f" % ratio if ratio is not None else "-",
            "-" if ratio is None or s["gate_high"] is None else ("yes" if s["actual"] <= s["gate_high"] else "NO"),
            "%s (%s)" % (s["actual_requests"] if s["actual_requests"] is not None else "?", s["planned_turns"] or "?"),
            {True: "passed", False: "FAILED", None: "-"}[s["check_passed"]]))
    lines += ["", "## Each step, estimated against actual"]
    for s in steps:
        est = s["gate_expected"] or s["plan_high"]
        if s["actual"] is None:
            lines.append("- Step %s: estimated %s, actual not measured." % (s["step"], fmt(est) if est else "no estimate"))
        elif not est:
            lines.append("- Step %s: no estimate, actual %s." % (s["step"], fmt(s["actual"])))
        else:
            lines.append("- Step %s: estimated %s, actual %s (%+.0f%%)." % (
                s["step"], fmt(est), fmt(s["actual"]), 100 * (s["actual"] - est) / est))
    lines += ["", "## Precision of the estimates"]
    if measured:
        lines.append("- Gate estimates (measured context): mean error %.0f%%, largest %.0f%%; actual within the high "
                     "figure in %d of %d steps." % (100 * sum(errs) / len(errs), 100 * max(errs), len(covered), len(measured)))
    else:
        lines.append("- No step was both gated with --spent auto and logged done in the same session, so no step "
                     "estimate can be compared with a measurement.")
    if plan_pairs:
        rs = [s["actual"] / s["plan_high"] for s in plan_pairs]
        lines.append("- Plan figures: actual was %s the plan's high estimate (%d step%s)." % (
            ("%.2f times" % rs[0]) if len(rs) == 1 else ("%.2f to %.2f times" % (min(rs), max(rs))), len(rs), "" if len(rs) == 1 else "s"))
    lines += ["", "## Measured spend", "- MEASURED from Claude Code's logs: %s tokens (%s weighted), %s at list price, %d requests, "
              "in %d session(s), from init to now. Requests made before the first measurement in a session are not included." % (
                  fmt(total["tokens"]), fmt(total["weighted"]), "$%.4f" % total["usd"], total["requests"], total["sessions"])]
    unit_name, unit_text = usage_in_user_unit(total)
    usage_info = {"tokens": total["tokens"], "weighted": total["weighted"], "usd": total["usd"], "unit": unit_name, "shown": unit_text}
    lines.append("- Total usage: %s tokens (%s weighted); in your display unit (%s): %s." % (
        fmt(total["tokens"]), fmt(total["weighted"]), unit_name, unit_text))
    est_s, est_src = estimated_time(root, steps)
    act_s, finished = elapsed_seconds(root, rows)
    time_info = {"estimated_seconds": est_s, "estimated_from": est_src, "actual_seconds": act_s, "complete": finished}
    lines += ["", "## Time",
              "- Estimated: %s." % (("%s (from %s)" % (fmt_dur(est_s), est_src)) if est_s is not None else "no time estimate"),
              "- Actual: %s, from init to %s." % (fmt_dur(act_s) if act_s is not None else "unknown", "complete" if finished else "now")]
    plan_lines, plan_usage = plan_usage_lines(before, after)
    lines += ["", "## Plan usage"] + ["- " + x for x in plan_lines]
    if moved:
        lines.append("- Plan readings: %s (start %s read %s, end %s read %s). Readings move in whole points, and "
                     "usage elsewhere on the account counts too; a reading taken long before the start or end "
                     "(take fresh ones with `init --probe` and `report --probe`) blurs this." % (
                         ", ".join("%s %+g points" % (w, v) for w, v in moved.items()),
                         ", ".join("%s %g%%" % kv for kv in before.items()), (t0 or "?")[:16].replace("T", " "),
                         ", ".join("%s %g%%" % kv for kv in after.items()), (t1 or "?")[:16].replace("T", " ")))
    if est_pct:
        lines.append("- From your calibrations, that spend is about %s of the plan." % ", ".join(
            "%.2f points of %s" % (v, w) for w, v in est_pct.items()))
    lines += ["", "## Accuracy of the task",
              "- Steps done: %d of %d planned." % (sum(1 for s in steps if s["state"] == "done"), len(steps)),
              "- Checks: %d of %d passed (each step's own check; it cannot prove the result right beyond what it tests)." % (
                  sum(1 for c in checks if c), len(checks))]
    if a.verdict:
        lines.append("- User's verdict: %s%s" % (a.verdict, (": " + a.note) if a.note else ""))
    else:
        lines.append("- User's verdict: not given yet (`tbr.py report --verdict accepted|partial|rejected`).")
    text = "\n".join(lines) + "\n"
    with open(hp(root, "REPORT.md"), "w", encoding="utf-8") as f:
        f.write(text)
    checkpoint(root)
    summary = {"ts": now_iso(), "kind": "task", "task": (read_lines(hp(root, "ROOT"))[1:2] or ["task"])[0],
               "mode": task_mode(root), "steps": steps, "total": total, "plan_moved": moved, "usage": usage_info, "time": time_info, "plan_usage": plan_usage,
               "precision": {"steps_measured": len(measured), "mean_abs_error": sum(errs) / len(errs) if errs else None,
                             "max_abs_error": max(errs) if errs else None, "within_high": len(covered)},
               "checks_passed": sum(1 for c in checks if c), "checks": len(checks), "verdict": a.verdict}
    file_history("tasks.jsonl", summary)
    if a.json:
        print(json.dumps(summary, indent=1))
    else:
        print(text)
        print("Saved to handoff/REPORT.md and the evaluator's history (tasks.jsonl).")
    dest = str(standards()[0].get("log_to") or "").strip()
    if dest:
        # the standards name a folder or git repository: copy the history there now (numbers only, no prompts)
        cmd = [sys.executable, os.path.join(HERE, "evaluator.py"), "export", "--to", os.path.expanduser(dest)]
        top = os.path.expanduser(dest)
        if os.path.isdir(os.path.join(top, ".git")):
            cmd += ["--git"]
            remotes = subprocess.run(["git", "-C", top, "remote"], stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout
            if remotes.strip():
                cmd += ["--push"]       # a repository with a remote (e.g. GitHub) gets the data pushed
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        out = r.stdout.decode("utf-8", "replace").strip().splitlines()
        msg = "Logged to %s (standards: log_to): %s" % (dest, out[-1] if out else "")
        print(msg, file=sys.stderr if a.json else sys.stdout)
    return 0


def calibrated_point():
    """{window: list-price dollars per plan point}, median of this plan's calibrations, or {}."""
    sys.path.insert(0, HERE)
    try:
        import evaluator as ev
    except Exception:
        return {}
    vals = defaultdict(list)
    for row in ev.read_jsonl(ev.hpath("calibrations.jsonl")):
        if row.get("plan") != ev.plan_label():
            continue
        for iv in row.get("intervals") or []:
            pp = ev.per_point(iv)
            if pp["usd"][0] is not None and not iv.get("coarse"):
                vals[iv["window"]].append((pp["usd"][0] + pp["usd"][1]) / 2.0)
    return dict((w, ev.median(v)) for w, v in vals.items() if v)


def file_history(name, row):
    sys.path.insert(0, HERE)
    try:
        import evaluator as ev
        row["plan"] = ev.plan_label()
        row["id"] = ev.row_id(row)
        ev.append(name, row)
        ev.refresh_model(quiet=True)     # later estimates and gates pick up what this task measured
    except Exception:
        pass


# ------------------------------------------------------------------ standards, permissions

DEFAULT_STANDARDS = {
    "mode_default": "",                 # interactive | project | go | skip; empty: ask the user (`tbr.py mode`)
    "budget": "1,000,000 tokens",       # used by Make It Go when the request names no budget
    "reserve": "10%",
    "max_tier": "D",                    # A to D: the strongest tier Make It Go may use without asking
    "report_after_go": "ask",           # ask | always | never
    "schedule_resume": "ask",           # ask | auto | never: scheduling a resume when a limit stops the task
    "apply_permissions": "ask",         # ask | auto | never: `tbr.py permissions --apply` for the project
    "stop_at_plan_pct": 90,             # do not start a step while any plan window is above this
    "log_to": "",                       # folder or git repository: `tbr.py report` exports there (commits, and pushes if it has a remote)
}


def standards_paths():
    sys.path.insert(0, HERE)
    import token_counter as tc
    user = os.path.join(tc.data_dir(), "standards.json")
    proj, d = None, os.getcwd()
    while True:
        cand = os.path.join(d, ".claude", "tbr-standards.json")
        if os.path.exists(cand):
            proj = cand
            break
        up = os.path.dirname(d)
        if up == d:
            break
        d = up
    return user, proj


def standards():
    """(merged standards, {key: where it came from})."""
    user, proj = standards_paths()
    merged, src = dict(DEFAULT_STANDARDS), dict((k, "default") for k in DEFAULT_STANDARDS)
    for path in (user, proj):
        if not path:
            continue
        try:
            with open(path, "r", encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            continue
        for k, v in d.items():
            merged[k] = v
            src[k] = path
    if merged.get("mode_default"):
        merged["mode_default"] = norm_mode(merged["mode_default"])
    return merged, src


def cmd_standards(a):
    user, proj = standards_paths()
    target = os.path.join(os.getcwd(), ".claude", "tbr-standards.json") if a.project else user
    if a.set:
        try:
            with open(target, "r", encoding="utf-8") as f:
                cur = json.load(f)
        except (OSError, ValueError):
            cur = {}
        for kv in a.set:
            if "=" not in kv:
                die("Use --set key=value.")
            k, v = kv.split("=", 1)
            if k not in DEFAULT_STANDARDS:
                die("Unknown standard %s. Known: %s." % (k, ", ".join(DEFAULT_STANDARDS)))
            cur[k] = int(v) if isinstance(DEFAULT_STANDARDS[k], int) and v.isdigit() else v
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            json.dump(cur, f, indent=1, sort_keys=True)
        print("Saved to %s." % target)
    merged, src = standards()
    for k in DEFAULT_STANDARDS:
        print("  %-18s %-22s (%s)" % (k, merged[k], src[k]))
    return 0


MODE_TEXT = """Two ways to run this task:

  Interactive  I look at the project, estimate the cost, and show you a plan: each step with its model, effort
               level and a high estimate, the total against your budget, and your plan's current usage. Nothing
               runs until you say go. Each build decision comes as a card whose options come from the
               evaluation, each naming a model and an effort. Steps that need a different model or effort open
               in named child sessions automatically. Every task ends with the report: estimated against actual
               usage for every step, time, weekly and 5-hour plan %, which checks passed, and your verdict.

  Make It Go   I run straight through without stopping for questions. The best default model and effort for
               each step comes from the evaluation; tests run where useful; questions get the recommended option
               and are noted. Permission rules for the skill's own scripts are added first, child sessions open
               automatically, and this session may read and message all of them. It cannot change Claude Code's
               own permission mode: choose that yourself (auto-accept or bypass permissions). Every task ends
               with the same report.

Either way every step is measured, and the task stops before the budget or the plan limit, with a handoff."""

MODE_SHORT = ("Interactive (plan first, option cards from the evaluation, child sessions open as needed, report every "
              "task) or Make It Go (best defaults chosen, no questions, child sessions open as needed, report every task)?")


def cmd_switch(a):
    """Change the mode at any point: this task now, and optionally this project or All Time. Make It Go uses the
    saved settings, asks nothing, and opens child sessions per remaining step at the model and effort the plan names."""
    mode = norm_mode(a.mode)
    sys.path.insert(0, HERE)
    import prefs
    scope = a.scope or "session"
    try:
        root = find_root(a.root)
    except SystemExit:
        root = None
    if root is None and scope == "session":
        print("No task folder here, so there is nothing to switch yet. Re-run with --scope project or --scope alltime to "
              "save %s for every later task, or start one with `tbr.py init \"name\" --mode %s`." % (MODE_NAMES[mode], mode))
        return 1
    if scope in ("project", "alltime"):
        cmd_mode(argparse.Namespace(set=mode, project=(scope == "project"), clear=False, explain=False))
        prefs.set_("make_it_go", "true" if mode == "go" else "false", scope)
    if root is None:
        print("Saved: %s for %s. Every later task starts in it without asking." % (MODE_NAMES[mode], "this project" if scope == "project" else "All Time"))
        return 0
    before = task_mode(root)
    with open(hp(root, "MODE"), "w", encoding="utf-8") as f:
        f.write(mode + "\n")
    note = "Mode switched from %s to %s at %s%s (saved settings in force; nothing re-asked)." % (
        MODE_NAMES[before], MODE_NAMES[mode], now_iso(), "" if scope == "session" else ", kept for " + ("this project" if scope == "project" else "All Time"))
    with open(hp(root, "context", "decisions.md"), "ab") as f:
        f.write(("\n--- %s ---\n%s\n" % (now_iso(), note)).encode("utf-8"))
    checkpoint(root)
    print(note)
    print(MODE_INIT[mode])
    if mode != "go":
        print("Plan, ledger and finished steps are untouched. Child sessions already open keep running.")
        return 0
    apply_go_setup(root)
    merged, src = standards()
    keys = ("budget", "unit", "reserve", "max_tier", "stop_at_plan_pct")
    print("Saved settings used from here: " + ", ".join("%s=%s (%s)" % (k, merged.get(k), src.get(k, "built-in")) for k in keys if k in merged) + ".")
    orch = [sys.executable, os.path.join(HERE, "orchestrate.py")]
    if not plan_steps(root):
        print("No plan yet: estimate and write it now (`tbr.py estimate`, then PLAN.md with a model and effort per step), "
              "then run `orchestrate.py spawn-plan --root %s`; each step then opens in its own session." % root)
        return 0
    for sub in (["spawn-plan"], ["permissions-carry"]):
        r = subprocess.run(orch + sub + ["--root", root, "--less"], capture_output=True, text=True, timeout=120)
        print((r.stdout or r.stderr).strip())
    try:
        steps = [x for x in json.load(open(hp(root, "sessions.json"), encoding="utf-8"))] if os.path.exists(hp(root, "sessions.json")) else []
    except (OSError, ValueError):
        steps = []
    for it in steps:
        if it.get("status") in ("done", "opened"):
            continue
        r = subprocess.run(orch + ["decide-open", "--root", root, "--step", str(it["step"]), "--less"], capture_output=True, text=True, timeout=60)
        print("Step %s: %s" % (it["step"], (r.stdout or "").strip().splitlines()[0] if r.stdout.strip() else "?"))
    print("Now, without asking: for each OPEN_NOW step run `orchestrate.py session-call --root %s --step N` and open it with "
          "create_session at that model and effort, link it, set the wait timer (`orchestrate.py wait-plan`), then read the "
          "children and keep the ledger. Sub-agents get model and effort on every call from the same plan." % root)
    return 0


def cmd_mode(a):
    """Which mode to use: the saved default, or the question to ask (explained in full the first time only)."""
    sys.path.insert(0, HERE)
    import token_counter as tc
    user, proj = standards_paths()
    if a.clear:
        for path in ([os.path.join(os.getcwd(), ".claude", "tbr-standards.json")] if a.project else [p for p in (user, proj) if p]):
            try:
                with open(path, encoding="utf-8") as f:
                    cur = json.load(f)
                cur.pop("mode_default", None)
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(cur, f, indent=1, sort_keys=True)
            except (OSError, ValueError):
                pass
        print("Default mode cleared: every session load asks again, in a card.")
        return 0
    if a.set == "ask":
        a.clear = True
        return cmd_mode(a)
    if a.set:
        target = os.path.join(os.getcwd(), ".claude", "tbr-standards.json") if a.project else user
        try:
            with open(target, encoding="utf-8") as f:
                cur = json.load(f)
        except (OSError, ValueError):
            cur = {}
        a.set = norm_mode(a.set)
        cur["mode_default"] = a.set
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            json.dump(cur, f, indent=1, sort_keys=True)
        print("Default mode is now %s for %s. Every later session uses it without asking, because you chose that; "
              "go back to being asked at every session load with `tbr.py mode ask` (add --project to match), or by telling Claude." % (
                  MODE_NAMES[a.set], "this project" if a.project else "all projects"))
        return 0
    merged, src = standards()
    mode = merged.get("mode_default")
    if mode in MODES:
        print("DEFAULT %s (%s). The user chose to stop being asked, so use it without asking; say in one line which mode "
              "is running and that they can go back to being asked with `tbr.py mode ask`." % (mode, src.get("mode_default")))
        return 0
    if setup_never_ask():
        print("DEFAULT interactive (built-in). The user chose never to be asked about setup (`tbr.py setup --ask-again` "
              "undoes it), so do not ask; say in one line that Interactive is running.")
        return 0
    flag = os.path.join(tc.data_dir(), "mode_explained")
    if os.path.exists(flag) and not a.explain:
        print("ASK, as a card, every time a session loads this skill (never choose for the user): " + MODE_SHORT
              + " Run `tbr.py setup` for the whole session-setup card set, including the choice to keep an answer.")
        return 0
    print("ASK the user, as a card, showing this explanation (it is shown in full only the first time; every session "
          "load still asks, and Claude never picks for them):\n\n" + MODE_TEXT + "\n\nRun `tbr.py setup` for the "
          "whole session-setup card set, including the choice to keep an answer.")
    try:
        os.makedirs(os.path.dirname(flag), exist_ok=True)
        with open(flag, "w") as f:
            f.write(now_iso() + "\n")
    except OSError:
        pass
    return 0


# ---------------------------------------------------------------- session setup cards
SETUP_CARDS = [
    {"key": "mode", "question": "How should this session run?", "header": "Mode", "options": [
        ("Interactive (Recommended)", "Plan first, option cards from the evaluation, child sessions open as needed, report every task.", "interactive"),
        ("Make It Go", "Best defaults chosen, no questions, child sessions open as needed, report every task.", "go")]},
    {"key": "budget", "question": "How much may this task use before a handoff?", "header": "Budget", "options": [
        ("Just use normal amount (Recommended)", "The plan's estimate plus a 10% reserve.", "normal"),
        ("A % of my plan", "Pick Other and type, for example 3% of the weekly limit.", None),
        ("A token amount", "Pick Other and type, for example 2M.", None),
        ("A dollar amount at list price", "Pick Other and type, for example 20 usd.", None)]},
    {"key": "unit", "question": "Show numbers as?", "header": "Numbers", "options": [
        ("Usage % of my plan (Recommended)", "Percent of your plan limit; tokens shown when no reading exists yet.", "usage_percent"),
        ("Tokens", "Raw counts.", "tokens"),
        ("Credits", "What you would buy at API list price.", "credits"),
        ("Dollars", "List prices only.", "dollars")]},
    {"key": "calibrate", "question": "Auto check-in and calibration? (PREVIEW, in testing)", "header": "Calibration", "options": [
        ("On (Recommended)", "Changes a model or effort only when a statistically significant difference is found.", "on"),
        ("Off", "Reports only; never suggests a change by itself.", "off")]},
    {"key": "verbosity", "question": "How much detail?", "header": "Detail", "options": [
        ("Normal (Recommended)", "Short explanations and a summary.", "normal"),
        ("Less verbose", "Five-line summaries, no extras.", "less")]},
    {"key": "archive", "question": "After a handover, once the new session is running, archive the old chat?", "header": "Old chats", "options": [
        ("Ask me each time (Recommended)", "You get a card listing the old chats; nothing is archived without your yes.", "ask"),
        ("Archive automatically", "The new session archives the old chat by itself, once it is running and the old one has been idle for 10 minutes with nothing running in it (no agent, subagent, task, child session or background job). Archived chats can be unarchived.", "on"),
        ("Never archive", "Old chats stay in your list.", "off")]},
]
KEEP_CARD = {"question": "Keep these answers for later?", "header": "Keep", "options": [
    ("Ask me again next session (Recommended)", "Use them for this session only; the cards come back every time you load the skill."),
    ("Keep for this project", "Use them in this project and stop asking about them here."),
    ("Keep for All Time", "Use them everywhere and stop asking about them."),
    ("Never ask setup again", "Always use what is saved, else the built-in defaults, with no cards in any session.")]}
SETUP_PREF = {"budget": "budget.default", "unit": "display.unit", "calibrate": "calibrate.auto", "verbosity": "display.verbosity", "archive": "handover.auto_archive"}


def setup_never_ask():
    try:
        import prefs
        return str(prefs.get("session.ask_setup") or "always").lower() == "never"
    except Exception:
        return False


def setup_marker_path():
    import prefs
    return os.path.join(prefs.alltime_dir(), "setup-asked.json")


def current_session_id():
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if sid:
        return sid
    try:
        sid, _stats = measured_session(None, quiet=True)
        return sid
    except SystemExit:
        return None


def setup_marker():
    try:
        with open(setup_marker_path(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def setup_mark(tasks_delta=0, asked=True):
    """Record that the setup cards were asked in this session (and how many tasks it has started)."""
    sid = current_session_id()
    if not sid:
        return
    m = setup_marker()
    row = m.get(sid, {})
    if asked:
        row["asked"] = datetime.now().isoformat(timespec="seconds")
    row["tasks"] = int(row.get("tasks", 0)) + tasks_delta
    m[sid] = row
    # keep the file small: the 50 newest sessions
    if len(m) > 50:
        for k in sorted(m, key=lambda k: m[k].get("asked", ""))[:len(m) - 50]:
            del m[k]
    try:
        os.makedirs(os.path.dirname(setup_marker_path()), exist_ok=True)
        with open(setup_marker_path(), "w", encoding="utf-8") as f:
            json.dump(m, f)
    except OSError:
        pass


def setup_due():
    """(due, reason): the setup cards are due when this session has not recorded them as asked, something is unanswered
    and the user did not choose never to be asked."""
    if setup_never_ask():
        return False, "never"
    sid = current_session_id()
    if sid and setup_marker().get(sid, {}).get("asked"):
        return False, "asked"
    if not setup_unanswered():
        return False, "all saved"
    return True, "not asked yet"


HOOK_CARD = {"key": "hook", "question": "Install the reminder hook, so the setup cards and fresh-session alerts always show before a prompt?",
             "header": "Reminders", "options": [
    ("Yes, in this project (Recommended)", "Adds a prompt hook to this project's .claude/settings.json; it prints a line only when the cards are due or a fresh session would pay.", "project"),
    ("Yes, for all my projects", "Adds it to your user-level ~/.claude/settings.json.", "user"),
    ("No, and do not ask again", "The skill still checks when it loads and after every gate and log.", "no")]}


PROBE_CARD = {"key": "probe", "question": "Take a plan-usage reading now? It reads your plan's weekly and 5-hour usage % straight from Claude Code (one tiny Haiku request, a fraction of a percent of your plan). With it, budgets, stop-before-limit gates and the fresh-session check use your real plan usage instead of token estimates. Without it, every figure stays in tokens until you type a % from claude.ai/settings/usage.",
              "header": "Plan reading", "options": [
    ("Yes, take a reading now (Recommended)", "Runs `handover.py preflight --probe` once so the data is ready for this session. It can take a few minutes, and it reports nothing on API-key sign-ins.", "yes"),
    ("No, not now", "Skip it this session; the cards come back next session.", "no"),
    ("No, and do not ask again", "Saves setup.probe off. Type a % from claude.ai/settings/usage into `units.py calibrate` whenever you want one.", "never")]}


def hook_installed():
    """True when the prompt hook is in this project's or the user's settings."""
    sys.path.insert(0, HERE)
    # installed as a plugin: <plugin>/skills/token-budget-runner/scripts, with <plugin>/hooks/hooks.json always on
    if os.path.exists(os.path.join(HERE, "..", "..", "..", "hooks", "hooks.json")):
        return True
    try:
        import handover as hv
        for user in (False, True):
            try:
                with open(hv.settings_path(user), encoding="utf-8") as f:
                    if hv.hook_entries(json.load(f)):
                        return True
            except (OSError, ValueError):
                pass
    except Exception:
        return True      # cannot tell: do not nag
    return False


def setup_unanswered():
    """The cards still to ask: whatever has no saved choice (this project or All Time)."""
    import prefs
    merged, _src = standards()
    src = prefs.sources()
    todo = []
    for c in SETUP_CARDS:
        if c["key"] == "mode":
            if merged.get("mode_default") in MODES:
                continue
        elif src.get(SETUP_PREF[c["key"]], (None, "built-in"))[1] != "built-in":
            continue
        todo.append(c)
    try:
        if not hook_installed() and str(prefs.get("session.hook") or "ask").lower() == "ask":
            todo.append(HOOK_CARD)
    except Exception:
        pass
    try:
        if str(prefs.get("setup.probe") or "ask").lower() == "ask":
            import handover as hv
            rows, _at, age = hv.plan_windows()
            if not rows or age is None or age > hv.STALE_HOURS:
                todo.append(PROBE_CARD)
    except Exception:
        pass
    return todo


def cmd_begin(a):
    """The one command to run when the skill loads: preflight, the setup cards, the fresh-session check and its cards,
    all printed as one ordered list to ask. It never fails: a part that cannot run says so and the rest still print."""
    def run_part(*args, timeout=90):
        try:
            r = subprocess.run([sys.executable] + list(args), capture_output=True, text=True, timeout=timeout,
                               cwd=os.getcwd())
            return (r.stdout or "").strip()
        except Exception as e:  # never block the load
            return "(could not run: %s)" % e
    ho = os.path.join(HERE, "handover.py")
    root_args = ["--root", a.root] if a.root else []
    out = ["SKILL LOAD CHECK (token-budget-runner). Do exactly this before anything else, in this order, as cards "
           "(AskUserQuestion, up to 4 per call, recommended first, never answer for the user):", ""]
    pre = run_part(ho, "preflight")
    lines = pre.splitlines()
    if lines and (lines[0].startswith("Preflight: OK") or lines[0].startswith("Preflight: FRESH_NOW")
                  or lines[0].startswith("Preflight: NO_READING") or lines[0].startswith("Preflight: OFF")):
        pre = lines[0]
    out += ["1. PREFLIGHT: " + (pre or "(no output)"), ""]
    due, why = setup_due()
    if due:
        out += ["2. SETUP CARDS (due: not asked in this session yet). Ask these now:", ""]
        setup = run_part(os.path.join(HERE, "tbr.py"), "setup")
        out += ["   " + l for l in setup.splitlines()]
        out += ["", "   After the answers run `tbr.py setup --apply ...` for what they keep, else `tbr.py setup --done`.", ""]
    else:
        nt = run_part(os.path.join(HERE, "tbr.py"), "setup", "--new-task")
        if nt.startswith("ASK"):
            out += ["2. SETUP CARDS: the full set was asked earlier in this session (%s), but no mode is saved, so ask the mode card "
                    "again for this invocation (a new task or a fresh call of the skill):" % why, ""]
            out += ["   " + l for l in nt.splitlines()]
            out += ["", "   Then `tbr.py setup --done` (or `--apply ...` for what they keep).", ""]
        else:
            out += ["2. SETUP CARDS: nothing to ask (%s; %s)" % (why, nt.splitlines()[0] if nt else "mode saved"), ""]
    start = run_part(ho, "start", *root_args)
    out += ["3. FRESH-SESSION CHECK (also asked every load, on the first prompt too):", ""]
    out += ["   " + l for l in start.splitlines()]
    clean = run_part(ho, "cleanup", "--brief", *root_args)
    avail = ("`handover.py cleanup` is available any time: it lists old chats that have a finished handover and archives them, by cards "
             "(`handover.py cleanup --cards --json`) or automatically when the user chose that; a chat with an agent, task or child session "
             "running is never archived, and one must be idle first (`--safe-check`).")
    out += ["", "3b. " + (clean + " " if clean else "CLEANUP: no old chat is waiting. ") + avail]
    trk = run_part(ho, "track", "--brief", *root_args)
    if trk:
        out += ["", "3c. " + trk]
    out += ["", "4. THEN: `token_counter.py sources` once per session (3 lines to the user), and only then start the task "
                "(`tbr.py init`, mode from the cards). Make It Go: no cards; follow the lines above that say so."]
    print("\n".join(out))
    return 0


# Every other question the skill can put to the user, as cards too (`tbr.py cards TOPIC`): data it needs, a scope, a verdict,
# a chart, a model switch, a plan name. Nothing is asked as free text: the typed answer is the card's Other.
CARD_TOPICS = {
    "reading": {"question": "I have no fresh plan usage reading. How should I get one?", "header": "Plan reading", "options": [
        ("Take a reading now (Recommended)", "Runs `handover.py preflight --probe`: one tiny Haiku request that reports your weekly and 5-hour usage %.", "probe"),
        ("I will type the %", "Pick Other and type the figure from claude.ai/settings/usage, for example 59% weekly; I enter it with `units.py calibrate`.", "type"),
        ("Continue in tokens", "No reading: every figure stays in tokens and is labelled ESTIMATED.", "skip")]},
    "import": {"question": "Do you have usage data from another place (another computer, the apps, Console) to add?", "header": "Usage data", "options": [
        ("No, use what is readable here (Recommended)", "Only the logs on this machine count.", "no"),
        ("Yes, a CSV export", "Pick Other and type the file path; I import it with `token_counter.py import FILE.csv` (add --map KIND=HEADER if the headers differ).", "csv"),
        ("Yes, a figure from /usage or Settings > Usage", "Pick Other and type it, for example 12% weekly; I enter it with `units.py calibrate`.", "figure")]},
    "scope": {"question": "How long should that last?", "header": "Keep it for", "options": [
        ("This project (Recommended)", "Every session in this project: `--scope project`.", "project"),
        ("All Time", "Every project and session: `--scope alltime`.", "alltime"),
        ("Just this session", "Nothing is saved.", "session")]},
    "verdict": {"question": "Was the result right?", "header": "Verdict", "options": [
        ("Yes, it is right (Recommended)", "Recorded as the human check for this task.", "yes"),
        ("Partly", "Pick Other and say what was wrong; it goes into the report.", "partly"),
        ("No", "Recorded as a failure; the step is routed up one tier on a retry.", "no")]},
    "chart": {"question": "Show it as a chart?", "header": "Chart", "options": [
        ("Just this time (Recommended)", "Draw the default chart for this function once.", "once"),
        ("Always", "Saves visuals.mode always (this project or All Time, asked next).", "always"),
        ("Never", "Saves visuals.mode never.", "never")]},
    "switch": {"question": "This step needs a different model or effort than this session. How should it run?", "header": "Model switch", "options": [
        ("Open a session at that tier (Recommended)", "A new named session at the model and effort the step needs, from a sealed handoff.", "open"),
        ("I will switch here", "You run `/model` and `/effort` in this session, then I continue.", "manual"),
        ("Run it here anyway", "Stay at this session's tier; the report notes it.", "here")]},
    "plan": {"question": "Which plan are you on?", "header": "Plan", "options": [
        ("Pro", "Saved as plan.name pro.", "pro"),
        ("Max (5x or 20x)", "Pick Other and type max5 or max20 if you know it.", "max"),
        ("Team or Enterprise", "Saved as plan.name team or enterprise.", "team"),
        ("API key or not sure", "Saved as plan.name api or unknown; there is no plan window to read.", "unknown")]},
    "keep": KEEP_CARD,
}


def cmd_cards(a):
    """Print the cards for one question the skill needs to ask, in the format every other card list uses."""
    if not a.topic:
        print("Topics (each is asked as cards, never as free text): " + ", ".join(sorted(CARD_TOPICS)))
        print("Run `tbr.py cards TOPIC [--json]` for one.")
        return 0
    c = CARD_TOPICS.get(a.topic)
    if not c:
        die("Unknown topic %r. Topics: %s." % (a.topic, ", ".join(sorted(CARD_TOPICS))))
    if a.json:
        print(json.dumps({"ask": [{"question": c["question"], "header": c["header"], "options": [
            {"label": o[0], "description": o[1], "value": o[2] if len(o) > 2 else None} for o in c["options"]]}]}, indent=1))
        return 0
    print("ASK this as a card now (one AskUserQuestion call, never answer for the user; the typed answer is Other):\n")
    print("1. %s  [%s]" % (c["question"], c["header"]))
    for o in c["options"]:
        print("     - %s: %s" % (o[0], o[1]))
    return 0


def cmd_setup(a):
    """The session-setup cards: asked at EVERY session load unless the user saved an answer or chose never to be asked."""
    sys.path.insert(0, HERE)
    import prefs
    scope = "project" if getattr(a, "project", False) else "alltime"
    if getattr(a, "session_only", False) and a.auto_archive:
        root = os.path.abspath(a.root or os.getcwd())
        if not os.path.isfile(hp(root, "ROOT")):
            die("--session-only needs a task folder (run `tbr.py init` first, or pass --root).")
        with open(hp(root, "session-choices.json"), "w", encoding="utf-8") as f:
            json.dump({"handover.auto_archive": a.auto_archive}, f)
            f.write("\n")
        print("Auto-archive %s for this task only. Every resume prompt now carries it; nothing is saved to prefs." % a.auto_archive)
        return 0
    if a.ask_again:
        prefs.reset("session.ask_setup", "alltime")
        prefs.reset("session.ask_setup", "project")
        print("Setup cards will be asked at every session load again.")
        return 0
    if a.done:
        setup_mark()
        print("Recorded: the setup cards were asked in this session.")
        return 0
    if a.due:
        due, why = setup_due()
        if a.hook:
            if due:
                print("<setup-cards-due>The skill's setup cards have not been asked in this session yet. Before anything else run "
                      "`python3 %s setup`, ask exactly the cards it prints (one AskUserQuestion call, never answer for the user), "
                      "then `tbr.py setup --done` (or `--apply` for answers they keep).</setup-cards-due>" % os.path.join(HERE, "tbr.py"))
            return 0
        print("DUE: setup cards not asked in this session yet. Run `tbr.py setup` and ask them." if due else "NOT_DUE (%s)" % why)
        return 0 if not due else 4
    if a.apply:
        setup_mark()
        sc = a.scope or "project"
        if a.hook_choice:
            if a.hook_choice == "no":
                prefs.set_("session.hook", "no", "alltime")
            else:
                subprocess.run([sys.executable, os.path.join(HERE, "handover.py"), "hook", "--apply"] + (["--user"] if a.hook_choice == "user" else []),
                               cwd=project_root_of(os.getcwd()), timeout=30)
        if a.probe_choice == "never":
            prefs.set_("setup.probe", "off", "alltime")
        elif a.probe_choice == "yes":
            try:
                r = subprocess.run([sys.executable, os.path.join(HERE, "handover.py"), "preflight", "--probe"],
                                   stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=200, cwd=os.getcwd())
                print((r.stdout or r.stderr or "").strip().splitlines()[0] if (r.stdout or r.stderr).strip() else "Probe finished with no output.")
            except subprocess.TimeoutExpired:
                print("The plan reading took longer than 5 minutes and was stopped; no reading yet. Type a % into `units.py calibrate` instead.")
            except OSError as e:
                print("Could not take the plan reading (%s)." % e)
        if a.never_ask:
            prefs.set_("session.ask_setup", "never", "alltime")
        for key, val in (("budget", a.budget), ("unit", a.unit), ("calibrate", a.calibrate), ("verbosity", a.verbosity), ("archive", a.auto_archive)):
            if val:
                prefs.set_(SETUP_PREF[key], val, sc)
        if a.auto_archive == "on" or (not a.auto_archive and auto_archive_on()):
            note = ensure_archive_permissions(sc)
            if note:
                print("Automatic archiving needs no permission prompt: " + note)
        if a.mode:
            cmd_mode(argparse.Namespace(set=a.mode, project=(sc == "project"), clear=False, explain=False))
        label = "All Time" if sc == "alltime" else "this project"
        print("Saved for %s%s. Change any of it by telling Claude, or `prefs.py set KEY VALUE`, `tbr.py mode ask`, "
              "`tbr.py setup --ask-again`." % (label, "; and you will not be asked about setup again" if a.never_ask else ""))
        return 0
    if setup_never_ask():
        merged, src = standards()
        mode = merged.get("mode_default") if merged.get("mode_default") in MODES else "interactive"
        msg = ("NONE: you chose never to be asked about session setup. Mode %s; every other setting uses your saved "
               "choice, else the built-in default. Undo with `tbr.py setup --ask-again`." % mode)
        print(json.dumps({"ask": [], "keep": None, "none": msg, "mode": mode}) if a.json else msg)
        return 0
    todo = setup_unanswered()
    if a.new_task:
        merged, _src = standards()
        if merged.get("mode_default") in MODES:
            msg = "NONE: a mode is saved, so ask nothing. Mode %s." % merged["mode_default"]
            print(json.dumps({"ask": [], "keep": None, "none": msg, "mode": merged["mode_default"]}) if a.json else msg)
            return 0
        todo = [c for c in SETUP_CARDS if c["key"] == "mode"]
    if a.json:
        print(json.dumps({"ask": [dict(c, options=[{"label": o[0], "description": o[1], "value": o[2] if len(o) > 2 else None}
                                                       for o in c["options"]]) for c in todo],
                          "keep": KEEP_CARD if todo else None}, indent=1))
        return 0
    if not todo:
        print("NONE: every setup choice is already saved (this project or All Time), so ask nothing. Show them with "
              "`prefs.py list`; change one by telling Claude.")
        return 0
    print("ASK these as cards now. Ask them in the order shown, in one question call of up to 4 cards (a second call "
          "for the rest). Never answer for the user. The first option of each card is the recommended one.\n")
    for i, c in enumerate(todo, 1):
        print("%d. %s  [%s]" % (i, c["question"], c["header"]))
        for o in c["options"]:
            print("     - %s: %s" % (o[0], o[1]))
    print("\nThen one last card, %s [%s]:" % (KEEP_CARD["question"], KEEP_CARD["header"]))
    for o in KEEP_CARD["options"]:
        print("     - %s: %s" % o)
    print("\nThen run: tbr.py setup --apply --scope project|alltime [--mode interactive|go] [--budget V] [--unit V] "
          "[--calibrate V] [--verbosity V] [--auto-archive ask|on|off] [--probe-choice yes|no|never] [--never-ask] (only for the choices they asked to keep; \"ask me again\" "
          "saves nothing: pass the answers to `tbr.py init --mode ...` for this session instead).")
    return 0


READONLY = ("ls", "wc", "head", "tail", "grep", "sort", "uniq", "diff")
# The session tools of the Claude Code remote server, so the orchestrator can use them without a prompt each time.
# "read" only looks; "all" also opens, names, tags and messages sessions. Never included: interrupt, archive,
# unarchive, scheduled-task changes, environment changes, EXCEPT archive_session once the user has turned on
# automatic archiving (setup card "Old chats", handover.auto_archive on) or asks for it: that choice is the consent,
# and without the rule a permission prompt would stop the archive. The safety check (handover.py cleanup --safe-check)
# still decides each time whether the chat is idle with nothing running.
SESSION_READ = ("list_sessions", "get_session", "list_events", "get_event", "list_environments")
SESSION_WRITE = ("create_session", "send_message", "set_session_title", "set_session_tags", "send_later")
SESSION_ARCHIVE = ("archive_session",)


def auto_archive_on():
    try:
        sys.path.insert(0, HERE)
        import prefs
        return str(prefs.get("handover.auto_archive") or "ask").lower() == "on"
    except Exception:
        return False


def session_rules(level, archive=False):
    names = SESSION_READ + (SESSION_WRITE if level == "all" else ()) + (SESSION_ARCHIVE if archive else ())
    return ["mcp__claude-code-remote__%s" % n for n in names]


def ensure_archive_permissions(scope, root=None):
    """Auto-archive was chosen: add the allow rules it needs (the skill's scripts, the session tools it reads, archive_session)
    to this project's settings (scope project) or the user's (scope alltime), so no permission prompt stops it."""
    try:
        import io
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cmd_permissions(argparse.Namespace(apply=True, project=project_root_of(root or os.getcwd()), user=(scope == "alltime"),
                                               readonly=False, sessions="read", archive=True))
        return buf.getvalue().strip().splitlines()[0] if buf.getvalue().strip() else ""
    except BaseException as e:
        return "Could not add the archive permission rules (%s); run `tbr.py permissions --apply --sessions read --archive`." % e


def cmd_permissions(a):
    py = "python3"
    rules = ["Bash(%s %s *)" % (py, os.path.join(HERE, n)) for n in ("tbr.py", "token_counter.py", "evaluator.py", "handover.py", "orchestrate.py")]
    if a.readonly:
        rules += ["Bash(%s *)" % c for c in READONLY]
    if getattr(a, "sessions", None):
        rules += session_rules(a.sessions, archive=bool(getattr(a, "archive", False)) or auto_archive_on())
    elif getattr(a, "archive", False):
        rules += session_rules("read", archive=True)
    if a.user:
        sys.path.insert(0, HERE)
        import token_counter as tc
        target = os.path.join(tc.default_claude_dir(), "settings.json")
    else:
        target = os.path.join(os.path.abspath(a.project or os.getcwd()), ".claude", "settings.json")
    if not a.apply:
        print("These allow rules let the skill's own commands run without asking (and unattended runs use them too):")
        print(json.dumps({"permissions": {"allow": rules}}, indent=2))
        print("Add them with `tbr.py permissions --apply` (to %s)." % target)
        return 0
    try:
        with open(target, "r", encoding="utf-8") as f:
            cur = json.load(f)
    except OSError:
        cur = {}
    except ValueError:
        die("%s is not valid JSON; fix it first, nothing was changed." % target, 1)
    if os.path.exists(target) and not os.path.exists(target + ".bak"):
        with open(target + ".bak", "w", encoding="utf-8") as f:
            json.dump(cur, f, indent=2)
    allow = cur.setdefault("permissions", {}).setdefault("allow", [])
    added = [r for r in rules if r not in allow]
    allow.extend(added)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        json.dump(cur, f, indent=2)
        f.write("\n")
    print("%d rule(s) added to %s%s." % (len(added), target, "" if added else " (all were there)"))
    for r in added:
        print("  " + r)
    return 0


# ------------------------------------------------------------------ schedule

def sh_quote(s):
    return "'" + s.replace("'", "'\\''") + "'"


def ps_quote(s):
    return "'" + s.replace("'", "''") + "'"


# Added to the prompt of a scheduled run. Each clause answers a refusal measured in tests/live (a real unattended
# resume lost 4 commands to them): shell variables, bash/awk/git called directly, files written outside the folder.
UNATTENDED = (" Nobody is watching this run: a command that needs approval is refused, not asked. Write every command "
              "out in full as python3 <full path> ... with no shell variables (no S=...), run checks through tbr.py "
              "check, do not call bash, awk, git, curl, node or pip directly, and keep every file inside the task folder.")


def resume_prompt(root):
    try:
        with open(hp(root, "HANDOFF.md"), "r", encoding="utf-8") as f:
            found = sections(f.read())
        key = next((k for k in found if k.lower().startswith("resume prompt")), None)
        text = " ".join(" ".join(found[key]).split()).lstrip("> ").strip() if key else ""
    except OSError:
        text = ""
    tool = os.path.join(HERE, "tbr.py")
    return text or ("Use the token-budget-runner skill. Resume the task in %s: run python3 %s status and "
                    "continue from what it prints." % (root, tool))


def cmd_schedule(a):
    root = find_root(a.root)
    sys.path.insert(0, HERE)
    import token_counter as tc
    now = datetime.now(timezone.utc)
    if a.at in (None, "auto"):
        lim = tc.read_limits(tc.default_claude_dir(), tc.default_codex_dir(), now)[a.tool]
        if not lim or not lim["windows"]:
            die("No plan-limit reading on record for %s. Pass --at with the reset time." % a.tool)
        wins = dict((w["window"], w) for w in lim["windows"])
        long_name, short_name = ("seven_day", "five_hour") if a.tool == "claude" else ("secondary", "primary")
        pick = wins.get(long_name) if (wins.get(long_name) and float(wins[long_name]["used_pct"] or 0) >= 99) \
            else wins.get(short_name) or wins.get(long_name)
        if not pick or pick["resets_at"] is None:
            die("The reading has no reset time. Pass --at.")
        when = datetime.fromtimestamp(pick["resets_at"], timezone.utc) + timedelta(minutes=a.buffer)
        source = "MEASURED: %s window, %s%% used, resets %s, plus %d min" % (
            pick["window"], fmt(float(pick["used_pct"] or 0)), pick["resets_at_local"], a.buffer)
    else:
        when = tc.parse_ts(a.at, None)
        if when is None:
            die("Bad --at '%s'. Use e.g. 2026-12-06T15:05 (local time) or 2026-12-06T20:05Z." % a.at)
        source = "given"
    if when <= now:
        die("That time has already passed (%s). Read the reset time again." % when.astimezone().isoformat(timespec="minutes"))
    local = when.astimezone()
    prompt = resume_prompt(root) + (UNATTENDED if a.tool == "claude" else "")
    for v in (a.model, a.effort):
        if v and not re.match(r"^[\w.\-]+$", v):
            die("Model and effort may only contain letters, digits, '.', '-' and '_'.")
    allow = "Bash(python3 *) Read Edit Write"
    if a.tool == "claude":
        flags = "".join(" --%s %s" % (k, v) for k, v in (("model", a.model), ("effort", a.effort)) if v)
        run = "cd %s && claude -p %s%s --permission-mode acceptEdits --allowedTools %s --output-format json > %s 2>&1" % (
            sh_quote(root), sh_quote(prompt), flags, sh_quote(allow), "handoff/" + RESUME_LOG)
        win = 'cd /d "%s" && claude -p "%s"%s --permission-mode acceptEdits --allowedTools "%s" --output-format json > handoff\\%s 2>&1' % (
            root, prompt.replace('"', "'"), flags, allow, RESUME_LOG)
    else:
        flags = (" -m %s" % a.model if a.model else "") + (" -c model_reasoning_effort=%s" % a.effort if a.effort else "")
        run = "cd %s && codex exec --full-auto%s %s" % (sh_quote(root), flags, sh_quote(prompt))
        win = 'cd /d "%s" && codex exec --full-auto%s "%s"' % (root, flags, prompt.replace('"', "'"))
    print("RESUME AT %s (%s)" % (local.isoformat(timespec="minutes"), source))
    if a.at in (None, "auto") and float(pick["used_pct"] or 0) < 90:
        print("NOTE: that window is only %s%% used, so the plan limit is not what stopped the work. If the budget "
              "is your own figure, pass --at with the time you want instead of waiting for this reset." % fmt(float(pick["used_pct"] or 0)))
    print("RESUME PROMPT: %s" % prompt)
    print("\nmacOS / Linux (needs the `at` service):\n  echo %s | at -t %s" % (sh_quote(run), local.strftime("%Y%m%d%H%M")))
    print("  cancel: atq, then atrm <job number>")
    print("\nmacOS / Linux with cron instead (remove the line after it runs):\n  %d %d %d %d * %s" % (
        local.minute, local.hour, local.day, local.month, run))
    print("\nWindows PowerShell:\n  Register-ScheduledTask -TaskName %s -Trigger (New-ScheduledTaskTrigger -Once -At %s) "
          "-Action (New-ScheduledTaskAction -Execute 'cmd.exe' -Argument %s)" % (
              ps_quote("tbr-resume"), ps_quote(local.strftime("%Y-%m-%dT%H:%M:%S")), ps_quote("/c " + win)))
    print("  cancel: Unregister-ScheduledTask -TaskName 'tbr-resume' -Confirm:$false")
    print("\nAn unattended run cannot ask for permission: a command that needs approval is refused at once (the run "
          "does not hang) and the session has to find another way. This command allows python3, which can do "
          "anything Python can, and file edits. Measured on Claude Code 2.1: ls, grep, wc, head, tail, mkdir, rm and "
          "cat into a file inside the folder ran without an entry; a command that sets a shell variable, bash, awk, "
          "git, curl, node, pip, chmod and a redirect to a file outside the folder were refused. Add what the task "
          "needs to --allowedTools or to permissions.allow in the project settings. The run's result, with any "
          "refused command, is written to handoff/%s and shown by `tbr.py status`." % RESUME_LOG)
    return 0


# ------------------------------------------------------------------ main

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    extra = []
    if "--" in argv:
        i = argv.index("--")
        argv, extra = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(description="Budget, checkpoint and handoff helper.")
    ap.add_argument("--root", help="task folder (default: found from the current folder)")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("init")
    p.add_argument("name")
    p.add_argument("--force", action="store_true")
    p.add_argument("--mode", choices=MODE_CHOICES, help="default: the standards' mode_default (interactive)")
    p.add_argument("--probe", action="store_true", help="take a fresh plan reading for the report (one small request)")
    p.add_argument("--auto-archive", dest="auto_archive", choices=("ask", "on", "off"),
                   help="old-chat archiving for THIS task only (a card answer of \"ask me again\"); recorded in the task folder and written into every resume prompt")
    sub.add_parser("decision")
    p = sub.add_parser("check")
    p.add_argument("step")
    p.add_argument("--sh")
    p = sub.add_parser("log")
    p.add_argument("step")
    p.add_argument("status")
    p.add_argument("spend")
    p.add_argument("files", nargs="*")
    p = sub.add_parser("gate")
    p.add_argument("--budget", help="default: the task's budget from `tbr.py budget`")
    p.add_argument("--spent", required=True, help="a number, or auto: measured from this session's Claude Code log")
    p.add_argument("--next", help="the next step's high estimate")
    p.add_argument("--turns", help="instead of --next: requests the step will take; the estimate is then measured")
    p.add_argument("--growth")
    p.add_argument("--output")
    p.add_argument("--unit", choices=("tokens", "weighted", "usd", "points"), default=None,
                   help="points: a plan-percent budget, converted to dollars with the calibration model")
    p.add_argument("--window", help="with --unit points: the plan window (default seven_day)")
    p.add_argument("--no-learned", action="store_true", help="do not apply the learned estimate correction")
    p.add_argument("--whole-session", action="store_true",
                   help="with --spent auto: count the whole session, not only what it spent since the task's init")
    p.add_argument("--step", help="step number: a GO is recorded in the ledger as 'started'")
    p.add_argument("--session", help="session id for auto (default: this session)")
    p.add_argument("--reserve")
    p = sub.add_parser("budget", help="explain the budget and ask for one, or set one in any unit: 3%%, $20, 500k tokens")
    p.add_argument("amount", nargs="*", help="3%% (points of the weekly limit), $20 (list price), 500k (tokens)")
    p.add_argument("--window", help="the plan window a percent refers to (default: weekly, seven_day)")
    p.add_argument("--default", action="store_true", help="also keep it as the budget for later tasks")
    p.add_argument("--project", action="store_true", help="with --default: this project only")
    p.add_argument("--probe", action="store_true", help="take a fresh plan reading first (one small request)")
    p.add_argument("--ask", action="store_true", help="explain and ask even when this task has a budget")
    p = sub.add_parser("estimate")
    p.add_argument("--turns", required=True)
    p.add_argument("--context")
    p.add_argument("--from", dest="source", choices=("claude", "codex"))
    p.add_argument("--session")
    p.add_argument("--usage", action="append", help="usage snapshot (JSON text or file); give two, earlier first")
    p.add_argument("--growth")
    p.add_argument("--output")
    p.add_argument("--context-chars", help="instead of --context: characters of text in the context (Claude apps)")
    p.add_argument("--context-file", action="append", help="instead of --context: files whose text is in the context")
    p.add_argument("--model", help="with --context-chars or --context-file: the model that will read the text, for its "
                                   "own characters per token (models count the same text differently)")
    p.add_argument("--factor", default="1.0")
    p.add_argument("--no-learned", action="store_true", help="do not apply the learned estimate correction")
    p.add_argument("--write-weight", default="2", help="weight of newly cached tokens (default 2)")
    p.add_argument("--read-weight", help="weight of a cache read: 0.1 Haiku 5.5, 0.05 Sonnet 5.5 and Opus 5.5, 0.025 "
                                         "Fable 5.2 (default: this session's model with --from claude, else 0.1)")
    for name in ("plan", "seal", "verify", "status"):
        sub.add_parser(name)
    p = sub.add_parser("complete")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("report")
    p.add_argument("--verdict", choices=("accepted", "partial", "rejected"))
    p.add_argument("--note")
    p.add_argument("--probe", action="store_true", help="take a fresh plan reading first (one small request)")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("mode", help="the saved default mode, or the question to ask the user")
    p.add_argument("set", nargs="?", choices=MODE_CHOICES + ("ask",), help="save this as the default for every later session; ask = go back to being asked each time")
    p.add_argument("--project", action="store_true", help="for this project only")
    p.add_argument("--clear", action="store_true", help="forget the default: ask again next time")
    p.add_argument("--explain", action="store_true", help="print the full explanation again")
    p = sub.add_parser("switch", help="change the mode at any point (e.g. to Make It Go mid-task) using the saved settings")
    p.add_argument("mode", choices=MODE_CHOICES)
    p.add_argument("--scope", choices=("session", "project", "alltime"), help="session = this task only (default); project / alltime also save it for later tasks")
    p = sub.add_parser("begin", help="run this when the skill loads: preflight, setup cards and fresh-session check as one ordered list of cards")
    p = sub.add_parser("setup", help="the session-setup cards to ask now (at every session load unless saved or turned off)")
    p.add_argument("--apply", action="store_true", help="save answers the user chose to keep")
    p.add_argument("--scope", choices=("project", "alltime"), help="where to keep them (default: this project)")
    p.add_argument("--mode", choices=MODE_CHOICES)
    p.add_argument("--new-task", action="store_true", help="a second or later task in this session: only the mode card and the keep card")
    p.add_argument("--budget")
    p.add_argument("--unit", choices=("usage_percent", "tokens", "credits", "dollars"))
    p.add_argument("--calibrate", choices=("on", "off"))
    p.add_argument("--verbosity", choices=("normal", "less"))
    p.add_argument("--auto-archive", dest="auto_archive", choices=("ask", "on", "off"), help="old chats after a handover: ask, archive automatically, or never")
    p.add_argument("--session-only", dest="session_only", action="store_true",
                   help="with --auto-archive: record it for THIS task only (the user chose \"ask me again\"); resume prompts then carry it")
    p.add_argument("--hook-choice", choices=("project", "user", "no"), help="answer to the reminder-hook card")
    p.add_argument("--probe-choice", choices=("yes", "no", "never"), help="answer to the plan-reading card (yes runs handover.py preflight --probe)")
    p.add_argument("--never-ask", action="store_true", help="never show the setup cards again")
    p.add_argument("--ask-again", action="store_true", help="undo --never-ask")
    p.add_argument("--due", action="store_true", help="is the card set due in this session? DUE (exit 4) or NOT_DUE")
    p.add_argument("--hook", action="store_true", help="with --due: print a prompt-hook line only when due")
    p.add_argument("--done", action="store_true", help="record that the cards were asked in this session (also for 'ask me again')")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("standards")
    p.add_argument("--set", action="append", help="key=value; repeat for several")
    p.add_argument("--project", action="store_true", help="write to this project's .claude/tbr-standards.json")
    p = sub.add_parser("permissions")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--project")
    p.add_argument("--user", action="store_true", help="write to ~/.claude/settings.json instead of the project's")
    p.add_argument("--readonly", action="store_true", help="also allow ls, wc, head, tail, grep, sort, uniq, diff")
    p.add_argument("--sessions", choices=("read", "all"),
                   help="also allow the session tools: read = list and read sessions; all = also open, name, tag and message them")
    p.add_argument("--archive", action="store_true", help="also allow archive_session (added automatically with --sessions when automatic archiving is on)")
    p = sub.add_parser("schedule")
    p.add_argument("--tool", choices=("claude", "codex"), required=True)
    p.add_argument("--at")
    p.add_argument("--buffer", type=int, default=5)
    p.add_argument("--model", help="model alias for the resumed session, e.g. sonnet")
    p.add_argument("--effort", help="effort for the resumed session, e.g. medium")
    p = sub.add_parser("cards", help="the cards for any other question the skill must ask (reading, import, scope, verdict, chart, switch, plan, keep)")
    p.add_argument("topic", nargs="?")
    p.add_argument("--json", action="store_true")
    for s in sub.choices.values():
        s.add_argument("--root", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if not a.cmd:
        print(__doc__)
        return 2
    if extra and a.cmd != "check":
        die("'--' is only used with check.")
    fn = {"init": cmd_init, "decision": cmd_decision, "log": cmd_log, "gate": cmd_gate, "budget": cmd_budget,
          "estimate": cmd_estimate, "seal": cmd_seal, "verify": cmd_verify, "status": cmd_status,
          "complete": cmd_complete, "schedule": cmd_schedule, "plan": cmd_plan, "report": cmd_report}
    if a.cmd == "standards":
        return cmd_standards(a)
    if a.cmd == "setup":
        return cmd_setup(a)
    if a.cmd == "begin":
        return cmd_begin(a)
    if a.cmd == "cards":
        return cmd_cards(a)
    if a.cmd == "mode":
        return cmd_mode(a)
    if a.cmd == "switch":
        return cmd_switch(a)
    if a.cmd == "permissions":
        return cmd_permissions(a)
    if a.cmd == "check":
        return cmd_check(a, extra)
    try:
        rc = fn[a.cmd](a)
    except SystemExit as e:
        if a.cmd in ("gate", "log"):
            fresh_session_alert(a)
        raise
    if a.cmd in ("gate", "log"):
        fresh_session_alert(a)
    return rc


def fresh_session_alert(a):
    """After every gate and log: one line if the context is large or a fresh session would pay (handover.py alert).
    It never changes the command's result and stays silent when nothing needs saying or anything goes wrong."""
    try:
        import subprocess
        cmd = [sys.executable, os.path.join(HERE, "handover.py"), "alert"]
        if getattr(a, "root", None):
            cmd += ["--root", a.root]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if r.returncode == 0 and r.stdout.strip():
            print(r.stdout.strip())
    except Exception:
        pass


if __name__ == "__main__":
    sys.exit(main())
