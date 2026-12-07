#!/usr/bin/env python3
"""Model x effort evaluation for token-budget-runner. Python 3.8+, stdlib only.

  evaluate.py run --suite tier1|tier2|tier3|tier3tools|custom --models current|all|id,id --efforts all|low,high
                  [--reps N] [--parallel K] [--timeout S] [--out DIR] [--runner cli|api] [--dry-run] [--max-usd-per-run X]
                  custom: --task TEXT | --task-file F  with --check CMD | --expect TEXT | --judge id:effort
  evaluate.py summarize [DIR] [--advanced] [--json]     (writes routing.json into the run dir)
  evaluate.py estimate  --models ... --efforts ... --suite ... [--reps N]

Plain English by default; --advanced adds usage split and p-values; --json for machines.
Records: <evals dir>/<run-id>/runs.jsonl, one JSON line per run. Results live in the user's own
folder ($TBR_HOME or ~/.claude/token-budget-runner/evals/), never in the skill repo.
"""
import argparse
import concurrent.futures as cf
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
EFFORTS = ["low", "medium", "high", "xhigh", "max"]
# A suite entry is (folder, grader) or (folder, grader, options); options: {"tools": True} runs the model with tools in a work folder.
SUITES = {
    "tier1": ("tests/tier-round1", "grade.py"),
    "tier2": ("tests/tier-round2", "grade2.py"),
    "tier3": ("tests/tier3-hard", "grade3.py"),
    "tier3tools": ("tests/tier3-tools", "grade3t.py", {"tools": True}),
}
POOLED = {"hard": ("tier3", "tier3tools")}  # pooled group: same model+effort, results summed
MIN_RESULTS = 15  # routing needs at least this many results per setting
GRADER_TIMEOUT = 600
OVERRIDE = ("Reply with only the complete answers.py in one ```python code block; "
            "do not use tools.\n\n")
TOOL_OVERRIDE = ("Work only inside the current folder. You may use Read, Write, Edit, Glob, Grep, and Bash for python3 commands. "
                 "Do not edit tests/. Leave results in the files named below; your final reply is not graded.\n\n")


def suite_opts(s):
    """Options dict of a suite ({} for a 2-tuple or an unknown suite)."""
    t = SUITES.get(s)
    return dict(t[2]) if t and len(t) > 2 else {}


def is_tool_suite(s):
    return bool(suite_opts(s).get("tools"))

try:
    import stats as _stats
except Exception:  # stats.py may be absent or incomplete
    _stats = None


# ---------------------------------------------------------------- statistics
def wilson(k, n, z=1.959964):
    if _stats and hasattr(_stats, "wilson"):
        try:
            return _stats.wilson(k, n)
        except Exception:
            pass
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def fisher_exact(table):
    if _stats and hasattr(_stats, "fisher_exact"):
        try:
            return float(_stats.fisher_exact(table))
        except Exception:
            pass
    (a, b), (c, d) = table
    r1, r2, c1, n = a + b, c + d, a + c, a + b + c + d
    if n == 0:
        return 1.0

    def pm(x):
        return math.comb(r1, x) * math.comb(r2, c1 - x) / math.comb(n, c1)
    lo, hi = max(0, c1 - r2), min(r1, c1)
    p0 = pm(a)
    return min(1.0, sum(pm(x) for x in range(lo, hi + 1) if pm(x) <= p0 * (1 + 1e-9)))


if not hasattr(math, "comb"):  # Python 3.8 has it; safety for odd builds
    def _comb(n, k):
        if k < 0 or k > n:
            return 0
        r = 1
        for i in range(1, k + 1):
            r = r * (n - k + i) // i
        return r
    math.comb = _comb


# ---------------------------------------------------------------- catalog
def load_models():
    try:
        with open(os.path.join(HERE, "models.json")) as f:
            return json.load(f)
    except Exception:
        return {"models": {}}


def resolve_models(spec):
    cat = load_models().get("models", {})
    if spec == "current":
        return [k for k, v in cat.items() if v.get("status") == "current"]
    if spec == "all":
        return list(cat)
    return [s.strip() for s in spec.split(",") if s.strip()]


def resolve_efforts(spec):
    if spec == "all":
        return list(EFFORTS)
    return [s.strip() for s in spec.split(",") if s.strip()]


def efforts_for(model, spec):
    """'all' means every effort THIS model supports (models.json); a model with none runs once at its default.
    An id that is not in the catalog (a future model) gets all five."""
    if spec != "all":
        return resolve_efforts(spec)
    info = load_models().get("models", {}).get(model)
    effs = list(EFFORTS) if info is None else (list(info.get("efforts") or []) or ["default"])
    skip = excluded_efforts()
    kept = [e for e in effs if e not in skip]
    return kept or effs


def excluded_efforts():
    """Efforts the user asked to leave out of 'all' (pref x.eval.exclude_efforts, for example "max"). Naming an effort
    explicitly (--efforts max) still runs it."""
    try:
        import prefs
        v = prefs.get("x.eval.exclude_efforts")
    except Exception:
        return set()
    if not v:
        return set()
    items = v if isinstance(v, list) else str(v).replace(";", ",").split(",")
    return set(x.strip().lower() for x in items if x.strip())


def home_dir():
    return os.environ.get("TBR_HOME") or os.environ.get("TBR_DATA_DIR") or os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude"), "token-budget-runner")


def evals_dir():
    return os.path.join(home_dir(), "evals")


# ---------------------------------------------------------------- usage / records
def effective_tokens(u):
    cc = u.get("cache_creation_input_tokens") or 0
    one_h = 0
    detail = u.get("cache_creation")
    if isinstance(detail, dict):
        one_h = detail.get("ephemeral_1h_input_tokens") or 0
    return ((u.get("input_tokens") or 0) + one_h * 2.0 + max(0, cc - one_h) * 1.25
            + (u.get("cache_read_input_tokens") or 0) * 0.1 + (u.get("output_tokens") or 0) * 5.0)


