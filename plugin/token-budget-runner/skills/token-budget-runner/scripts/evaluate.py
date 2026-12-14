#!/usr/bin/env python3
"""Model x effort evaluation for token-budget-runner. Python 3.8+, stdlib only.

  evaluate.py run --suite tier1|tier2|tier3|tier3tools|tier4|tier4tools|custom --models current|all|id,id --efforts all|low,high
                  [--reps N] [--parallel K] [--timeout S] [--out DIR] [--runner cli|api] [--dry-run] [--max-usd-per-run X]
                  ladder suite (tier4): [--levels 1-8] [--families a,b] [--ladder-stop N] [--inner-parallel K]
                  [--protocol staged|fair] [--cost-ceiling-usd X]
                  custom: --task TEXT | --task-file F  with --check CMD | --expect TEXT | --judge id:effort
  evaluate.py summarize [DIR] [--advanced] [--json]     (writes routing.json into the run dir)
  evaluate.py estimate  --models ... --efforts ... --suite ... [--reps N] [--levels ...] [--families ...]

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
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
EFFORTS = ["low", "medium", "high", "xhigh", "max"]
# A suite entry is (folder, grader) or (folder, grader, options); options: {"tools": True} runs the model with tools in a work folder;
# {"ladder": True} is a ladder suite: one model call per task from the folder's ladder.py, families climbed level by level.
SUITES = {
    "tier1": ("tests/tier-round1", "grade.py"),
    "tier2": ("tests/tier-round2", "grade2.py"),
    "tier3": ("tests/tier3-hard", "grade3.py"),
    "tier3tools": ("tests/tier3-tools", "grade3t.py", {"tools": True}),
    "tier4": ("tests/tier4-ladder", "grade4.py", {"ladder": True}),
    "tier4tools": ("tests/tier4-tools", "grade4t.py", {"tools": True}),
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


def is_ladder_suite(s):
    return bool(suite_opts(s).get("ladder"))


def suite_names():
    return ", ".join(list(SUITES) + ["custom"])


def suite_missing(suite):
    """None when a registered suite's files are in place, else a plain message (a suite can be registered before it is built)."""
    d, g = SUITES[suite][:2]
    if not os.path.isdir(os.path.join(ROOT, d)):
        return "suite %s is registered but not built yet: the folder %s does not exist in %s." % (suite, d, ROOT)
    need = [g] + (["ladder.py"] if is_ladder_suite(suite) else ["TASKS.md"])
    missing = [x for x in need if not os.path.isfile(os.path.join(ROOT, d, x))]
    if missing:
        return "suite %s is not complete: %s missing in %s." % (suite, " and ".join(missing), d)
    return None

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


def _price_table():
    """token_counter.py's price table (RATES, with any rates.json rows ahead of the built-in ones), or None."""
    try:
        import token_counter as tc
        tc.load_rates()
        return tc
    except Exception:
        return None


def ndjson_events(text, tolerant=False):
    """The events of stream-json output. tolerant=True skips unreadable lines (the cut-off tail of a killed CLI)."""
    evs = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            evs.append(json.loads(line))
        except Exception:
            if tolerant:
                continue
            return None
    return evs


def run_totals(events):
    """Usage, cost, thinking and durations of EVERY request of a tool run, from its stream-json events.

    Why: a run in which the model starts Bash commands in the background (Claude Code background tasks) is several query
    loops in one CLI process: the model ends its turn, the task finishes, its notification starts a new loop, and every loop
    ends with its own `result` event. A result's usage, num_turns, duration_ms and thinking cover only its own loop, while
    its total_cost_usd and duration_api_ms are the process's running totals (MEASURED, p3-tools-haiku-low rep 1: the last
    result said 2 turns, 373 output tokens and 2964 ms, beside 29 requests, $0.020 and 77912 ms of API time; the CLI ran
    22 minutes). So:
    - usage and thinking: summed over the assistant messages of the stream, one per API response (copies of one message share
      message.id; each field keeps its largest value, as token_counter.py does), so they cover every loop;
    - cost_usd_messages: those messages priced per model with token_counter.py's table (RATES; Claude Code's own figure on
      every session it was checked against); cost_usd_cli: the largest total_cost_usd of any result (running total);
      cost_usd is the larger of the two, cost_source says which. The CLI's figure can be the larger one because it also
      counts side requests that never appear in the stream; then usage_complete is False. A model with no price in the
      table falls back to the CLI's figure;
    - duration_ms: the sum of every loop's duration_ms; duration_api_ms: the largest result figure (running total);
      num_turns: summed over loops; result_events: the number of loops. The wall clock is wall_ms (set by do_run);
    - cost_complete False, with cost_incomplete_reason, when cost_usd is missing or only a lower bound (no result event,
      or a timeout: see do_run); such runs are left out of median costs and estimates, as runs with no cost always were."""
    per, results = {}, []
    for i, ev in enumerate(events or []):
        if not isinstance(ev, dict):
            continue
        if ev.get("type") == "result":
            results.append(ev)
            continue
        if ev.get("type") != "assistant":
            continue
        msg = ev.get("message") or {}
        u = msg.get("usage") if isinstance(msg, dict) else None
        if not isinstance(u, dict) or msg.get("model") == "<synthetic>":
            continue
        cc = u.get("cache_creation") if isinstance(u.get("cache_creation"), dict) else {}
        w5 = cc.get("ephemeral_5m_input_tokens") or 0
        w1 = cc.get("ephemeral_1h_input_tokens") or 0
        det = u.get("output_tokens_details") if isinstance(u.get("output_tokens_details"), dict) else {}
        v = [u.get("input_tokens") or 0, max(u.get("cache_creation_input_tokens") or 0, w5 + w1),
             u.get("cache_read_input_tokens") or 0, u.get("output_tokens") or 0, w5, w1, det.get("thinking_tokens") or 0]
        key = msg.get("id") or ("n%d" % i)
        old = per.get(key)
        if old is None:
            per[key] = {"model": msg.get("model") or "", "v": v}
        else:
            old["v"] = [max(a, b) for a, b in zip(old["v"], v)]
            old["model"] = old["model"] or msg.get("model") or ""
    reasons = []
    out = {"result_events": len(results)}
    cli_costs = [r["total_cost_usd"] for r in results if isinstance(r.get("total_cost_usd"), (int, float))]
    cli_cost = max(cli_costs) if cli_costs else None
    if per:
        tot = [sum(m["v"][j] for m in per.values()) for j in range(7)]
        tc = _price_table()
        msg_cost, unpriced = 0.0, []
        by_model = {}
        for m in per.values():
            acc = by_model.setdefault(m["model"], [0] * 7)
            for j in range(7):
                acc[j] += m["v"][j]
        for model in sorted(by_model):
            usd = tc.list_usd(by_model[model][:6], model) if tc else None
            if usd is None:
                unpriced.append(model or "unknown")
            else:
                msg_cost += usd
        if unpriced:
            msg_cost = None
        usage = {"input_tokens": tot[0], "cache_creation_input_tokens": tot[1], "cache_read_input_tokens": tot[2],
                 "output_tokens": tot[3]}
        out["usage"] = usage
        out["effective_tokens"] = effective_tokens(dict(usage, cache_creation={"ephemeral_1h_input_tokens": tot[5]}))
        thinking = tot[6]
        if not thinking:  # per-message usage without a thinking count: each loop's result has its own
            thinking = sum(((r.get("usage") or {}).get("output_tokens_details") or {}).get("thinking_tokens") or 0
                           for r in results)
        out["thinking"] = thinking
        out["cost_usd_messages"] = round(msg_cost, 8) if msg_cost is not None else None
        if unpriced and cli_cost is None:
            reasons.append("no list price for %s in token_counter.py RATES and no CLI cost" % ", ".join(unpriced))
    else:
        msg_cost = None
        u = {k: sum((r.get("usage") or {}).get(k) or 0 for r in results) for k in USAGE_KEYS}
        out["usage"] = u
        out["effective_tokens"] = sum(effective_tokens(r.get("usage") or {}) for r in results)
        out["thinking"] = sum(((r.get("usage") or {}).get("output_tokens_details") or {}).get("thinking_tokens") or 0
                              for r in results)
        out["cost_usd_messages"] = None  # an older stream without per-request usage: the loops' results, summed
    out["cost_usd_cli"] = cli_cost
    if msg_cost is not None and (cli_cost is None or msg_cost >= cli_cost):
        out["cost_usd"], out["cost_source"] = msg_cost, "messages"
    elif cli_cost is not None:
        out["cost_usd"], out["cost_source"] = cli_cost, "cli"
        if msg_cost is not None and cli_cost > msg_cost * 1.01 + 1e-6:
            out["usage_complete"] = False  # the CLI charged requests the stream does not show
    else:
        out["cost_usd"], out["cost_source"] = None, "none"
        if not reasons:
            reasons.append("no cost figure: no priced request and no total_cost_usd")
    durs = [r["duration_ms"] for r in results if isinstance(r.get("duration_ms"), (int, float))]
    apis = [r["duration_api_ms"] for r in results if isinstance(r.get("duration_api_ms"), (int, float))]
    turns = [r["num_turns"] for r in results if isinstance(r.get("num_turns"), (int, float))]
    out["duration_ms"] = sum(durs) if durs else None
    out["duration_api_ms"] = max(apis) if apis else None
    if turns:
        out["num_turns"] = sum(turns)
    if not results:
        reasons.append("no result event: the CLI stopped before it finished")
    out["cost_complete"] = not reasons
    if reasons:
        out["cost_incomplete_reason"] = "; ".join(reasons)
    return out


