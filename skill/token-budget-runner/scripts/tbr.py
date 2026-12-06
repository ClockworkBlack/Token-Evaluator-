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
    for stale in ("SEALED", "COMPLETE"):
        if os.path.exists(hp(root, stale)):
            os.remove(hp(root, stale))
    checkpoint(root)
    print("Started '%s' in %s; request saved verbatim (%d bytes)." % (a.name, root, len(data)))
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


def measured_session(session=None):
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
        die("No Claude Code session log found, so spend cannot be measured here. Pass --spent with a number.")
    return sid, tc.session_stats(sel)


def cmd_gate(a):
    weighted = a.unit == "weighted"
    budget = amount(a.budget)
    stats = None
    if str(a.spent).lower() == "auto" or a.turns is not None:
        sid, stats = measured_session(a.session)
    if str(a.spent).lower() == "auto":
        spent = float(stats["spent_effective"] if weighted else stats["spent_tokens"])
        print("MEASURED spend of session %s: %s %s over %d requests" % (
            sid, fmt(spent), "weighted tokens" if weighted else "tokens", stats["requests"]))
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
        raw, wtd = estimate_cost(stats["context_now"], growth, output, t, read_weight=stats.get("read_weight", 0.1))
        nxt = wtd * 2.0 if weighted else raw * 1.5
        print("ESTIMATED next step, %d requests: high %s %s (context %s, growth %s, output %s per request, MEASURED)" % (
            t, fmt(nxt), "weighted tokens" if weighted else "tokens", fmt(stats["context_now"]), fmt(growth), fmt(output)))
    else:
        die("Give --next <the step's high estimate> or --turns <requests the step will take>.")
    reserve = amount(a.reserve) if a.reserve is not None else 0.10 * budget
    need, limit = spent + nxt, budget - reserve
    word = "GO" if need <= limit else "STOP"
    print("%s: spent %s + next step (high) %s = %s %s budget %s - reserve %s = %s" % (
        word, fmt(spent), fmt(nxt), fmt(need), "<=" if word == "GO" else ">", fmt(budget), fmt(reserve), fmt(limit)))
    if word == "STOP":
        print("Do not start the step. Write the handoff, then `tbr.py seal`.")
    elif a.step is not None:
        root = find_root(a.root)
        ledger_add(root, a.step, "started", "-", "-")
        checkpoint(root)
    return 0 if word == "GO" else 3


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


def estimate_cost(context, growth, output, turns, write_weight=2.0, read_weight=0.1):
    """(raw tokens, weighted tokens) for the next `turns` requests.

    Each request re-reads the context so far from the cache (weight `read_weight`: 0.1 for Haiku 5.5, 0.05 for
    Sonnet 5.5 and Opus 5.5, 0.025 for Fable 5.2), adds `growth` new tokens that are written to the cache
    (weight `write_weight`), and produces `output` tokens (weight 5)."""
    t = turns
    ctx = t * context + growth * t * (t + 1) / 2.0
    raw = ctx + t * output
    weighted = read_weight * (ctx - growth * t) + write_weight * growth * t + 5.0 * output * t
    return raw, weighted


def cmd_estimate(a):
    context, growth, output, ratio = None, a.growth, a.output, None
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
        print("MEASURED from %s session %s: context %s, growth %s/request, output %s/request" % (
            a.source, sid, fmt(context), fmt(growth), fmt(output)))
    else:
        die("Give --context (tokens re-read per request), --from claude|codex, or --usage <snapshot>.")
    growth = 1500.0 if growth is None else (growth if isinstance(growth, float) else amount(growth))
    output = 500.0 if output is None else (output if isinstance(output, float) else amount(output))
    t = int(a.turns)
    if t < 1:
        die("--turns must be at least 1 (tool calls + 1).")
    read_weight = 0.1 if read_weight is None else read_weight
    raw, weighted = estimate_cost(context, growth, output, t, float(a.write_weight), read_weight)
    expected, weighted = raw * float(a.factor), weighted * float(a.factor)
    print("ESTIMATED %d requests: expected %s tokens, high %s" % (t, fmt(expected), fmt(expected * 1.5)))
    print("  weighted (cache reads x%s, new context x%s, output x5): expected %s, high %s" % (
        ("%g" % read_weight), a.write_weight, fmt(weighted), fmt(weighted * 2.0)))
    print("  one re-write of the cached context would add about %s weighted; keep at least that in reserve "
          "when the budget is plan %% or weighted." % fmt(float(a.write_weight) * (context + growth * t)))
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
    if root not in prompt:
        problems.append("'## Resume prompt' must contain the task folder: %s" % root)
    if not re.search(r"(?:/|[A-Za-z]:[\\/])\S*tbr\.py", prompt):
        problems.append("'## Resume prompt' must give the absolute path of tbr.py: %s" % os.path.join(HERE, "tbr.py"))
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
    p.add_argument("--spent", required=True, help="a number, or auto: measured from this session's Claude Code log")
    p.add_argument("--next", help="the next step's high estimate")
    p.add_argument("--turns", help="instead of --next: requests the step will take; the estimate is then measured")
    p.add_argument("--growth")
    p.add_argument("--output")
    p.add_argument("--unit", choices=("tokens", "weighted"), default="tokens")
    p.add_argument("--step", help="step number: a GO is recorded in the ledger as 'started'")
    p.add_argument("--session", help="session id for auto (default: this session)")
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
    p.add_argument("--read-weight", help="weight of a cache read: 0.1 Haiku 5.5, 0.05 Sonnet 5.5 and Opus 5.5, 0.025 "
                                         "Fable 5.2 (default: this session's model with --from claude, else 0.1)")
    for name in ("plan", "seal", "verify", "status"):
        sub.add_parser(name)
    p = sub.add_parser("complete")
    p.add_argument("--force", action="store_true")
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