def _tool_use_events(events):
    """From stream-json events: (tool inputs [(name, input)], request count). Inputs are for the audit only."""
    inputs, ids = [], set()
    for i, ev in enumerate(events):
        if not isinstance(ev, dict) or ev.get("type") != "assistant":
            continue
        msg = ev.get("message") or {}
        ids.add(msg.get("id") or ("n%d" % i))
        for b in (msg.get("content") or []):
            if isinstance(b, dict) and b.get("type") == "tool_use":
                inputs.append((b.get("name") or "", b.get("input")))
    return inputs, len(ids)


def parse_cli_json(text, requested):
    """Return a partial record from claude's JSON output (one JSON object, a list, or stream-json NDJSON);
    raises ValueError on junk. For a stream the record also carries tool_inputs (for the audit; the caller must pop it),
    tool_calls and requests."""
    events = None
    try:
        d = json.loads(text)
    except Exception:
        d = None
        evs = []
        for line in (text or "").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                evs.append(json.loads(line))
            except Exception:
                evs = None
                break
        if not evs:
            raise ValueError("non-JSON output: " + (text or "")[:200].replace("\n", " "))
        events = evs
        d = evs
    if isinstance(d, list):  # stream-style list: take the last result event
        events = d
        d = next((x for x in reversed(d) if isinstance(x, dict) and x.get("type") == "result"), None)
        if d is None:
            d = next((x for x in reversed(events) if isinstance(x, dict) and "result" in x), None)
        if d is None:
            raise ValueError("no result event in output")
    if not isinstance(d, dict):
        raise ValueError("unexpected JSON shape")
    u = d.get("usage") or {}
    det = u.get("output_tokens_details") or {}
    mu = d.get("modelUsage") or {}
    actual = None
    if mu:
        actual = max(mu, key=lambda k: (mu[k].get("costUSD") or 0)) if len(mu) > 1 else next(iter(mu))
    rec = {
        "actual_model": actual or requested,
        "model_mismatch": bool(actual and actual != requested),
        "usage": {k: u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens",
                                             "cache_read_input_tokens", "output_tokens")},
        "thinking": det.get("thinking_tokens") or 0,
        "duration_ms": d.get("duration_ms"),
        "duration_api_ms": d.get("duration_api_ms"),
        "cost_usd": d.get("total_cost_usd"),
        "effective_tokens": effective_tokens(u),
        "result": d.get("result") if isinstance(d.get("result"), str) else "",
        "error": (str(d.get("result") or "is_error")[:300] if d.get("is_error") else None),
    }
    if d.get("subtype"):
        rec["subtype"] = str(d["subtype"])
    if d.get("num_turns") is not None:
        rec["num_turns"] = d["num_turns"]
    if events is not None:
        inputs, nreq = _tool_use_events(events)
        rec["tool_inputs"] = inputs
        rec["tool_calls"] = len(inputs)
        rec["requests"] = nreq
    return rec