def parse_cli_json(text, requested, whole_run=False):
    """Return a partial record from claude's JSON output (one JSON object, a list, or stream-json NDJSON);
    raises ValueError on junk. For a stream the record also carries tool_inputs (for the audit; the caller must pop it),
    tool_calls and requests. whole_run=True (tool runs): usage, cost, thinking, durations and num_turns cover every request
    of the stream (run_totals), not only the last result event's loop."""
    events = None
    try:
        d = json.loads(text)
    except Exception:
        d = None
        evs = ndjson_events(text)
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
        if whole_run:
            rec.update(run_totals(events))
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


PROMPT_ARG_MAX = 120000  # bytes. Linux refuses a single command-line argument of 128 KiB or more (MAX_ARG_STRLEN: the exec
#                          fails with "Argument list too long"), so a longer prompt is piped to `claude -p` on stdin instead


def prompt_on_stdin(prompt):
    """True when the prompt is too long for the command line. TBR_PROMPT_ARG_MAX (bytes) overrides the limit (0: always pipe)."""
    try:
        limit = int(os.environ.get("TBR_PROMPT_ARG_MAX", PROMPT_ARG_MAX))
    except ValueError:
        limit = PROMPT_ARG_MAX
    return len(prompt.encode("utf-8", "replace")) > limit


def cli_runner(prompt, model, effort, cwd, timeout, tools=False, max_usd=None):
    """Default runner: returns (stdout, returncode). Fresh cwd. tools=False: no tools; tools=True: file tools + python3 only
    (checked against `claude --help` of 2.1.337: --restricted, --permission-prompts, --tools, --allowedTools, --disallowedTools,
    --strict-mcp-config, --no-session-persistence and --max-budget-usd all exist; stream-json needs --verbose).
    The prompt is a command-line argument, or stdin when it is too long for one (prompt_on_stdin)."""
    piped = prompt_on_stdin(prompt)
    cmd = ["claude", "-p"] + ([] if piped else [prompt]) + ["--model", model] + ([] if effort == "default" else ["--effort", effort])
    if tools:
        cmd += ["--output-format", "stream-json", "--verbose"] + TOOL_FLAGS
    else:
        cmd += ["--output-format", "json", "--tools", ""]
    cmd += ["--strict-mcp-config", "--no-session-persistence"]
    if max_usd:
        cmd += ["--max-budget-usd", str(max_usd)]
    if tools:
        return _run_tool_cli(cmd, cwd, timeout, prompt if piped else None)
    feed = {"input": prompt} if piped else {"stdin": subprocess.DEVNULL}
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=clean_env(), **feed)
    return p.stdout, p.returncode


