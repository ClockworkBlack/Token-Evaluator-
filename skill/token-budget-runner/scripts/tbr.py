#!/usr/bin/env python3
"""Budget, checkpoint and handoff helper for the token-budget-runner skill.

Each command finds the task folder by walking up from the current folder to
the nearest one holding handoff/ROOT, or takes --root. Exit codes: 0 ok,
1 a check failed, 2 usage error, 3 the gate says STOP.

  tbr.py init "<task name>" < request.txt      save the request verbatim, create handoff/
  tbr.py decision < note.txt                   append a user decision verbatim
  tbr.py check N -- <command ...>              run a done-when check, keep its output as evidence
  tbr.py check N --sh "<shell command>"        the same, through the shell
  tbr.py log N <status> "<MEASURED|ESTIMATED ...>" [file ...]
  tbr.py gate --budget B --spent S --next H [--reserve R]
  tbr.py estimate --turns T (--context C | --from claude|codex | --usage SNAP [--usage SNAP2])
                  [--growth G --output O --factor F]
  tbr.py plan                                  check handoff/PLAN.md (gate G1)
  tbr.py seal                                  check HANDOFF.md, write and verify the manifest
  tbr.py verify                                check every recorded file against the manifest
  tbr.py status                                where the task stands
  tbr.py complete                              mark the task finished
  tbr.py schedule --tool claude|codex [--at <time>|auto] [--model M --effort E]
                                               resume prompt + scheduler commands

Python 3.8+, standard library only.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
HEADINGS = ["Original request", "Decisions and constraints", "Done", "In progress", "Remaining steps",
            "Next action", "Open questions", "Budget", "Resume prompt"]
MANIFEST = "MANIFEST.sha256"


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

def cmd_init(a):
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
    print("Started '%s' in %s; request saved verbatim (%d bytes)." % (a.name, root, len(data)))
    return 0


def cmd_decision(a):
    root = find_root(a.root)
    data = sys.stdin.buffer.read()
    if not data.strip():
        die("Nothing to record. Pipe the user's words in verbatim.")
    with open(hp(root, "context", "decisions.md"), "ab") as f:
        f.write(("\n--- %s ---\n" % now_iso()).encode("utf-8") + data + (b"" if data.endswith(b"\n") else b"\n"))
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
    line = " | ".join([a.step, a.status, a.spend.strip(), ", ".join(recorded) or "-", now_iso()])
    with open(hp(root, "LEDGER.md"), "a", encoding="utf-8") as f:
        f.write(line + "\n")
    known = set(read_lines(hp(root, "ARTIFACTS.txt")))
    with open(hp(root, "ARTIFACTS.txt"), "a", encoding="utf-8") as f:
        for r in recorded:
            if r not in known:
                f.write(r + "\n")
                known.add(r)
    print("Logged step %s (%s); %d file(s) recorded." % (a.step, a.status, len(recorded)))
    return 0


# ------------------------------------------------------------------ gate / estimate

def amount(text):
    m = re.match(r"^\s*\$?\s*([0-9][0-9,_]*(?:\.[0-9]+)?)\s*([kKmM]?)\s*%?\s*$", str(text))
    if not m:
        die("Not a number: %s (use e.g. 120000, 120k, 1.5M, 35%%, $2.50)" % text)
    return float(m.group(1).replace(",", "").replace("_", "")) * {"": 1, "k": 1e3, "m": 1e6}[m.group(2).lower()]


def fmt(x):
    return format(int(round(x)), ",") if abs(x) >= 100 else ("%.2f" % x).rstrip("0").rstrip(".")


def cmd_gate(a):
    budget, spent, nxt = amount(a.budget), amount(a.spent), amount(a.next)
    reserve = amount(a.reserve) if a.reserve is not None else 0.10 * budget
    need, limit = spent + nxt, budget - reserve
    word = "GO" if need <= limit else "STOP"
    print("%s: spent %s + next step (high) %s = %s %s budget %s - reserve %s = %s" % (
        word, fmt(spent), fmt(nxt), fmt(need), "<=" if word == "GO" else ">", fmt(budget), fmt(reserve), fmt(limit)))
    if word == "STOP":
        print("Do not start the step. Write the handoff, then `tbr.py seal`.")
    return 0 if word == "GO" else 3


def usage_point(text):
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
    return {"n": n, "ctx": inp + cw + cr, "out": out, "eff": inp + 2.0 * cw + 0.1 * cr + 5.0 * out}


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


def estimate_cost(context, growth, output, turns, write_weight=2.0):
    """(raw tokens, weighted tokens) for the next `turns` requests.

    Each request re-reads the context so far from the cache (weight 0.1), adds `growth` new tokens that
    are written to the cache (weight `write_weight`), and produces `output` tokens (weight 5)."""
    t = turns
    ctx = t * context + growth * t * (t + 1) / 2.0
    raw = ctx + t * output
    weighted = 0.1 * (ctx - growth * t) + write_weight * growth * t + 5.0 * output * t
    return raw, weighted


def cmd_estimate(a):
    context, growth, output, ratio = None, a.growth, a.output, None
    if a.usage:
        if len(a.usage) > 2:
            die("Give one or two --usage snapshots.")
        context, g, o, ratio, n = from_usage([usage_point(u) for u in a.usage])
        growth = g if growth is None else growth
        output = o if output is None else output
        print("MEASURED from %d usage snapshot%s (last %d requests): context %s, growth %s/request, output %s/request" % (
            len(a.usage), "" if len(a.usage) == 1 else "s", n, fmt(context),
            "unknown (default used; give two snapshots)" if growth is None else fmt(growth), fmt(output)))
    elif a.context is not None:
        context = amount(a.context)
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
        print("MEASURED from %s session %s: context %s, growth %s/request, output %s/request" % (
            a.source, sid, fmt(context), fmt(growth), fmt(output)))
    else:
        die("Give --context (tokens re-read per request), --from claude|codex, or --usage <snapshot>.")
    growth = 1500.0 if growth is None else (growth if isinstance(growth, float) else amount(growth))
    output = 500.0 if output is None else (output if isinstance(output, float) else amount(output))
    t = int(a.turns)
    if t < 1:
        die("--turns must be at least 1 (tool calls + 1).")
    raw, weighted = estimate_cost(context, growth, output, t, float(a.write_weight))
    expected, weighted = raw * float(a.factor), weighted * float(a.factor)
    print("ESTIMATED %d requests: expected %s tokens, high %s" % (t, fmt(expected), fmt(expected * 1.5)))
    print("  weighted (cache reads x0.1, new context x%s, output x5): expected %s, high %s" % (
        a.write_weight, fmt(weighted), fmt(weighted * 2.0)))
    print("  one re-write of the cached context would add about %s weighted; keep at least that in reserve "
          "when the budget is plan %% or weighted." % fmt(float(a.write_weight) * (context + growth * t)))
    return 0


# ------------------------------------------------------------------ plan (gate G1)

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
    steps = [line for line in lines if re.match(r"^\s*\|?\s*[1-9]\d*\s*\|", line)]
    if not steps:
        problems.append("no step rows (# | step | tier | model/effort | est high | done when)")
    for row in steps:
        f = [x.strip() for x in row.strip().strip("|").split("|")]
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
    print("PLAN OK: %d steps." % len(steps))
    return 0


# ------------------------------------------------------------------ seal / verify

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


def handoff_problems(root):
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
        key = next((k for k in found if k.lower().startswith(h.lower())), None)
        if key is None:
            problems.append("missing section '## %s'" % h)
        elif not "\n".join(found[key]).strip():
            problems.append("section '## %s' is empty (write 'none' if there is nothing)" % h)
    for r in read_lines(hp(root, "ARTIFACTS.txt")):
        if r.strip() and not os.path.exists(resolve(root, r.strip())):
            problems.append("recorded file is missing: %s" % r.strip())
    return problems


def manifest_files(root):
    files = set(r.strip() for r in read_lines(hp(root, "ARTIFACTS.txt")) if r.strip())
    for d, _dirs, names in os.walk(hp(root)):
        for n in names:
            full = os.path.join(d, n)
            if os.path.abspath(full) != os.path.abspath(hp(root, MANIFEST)):
                files.add(rel(root, full))
    return sorted(f for f in files if os.path.isfile(resolve(root, f)))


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


def cmd_seal(a):
    root = find_root(a.root)
    problems = handoff_problems(root)
    if problems:
        print("NOT SEALED. Fix these, then run seal again:")
        for p in problems:
            print("  - " + p)
        return 1
    files = manifest_files(root)
    if any("\n" in f for f in files):
        die("A file name contains a line break; rename it.", 1)
    with open(hp(root, MANIFEST), "w", encoding="utf-8", newline="\n") as f:
        for r in files:
            f.write("%s  %s\n" % (sha256(resolve(root, r)), r))
    n, bad = verify(root)
    if bad:
        print("Manifest written but does not verify:\n  " + "\n  ".join(bad))
        return 1
    print("SEALED: %d files recorded in handoff/%s and verified." % (n, MANIFEST))
    return 0


def cmd_verify(a):
    root = find_root(a.root)
    n, bad = verify(root)
    if bad:
        print("VERIFY FAILED (%d problem%s). Stop and report before doing any work:" % (len(bad), "" if len(bad) == 1 else "s"))
        for b in bad:
            print("  " + b)
        return 1
    print("VERIFIED: %d files match the manifest." % n)
    return 0


# ------------------------------------------------------------------ status / complete

def cmd_status(a):
    root = find_root(a.root)
    info = read_lines(hp(root, "ROOT"))
    print("Task: %s" % (info[1] if len(info) > 1 else "?"))
    print("Folder: %s" % root)
    if os.path.exists(hp(root, "COMPLETE")):
        print("State: COMPLETE (%s). Nothing to resume." % (read_lines(hp(root, "COMPLETE")) or ["?"])[0])
        return 0
    ledger = [line for line in read_lines(hp(root, "LEDGER.md"))[1:] if line.strip()]
    print("Steps logged: %d%s" % (len(ledger), ("; last: " + ledger[-1]) if ledger else ""))
    if os.path.exists(hp(root, MANIFEST)):
        n, bad = verify(root)
        print("Handoff: sealed, %s" % ("verifies" if not bad else "DOES NOT VERIFY (%d problems)" % len(bad)))
    else:
        print("Handoff: not sealed")
    return 0


def cmd_complete(a):
    root = find_root(a.root)
    with open(hp(root, "COMPLETE"), "w", encoding="utf-8") as f:
        f.write(now_iso() + "\n")
    print("Marked complete. Cancel any scheduled resume for this task.")
    return 0


# ------------------------------------------------------------------ schedule

def sh_quote(s):
    return "'" + s.replace("'", "'\\''") + "'"


def ps_quote(s):
    return "'" + s.replace("'", "''") + "'"


def resume_prompt(root):
    try:
        with open(hp(root, "HANDOFF.md"), "r", encoding="utf-8") as f:
            found = sections(f.read())
        key = next((k for k in found if k.lower().startswith("resume prompt")), None)
        text = " ".join(" ".join(found[key]).split()).lstrip("> ").strip() if key else ""
    except OSError:
        text = ""
    tool = os.path.join(HERE, "tbr.py")
    return text or ("Use the token-budget-runner skill. Resume the task in %s: run python3 %s status, then "
                    "python3 %s verify (stop on any mismatch), then continue from handoff/HANDOFF.md." % (root, tool, tool))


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
        source = "MEASURED: %s window resets %s, plus %d min" % (pick["window"], pick["resets_at_local"], a.buffer)
    else:
        when = tc.parse_ts(a.at, None)
        if when is None:
            die("Bad --at '%s'. Use e.g. 2026-12-06T15:05 (local time) or 2026-12-06T20:05Z." % a.at)
        source = "given"
    if when <= now:
        die("That time has already passed (%s). Read the reset time again." % when.astimezone().isoformat(timespec="minutes"))
    local = when.astimezone()
    prompt = resume_prompt(root)
    for v in (a.model, a.effort):
        if v and not re.match(r"^[\w.\-]+$", v):
            die("Model and effort may only contain letters, digits, '.', '-' and '_'.")
    allow = "Bash(python3 *) Read Edit Write"
    if a.tool == "claude":
        flags = "".join(" --%s %s" % (k, v) for k, v in (("model", a.model), ("effort", a.effort)) if v)
        run = "cd %s && claude -p %s%s --permission-mode acceptEdits --allowedTools %s" % (
            sh_quote(root), sh_quote(prompt), flags, sh_quote(allow))
        win = 'cd /d "%s" && claude -p "%s"%s --permission-mode acceptEdits --allowedTools "%s"' % (
            root, prompt.replace('"', "'"), flags, allow)
    else:
        flags = (" -m %s" % a.model if a.model else "") + (" -c model_reasoning_effort=%s" % a.effort if a.effort else "")
        run = "cd %s && codex exec --full-auto%s %s" % (sh_quote(root), flags, sh_quote(prompt))
        win = 'cd /d "%s" && codex exec --full-auto%s "%s"' % (root, flags, prompt.replace('"', "'"))
    print("RESUME AT %s (%s)" % (local.isoformat(timespec="minutes"), source))
    print("RESUME PROMPT: %s" % prompt)
    print("\nmacOS / Linux (needs the `at` service):\n  echo %s | at -t %s" % (sh_quote(run), local.strftime("%Y%m%d%H%M")))
    print("  cancel: atq, then atrm <job number>")
    print("\nmacOS / Linux with cron instead (remove the line after it runs):\n  %d %d %d %d * %s" % (
        local.minute, local.hour, local.day, local.month, run))
    print("\nWindows PowerShell:\n  Register-ScheduledTask -TaskName %s -Trigger (New-ScheduledTaskTrigger -Once -At %s) "
          "-Action (New-ScheduledTaskAction -Execute 'cmd.exe' -Argument %s)" % (
              ps_quote("tbr-resume"), ps_quote(local.strftime("%Y-%m-%dT%H:%M:%S")), ps_quote("/c " + win)))
    print("  cancel: Unregister-ScheduledTask -TaskName 'tbr-resume' -Confirm:$false")
    print("\nAn unattended run cannot ask for permission. The command allows python3 and file edits; add any other "
          "command this task runs to --allowedTools (or to permissions.allow in the project settings).")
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
    p.add_argument("--budget", required=True)
    p.add_argument("--spent", required=True)
    p.add_argument("--next", required=True)
    p.add_argument("--reserve")
    p = sub.add_parser("estimate")
    p.add_argument("--turns", required=True)
    p.add_argument("--context")
    p.add_argument("--from", dest="source", choices=("claude", "codex"))
    p.add_argument("--session")
    p.add_argument("--usage", action="append", help="usage snapshot (JSON text or file); give two, earlier first")
    p.add_argument("--growth")
    p.add_argument("--output")
    p.add_argument("--factor", default="1.0")
    p.add_argument("--write-weight", default="2", help="weight of newly cached tokens (default 2)")
    for name in ("plan", "seal", "verify", "status", "complete"):
        sub.add_parser(name)
    p = sub.add_parser("schedule")
    p.add_argument("--tool", choices=("claude", "codex"), required=True)
    p.add_argument("--at")
    p.add_argument("--buffer", type=int, default=5)
    p.add_argument("--model", help="model alias for the resumed session, e.g. sonnet")
    p.add_argument("--effort", help="effort for the resumed session, e.g. medium")
    for s in sub.choices.values():
        s.add_argument("--root", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if not a.cmd:
        print(__doc__)
        return 2
    if extra and a.cmd != "check":
        die("'--' is only used with check.")
    fn = {"init": cmd_init, "decision": cmd_decision, "log": cmd_log, "gate": cmd_gate,
          "estimate": cmd_estimate, "seal": cmd_seal, "verify": cmd_verify, "status": cmd_status,
          "complete": cmd_complete, "schedule": cmd_schedule, "plan": cmd_plan}
    if a.cmd == "check":
        return cmd_check(a, extra)
    return fn[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