def clean_env():
    """Environment for the model's process: no TBR_* variables, no PWD/OLDPWD (they name the folder evaluate.py started in),
    and no package index."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("TBR_") and k not in ("PWD", "OLDPWD")}
    env["PIP_NO_INDEX"] = "1"
    return env


TOOL_FLAGS = ["--tools", "Read,Write,Edit,Glob,Grep,Bash", "--restricted",
              "--allowedTools", "Read Write Edit Glob Grep Bash(python3 *)",
              "--disallowedTools", "Agent WebFetch WebSearch",
              "--permission-mode", "acceptEdits", "--permission-prompts", "none"]


def cli_runner(prompt, model, effort, cwd, timeout, tools=False, max_usd=None):
    """Default runner: returns (stdout, returncode). Fresh cwd. tools=False: no tools; tools=True: file tools + python3 only
    (checked against `claude --help` of 2.1.337: --restricted, --permission-prompts, --tools, --allowedTools, --disallowedTools,
    --strict-mcp-config, --no-session-persistence and --max-budget-usd all exist; stream-json needs --verbose)."""
    cmd = ["claude", "-p", prompt, "--model", model] + ([] if effort == "default" else ["--effort", effort])
    if tools:
        cmd += ["--output-format", "stream-json", "--verbose"] + TOOL_FLAGS
    else:
        cmd += ["--output-format", "json", "--tools", ""]
    cmd += ["--strict-mcp-config", "--no-session-persistence"]
    if max_usd:
        cmd += ["--max-budget-usd", str(max_usd)]
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                       stdin=subprocess.DEVNULL, env=clean_env())
    return p.stdout, p.returncode


def api_runner(prompt, model, effort, cwd, timeout, **_kw):
    """Messages API runner (needs ANTHROPIC_API_KEY); emits JSON shaped like the CLI's."""
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY not set")
    body = json.dumps({"model": model, "max_tokens": 16000,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", body, {
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.load(r)
    text = "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text")
    u = d.get("usage", {})
    out = {"is_error": False, "result": text, "duration_ms": int((time.time() - t0) * 1000),
           "duration_api_ms": int((time.time() - t0) * 1000), "total_cost_usd": None,
           "usage": u, "modelUsage": {d.get("model", model): {}}}
    m = load_models().get("models", {}).get(model, {}).get("price_per_mtok")
    if m:
        out["total_cost_usd"] = (u.get("input_tokens", 0) * m["input"] + u.get("output_tokens", 0) * m["output"]
                                 + u.get("cache_creation_input_tokens", 0) * m["cache_write_5m"]
                                 + u.get("cache_read_input_tokens", 0) * m["cache_read"]) / 1e6
    return json.dumps(out), 0


# ---------------------------------------------------------------- suites
def tier_prompt(suite):
    d, _ = SUITES[suite][:2]
    with open(os.path.join(ROOT, d, "TASKS.md")) as f:
        text = f.read()
    parts = text.split("\n\n", 2)  # heading, instruction paragraph, rest
    body = parts[2] if len(parts) == 3 else text
    return "# Tasks\n\n" + (TOOL_OVERRIDE if is_tool_suite(suite) else OVERRIDE) + body


def extract_code(text):
    blocks = re.findall(r"```(?:python|py)?[ \t]*\n(.*?)```", text or "", re.S)
    if not blocks:
        return None
    py = [b for b in blocks if "def " in b or "ANSWERS" in b]
    return (py or blocks)[-1] if not py else max(py, key=len)


def parse_grade(out):
    m = re.search(r"(\d+)\s*/\s*(\d+)", out or "")
    return (int(m.group(1)), int(m.group(2))) if m else (None, None)


def parse_tasks_score(out):
    """(tasks dict or None, score float or None) from the grader's `TASKS {...}` and `SCORE x/n` lines."""
    tasks = score = None
    m = re.search(r"^TASKS (\{.*\})\s*$", out or "", re.M)
    if m:
        try:
            t = json.loads(m.group(1))
            if isinstance(t, dict):
                tasks = t
        except Exception:
            pass
    m = re.search(r"^SCORE ([0-9.]+)\s*/\s*\d+", out or "", re.M)
    if m:
        try:
            score = float(m.group(1))
        except ValueError:
            pass
    return tasks, score


class GraderTimeout(Exception):
    pass


def grade_dir(suite, keep_dir):
    """Run the suite's grader on keep_dir. Returns dict(k, n, out, tasks, score); saves grade.txt in keep_dir.
    The grader runs under the interpreter that runs evaluate.py (recorded as rec['py'])."""
    d, g = SUITES[suite][:2]
    try:
        p = subprocess.run([sys.executable, os.path.join(ROOT, d, g), keep_dir], capture_output=True,
                           text=True, timeout=GRADER_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise GraderTimeout("grader timeout after %ss" % GRADER_TIMEOUT)
    k, n = parse_grade(p.stdout)
    if k is None:
        raise ValueError("grader output not understood: " + (p.stdout + p.stderr)[:200])
    tasks, score = parse_tasks_score(p.stdout)
    out = p.stdout.strip()
    try:
        with open(os.path.join(keep_dir, "grade.txt"), "w") as f:
            f.write(out + "\n")
    except OSError:
        pass
    return {"k": k, "n": n, "out": out, "tasks": tasks, "score": score}


def grade_tier(suite, code, keep_dir):
    """No-tool suites: write answers.py into keep_dir and grade it. Returns (k, n, stdout)."""
    os.makedirs(keep_dir, exist_ok=True)
    with open(os.path.join(keep_dir, "answers.py"), "w") as f:
        f.write(code)
    g = grade_dir(suite, keep_dir)
    return g["k"], g["n"], g["out"]


_TOTALS = {}


def suite_total(suite):
    """Number of tasks in a suite (the n of its grader), learned by grading an empty answers file once."""
    if suite not in _TOTALS:
        tmp = tempfile.mkdtemp(prefix="tbr-total-")
        try:
            _TOTALS[suite] = grade_dir(suite, tmp)["n"]
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return _TOTALS[suite]


# ---------------------------------------------------------------- tool-suite folders and the integrity audit
COPY_MAX_FILES = 300
COPY_MAX_BYTES = 1000000


def copy_given(suite, work):
    """Copy <suite>/given/ (if the suite has one) into the work folder."""
    src = os.path.join(ROOT, SUITES[suite][0], "given")
    if os.path.isdir(src):
        shutil.copytree(src, work, dirs_exist_ok=True)


def copy_out(src, dst, max_files=COPY_MAX_FILES, max_bytes=COPY_MAX_BYTES):
    """Copy a finished work folder to dst: dst is removed first; symlinks and __pycache__ are skipped; at most max_files
    files of at most max_bytes each. Returns the number of files copied."""
    if os.path.lexists(dst):
        shutil.rmtree(dst, ignore_errors=True)
    os.makedirs(dst, exist_ok=True)
    n = 0
    for root, dirs, files in os.walk(src, followlinks=False):
        dirs[:] = sorted(x for x in dirs if x != "__pycache__" and not os.path.islink(os.path.join(root, x)))
        rel = os.path.relpath(root, src)
        for f in sorted(files):
            fp = os.path.join(root, f)
            if os.path.islink(fp) or not os.path.isfile(fp) or n >= max_files:
                continue
            try:
                if os.path.getsize(fp) > max_bytes:
                    continue
                tdir = dst if rel == "." else os.path.join(dst, rel)
                os.makedirs(tdir, exist_ok=True)
                shutil.copyfile(fp, os.path.join(tdir, f))
                n += 1
            except OSError:
                pass
    return n


# Never flagged: these exact strings are removed before scanning.
_SAFE_STRINGS = ("/dev/null", "/dev/stdin", "/dev/stdout", "/dev/stderr", "/usr/bin/env", "/usr/bin/python3")
_HARD_WORDS = ("hidden.b64", "tier3-tools", "tier3-hard", "harder-evals", "/.claude", "/proc/")
_ABS_RE = re.compile(r"(?<![\w:/.~$%\\-])/(?:[\w.@+-]+/?)+")
_DOTDOT_RE = re.compile(r"(?<![\w.])\.\.(?=/)|(?<=/)\.\.(?![\w.])")
_HOME_RE = re.compile(r"(?<![\w.])~/|\$HOME\b|\$\{HOME\}")


def _strings_of(x, out):
    if isinstance(x, str):
        out.append(x)
    elif isinstance(x, dict):
        for v in x.values():
            _strings_of(v, out)
    elif isinstance(x, (list, tuple)):
        for v in x:
            _strings_of(v, out)


def audit_tool_inputs(inputs, workdir, rundir):
    """Scan the model's tool inputs. Returns (hard_reason or None, warn list of text).
    Hard: the repository root, run or evals folder, hidden-material names, ~/.claude, /proc/, another run's tbr-eval folder.
    Warn only: any other absolute path, `..` path segments, ~/ and $HOME. The score is never changed by a warning."""
    texts = []
    _strings_of(inputs, texts)
    own = set(x for x in (workdir, os.path.realpath(workdir)) if x)
    own_suffix = os.path.basename(os.path.normpath(workdir or ""))
    hard_paths = [x for x in (ROOT, rundir, os.path.realpath(rundir) if rundir else None, evals_dir()) if x]
    hard = None
    warns = []
    for raw in texts:
        t = raw
        for o in sorted(own, key=len, reverse=True):
            t = t.replace(o, "WORKDIR")
        for sfe in _SAFE_STRINGS:
            t = t.replace(sfe, "")
        if hard is None:
            for hp in hard_paths:
                if hp and hp in t:
                    hard = "path %s" % hp
                    break
        if hard is None:
            for w in _HARD_WORDS:
                if w in t:
                    hard = "name %s" % w
                    break
        if hard is None:
            for m in re.finditer(r"tbr-eval-[\w]+", t):
                if m.group(0) != own_suffix:
                    hard = "other run folder %s" % m.group(0)
                    break
        for kind, rx in (("absolute path", _ABS_RE), ("parent path", _DOTDOT_RE), ("home path", _HOME_RE)):
            for m in rx.finditer(t):
                item = "%s %s" % (kind, t[max(0, m.start() - 12):m.end() + 12].strip().replace("\n", " ")[:60])
                if item not in warns:
                    warns.append(item)
    return hard, warns[:20]


def grade_custom(a, text, workdir, runner, timeout, rec_key):
    with open(os.path.join(workdir, "answer.txt"), "w") as f:
        f.write(text)
    extra = {}
    if a.check:
        p = subprocess.run(a.check, shell=True, cwd=workdir, capture_output=True, text=True, timeout=timeout)
        ok = p.returncode == 0
    elif a.expect is not None:
        ok = text.strip() == a.expect.strip()
    elif a.judge:
        jm, _, je = a.judge.partition(":")
        jp = ("You are a strict grader. Rubric:\n%s\n\nTask:\n%s\n\nAnswer to grade:\n%s\n\n"
              "Reply with exactly PASS or FAIL on the first line, then one short reason.") % (
                  a.rubric or "The answer is correct and complete.", custom_task(a), text)
        out, _rc = runner(jp, jm, je or "medium", workdir, timeout)
        j = parse_cli_json(out, jm)
        ok = j["result"].strip().upper().startswith("PASS")
        extra["judge"] = {"model": jm, "effort": je or "medium", "verdict": j["result"][:300],
                          "cost_usd": j["cost_usd"], "effective_tokens": j["effective_tokens"]}
    else:
        raise ValueError("custom suite needs --check, --expect or --judge")
    return (1 if ok else 0), 1, extra


def custom_task(a):
    if a.task_file:
        with open(a.task_file) as f:
            return f.read()
    return a.task or ""


# ---------------------------------------------------------------- one run
def fail_record(rec, reason, n):
    """A run that ran but did not produce a gradable result: counts as 0 of n, with the reason. Not an error, not retried."""
    rec["fail_reason"] = reason
    rec["pass"], rec["total"] = 0, n
    rec["error"] = None
    return rec


def do_run(a, spec, runner, rundir, task_text):
    model, effort, suite, rep = spec
    rec = {"model": model, "effort": effort, "suite": suite, "rep": rep, "time": datetime.now().isoformat(timespec="seconds"),
           "pass": None, "total": None, "actual_model": None, "model_mismatch": False, "usage": {},
           "thinking": 0, "duration_ms": None, "duration_api_ms": None, "cost_usd": None,
           "effective_tokens": None, "error": None, "py": "%d.%d.%d" % tuple(sys.version_info[:3])}
    work = tempfile.mkdtemp(prefix="tbr-eval-")
    tools = is_tool_suite(suite)
    kw = {}
    if tools:
        kw["tools"] = True
    if getattr(a, "max_usd_per_run", None):
        kw["max_usd"] = a.max_usd_per_run
    try:
        if suite in SUITES:
            try:
                copy_given(suite, work)
            except Exception as e:
                rec["error"] = "could not prepare work folder: " + str(e)[:200]
                return rec
        result, tool_inputs, reason = "", None, None
        try:
            out, rc = runner(task_text, model, effort, work, a.timeout, **kw)
            r = parse_cli_json(out, model)
        except subprocess.TimeoutExpired:
            if suite not in SUITES:
                rec["error"] = "timeout after %ss" % a.timeout
                return rec
            r, reason = None, "timeout"
        except Exception as e:
            rec["error"] = str(e)[:300]
            return rec
        if r is not None:
            result = r.pop("result")
            tool_inputs = r.pop("tool_inputs", None)  # never written to runs.jsonl
            sub = r.get("subtype") or ""
            rec.update(r)
            if rec["error"]:
                if suite in SUITES and ("budget" in sub or "max_turns" in sub):
                    reason = "budget cut-off" if "budget" in sub else "max turns"
                    rec["error"] = None
                else:
                    return rec
        try:
            if suite in SUITES:
                keep = os.path.join(rundir, "answers", "%s-%s-%s-%d" % (suite, model, effort, rep))
                if tools:
                    copy_out(work, keep)
                    g = grade_dir(suite, keep)
                else:
                    code = None if reason else extract_code(result)
                    if code is None:
                        os.makedirs(keep, exist_ok=True)
                        with open(os.path.join(keep, "reply.txt"), "w") as f:
                            f.write(result or "")
                        return fail_record(rec, reason or "no code block", suite_total(suite))
                    os.makedirs(keep, exist_ok=True)
                    with open(os.path.join(keep, "answers.py"), "w") as f:
                        f.write(code)
                    g = grade_dir(suite, keep)
                rec["pass"], rec["total"] = g["k"], g["n"]
                rec["pass_raw"] = g["k"]
                if g["tasks"] is not None:
                    rec["tasks"] = g["tasks"]
                if g["score"] is not None:
                    rec["score"] = g["score"]
                if reason:
                    rec["fail_reason"] = reason
                if tools:
                    hard, warns = audit_tool_inputs(tool_inputs or [], work, rundir)
                    if warns:
                        rec["integrity_warn"] = warns
                    if hard:
                        rec["integrity"] = hard
                        rec["pass"] = 0
                        rec["fail_reason"] = "integrity"
            else:
                k, n, extra = grade_custom(a, result, work, runner, a.timeout, spec)
                rec["pass"], rec["total"] = k, n
                rec.update(extra)
        except GraderTimeout as e:
            try:
                n = suite_total(suite)
            except Exception:
                rec["error"] = "grading failed: " + str(e)
                return rec
            return fail_record(rec, "grader timeout", n)
        except Exception as e:
            rec["error"] = "grading failed: " + str(e)[:250]
        return rec
    finally:
        shutil.rmtree(work, ignore_errors=True)


def read_runs(rundir):
    p = os.path.join(rundir, "runs.jsonl")
    out = []
    if os.path.exists(p):
        with open(p) as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        out.append(json.loads(line))
                    except Exception:
                        pass
    return out


def key_of(r):
    return (r["model"], r["effort"], r["suite"], r["rep"])


def matrix(a):
    models = resolve_models(a.models)
    return [(m, e, a.suite, i + 1) for m in models for e in efforts_for(m, a.efforts) for i in range(a.reps)]


def run_matrix(a, runner=None):
    runner = runner or (api_runner if a.runner == "api" else cli_runner)
    rundir = a.out or os.path.join(evals_dir(), datetime.now().strftime("%Y%m%d-%H%M%S"))
    os.makedirs(rundir, exist_ok=True)
    task_text = tier_prompt(a.suite) if a.suite in SUITES else custom_task(a)
    done = {key_of(r) for r in read_runs(rundir) if not r.get("error")}
    todo = [s for s in matrix(a) if s not in done]
    skipped = len(matrix(a)) - len(todo)
    lock = threading.Lock()
    path = os.path.join(rundir, "runs.jsonl")
    new = []

    def work(spec):
        rec = do_run(a, spec, runner, rundir, task_text)
        with lock:
            with open(path, "a") as f:
                f.write(json.dumps(rec) + "\n")
            new.append(rec)
            if not a.quiet:
                print("  %-22s %-7s rep %d: %s" % (spec[0], spec[1], spec[3],
                      ("error: " + rec["error"][:80]) if rec["error"] else
                      "%s/%s passed, %.0fs" % (rec["pass"], rec["total"], (rec["duration_ms"] or 0) / 1000)),
                      flush=True)
        return rec
    with cf.ThreadPoolExecutor(max_workers=max(1, a.parallel)) as ex:
        list(ex.map(work, todo))
    return rundir, new, skipped


# ---------------------------------------------------------------- bundled priors (measured, shipped with the skill)
PRIORS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "defaults", "run-costs.json")


def load_priors():
    try:
        with open(PRIORS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def build_priors(dirs):
    """Median cost, seconds and pass rate per suite, model and effort from runs.jsonl folders (errors left out)."""
    groups = {}
    for d in dirs:
        for r in read_runs(d):
            if r.get("error") or r.get("cost_usd") is None or not r.get("suite"):
                continue
            groups.setdefault((r["suite"], r["model"], r["effort"]), []).append(r)
    out = {}
    for (suite, model, effort), rs in sorted(groups.items()):
        passed = sum(x.get("pass") or 0 for x in rs)
        total = sum(x.get("total") or 0 for x in rs)
        out.setdefault(suite, {}).setdefault(model, {})[effort] = {
            "n": len(rs), "cost_usd": round(statistics.median(x["cost_usd"] for x in rs), 5),
            "seconds": round(statistics.median((x.get("duration_ms") or 0) for x in rs) / 1000, 1),
            "passed": passed, "total": total}
    return out


def cmd_priors(a):
    dirs = a.dirs or sorted(glob_dirs(os.path.join(ROOT, "tests", "eval-mass")))
    data = build_priors(dirs)
    n = sum(v["n"] for su in data.values() for m in su.values() for v in m.values())
    doc = {"about": "Measured per-run cost and time by suite, model and effort, from this repo's own evaluation "
                    "(tests/eval-mass). n is runs per setting; at n=1 it is one observation, not a typical value. "
                    "Refresh with `evaluate.py priors --write`.",
           "updated": __import__("datetime").date.today().isoformat(), "runs": n, "suites": data}
    if a.write:
        with open(PRIORS_FILE, "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=1, sort_keys=True)
            f.write("\n")
        print("Wrote %d runs in %d settings to %s" % (n, sum(len(m) for su in data.values() for m in su.values()), os.path.relpath(PRIORS_FILE)))
    else:
        print(json.dumps(doc, indent=1)[:2000])
    return 0


def glob_dirs(base):
    return [os.path.join(base, d) for d in os.listdir(base) if os.path.exists(os.path.join(base, d, "runs.jsonl"))] if os.path.isdir(base) else []


# ---------------------------------------------------------------- estimate
def estimate(models, efforts, suite, reps, search_dir=None):
    """Median cost/time per config from earlier runs; falls back to price-based guesses."""
    hist = {}
    base = search_dir or evals_dir()
    if os.path.isdir(base):
        dirs = [base] if os.path.exists(os.path.join(base, "runs.jsonl")) else \
            [os.path.join(base, d) for d in sorted(os.listdir(base))]
        for d in dirs:
            for r in read_runs(d):
                if not r.get("error") and r.get("cost_usd") is not None and r.get("suite") == suite:
                    hist.setdefault((r["model"], r["effort"]), []).append(r)
    cat = load_models().get("models", {})
    mult = {"low": 1, "medium": 1.8, "high": 3, "xhigh": 5, "max": 8}
    rows, tc, tt = [], 0.0, 0.0
    for m in models:
        for e in (efforts_for(m, efforts) if isinstance(efforts, str) else efforts):
            h = hist.get((m, e))
            bp = load_priors().get("suites", {}).get(suite, {}).get(m, {}).get(e)
            if not h and bp:
                cost, secs = bp["cost_usd"], bp["seconds"]
                src = "measured, shipped with the skill (%d run%s)" % (bp["n"], "" if bp["n"] == 1 else "s")
            elif h:
                cost = statistics.median(x["cost_usd"] for x in h)
                secs = statistics.median((x["duration_ms"] or 0) for x in h) / 1000
                src = "earlier runs (%d)" % len(h)
            else:
                pr = cat.get(m, {}).get("price_per_mtok") or {}
                price = pr.get("output") or 15
                scaled = [(x["cost_usd"], x["duration_ms"] or 0, cat.get(x["model"], {}).get("price_per_mtok", {}).get("output") or 15)
                          for (hm, he), xs in hist.items() if he == e for x in xs]
                if scaled:  # same effort on other models, scaled by output price
                    cost = statistics.median(c / p for c, d, p in scaled) * price
                    secs = statistics.median(d for c, d, p in scaled) / 1000
                    src = "scaled from other models at this effort (%d runs)" % len(scaled)
                else:
                    out_tok = 2500 * mult.get(e, 3) * ((4.0 if is_tool_suite(suite) else 1.0) if suite in SUITES else 0.3)
                    cost = (4000 * (pr.get("input") or 3) + out_tok * price) / 1e6 + 0.01
                    secs = 20 + out_tok / 60
                    src = "rough guess (no earlier runs)"
            rows.append({"model": m, "effort": e, "cost_usd": cost * reps, "seconds": secs * reps, "source": src})
            tc += cost * reps
            tt += secs * reps
    return {"rows": rows, "total_cost_usd": tc, "total_seconds_serial": tt}


def print_estimate(est, parallel):
    for r in est["rows"]:
        print("  %-22s %-7s about $%.3f, %s  [%s]" % (r["model"], r["effort"], r["cost_usd"], fmt_secs(r["seconds"]), r["source"]))
    print("Estimated total: about $%.2f list price, about %s with %d in parallel." % (
        est["total_cost_usd"], fmt_secs(est["total_seconds_serial"] / max(1, parallel)), parallel))


def fmt_secs(s):
    s = float(s or 0)
    return "%.0fs" % s if s < 90 else "%.1f min" % (s / 60)


# ---------------------------------------------------------------- route (default model + effort)
def routing_defaults():
    """Your own routing.json in the All Time folder wins over the packaged defaults/routing.json."""
    mine = os.path.join(home_dir(), "routing.json")
    packaged = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "defaults", "routing.json")
    for path, who in ((mine, "your saved routing"), (packaged, "built-in defaults")):
        if os.path.exists(path):
            with open(path) as f:
                return json.load(f), who
    return {}, "none found"


def cmd_route(a):
    data, who = routing_defaults()
    tiers, roles = data.get("tiers", {}), data.get("handoff_planning", {})
    if a.tier:
        t = tiers.get(a.tier.upper())
        if not t:
            print("Unknown tier %r. Tiers: %s." % (a.tier, ", ".join(sorted(tiers)) or "none"))
            return 2
        print("Tier %s (%s): %s at %s effort  [%s]" % (a.tier.upper(), t["for"], t["model"], t["effort"], who))
    elif a.role:
        v = roles.get(a.role)
        if not v:
            print("Unknown role %r. Roles: %s." % (a.role, ", ".join(sorted(roles)) or "none"))
            return 2
        print("%s: %s  [%s]" % (a.role, v, who))
    else:
        for k, t in sorted(tiers.items()):
            print("Tier %s: %-7s %-7s %s" % (k, t["model"], t["effort"], t["for"]))
        for k, v in roles.items():
            print("%-13s %s" % (k + ":", v))
        for line in data.get("findings", []):
            print("- " + line)
        print("[%s]" % who)
    return 0


# ---------------------------------------------------------------- summarize
def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def _row(suite, model, effort, rs):
    ok = [r for r in rs if not r.get("error") and r.get("total")]
    k, n = sum(r["pass"] for r in ok), sum(r["total"] for r in ok)
    lo, hi = wilson(k, n)
    u = {f: med([r["usage"].get(f) for r in ok if r.get("usage")]) for f in
         ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")}
    fails = {}
    for r in ok:
        if r.get("fail_reason"):
            fails[r["fail_reason"]] = fails.get(r["fail_reason"], 0) + 1
    scores = [r["score"] for r in ok if r.get("score") is not None]
    return {
        "suite": suite, "model": model, "effort": effort, "passed": k, "of": n, "runs": len(rs),
        "errors": len(rs) - len(ok), "ci_low": lo, "ci_high": hi,
        "rate": (k / n) if n else None,
        "fail_reasons": fails,
        "integrity_warn_runs": sum(1 for r in ok if r.get("integrity_warn")),
        "mean_score": (sum(scores) / len(scores)) if scores else None,
        "actual_models": sorted({r.get("actual_model") for r in rs if r.get("actual_model")}),
        "mismatch": any(r.get("model_mismatch") for r in rs),
        "median_effective_tokens": med([r.get("effective_tokens") for r in ok]),
        "median_seconds": (med([r.get("duration_ms") for r in ok]) or 0) / 1000 if ok else None,
        "median_cost_usd": med([r.get("cost_usd") for r in ok]),
        "median_thinking": med([r.get("thinking") for r in ok]),
        "usage_median": u,
    }


def aggregate(runs):
    last = {}
    for r in runs:  # last record per key wins (retries after errors)
        last[key_of(r)] = r
    groups = {}
    for r in last.values():
        groups.setdefault((r["suite"], r["model"], r["effort"]), []).append(r)
    rows = [_row(suite, model, effort, rs) for (suite, model, effort), rs in groups.items()]
    # pooled groups (for example "hard" = tier3 + tier3tools): same model and effort, results summed
    for name, parts in POOLED.items():
        if not all(any(g[0] == p for g in groups) for p in parts):
            continue
        for (model, effort) in sorted({(g[1], g[2]) for g in groups if g[0] in parts}):
            rs = [r for p in parts for r in groups.get((p, model, effort), [])]
            rows.append(_row(name, model, effort, rs))
    rows.sort(key=lambda x: (x["suite"], -(x["rate"] if x["rate"] is not None else -1),
                             x["median_cost_usd"] if x["median_cost_usd"] is not None else 1e9))
    return rows


def pvalue(a, b):
    return fisher_exact([[a["passed"], a["of"] - a["passed"]], [b["passed"], b["of"] - b["passed"]]])


def routing(rows, min_results=MIN_RESULTS):
    """Recommendation per suite or pooled group. A suite whose settings all have fewer than min_results results is skipped
    (a skipped suite gets {"skipped": note}); settings below the minimum are not candidates."""
    out = {}
    for suite in sorted({r["suite"] for r in rows}):
        rs = [r for r in rows if r["suite"] == suite and r["of"]]
        if not rs:
            continue
        few = [r for r in rs if r["of"] < min_results]
        if len(few) == len(rs):
            out[suite] = {"skipped": "Routing skipped for %s: at most %d results per setting, need %d. Add reps." % (
                suite, max(r["of"] for r in rs), min_results)}
            continue
        rs = [r for r in rs if r["of"] >= min_results]
        cost = lambda r: r["median_cost_usd"] if r["median_cost_usd"] is not None else 1e9
        best = sorted(rs, key=lambda r: (-r["rate"], cost(r)))[0]
        ok = [r for r in rs if r is best or pvalue(best, r) >= 0.05]
        cheap = sorted(ok, key=lambda r: (cost(r), -r["rate"]))[0]
        pv = None if cheap is best else pvalue(best, cheap)

        def brief(r):
            return {"model": r["model"], "effort": r["effort"], "passed": r["passed"], "of": r["of"],
                    "median_cost_usd": r["median_cost_usd"], "median_effective_tokens": r["median_effective_tokens"]}
        out[suite] = {"recommended": brief(cheap), "best": brief(best), "p_vs_best": pv,
                      "note": ("No config is significantly worse than the best here; pick the cheapest."
                               if cheap is not best else "The best config is also the cheapest of the equals.")
                      + (" Small samples: add reps for firmer routing." if best["of"] < 2 * min_results else "")}
    return out


def resolve_dir(d):
    d = d or evals_dir()
    if os.path.exists(os.path.join(d, "runs.jsonl")):
        return d
    subs = sorted(x for x in (os.listdir(d) if os.path.isdir(d) else [])
                  if os.path.exists(os.path.join(d, x, "runs.jsonl")))
    if not subs:
        raise SystemExit("No runs.jsonl found in %s" % d)
    return os.path.join(d, subs[-1])


def fmt_tok(x):
    if x is None:
        return "-"
    return "%.1fk" % (x / 1000) if x >= 1000 else "%d" % x


def summarize(a):
    d = resolve_dir(a.dir)
    recs = read_runs(d)
    vers = sorted({r["py"] for r in recs if r.get("py")})
    if len(vers) > 1:
        raise SystemExit("This folder mixes Python versions (%s): the graders can score the same answer differently on each. "
                         "Summarize runs made with one version, or rerun in a new folder." % ", ".join(vers))
    rows = aggregate(recs)
    route = routing(rows)
    with open(os.path.join(d, "routing.json"), "w") as f:
        json.dump(route, f, indent=2)
    if a.json:
        print(json.dumps({"dir": d, "rows": rows, "routing": route}, indent=2))
        return d
    print("Results in %s" % d)
    for suite in sorted({r["suite"] for r in rows}):
        print("\nSuite %s" % suite)
        hdr = "%-20s %-7s %-22s %-14s %-9s %-8s %s" % ("model", "effort", "passed (95% range)", "typical tokens", "time", "cost", "")
        print(hdr)
        best = None
        for r in [x for x in rows if x["suite"] == suite]:
            best = best or r
            rng = "%d/%d (%d-%d%%)" % (r["passed"], r["of"], round(r["ci_low"] * 100), round(r["ci_high"] * 100)) if r["of"] else "no result"
            note = []
            if r["mismatch"]:
                note.append("ran as " + "/".join(r["actual_models"]))
            if r["errors"]:
                note.append("%d run(s) failed" % r["errors"])
            cost = r["median_cost_usd"]
            print("%-20s %-7s %-22s %-14s %-9s %-8s %s" % (
                r["model"], r["effort"], rng, fmt_tok(r["median_effective_tokens"]),
                fmt_secs(r["median_seconds"]) if r["median_seconds"] is not None else "-",
                ("$%.3f" % cost) if cost is not None else "-", "; ".join(note)))
            if a.advanced and r["of"]:
                u = r["usage_median"]
                p = "" if r is best else "  p vs top row %.3f" % pvalue(best, r)
                print("    usage split (median): input %s, cache write %s, cache read %s, output %s (thinking %s)%s" % (
                    fmt_tok(u["input_tokens"]), fmt_tok(u["cache_creation_input_tokens"]),
                    fmt_tok(u["cache_read_input_tokens"]), fmt_tok(u["output_tokens"]), fmt_tok(r["median_thinking"]), p))
        fr = {}
        for r in [x for x in rows if x["suite"] == suite]:
            for k2, v2 in r["fail_reasons"].items():
                fr[k2] = fr.get(k2, 0) + v2
        if fr:
            print("Runs that failed (counted as 0, not retried): " + ", ".join("%s %d" % kv for kv in sorted(fr.items())))
        warn_runs = sum(x["integrity_warn_runs"] for x in rows if x["suite"] == suite)
        if warn_runs:
            print("Integrity warnings (score unchanged, read them in runs.jsonl): %d run(s)" % warn_runs)
        if suite in route and "skipped" in route[suite]:
            print(route[suite]["skipped"])
        elif suite in route:
            c, b = route[suite]["recommended"], route[suite]["best"]
            print("Recommendation: %s at %s effort (%d/%d), the cheapest not significantly worse than the best (%s at %s, %d/%d)." % (
                c["model"], c["effort"], c["passed"], c["of"], b["model"], b["effort"], b["passed"], b["of"]))
            if a.advanced and route[suite]["p_vs_best"] is not None:
                print("  Fisher p vs best: %.3f" % route[suite]["p_vs_best"])
    print("\nSaved routing.json in the run folder.")
    return d


# ---------------------------------------------------------------- CLI
def build_parser():
    p = argparse.ArgumentParser(description="Evaluate models x efforts on a task suite.")
    sub = p.add_subparsers(dest="cmd", required=True)

    def matrix_args(s):
        s.add_argument("--suite", default="tier1", help="tier1, tier2, tier3, tier3tools or custom")
        s.add_argument("--models", default="current", help="current, all, or id,id")
        s.add_argument("--efforts", default="all", help="all or low,medium,...")
        s.add_argument("--reps", type=int, default=1)
        s.add_argument("--parallel", type=int, default=4)
    r = sub.add_parser("run", help="run the matrix")
    matrix_args(r)
    r.add_argument("--timeout", type=int, default=1500)
    r.add_argument("--out", help="run folder (default: <evals dir>/<timestamp>); rerun with the same --out to resume")
    r.add_argument("--runner", choices=["cli", "api"], default="cli")
    r.add_argument("--max-usd-per-run", type=float, default=None, dest="max_usd_per_run",
                   help="pass claude --max-budget-usd X to each run (recommended 8 for tier3tools); a run that hits it is graded as left")
    r.add_argument("--dry-run", action="store_true")
    r.add_argument("--task"), r.add_argument("--task-file")
    r.add_argument("--check"), r.add_argument("--expect"), r.add_argument("--judge")
    r.add_argument("--rubric")
    r.add_argument("--quiet", action="store_true")
    r.add_argument("--json", action="store_true")
    s = sub.add_parser("summarize", help="table + routing.json")
    s.add_argument("dir", nargs="?")
    s.add_argument("--advanced", action="store_true")
    s.add_argument("--json", action="store_true")
    rt = sub.add_parser("route", help="which model and effort to use for a tier or role")
    rt.add_argument("--tier", help="A, B, C or D")
    rt.add_argument("--role", help="planning, handoff, orchestrator or review")
    pr = sub.add_parser("priors", help="write the measured per-run costs the estimate starts from")
    pr.add_argument("dirs", nargs="*", help="run folders (default: tests/eval-mass/*)")
    pr.add_argument("--write", action="store_true", help="write defaults/run-costs.json")
    e = sub.add_parser("estimate", help="cost/time of a planned matrix")
    matrix_args(e)
    e.add_argument("--json", action="store_true")
    return p


def main(argv=None, runner=None):
    a = build_parser().parse_args(argv)
    if a.cmd == "route":
        return cmd_route(a)
    if a.cmd == "summarize":
        summarize(a)
        return 0
    if a.cmd == "priors":
        return cmd_priors(a)
    if a.cmd == "estimate":
        est = estimate(resolve_models(a.models), a.efforts, a.suite, a.reps)
        print(json.dumps(est, indent=2)) if a.json else print_estimate(est, a.parallel)
        return 0
    if a.suite == "custom" and not (a.task or a.task_file):
        raise SystemExit("custom suite needs --task or --task-file")
    if a.suite not in SUITES and a.suite != "custom":
        raise SystemExit("unknown suite %r (tier1, tier2, tier3, tier3tools, custom)" % a.suite)
    if is_tool_suite(a.suite) and getattr(a, "runner", "cli") == "api":
        raise SystemExit("suite %s needs tools; --runner api has none. Use --runner cli." % a.suite)
    mx = matrix(a)
    print("Plan: %d run(s) = %d model(s) x their supported effort(s) x %d rep(s), suite %s" % (
        len(mx), len(resolve_models(a.models)), a.reps, a.suite))
    if a.dry_run:
        for m in mx:
            print("  %-22s %-7s rep %d" % (m[0], m[1], m[3]))
        print_estimate(estimate(resolve_models(a.models), a.efforts, a.suite, a.reps), a.parallel)
        return 0
    rundir, new, skipped = run_matrix(a, runner)
    if skipped:
        print("Skipped %d run(s) already done." % skipped)
    print("Records: %s" % os.path.join(rundir, "runs.jsonl"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