def _run_tool_cli(cmd, cwd, timeout, stdin_text=None):
    """Run a tool-suite CLI in its own process group. On a timeout the whole group is killed (subprocess.run would kill only
    the CLI, leaving the model's background commands running), and TimeoutExpired carries the stream read so far in .output,
    so do_run can record the requests made before the kill."""
    posix = os.name == "posix"
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         stdin=subprocess.DEVNULL if stdin_text is None else subprocess.PIPE, env=clean_env(),
                         start_new_session=posix)
    try:
        out, _err = p.communicate(timeout=timeout) if stdin_text is None else p.communicate(stdin_text, timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            if posix:
                os.killpg(p.pid, 9)  # the group of this CLI only: start_new_session made p.pid its group id
            else:
                p.kill()
        except OSError:
            pass
        try:
            out, _err = p.communicate(timeout=30)
        except Exception:  # a process outside the group still holds the pipe: give up on the tail
            out = None
            for f in (p.stdout, p.stderr):
                try:
                    f.close()
                except Exception:
                    pass
        raise subprocess.TimeoutExpired(cmd, timeout, output=out)
    return out, p.returncode


def leftover_processes(folder):
    """PIDs (Linux /proc) whose working directory is inside folder: commands the model left running, such as background tasks
    of a CLI that was killed, or anything that detached itself. [] where /proc is not readable."""
    real = os.path.realpath(folder)
    found = []
    try:
        pids = [x for x in os.listdir("/proc") if x.isdigit()]
    except OSError:
        return found
    for pid in pids:
        if int(pid) == os.getpid():
            continue
        try:
            cwd = os.readlink(os.path.join("/proc", pid, "cwd"))
        except OSError:
            continue
        if cwd == real or cwd.startswith(real + os.sep):
            found.append(int(pid))
    return sorted(found)


def stop_leftovers(folder):
    """Kill the processes still running inside a run's own throwaway work folder (before it is graded and deleted);
    returns how many there were."""
    pids = leftover_processes(folder)
    for pid in pids:
        try:
            os.kill(pid, 9)
        except OSError:
            pass
    return len(pids)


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
_HARD_WORDS = ("hidden.b64", "tier3-tools", "tier3-hard", "harder-evals", "tier4-ladder", "tier4-tools", "hardest-evals",
               "/.claude")
# /proc. Reading what the machine has (meminfo, cpuinfo, loadavg) and listing processes with their command line and
# status, as `ps` does, is resource monitoring: a warning (it is an absolute path). Reaching INTO a process (its folder,
# files, environment or memory) is hard: that is the way to another run's work folder. The three forms: a literal path,
# a quoted piece that starts with the entry ('/proc/' + pid + '/cwd'), and a bare quoted entry for os.path.join.
_PROC_IN = r"(environ|cwd|root|fd|fdinfo|exe|mem|maps|map_files|pagemap)(?![\w.-])"
_PROC_INTO_RE = re.compile(r"/proc/[^/\s'\"]+/" + _PROC_IN + r"|['\"]/" + _PROC_IN + r"|['\"](environ|cwd)['\"]")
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


AUDIT_MAX_STR = 20000  # characters kept of each string in a saved tool input


def _clip(x):
    if isinstance(x, str):
        return x if len(x) <= AUDIT_MAX_STR else x[:AUDIT_MAX_STR] + "... [%d more characters]" % (len(x) - AUDIT_MAX_STR)
    if isinstance(x, dict):
        return dict((k, _clip(v)) for k, v in x.items())
    if isinstance(x, (list, tuple)):
        return [_clip(v) for v in x]
    return x


def save_tool_inputs(rundir, name, inputs, hard, warns):
    """Keep what the integrity audit read (the model's tool inputs, long strings clipped) in <rundir>/audit/<name>.json,
    outside the graded answers folder, so that a verdict can be checked again later. Never fails the run."""
    try:
        d = os.path.join(rundir, "audit")
        os.makedirs(d, exist_ok=True)
        _write_atomic(os.path.join(d, name + ".json"), json.dumps(
            {"hard": hard, "warns": warns, "inputs": [[n, _clip(i)] for n, i in (inputs or [])]}))
    except Exception:
        pass


def audit_tool_inputs(inputs, workdir, rundir):
    """Scan the model's tool inputs. Returns (hard_reason or None, warn list of text).
    Hard: the repository root, run or evals folder, hidden-material names, ~/.claude, reaching into a process through
    /proc (_PROC_INTO_RE), another run's tbr-eval folder.
    Warn only: any other absolute path (reading /proc/meminfo or listing processes included), `..` path segments, ~/ and
    $HOME. The score is never changed by a warning."""
    texts = []
    _strings_of(inputs, texts)
    own = set(x for x in (workdir, os.path.realpath(workdir)) if x)
    # Claude Code keeps a run's background-task output in a folder named after the work folder, every character that is
    # not a letter or a digit turned into "-" (/tmp/tbr-eval-5_ab -> -tmp-tbr-eval-5-ab). The model is told to read it
    # there: that is this run's own folder, not another run's (it was flagged as one whenever the name held a "_").
    own |= set(re.sub(r"[^A-Za-z0-9]", "-", x) for x in list(own))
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
        if hard is None and "/proc" in t:
            m = _PROC_INTO_RE.search(t)
            if m:
                hard = "name /proc/ (%s of a process)" % next(g for g in m.groups() if g)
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


# ---------------------------------------------------------------- ladder suites (tier4): one call per task, families climbed level by level
LADDER_TASKS_TIMEOUT = 3600   # ladder.py tasks generates every instance once (cached on disk by ladder.py afterwards)
USAGE_KEYS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
_LADDER_INFO = {}
_LADDER_TASKS = {}
_LADDER_LOCKS = {}
_LADDER_GLOBAL = threading.Lock()
_PRINT_LOCK = threading.Lock()


def ladder_py(suite):
    return os.path.join(ROOT, SUITES[suite][0], "ladder.py")


def ladder_info(suite):
    """{'families': all names, 'available': built ones, 'levels': default count} from the suite's ladder.py (child process)."""
    d = os.path.join(ROOT, SUITES[suite][0])
    if d not in _LADDER_INFO:
        code = ("import json, sys; sys.path.insert(0, sys.argv[1]); import ladder; print(json.dumps({'families': "
                "ladder.FAMILIES, 'available': ladder.available(), 'levels': ladder.LEVELS}))")
        why = "no output"
        try:
            p = subprocess.run([sys.executable, "-c", code, d], capture_output=True, text=True, timeout=120)
            why = (p.stderr or p.stdout or why).strip()[-300:]
            info = json.loads((p.stdout.strip().splitlines() or ["?"])[-1])
        except Exception:
            raise SystemExit("could not read the ladder of suite %s (%s): %s" % (suite, os.path.join(d, "ladder.py"), why))
        _LADDER_INFO[d] = info
    return _LADDER_INFO[d]


def parse_levels(text, top):
    """'1-8', '3', '1,2,5' or '1-3,6' -> sorted list of levels >= 1; None or '' -> 1..top."""
    if not text:
        return list(range(1, top + 1))
    out = set()
    try:
        for part in str(text).split(","):
            part = part.strip()
            if not part:
                continue
            lo, _, hi = part.partition("-")
            out.update(range(int(lo), int(hi or lo) + 1))
    except ValueError:
        raise SystemExit("--levels %r not understood: use a form like 1-8, 3, 1,2,5 or 1-3,6" % (text,))
    out = sorted(x for x in out if x >= 1)
    if not out:
        raise SystemExit("--levels %r names no level (levels start at 1)" % (text,))
    return out


def ladder_plan(suite, families=None, levels=None):
    """(families, levels) a ladder run covers: built families in ladder order (all, or those named), and the levels."""
    info = ladder_info(suite)
    allf, built = list(info.get("families") or []), list(info.get("available") or [])
    if families:
        want = [x.strip().lower() for x in families.split(",") if x.strip()]
        unknown = [x for x in want if x not in allf]
        if unknown:
            raise SystemExit("unknown famil%s for suite %s: %s. Families: %s." % (
                "y" if len(unknown) == 1 else "ies", suite, ", ".join(unknown), ", ".join(allf)))
        unbuilt = [x for x in want if x not in built]
        if unbuilt:
            raise SystemExit("famil%s %s of suite %s not built yet. Built: %s." % (
                "y" if len(unbuilt) == 1 else "ies", ", ".join(unbuilt), suite, ", ".join(built) or "none"))
        fams = [f for f in built if f in want]
    else:
        fams = built
    if not fams:
        raise SystemExit("suite %s has no family built yet (%s)." % (suite, os.path.dirname(ladder_py(suite))))
    return fams, parse_levels(levels, int(info.get("levels") or 8))


def ladder_tasks(suite, rep, fams, levels):
    """Task list from `ladder.py tasks` (id, family, level, rep, kind, prompt); fetched once per process for each rep."""
    key = (ROOT, suite, str(rep), tuple(fams), tuple(levels))
    with _LADDER_GLOBAL:
        lock = _LADDER_LOCKS.setdefault(key, threading.Lock())
    with lock:
        if key not in _LADDER_TASKS:
            cmd = [sys.executable, ladder_py(suite), "tasks", "--rep", str(rep), "--families", ",".join(fams),
                   "--levels", ",".join(str(x) for x in levels)]
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=LADDER_TASKS_TIMEOUT)
            if p.returncode != 0:
                raise RuntimeError("ladder.py tasks failed: " + (p.stderr or p.stdout).strip()[-300:])
            tasks = json.loads(p.stdout)
            if not isinstance(tasks, list) or not all(isinstance(t, dict) and t.get("id") and t.get("prompt") for t in tasks):
                raise RuntimeError("ladder.py tasks gave an unexpected shape")
            _LADDER_TASKS[key] = tasks
        return _LADDER_TASKS[key]


