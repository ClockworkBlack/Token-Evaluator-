#!/usr/bin/env python3
"""Orchestration helpers for token-budget-runner: one orchestrator session, named child sessions.

  orchestrate.py name --project P --step N --title T --model M --effort E [--ascii]
  orchestrate.py spawn-plan --root R            briefs for each remaining step -> handoff/sessions.json
  orchestrate.py link --root R --step N --session-id ID [--status opened|done]
  orchestrate.py decide-open --root R --step N  OPEN_NOW | ASK | NO (prefs sessions.auto_open)
  orchestrate.py set-auto --on|--off|--ask [--scope project|alltime]
  orchestrate.py wait-plan --root R             when to check back (one timer per batch, never polling)
  orchestrate.py checkin --interval <N>m|h|d|w|mo|off [--scope S]   |   checkin --run --root R
  orchestrate.py budget-live --root R (--amount X | --normal)
  orchestrate.py permissions-carry --root R
  orchestrate.py session-call --root R --step N   ready arguments for the create_session tool, and how to check what ran

All commands take --json (machine output) and --less (terse). Python 3.8+, standard library only.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import prefs  # noqa: E402

TBR = os.path.join(HERE, "tbr.py")
TERSE = ("terse", "less", "brief", "short", "minimal")
UNIT_SECONDS = {"m": 60, "h": 3600, "d": 86400, "w": 7 * 86400, "mo": 30 * 86400}


def interval_seconds(text):
    """'45m', '2h', '3d', '1w', '2mo' -> seconds; None if not a valid interval."""
    m = re.match(r"^(\d+)(mo|m|h|d|w)$", text.strip().lower())
    if not m or int(m.group(1)) < 1:
        return None
    return int(m.group(1)) * UNIT_SECONDS[m.group(2)]


def die(msg, code=2):
    sys.stderr.write(msg.rstrip() + "\n")
    sys.exit(code)


def emit(a, data, lines):
    if getattr(a, "json", False):
        print(json.dumps(data, indent=2))
    else:
        print("\n".join(lines))


def terse(a, cwd=None):
    if getattr(a, "less", False):
        return True
    return str(prefs.get("display.verbosity", cwd) or "").lower() in TERSE


def run(cmd, timeout=120):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except (OSError, subprocess.SubprocessError) as e:
        return 99, str(e)


def tbr(root, *args):
    return run([sys.executable, TBR, "--root", root] + list(args))


# ------------------------------------------------------------------ task folder

def hp(root, *parts):
    return os.path.join(root, "handoff", *parts)


def need_root(a):
    root = os.path.abspath(a.root or os.getcwd())
    if not os.path.isfile(hp(root, "ROOT")):
        die("No handoff/ROOT in %s. Run `tbr.py init` there first, or pass --root." % root)
    return root


def read_lines(path):
    try:
        with open(path, encoding="utf-8") as f:
            return [x.rstrip("\r\n") for x in f]
    except OSError:
        return []


def plan_rows(root):
    """Step rows of handoff/PLAN.md: [{n, title, tier, model, effort, est, done_when}]."""
    rows = []
    for line in read_lines(hp(root, "PLAN.md")):
        if re.match(r"^\s*\|?\s*[1-9]\d*\s*\|", line):
            f = [x.strip() for x in line.strip().strip("|").split("|")]
            f += [""] * (6 - len(f))
            m, _, e = f[3].partition("/")
            rows.append({"n": f[0], "title": f[1], "tier": f[2], "model": m.strip() or "sonnet",
                         "effort": e.strip() or "medium", "est": f[4], "done_when": f[5]})
    return rows


def ledger_status(root):
    out = {}
    for line in read_lines(hp(root, "LEDGER.md"))[1:]:
        f = line.split(" | ")
        if len(f) >= 5:
            out[f[0].strip()] = f[1].strip()
    return out


def est_tokens(text):
    m = re.match(r"^\s*~?\$?([0-9][0-9,.]*)\s*([kKmM]?)\b", text or "")
    if not m or "request" in (text or ""):
        return None
    try:
        return float(m.group(1).replace(",", "")) * {"": 1, "k": 1e3, "m": 1e6}[m.group(2).lower()]
    except ValueError:
        return None


def git_branch(root):
    rc, out = run(["git", "-C", root, "rev-parse", "--abbrev-ref", "HEAD"], 15)
    b = out.strip()
    return b if rc == 0 and b and b != "HEAD" else "(no git branch)"


def project_name(root):
    return os.path.basename(prefs.project_dir(root).rstrip("/\\")) or "project"


def sessions_path(root):
    return hp(root, "sessions.json")


def load_sessions(root):
    try:
        with open(sessions_path(root), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def save_sessions(root, items):
    with open(sessions_path(root), "w", encoding="utf-8") as f:
        json.dump(items, f, indent=2)
        f.write("\n")


# ------------------------------------------------------------------ 1. name

def make_name(project, step, title, model, effort, ascii_only=False, limit=80):
    sep = " - " if ascii_only else " · "
    ell = "..." if ascii_only else "…"
    tail = "%s%s/%s" % (sep, model, effort)
    title = " ".join(str(title).split())

    def build(p, t):
        return "%s%sstep %s %s%s" % (p, sep, step, t, tail) if t else "%s%sstep %s%s" % (p, sep, step, tail)
    name = build(project, title)
    if len(name) > limit:
        room = limit - len(build(project, ""))
        title = (title[:max(room - len(ell) - 1, 0)].rstrip() + ell) if room > len(ell) + 3 else ""
        name = build(project, title)
    if len(name) > limit:
        room = limit - len(build("", title))
        project = project[:max(room - len(ell), 1)] + ell
        name = build(project, title)
    return name[:limit]


def cmd_name(a):
    n = make_name(a.project, a.step, a.title, a.model, a.effort, a.ascii)
    emit(a, {"name": n, "length": len(n)}, [n])
    return 0


# ------------------------------------------------------------------ 2. spawn-plan, link

FRESH_RULE = ("Fresh-session rule: at the start and after every step run `python3 %s alert`. In Make It Go, when it says SUGGEST or "
              "URGENT, run `python3 %s auto`, open the session it describes (create_session), tell the user its name and stop. "
              "If you cannot open sessions (a sub-agent cannot), write the handover with `handover.py write --auto` and put its "
              "path and name first in your reply so the orchestrator opens it. In Interactive, ask the user by card instead."
              % (os.path.join(HERE, "handover.py"), os.path.join(HERE, "handover.py")))


def first_prompt(root, row, branch):
    gate = "python3 %s --root %s gate --spent auto --turns <T> --step %s" % (TBR, root, row["n"])
    return ("You are the child session for step %s (%s) of the task in %s, on branch %s. "
            "Read handoff/HANDOFF.md (if it exists) and handoff/PLAN.md first; do only step %s. "
            "Before the step run the budget gate: %s . If it says STOP, stop and report. "
            "Done when: %s. Write results to files in the task folder, log them with `tbr.py log %s done ...`, "
            "then report the path and 5 lines, nothing more. You are a child: open no session, no scheduled task and no reminder; use subagents (the Agent tool) for heavy reading. %s"
            % (row["n"], row["title"], root, branch, row["n"], gate, row["done_when"] or "see PLAN.md", row["n"], FRESH_RULE))


def cmd_spawn_plan(a):
    root = need_root(a)
    rows = plan_rows(root)
    if not rows:
        die("handoff/PLAN.md has no step rows yet; write the plan first.")
    status = ledger_status(root)
    branch, project = git_branch(root), project_name(root)
    old = dict((s["step"], s) for s in load_sessions(root))
    items, briefs = [], []
    for r in rows:
        if status.get(r["n"]) == "done":
            continue
        prev = old.get(r["n"], {})
        name = make_name(project, r["n"], r["title"], r["model"], r["effort"], a.ascii)
        item = {"id": "step-%s" % r["n"], "name": name, "step": r["n"], "model": r["model"], "effort": r["effort"],
                "branch": branch, "status": prev.get("status", "planned"), "session_id": prev.get("session_id"),
                "parent_session_id": prev.get("parent_session_id") or os.environ.get("CLAUDE_CODE_SESSION_ID"),
                "opened_status": prev.get("opened_status"),
                "task_folder": root, "prompt": first_prompt(root, r, branch),
                "permissions": prev.get("permissions", "run `orchestrate.py permissions-carry` to fill this in")}
        items.append(item)
    keep = [s for s in load_sessions(root) if s["step"] not in set(i["step"] for i in items)]
    save_sessions(root, sorted(keep + items, key=lambda s: int(s["step"])))
    lines = ["%d step(s) remaining; briefs saved to handoff/sessions.json." % len(items)]
    if not items:
        lines = ["Every plan step is done; nothing to open."]
    for i in items:
        lines.append("")
        lines.append("Session name: %s" % i["name"])
        lines.append("  model %s, effort %s, branch %s, step %s, task folder %s" % (
            i["model"], i["effort"], i["branch"], i["step"], root))
        if not terse(a, root):
            lines.append("  first prompt: %s" % i["prompt"])
            lines.append("  permissions: %s" % i["permissions"])
    emit(a, items, lines)
    return 0


def cmd_link(a):
    root = need_root(a)
    items = load_sessions(root)
    it = next((s for s in items if s["step"] == str(a.step)), None)
    if it is None:
        die("Step %s is not in handoff/sessions.json; run spawn-plan first." % a.step)
    it["session_id"], it["status"] = a.session_id, a.status
    save_sessions(root, items)
    cur = ledger_status(root).get(str(a.step), "planned")
    rc, out = tbr(root, "log", str(a.step), cur, "ESTIMATED session=%s branch=%s name=%s" % (
        a.session_id, it["branch"], it["name"].replace(" | ", " / ")))
    msg = "Linked step %s to session %s on branch %s (ledger %s)." % (
        a.step, a.session_id, it["branch"], "updated" if rc == 0 else "NOT updated: " + out.strip()[:120])
    emit(a, {"step": str(a.step), "session_id": a.session_id, "ledger_ok": rc == 0}, [msg])
    return 0 if rc == 0 else 1


# ------------------------------------------------------------------ 3. decide-open / set-auto

def cmd_decide_open(a):
    root = need_root(a)
    src = prefs.sources(root)
    ov, oo = src["sessions.auto_open"]
    mv, mo = src["sessions.auto_switch_model"]
    v = str(ov).lower()
    try:
        with open(os.path.join(root, "handoff", "MODE"), encoding="utf-8") as f:
            task_mode = f.read().strip().lower()
    except OSError:
        task_mode = ""
    task_mode = {"project": "interactive", "skip": "go"}.get(task_mode, task_mode)
    if task_mode in ("interactive", "go") and not (oo != "built-in" and v in ("off", "false", "no")):
        v = "mode"
        oo = "the task's mode (%s)" % task_mode
        mv, mo = "on", oo
        res, why = "OPEN_NOW", "this task runs in %s mode, which opens child sessions as needed" % (
            "Interactive" if task_mode == "interactive" else "Make It Go")
    elif v in ("on", "true", "yes"):
        res, why = "OPEN_NOW", "Opening is set to automatic, so step %s opens now without asking." % a.step
    elif v in ("off", "false", "no"):
        res, why = "NO", "Opening is set to off, so step %s stays in this session." % a.step
    else:
        res, why = "ASK", "Opening is not set to automatic, so ask the user as a card (AskUserQuestion) before opening step %s." % a.step
    where = "built-in default" if oo == "built-in" else oo
    model_auto = str(mv).lower() in ("on", "true", "yes")
    lines = [res, "%s Setting from: %s." % (why, where)]
    if not terse(a, root):
        lines.append("Switching model automatically: %s (from %s)." % ("on" if model_auto else
                     "off" if str(mv).lower() in ("off", "false", "no") else "ask", "built-in default" if mo == "built-in" else mo))
    emit(a, {"decision": res, "reason": why, "from": where, "auto_switch_model": str(mv), "auto_switch_from": mo}, lines)
    return 0


EFFORTS = ("low", "medium", "high", "xhigh", "max")


def cmd_session_call(a):
    """The exact arguments for the session tools: create_session to open step N, then get_session to confirm what ran."""
    root = need_root(a)
    it = next((s for s in load_sessions(root) if s["step"] == str(a.step)), None)
    if it is None:
        die("Step %s is not in handoff/sessions.json; run spawn-plan first." % a.step)
    model = str(it["model"])   # a family name (opus, sonnet, haiku) or an exact model id: create_session takes either
    effort = str(it["effort"]).lower()
    args = {"title": it["name"], "prompt": it["prompt"], "model": model,
            "tags": [project_name(root), "token-budget-runner", "step-%s" % it["step"]]}
    if effort in EFFORTS:
        args["effort"] = effort
    call = {"tool": "mcp__claude-code-remote__create_session", "arguments": args}
    check = ("After it opens: `mcp__claude-code-remote__get_session` with its session_id. Compare configured_model with "
             "session_context.model and external_metadata.last_served_model (a difference means a fallback), then "
             "`orchestrate.py link --root %s --step %s --session-id ID`, then `handover.py verify-open --session-id ID --from-json -` (pipe the get_session result): "
             "it prints OPEN or NOT_OPEN and, if not open, the ladder: retry once, then fan out, then tell the user to start it. Read its progress with "
             "`mcp__claude-code-remote__list_events` (kinds [\"assistant\", \"result\"]); steer it with "
             "`mcp__claude-code-remote__send_message`." % (root, it["step"]))
    emit(a, {"call": call, "check": check}, ["Open step %s with:" % it["step"], json.dumps(call, indent=1), "", check])
    return 0


def cmd_set_auto(a):
    val = "on" if a.on else "off" if a.off else "ask"
    scope = prefs.normalize_scope(a.scope)
    cwd = os.path.abspath(a.root) if a.root else None
    for k in ("sessions.auto_open", "sessions.auto_switch_model"):
        prefs.set_(k, val, scope, cwd)
    label = "All Time" if scope == "alltime" else "this project"
    meaning = {"on": "Claude will open child sessions and switch model/effort without asking",
               "off": "Claude will never open child sessions on its own",
               "ask": "Claude will ask before opening a child session or switching model"}[val]
    msg = "Saved for %s: automatic session opening and model switching are %s. %s." % (label, val, meaning)
    emit(a, {"value": val, "scope": label}, [msg])
    return 0


# ------------------------------------------------------------------ 4. wait-plan

def seconds_per_request(root, model, effort):
    rc, out = run([sys.executable, os.path.join(HERE, "report.py"), "eta", "--turns", "1", "--json"], 60)
    try:
        d = json.loads(out)
        return float(d["seconds_per_request"]), d.get("source", "report.py eta")
    except (ValueError, KeyError, TypeError):
        return 30.0, "no measured pace yet; assuming 30 s per request"


def cmd_wait_plan(a):
    root = need_root(a)
    items = [s for s in load_sessions(root) if s.get("status") == "opened"]
    if not items:
        lines = ["No child session is running (none marked opened in handoff/sessions.json). Nothing to wait for."]
        emit(a, {"running": [], "wait_seconds": 0}, lines)
        return 0
    est = dict((r["n"], est_tokens(r["est"])) for r in plan_rows(root))
    pace, src = seconds_per_request(root, None, None)
    secs = []
    for s in items:
        t = est.get(s["step"])
        turns = max(t / 40000.0, 3) if t else 10
        secs.append(turns * pace)
    wait = int(max(secs) * 1.2 + 60)
    due = datetime.datetime.now().astimezone() + datetime.timedelta(seconds=wait)
    mins = max(1, int(round(wait / 60.0)))
    names = ", ".join("step %s" % s["step"] for s in items)
    msg = ("Check back on %s: run `python3 %s checkin --run --root %s`, read each child's reported result path, "
           "then start the next batch." % (names, os.path.join(HERE, "orchestrate.py"), root))
    lines = ["Check back in about %d min (%s), once for this whole batch (%s)." % (mins, due.strftime("%H:%M"), names),
             "Scheduled one-shot message text: \"%s\"" % msg,
             "Rule: one orchestrator session keeps the thread; children report a path and 5 lines only; never poll."]
    if not terse(a, root):
        lines.append("Basis: longest child, plan estimate / 40k tokens per request x %.0f s per request (%s), +20%%." % (pace, src))
    emit(a, {"running": [s["step"] for s in items], "wait_seconds": wait, "due": due.isoformat(timespec="minutes"),
             "message": msg}, lines)
    return 0


# ------------------------------------------------------------------ 5. checkin

def cmd_checkin(a):
    if a.run:
        return checkin_run(a)
    if not a.interval:
        die("Give --interval (for example 45m, 6h, 3d, 1w, 1mo, or off), or --run --root R.")
    iv = a.interval.lower()
    if iv != "off" and interval_seconds(iv) is None:
        die("Interval must be a number plus m, h, d, w or mo (for example 45m, 6h, 3d, 2w, 1mo), or off (got %r)." % a.interval)
    scope = prefs.normalize_scope(a.scope)
    cwd = os.path.abspath(a.root) if a.root else None
    prefs.set_("checkin.interval", iv, scope, cwd)
    label = "All Time" if scope == "alltime" else "this project"
    if iv == "off":
        msg, due = "Check-ins are off for %s." % label, None
    else:
        d = datetime.datetime.now().astimezone() + datetime.timedelta(seconds=interval_seconds(iv))
        due = d.isoformat(timespec="minutes")
        msg = "Check-in every %s saved for %s. Next due %s." % (iv, label, d.strftime("%Y-%m-%d %H:%M"))
    emit(a, {"interval": iv, "scope": label, "next_due": due}, [msg])
    return 0


def spent_now():
    rc, out = run([sys.executable, os.path.join(HERE, "token_counter.py"), "session", "--spent"], 60)
    last = out.strip().splitlines()[-1] if out.strip() else ""
    return last if rc == 0 and last else None


def load_runs():
    try:
        import report
        return report.load_runs()
    except Exception:
        return []


def pass_list(runs):
    out = []
    for r in runs:
        k, n = r.get("pass"), r.get("total")
        if isinstance(k, int) and isinstance(n, int) and n > 0:
            out += [1] * k + [0] * (n - k)
    return out


def calibration(root, runs=None):
    """Lines of the PREVIEW calibration note. Suggests only when p < 0.05 and n >= 5 per side."""
    import stats
    rows = [r for r in plan_rows(root) if ledger_status(root).get(r["n"]) != "done"] or plan_rows(root)
    head = ["PREVIEW (in testing): calibration"]
    if not rows:
        return head + ["  no plan steps to calibrate."]
    combos = [(r["model"], r["effort"]) for r in rows]  # most common config; ties go to the earliest step
    cur = max(combos, key=lambda c: (combos.count(c), -combos.index(c)))
    runs = load_runs() if runs is None else runs
    groups = {}
    for r in runs:
        groups.setdefault((r.get("model", ""), r.get("effort", "")), []).append(r)
    mine = pass_list([r for k, v in groups.items() if k[1] == cur[1] and cur[0] in k[0] for r in v])
    if prefs.get("calibrate.auto", root) in ("off", False):
        head.append("  calibrate.auto is off: report only, nothing is proposed.")
    sugg = None
    seen = []
    for k, v in sorted(groups.items()):
        if k[1] == cur[1] and cur[0] in k[0]:
            continue
        other = pass_list(v)
        if not other:
            continue
        sig, p, text = stats.significant(mine, other, "pass")
        seen.append("  %s/%s vs %s/%s: %s" % (cur[0], cur[1], k[0], k[1], text))
        if sig and sum(other) / len(other) > (sum(mine) / len(mine) if mine else 0):
            sugg = "  suggestion: try %s/%s for similar steps (%s)." % (k[0], k[1], text)
    if not seen:
        n = len(mine)
        head.append("  no significant difference yet (n=%d)" % n)
        return head
    head += seen
    auto = prefs.get("calibrate.auto", root)
    if sugg and auto not in ("off", False):
        head.append(sugg)
    elif not sugg:
        head.append("  no model/effort change suggested.")
    return head


def checkin_run(a):
    root = need_root(a)
    rows, status = plan_rows(root), ledger_status(root)
    lines = ["Check-in for %s" % project_name(root)]
    steps = []
    for r in rows:
        st = status.get(r["n"], "not started")
        steps.append({"step": r["n"], "title": r["title"], "status": st, "estimate": r["est"]})
        lines.append("  step %s %s: %s (estimate %s)" % (r["n"], r["title"], st, r["est"] or "-"))
    done = sum(1 for s in steps if s["status"] == "done")
    lines.insert(1, "%d of %d steps done." % (done, len(steps)))
    spent = spent_now()
    lines.append("Spent so far: %s" % (spent or "not measurable here (token_counter gave nothing)"))
    tot = sum(est_tokens(r["est"]) or 0 for r in rows)
    if tot:
        lines.append("Estimate vs actual: plan total about %s tokens (high); actual is the line above." % format(int(tot), ","))
    # fresh-session check for this (orchestrator) session, and any handover written but never opened
    rc, out = run([sys.executable, os.path.join(HERE, "handover.py"), "alert", "--root", root, "--force"], 60)
    if rc == 0 and out.strip():
        lines.append(out.strip())
    try:
        for lp in (os.path.join(root, "handoff", "handovers", "handovers.json"), os.path.join(root, "handoff", "handovers.json")):
            if os.path.exists(lp):
                with open(lp, encoding="utf-8") as f:
                    waiting = [h for h in json.load(f) if not h.get("session_id")]
                break
        else:
            waiting = []
    except (OSError, ValueError):
        waiting = []
    for h in waiting:
        lines.append("Handover written but no session opened for it: %s (%s). In Make It Go open it now with create_session "
                     "(`handover.py auto --force` prints the call); in Interactive ask by card." % (h.get("name"), h.get("path")))
    calib = []
    if not terse(a, root):
        try:
            calib = calibration(root)
        except Exception as e:  # never let a preview break the check-in
            calib = ["PREVIEW (in testing): calibration unavailable (%s)" % e]
        lines += calib
    emit(a, {"steps": steps, "spent": spent, "calibration": calib}, lines)
    return 0


# ------------------------------------------------------------------ 6. budget-live

def cmd_budget_live(a):
    root = need_root(a)
    if a.normal == bool(a.amount):
        die("Give exactly one of --amount X or --normal.")
    arg = "normal" if a.normal else a.amount
    rc, out = tbr(root, "budget", arg)
    lines = [x for x in out.strip().splitlines()]
    if rc != 0:
        emit(a, {"ok": False, "output": out}, ["Budget not changed: " + out.strip()])
        return 1
    nxt = next((r for r in plan_rows(root) if ledger_status(root).get(r["n"]) != "done"), None)
    fits = None
    if nxt:
        high = est_tokens(nxt["est"])
        if high:
            grc, gout = tbr(root, "gate", "--spent", "auto", "--next", str(int(high)))
            fits = grc == 0
            lines.append("Remaining and fit check for step %s:" % nxt["n"])
            lines += ["  " + x for x in gout.strip().splitlines()[:6]]
            lines.append("Step %s %s fit." % (nxt["n"], "still does" if fits else "does NOT"))
        else:
            lines.append("Step %s has no numeric estimate in the plan, so fit cannot be checked." % nxt["n"])
    else:
        lines.append("No remaining step to check.")
    if terse(a, root):
        lines = lines[:1] + lines[-1:]
    emit(a, {"ok": True, "next_step_fits": fits, "output": out}, lines)
    return 0


# ------------------------------------------------------------------ 7. permissions-carry

def cmd_permissions_carry(a):
    root = need_root(a)
    rc, out = tbr(root, "permissions", "--project", root)
    if rc != 0 or "allow" not in out:
        lines = ["Limitation: `tbr.py permissions` gave no readable rules (%s); nothing was written to the briefs." % out.strip()[:100]]
        emit(a, {"ok": False}, lines)
        return 1
    m = re.search(r"\{.*\}", out, re.S)
    try:
        rules = json.loads(m.group(0))["permissions"]["allow"]
    except (AttributeError, ValueError, KeyError):
        rules = []
    note = "Allow rules for children: %s. Apply with `tbr.py permissions --apply`." % "; ".join(rules)
    items = load_sessions(root)
    for s in items:
        s["permissions"] = note
        s["permission_rules"] = rules
    if items:
        save_sessions(root, items)
    lines = ["Children inherit these allow rules (they read the project's .claude/settings.json):"]
    lines += ["  " + r for r in rules]
    lines.append("Written into %d brief(s) in handoff/sessions.json." % len(items) if items else
                 "No briefs yet; run spawn-plan, then this again.")
    lines.append("Limitation: tbr.py only prints or applies these rules; it cannot read what the current session already "
                 "allows, and rules in ~/.claude/settings.json are only copied with `tbr.py permissions --apply --user`.")
    emit(a, {"rules": rules, "briefs": len(items)}, lines)
    return 0


# ------------------------------------------------------------------ main

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, root=True):
        p = sub.add_parser(name)
        p.add_argument("--json", action="store_true")
        p.add_argument("--less", action="store_true")
        if root:
            p.add_argument("--root")
        p.set_defaults(fn=fn)
        return p
    p = add("name", cmd_name, False)
    for k in ("project", "title", "model", "effort"):
        p.add_argument("--" + k, required=True)
    p.add_argument("--step", required=True)
    p.add_argument("--ascii", action="store_true")
    p = add("spawn-plan", cmd_spawn_plan)
    p.add_argument("--ascii", action="store_true")
    p = add("link", cmd_link)
    p.add_argument("--step", required=True)
    p.add_argument("--session-id", required=True)
    p.add_argument("--status", default="opened", choices=["planned", "opened", "done"])
    p = add("decide-open", cmd_decide_open)
    p.add_argument("--step", default="?")
    p = add("set-auto", cmd_set_auto)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--on", action="store_true")
    g.add_argument("--off", action="store_true")
    g.add_argument("--ask", action="store_true")
    p.add_argument("--scope", default="project")
    add("wait-plan", cmd_wait_plan)
    p = add("checkin", cmd_checkin)
    p.add_argument("--interval")
    p.add_argument("--scope", default="project")
    p.add_argument("--run", action="store_true")
    p = add("budget-live", cmd_budget_live)
    p.add_argument("--amount")
    p.add_argument("--normal", action="store_true")
    add("permissions-carry", cmd_permissions_carry)
    p = add("session-call", cmd_session_call)
    p.add_argument("--step", required=True)
    a = ap.parse_args(argv)
    try:
        return a.fn(a) or 0
    except (ValueError, KeyError) as e:
        die(str(e))


if __name__ == "__main__":
    sys.exit(main())