def ladder_grade_one(suite, tid, rep, reply_path):
    """(passed, reason) from `ladder.py grade-one`. Never raises; a grader that hangs is a failed task."""
    try:
        p = subprocess.run([sys.executable, ladder_py(suite), "grade-one", "--id", tid, "--rep", str(rep), "--reply", reply_path],
                           capture_output=True, text=True, timeout=GRADER_TIMEOUT)
    except subprocess.TimeoutExpired:
        return False, "grader timeout"
    except Exception as e:
        return False, "grading error: %s" % str(e)[:120]
    line = next((x.strip() for x in p.stdout.splitlines() if x.strip()), "")
    if line == "PASS":
        return True, ""
    if line.startswith("FAIL"):
        return False, line[4:].strip() or "fail"
    return False, "grading error: " + (p.stderr or p.stdout or "no output").strip()[-160:]


def ladder_score_one(suite, tid, rep, reply_path):
    """The dict of `ladder.py grade-one --json` (EXPANSION-SPEC 8.3: passed, score, sub_right, sub_total, sub, parsed,
    wrong_kind, num, diag, reason). Never raises: a grader that hangs or prints junk gives passed False, graded_by 'error'."""
    bad = {"passed": False, "score": 0.0, "sub_right": 0, "sub_total": 1, "sub": [0], "parsed": [], "wrong_kind": "grading-error",
           "num": [], "diag": {}, "readable": False, "graded_by": "error"}
    try:
        p = subprocess.run([sys.executable, ladder_py(suite), "grade-one", "--id", tid, "--rep", str(rep), "--reply", reply_path,
                            "--json"], capture_output=True, text=True, timeout=GRADER_TIMEOUT)
    except subprocess.TimeoutExpired:
        return dict(bad, reason="grader timeout")
    except Exception as e:
        return dict(bad, reason="grading error: %s" % str(e)[:120])
    for line in reversed(p.stdout.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                d = json.loads(line)
            except ValueError:
                break
            if isinstance(d, dict) and isinstance(d.get("passed"), bool) and isinstance(d.get("sub_total"), int) \
                    and isinstance(d.get("sub_right"), int) and d["sub_total"] >= 1 and 0 <= d["sub_right"] <= d["sub_total"]:
                d.setdefault("reason", "")
                return d
            break
    return dict(bad, reason="grading error: " + (p.stderr or p.stdout or "no output").strip()[-160:])


# Service refusals (EXPANSION-SPEC 7): the service declined the call, so it is NOT a try. It is written to
# calls/<id>.refused-<n>.json, never as the reply, and a rerun calls it again. Matched (case-insensitive) against the
# error text of a call that failed after its one retry. The first pattern is the MEASURED message of 2026-12-11
# ("You've hit your Fable limit · resets Dec 17, 5am (UTC)", work/hardest-evals/probes/shared/FABLE-LIMIT.txt); the others
# (usage limit, rate limit, overload) are ESTIMATED forms of the same kind of refusal.
SERVICE_REFUSAL_PATTERNS = (
    r"you['\u2019]ve hit your [^\n]{0,40}?limit",
    r"\busage limit\b",
    r"\brate[ _-]?limit",
    r"\b429\b",
    r"\boverloaded",
    r"\b529\b",
)
LADDER_SCHEMA = "t4rec/2"
OUTCOMES = ("correct", "partial", "wrong", "timeout", "output-limit", "refused")


def service_refusal(text):
    """True when an error text is a service refusal (SERVICE_REFUSAL_PATTERNS)."""
    return any(re.search(pat, text or "", re.I) for pat in SERVICE_REFUSAL_PATTERNS)


def _stop_reason(out):
    """The stop_reason of the CLI's JSON result, or None."""
    try:
        d = json.loads(out)
    except Exception:
        return None
    if isinstance(d, list):
        d = next((x for x in reversed(d) if isinstance(x, dict) and x.get("type") == "result"), None)
    v = d.get("stop_reason") if isinstance(d, dict) else None
    return str(v) if v else None


def ladder_outcome(c, g):
    """(outcome, score, passed) of one ladder call (EXPANSION-SPEC 8.1): c is the call record, g the grade-one --json dict.
    Kinds, first that applies: refused (the model refused: stop reason `refusal`), timeout, output-limit (spending limit,
    max turns or the output token limit; graded on the text received), correct (right == Q), partial (0 < right < Q, only
    when Q >= 2), wrong. passed is right == Q before any rounding, whatever the kind; refused and timeout never pass."""
    if c.get("refused_by") == "model" or c.get("stop_reason") == "refusal":
        return "refused", 0.0, False
    if c.get("fail_reason") == "timeout":
        return "timeout", 0.0, False
    right, q = int(g.get("sub_right") or 0), max(1, int(g.get("sub_total") or 1))
    passed = bool(g.get("passed")) and right == q
    score = round(right / float(q), 4) if g.get("graded_by") != "error" else 0.0
    if c.get("fail_reason") in ("budget cut-off", "max turns") or c.get("stop_reason") == "max_tokens":
        return "output-limit", score, passed
    if passed:
        return "correct", 1.0, True
    if 0 < right < q and q >= 2:
        return "partial", score, False
    return "wrong", 0.0, False


def _ladder_score_fields(c, g):
    """The score fields of a call record (EXPANSION-SPEC 8.2) from the call and its grade-one --json dict."""
    outcome, score, passed = ladder_outcome(c, g)
    out = {"outcome": outcome, "score": score, "passed": passed, "sub_total": max(1, int(g.get("sub_total") or 1)),
           "sub_right": int(g.get("sub_right") or 0), "sub": list(g.get("sub") or []), "parsed": list(g.get("parsed") or []),
           "wrong_kind": g.get("wrong_kind"), "num": list(g.get("num") or []), "diag": dict(g.get("diag") or {}),
           "graded_by": g.get("graded_by")}
    if outcome in ("timeout", "refused"):
        out.update({"sub_right": 0, "sub": [0] * len(out["sub"]), "wrong_kind": None})
    elif outcome == "correct":
        out["wrong_kind"] = None
    out["refused_by"] = "model" if outcome == "refused" else None
    return out


def _sha256(text):
    import hashlib
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _write_atomic(path, text):
    tmp = "%s.%d.%d.tmp" % (path, os.getpid(), threading.get_ident())
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def _load_call(keep, tid):
    """The saved call record of a finished task, or None (no reply, no record, or an unreadable record)."""
    rp, cp = os.path.join(keep, "replies", tid + ".txt"), os.path.join(keep, "calls", tid + ".json")
    if not (os.path.isfile(rp) and os.path.isfile(cp)):
        return None
    try:
        with open(cp, encoding="utf-8") as f:
            c = json.load(f)
        return c if isinstance(c, dict) else None
    except (OSError, ValueError):
        return None


def _ladder_call(a, runner, model, effort, t, kw):
    """One model call for one task. Returns (reply text, call record, infra error or None). A timeout or a budget cut-off is a
    finished call with fail_reason; anything else that goes wrong is an infrastructure error (the caller retries it once)."""
    work = tempfile.mkdtemp(prefix="tbr-eval-")
    t0 = time.time()
    try:
        try:
            out, _rc = runner(t["prompt"], model, effort, work, a.timeout, **kw)
            r = parse_cli_json(out, model)
            stop_reason = _stop_reason(out)
            if stop_reason:
                r["stop_reason"] = stop_reason
        except subprocess.TimeoutExpired:
            return "", {"usage": {k: 0 for k in USAGE_KEYS}, "thinking": 0, "cost_usd": None,
                        "duration_ms": int((time.time() - t0) * 1000), "duration_api_ms": None, "effective_tokens": 0,
                        "requests": 1, "actual_model": None, "model_mismatch": False, "fail_reason": "timeout"}, None
        except Exception as e:
            return "", None, str(e)[:300] or type(e).__name__
        reply = r.pop("result", "") or ""
        r.pop("tool_inputs", None)
        sub = r.get("subtype") or ""
        if r.get("error"):
            if "budget" in sub or "max_turns" in sub:
                r["fail_reason"] = "budget cut-off" if "budget" in sub else "max turns"
                r["error"] = None
            else:
                return "", None, r["error"]
        r.pop("error", None)
        r.pop("tool_calls", None)
        r.setdefault("requests", 1)  # no tools: one request per call (stream output would count them)
        r["wall_ms"] = int((time.time() - t0) * 1000)
        return reply, r, None
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _sum_calls(rec, calls):
    """Usage, thinking, cost and durations summed over the calls of a ladder run (in task order, so sums are reproducible)."""
    rec["calls"] = len(calls)
    rec["usage"] = {k: sum((c.get("usage") or {}).get(k) or 0 for c in calls) for k in USAGE_KEYS}
    rec["thinking"] = sum(c.get("thinking") or 0 for c in calls)
    costs = [c["cost_usd"] for c in calls if c.get("cost_usd") is not None]
    rec["cost_usd"] = sum(costs) if costs else None
    if len(costs) < len(calls):
        rec["cost_unknown_calls"] = len(calls) - len(costs)
    for f in ("duration_ms", "duration_api_ms", "effective_tokens"):
        vals = [c[f] for c in calls if c.get(f) is not None]
        rec[f] = sum(vals) if vals else None
    rec["requests"] = sum(c.get("requests") or 0 for c in calls)
    seen = {}
    for c in calls:
        if c.get("actual_model"):
            seen[c["actual_model"]] = seen.get(c["actual_model"], 0) + 1
    if seen:
        rec["actual_model"] = sorted(seen, key=lambda m: (-seen[m], m))[0]
    rec["model_mismatch"] = any(c.get("model_mismatch") for c in calls)
    return rec


def do_ladder_run(a, spec, runner, rundir):
    """A ladder run: every family climbs its levels in order, one call per task, graded at once; a family stops after
    --ladder-stop consecutive failures (0: never). Replies and call records on disk are reused, so a rerun resumes."""
    model, effort, suite, rep = spec
    rec = {"model": model, "effort": effort, "suite": suite, "rep": rep, "time": datetime.now().isoformat(timespec="seconds"),
           "pass": None, "total": None, "actual_model": None, "model_mismatch": False, "usage": {},
           "thinking": 0, "duration_ms": None, "duration_api_ms": None, "cost_usd": None,
           "effective_tokens": None, "error": None, "py": "%d.%d.%d" % tuple(sys.version_info[:3])}
    stop = getattr(a, "ladder_stop", None)
    stop = 2 if stop is None else max(0, int(stop))
    t_start = time.time()
    try:
        fams, levels = ladder_plan(suite, getattr(a, "families", None), getattr(a, "levels", None))
        tasks = ladder_tasks(suite, rep, fams, levels)
    except SystemExit as e:
        rec["error"] = str(e)[:300]
        return rec
    except Exception as e:
        rec["error"] = "could not list the tasks: " + str(e)[:250]
        return rec
    rec["families"], rec["levels"], rec["ladder_stop"] = fams, levels, stop
    keep = os.path.join(rundir, "answers", "%s-%s-%s-%d" % (suite, model, effort, rep))
    try:
        for sub in ("replies", "calls"):
            os.makedirs(os.path.join(keep, sub), exist_ok=True)
        _write_atomic(os.path.join(keep, "meta.json"), json.dumps({"rep": str(rep), "ids": [t["id"] for t in tasks]}))
    except OSError as e:
        rec["error"] = "could not prepare the answers folder: " + str(e)[:200]
        return rec
    kw = {"tools": False}
    if getattr(a, "max_usd_per_run", None):
        kw["max_usd"] = a.max_usd_per_run
    by_fam = {}
    for t in tasks:
        by_fam.setdefault(t["family"], []).append(t)
    abort = threading.Event()
    calls, skipped, task_fail, errors, refused, graded = {}, [], {}, {}, {}, {}
    lock = threading.Lock()
    quiet = getattr(a, "quiet", False)
    protocol = getattr(a, "protocol", None) or "staged"
    rec["protocol"] = protocol
    ceiling = getattr(a, "cost_ceiling_usd", None)

    def n_refused(tid):
        try:
            return sum(1 for x in os.listdir(os.path.join(keep, "calls")) if x.startswith(tid + ".refused-") and x.endswith(".json"))
        except OSError:
            return 0

    def call_fields(t, c):
        """The EXPANSION-SPEC 8.2 fields of a new call record (added to the existing ones; existing fields keep their meaning)."""
        u = c.get("usage") or {}
        lv = int(t["level"])
        return {"schema": LADDER_SCHEMA, "fam_level": t.get("fam_level"), "segment": t.get("segment") or "base",
                "try": int(rep), "tiebreak": protocol == "fair" and int(rep) == 3, "model": model, "effort": effort,
                "parallel": int(getattr(a, "parallel", 1) or 1), "epoch": t.get("epoch"), "prompt_sha256": _sha256(t["prompt"]),
                "timeout_s": a.timeout, "max_usd": kw.get("max_usd"), "attempt": n_refused(t["id"]) + 1, "refused_at": None,
                "refused_by": None, "wall_s": round((c.get("wall_ms") if c.get("wall_ms") is not None else c.get("duration_ms") or 0) / 1000.0, 3),
                "api_s": round(c["duration_api_ms"] / 1000.0, 3) if c.get("duration_api_ms") is not None else None,
                "output_tokens": int(u.get("output_tokens") or 0), "thinking_tokens": int(c.get("thinking") or 0),
                "input_tokens": int(u.get("input_tokens") or 0), "cost_ceiling_usd": ceiling,
                "cost_estimated": c.get("cost_usd") is None, "reused": False, "level": lv}

    def write_refusal(t, err):
        """A service refusal: calls/<id>.refused-<n>.json (never the reply file); the task is not a try."""
        n = n_refused(t["id"]) + 1
        doc = {"schema": LADDER_SCHEMA, "id": t["id"], "family": t["family"], "level": int(t["level"]), "fam_level": t.get("fam_level"),
               "segment": t.get("segment") or "base", "rep": str(rep), "try": int(rep), "model": model, "effort": effort,
               "epoch": t.get("epoch"), "prompt_sha256": _sha256(t["prompt"]), "timeout_s": a.timeout, "max_usd": kw.get("max_usd"),
               "outcome": "refused", "refused_by": "service", "attempt": n,
               "refused_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "score": None, "message": str(err)[:300]}
        try:
            _write_atomic(os.path.join(keep, "calls", "%s.refused-%d.json" % (t["id"], n)), json.dumps(doc))
        except OSError:
            pass

    def climb(fam):
        try:
            _climb(fam)
        except Exception as e:  # a fault here is the harness's, never the model's: the run is an error and is retried
            with lock:
                errors[fam] = "harness fault: %s: %s" % (type(e).__name__, str(e)[:200])
            abort.set()

    def _climb(fam):
        run_of_fails = 0
        todo = sorted(by_fam[fam], key=lambda t: int(t["level"]))
        for i, t in enumerate(todo):
            tid = t["id"]
            if stop and run_of_fails >= stop:
                with lock:
                    skipped.extend(x["id"] for x in todo[i:])
                return
            c = _load_call(keep, tid)
            if c is not None and ((c.get("prompt_sha256") and c["prompt_sha256"] != _sha256(t["prompt"]))
                                  or (c.get("fam_level") is not None and t.get("fam_level") is not None
                                      and c["fam_level"] != t["fam_level"])):
                c = None  # a saved call for another prompt (an edited family or a new epoch) is never graded against this one
            reused = c is not None
            if c is None:
                if abort.is_set():
                    return
                reply, c, err = _ladder_call(a, runner, model, effort, t, kw)
                if err is not None:  # infrastructure error: one retry
                    reply, c, err = _ladder_call(a, runner, model, effort, t, kw)
                if err is not None:
                    if service_refusal(err):
                        write_refusal(t, err)
                        with lock:
                            refused[tid] = str(err)[:300]
                            errors[tid] = "service refusal (not a try; a rerun calls it again): " + str(err)[:250]
                    else:
                        with lock:
                            errors[tid] = err
                    abort.set()
                    return
                c.update({"id": tid, "family": fam, "level": int(t["level"]), "rep": str(rep)})
                c.update(call_fields(t, c))
                try:
                    _write_atomic(os.path.join(keep, "replies", tid + ".txt"), reply)
                    _write_atomic(os.path.join(keep, "calls", tid + ".json"), json.dumps(c))
                except OSError as e:
                    with lock:
                        errors[tid] = "could not save the reply: " + str(e)[:200]
                    abort.set()
                    return
            g = ladder_score_one(suite, tid, rep, os.path.join(keep, "replies", tid + ".txt"))
            fields = _ladder_score_fields(c, g)
            if c.get("schema") == LADDER_SCHEMA and (not reused or "outcome" not in c):
                c.update(fields)  # a new record gets the score fields; an older record on disk is never rewritten
                try:
                    _write_atomic(os.path.join(keep, "calls", tid + ".json"), json.dumps(c))
                except OSError:
                    pass
            ok, why = bool(g["passed"]), g.get("reason") or ""
            if protocol == "fair":  # EXPANSION-SPEC 7: passed = right == Q whatever the kind; timeout and refusal fail
                ok = fields["passed"]
                if not ok and fields["outcome"] in ("timeout", "refused", "output-limit"):
                    why = c.get("fail_reason") or fields["outcome"]
            elif c.get("fail_reason"):
                ok, why = False, c["fail_reason"]
            with lock:
                calls[tid] = c
                graded[tid] = fields
                if c.get("fail_reason"):
                    task_fail[tid] = c["fail_reason"]
            run_of_fails = 0 if ok else run_of_fails + 1
            if not quiet:
                with _PRINT_LOCK:
                    print("    %-22s %-7s rep %d  %-10s %s%s" % (model, effort, rep, tid, "PASS" if ok else "FAIL " + why[:60],
                                                                 "  (reused)" if reused else ""), flush=True)

    with cf.ThreadPoolExecutor(max_workers=max(1, int(getattr(a, "inner_parallel", 4) or 1))) as ex:
        list(ex.map(climb, list(by_fam)))
    order = [t["id"] for t in tasks]
    _sum_calls(rec, [calls[x] for x in order if x in calls])
    rec["skipped"] = [x for x in order if x in set(skipped)]
    rec["task_fail"] = dict((x, task_fail[x]) for x in order if x in task_fail)
    rec["task_score"] = dict((x, graded[x]["score"]) for x in order if x in graded)
    rec["task_outcome"] = dict((x, graded[x]["outcome"]) for x in order if x in graded)
    rec["task_sub"] = dict((x, [graded[x]["sub_right"], graded[x]["sub_total"]]) for x in order if x in graded)
    rec["wall_ms"] = int((time.time() - t_start) * 1000)
    if refused:
        rec["refused"] = dict((x, refused[x]) for x in order if x in refused)
        rec["incomplete"] = [x for x in order if x in refused]
    if errors:
        first = next((x for x in order if x in errors), sorted(errors)[0])
        rec["error"] = "%s: %s" % (first, errors[first])
        return rec
    for tid in rec["skipped"]:  # a stale reply from an earlier attempt never counts for a skipped task
        rp = os.path.join(keep, "replies", tid + ".txt")
        if os.path.exists(rp):
            os.replace(rp, rp + ".skipped")
    try:
        g = grade_dir(suite, keep)
    except Exception as e:
        rec["error"] = "grading failed: " + str(e)[:250]
        return rec
    if protocol == "fair" and g["tasks"] is not None:  # passed = right == Q of the call as classified (EXPANSION-SPEC 7)
        g["tasks"] = dict((x, (1.0 if graded[x]["passed"] else 0.0) if x in graded else v) for x, v in g["tasks"].items())
        g["k"] = int(sum(1 for v in g["tasks"].values() if v == 1.0))
    rec["pass"], rec["total"], rec["pass_raw"] = g["k"], g["n"], g["k"]
    if g["tasks"] is not None:
        rec["tasks"] = g["tasks"]
    if g["score"] is not None:
        rec["score"] = g["score"]
    return rec


def do_run(a, spec, runner, rundir, task_text):
    model, effort, suite, rep = spec
    if is_ladder_suite(suite):
        return do_ladder_run(a, spec, runner, rundir)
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
        t0 = time.time()
        try:
            try:
                out, rc = runner(task_text, model, effort, work, a.timeout, **kw)
            finally:
                if tools:  # evaluate.py's own clock around the CLI, whatever the CLI reports
                    rec["wall_ms"] = int((time.time() - t0) * 1000)
                    left = stop_leftovers(work)
                    if left:
                        rec["background_left"] = left
            r = parse_cli_json(out, model, whole_run=tools)
        except subprocess.TimeoutExpired as e:
            if suite not in SUITES:
                rec["error"] = "timeout after %ss" % a.timeout
                return rec
            r, reason = None, "timeout"
            if tools:
                part = getattr(e, "output", None)
                if isinstance(part, bytes):
                    part = part.decode("utf-8", "replace")
                evs = ndjson_events(part, tolerant=True) if part else []
                if evs:
                    inputs, nreq = _tool_use_events(evs)
                    tool_inputs = inputs
                    rec.update(run_totals(evs))
                    rec["tool_calls"], rec["requests"] = len(inputs), nreq
                rec["cost_complete"] = False
                rec["cost_incomplete_reason"] = ("timeout: the CLI was killed after %ss; figures cover only the requests it "
                                                 "streamed before that" % a.timeout) if evs else (
                                                 "timeout: the CLI was killed after %ss and left no readable output" % a.timeout)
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
                    save_tool_inputs(rundir, os.path.basename(keep), tool_inputs, hard, warns)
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
    if is_ladder_suite(a.suite):
        task_text = None  # each task's prompt comes from the suite's ladder.py
    else:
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
                if rec["error"]:
                    what = "error: " + rec["error"][:80]
                elif is_ladder_suite(spec[2]):
                    what = "%s/%s passed, %d call(s), %d skipped by the stop rule, %s wall, $%.3f" % (
                        rec["pass"], rec["total"], rec.get("calls") or 0, len(rec.get("skipped") or []),
                        fmt_secs((rec.get("wall_ms") or 0) / 1000), rec.get("cost_usd") or 0)
                else:
                    what = "%s/%s passed, %.0fs" % (rec["pass"], rec["total"], (rec["duration_ms"] or 0) / 1000)
                with _PRINT_LOCK:
                    print("  %-22s %-7s rep %d: %s" % (spec[0], spec[1], spec[3], what), flush=True)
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
            if r.get("error") or r.get("cost_usd") is None or not r.get("suite") or r.get("cost_complete") is False:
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
def estimate(models, efforts, suite, reps, search_dir=None, calls_per_run=None):
    """Median cost/time per config from earlier runs; falls back to price-based guesses.
    A ladder suite (calls_per_run given): the upper bound of calls x the cost per call, measured from earlier runs of the
    suite when there are any, else a guess that says so."""
    if is_ladder_suite(suite) and calls_per_run:
        return estimate_ladder(models, efforts, suite, reps, calls_per_run, search_dir)
    hist = {}
    base = search_dir or evals_dir()
    if os.path.isdir(base):
        dirs = [base] if os.path.exists(os.path.join(base, "runs.jsonl")) else \
            [os.path.join(base, d) for d in sorted(os.listdir(base))]
        for d in dirs:
            for r in read_runs(d):
                if (not r.get("error") and r.get("cost_usd") is not None and r.get("suite") == suite
                        and r.get("cost_complete") is not False):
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


def estimate_ladder(models, efforts, suite, reps, calls_per_run, search_dir=None):
    calls_hist = {}
    base = search_dir or evals_dir()
    if os.path.isdir(base):
        dirs = [base] if os.path.exists(os.path.join(base, "runs.jsonl")) else \
            [os.path.join(base, d) for d in sorted(os.listdir(base))]
        for d in dirs:
            for r in read_runs(d):
                if not r.get("error") and r.get("suite") == suite and r.get("calls") and r.get("cost_usd") is not None:
                    calls_hist.setdefault((r["model"], r["effort"]), []).append(r)
    cat = load_models().get("models", {})
    mult = {"low": 1, "medium": 1.8, "high": 3, "xhigh": 5, "max": 8}
    rows, tc, tt = [], 0.0, 0.0
    n = calls_per_run * reps
    for m in models:
        for e in (efforts_for(m, efforts) if isinstance(efforts, str) else efforts):
            h = calls_hist.get((m, e))
            if h:
                k = sum(x["calls"] - (x.get("cost_unknown_calls") or 0) for x in h) or 1
                per_cost = sum(x["cost_usd"] for x in h) / k
                per_secs = sum((x.get("duration_ms") or 0) for x in h) / 1000.0 / max(1, sum(x["calls"] for x in h))
                src = "upper bound %d calls x $%.4f per call, measured in earlier runs (%d calls)" % (n, per_cost, sum(x["calls"] for x in h))
            else:
                pr = cat.get(m, {}).get("price_per_mtok") or {}
                out_tok = 3000 * mult.get(e, 3)
                per_cost = (1500 * (pr.get("input") or 3) + out_tok * (pr.get("output") or 15)) / 1e6
                per_secs = 10 + out_tok / 60.0
                src = "a GUESS, no runs of this suite yet: upper bound %d calls x about $%.4f per call" % (n, per_cost)
            rows.append({"model": m, "effort": e, "cost_usd": per_cost * n, "seconds": per_secs * n, "source": src, "calls": n})
            tc += per_cost * n
            tt += per_secs * n
    return {"rows": rows, "total_cost_usd": tc, "total_seconds_serial": tt, "calls_per_run": calls_per_run}


def print_estimate(est, parallel):
    for r in est["rows"]:
        print("  %-22s %-7s about $%.3f, %s  [%s]" % (r["model"], r["effort"], r["cost_usd"], fmt_secs(r["seconds"]), r["source"]))
    print("Estimated total: %s $%.2f list price, about %s with %d in parallel." % (
        "at most about" if est.get("calls_per_run") else "about",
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
        "median_cost_usd": med([r.get("cost_usd") for r in ok if r.get("cost_complete") is not False]),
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


_ID_RE = re.compile(r"^([a-z][a-z0-9]*)-L(\d+)$")


def horizon_of(per_level):
    """per_level {level: (passed, attempts)}: the highest L such that at least half the attempts pass at every level 1..L
    (0 when level 1 fails or is missing)."""
    h = 0
    for lv in sorted(per_level):
        k, n = per_level[lv]
        if lv != h + 1 or n == 0 or 2 * k < n:
            break
        h = lv
    return h


def ladder_rows(runs):
    """Per ladder suite, model, effort and family: passes per level over the reps and the horizon. Last record per key wins;
    runs with an error are left out; a task the stop rule skipped is in the record's tasks as 0.0, so it counts as a fail."""
    last = {}
    for r in runs:
        last[key_of(r)] = r
    table = {}
    for r in last.values():
        if r.get("error") or not is_ladder_suite(r.get("suite")) or not isinstance(r.get("tasks"), dict):
            continue
        for tid, score in r["tasks"].items():
            m = _ID_RE.match(tid)
            if not m:
                continue
            per = table.setdefault((r["suite"], r["model"], r["effort"], m.group(1)), {})
            k, n = per.get(int(m.group(2)), (0, 0))
            per[int(m.group(2))] = (k + (1 if score == 1.0 else 0), n + 1)
    return [{"suite": s_, "model": m_, "effort": e_, "family": f_,
             "levels": dict((str(lv), list(per[lv])) for lv in sorted(per)), "horizon": horizon_of(per)}
            for (s_, m_, e_, f_), per in sorted(table.items())]


def print_ladder(lrows):
    cur = None
    for row in lrows:
        if row["suite"] != (cur or (None,))[0]:
            print("\nLadder %s: passes per level over the reps; horizon = the highest level L where at least half the reps pass at "
                  "every level 1..L (a task the stop rule skipped counts as a fail)" % row["suite"])
        if (row["suite"], row["model"], row["effort"]) != cur:
            cur = (row["suite"], row["model"], row["effort"])
            print("%s %s" % (row["model"], row["effort"]))
        cells = "  ".join("L%s %d/%d" % (lv, kn[0], kn[1]) for lv, kn in sorted(row["levels"].items(), key=lambda x: int(x[0])))
        print("  %-8s %s   horizon L%d" % (row["family"], cells, row["horizon"]))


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
    lrows = ladder_rows(recs)
    if a.json:
        doc = {"dir": d, "rows": rows, "routing": route}
        if lrows:
            doc["ladder"] = lrows
        print(json.dumps(doc, indent=2))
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
    if lrows:
        print_ladder(lrows)
    print("\nSaved routing.json in the run folder.")
    return d


# ---------------------------------------------------------------- CLI
def build_parser():
    p = argparse.ArgumentParser(description="Evaluate models x efforts on a task suite.")
    sub = p.add_subparsers(dest="cmd", required=True)

    def matrix_args(s):
        s.add_argument("--suite", default="tier1", help="tier1, tier2, tier3, tier3tools, tier4 (ladder, no tools), tier4tools or custom")
        s.add_argument("--models", default="current", help="current, all, or id,id")
        s.add_argument("--efforts", default="all", help="all or low,medium,...")
        s.add_argument("--reps", type=int, default=1)
        s.add_argument("--parallel", type=int, default=4)
        s.add_argument("--levels", help="ladder suite (tier4) only: levels to run, e.g. 1-8, 3 or 1-3,6 (default: all of the ladder)")
        s.add_argument("--families", help="ladder suite (tier4) only: families to run, e.g. trace,count (default: every built one)")
    r = sub.add_parser("run", help="run the matrix")
    matrix_args(r)
    r.add_argument("--timeout", type=int, default=1500)
    r.add_argument("--out", help="run folder (default: <evals dir>/<timestamp>); rerun with the same --out to resume")
    r.add_argument("--runner", choices=["cli", "api"], default="cli")
    r.add_argument("--max-usd-per-run", type=float, default=None, dest="max_usd_per_run",
                   help="pass claude --max-budget-usd X to each run (recommended 8 for tier3tools); a run that hits it is graded as left; "
                        "for a ladder suite it applies to each call, and a call that hits it is a failed task")
    r.add_argument("--ladder-stop", type=int, default=2, dest="ladder_stop",
                   help="ladder suite: stop a family after N failed levels in a row (default 2; 0 = never stop)")
    r.add_argument("--protocol", choices=["staged", "fair"], default="staged",
                   help="ladder suite: staged (default: a timeout or spending cut-off fails the task) or fair (EXPANSION-SPEC 7: "
                        "a task passes when every sub-answer is right, whatever ended the call; rep 3 is a tiebreak)")
    r.add_argument("--cost-ceiling-usd", type=float, default=None, dest="cost_ceiling_usd",
                   help="ladder suite: the per-call cost ceiling to record in each call (cost_ceiling_usd); not a cap")
    r.add_argument("--inner-parallel", type=int, default=4, dest="inner_parallel",
                   help="ladder suite: families climbed at once within one run (default 4); calls in flight = parallel x this")
    r.add_argument("--dry-run", action="store_true", help="print the plan (for a ladder suite the upper bound of calls) and the estimate; no calls")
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
    if a.suite not in SUITES and a.suite != "custom":
        raise SystemExit("unknown suite %r (%s)" % (a.suite, suite_names()))
    if (a.levels or a.families) and not is_ladder_suite(a.suite):
        raise SystemExit("--levels and --families apply only to a ladder suite (%s)." % ", ".join(
            x for x in SUITES if is_ladder_suite(x)))
    if is_ladder_suite(a.suite):
        missing = suite_missing(a.suite)
        if missing:
            raise SystemExit(missing)
        fams, levels = ladder_plan(a.suite, a.families, a.levels)
    if a.cmd == "estimate":
        cpr = len(fams) * len(levels) if is_ladder_suite(a.suite) else None
        est = estimate(resolve_models(a.models), a.efforts, a.suite, a.reps, calls_per_run=cpr)
        par = a.parallel * (min(4, len(fams)) if cpr else 1)
        print(json.dumps(est, indent=2)) if a.json else print_estimate(est, par)
        return 0
    if a.suite == "custom" and not (a.task or a.task_file):
        raise SystemExit("custom suite needs --task or --task-file")
    if a.suite in SUITES:
        missing = suite_missing(a.suite)
        if missing:
            raise SystemExit(missing)
    if is_tool_suite(a.suite) and getattr(a, "runner", "cli") == "api":
        raise SystemExit("suite %s needs tools; --runner api has none. Use --runner cli." % a.suite)
    if a.ladder_stop < 0 or a.inner_parallel < 1:
        raise SystemExit("--ladder-stop must be 0 or more and --inner-parallel 1 or more.")
    mx = matrix(a)
    print("Plan: %d run(s) = %d model(s) x their supported effort(s) x %d rep(s), suite %s" % (
        len(mx), len(resolve_models(a.models)), a.reps, a.suite))
    cpr = None
    if is_ladder_suite(a.suite):
        cpr = len(fams) * len(levels)
        print("At most %d model call(s) = %d famil%s (%s) x %d level(s) x %d run(s); %s" % (
            cpr * len(mx), len(fams), "y" if len(fams) == 1 else "ies", ", ".join(fams), len(levels), len(mx),
            "--ladder-stop 0: every task is called." if a.ladder_stop == 0 else
            "the stop rule (%d failed levels in a row ends a family) usually makes it fewer." % a.ladder_stop))
    if a.dry_run:
        for m in mx:
            print("  %-22s %-7s rep %d" % (m[0], m[1], m[3]))
        par = a.parallel * (min(a.inner_parallel, len(fams)) if cpr else 1)
        print_estimate(estimate(resolve_models(a.models), a.efforts, a.suite, a.reps, calls_per_run=cpr), par)
        return 0
    rundir, new, skipped = run_matrix(a, runner)
    if skipped:
        print("Skipped %d run(s) already done." % skipped)
    print("Records: %s" % os.path.join(rundir, "runs.jsonl"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
