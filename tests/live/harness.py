#!/usr/bin/env python3
"""Shared helpers for the live tests: run real Claude Code sessions and read back what was logged.

Every run uses `claude -p ... --output-format stream-json --verbose`, so the harness sees
Claude Code's own usage figures (the `result` event), its plan-limit readings (`rate_limit_event`)
and the session id. `counter()` then reads the same session back through token_counter.py.

Nothing here is needed to use the skill. Python 3.8+, standard library only.
"""
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
SCRIPTS = os.path.join(REPO, "skill", "token-budget-runner", "scripts")
sys.path.insert(0, SCRIPTS)
import token_counter as tc  # noqa: E402

KEYS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
MODEL_KEYS = ("inputTokens", "cacheCreationInputTokens", "cacheReadInputTokens", "outputTokens")
NAMES = ("input", "cache_write", "cache_read", "output")
READINGS = os.path.join(HERE, "limits", "plan_readings.jsonl")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def all_records():
    return tc.read_claude(os.path.join(tc.default_claude_dir(), "projects"), tc.new_stats())


def counter(session_id, recs=None):
    """What token_counter.py reads from the logs for one session: totals, per model, request count."""
    recs = all_records() if recs is None else recs
    mine = [r for r in recs.values() if r["session"] == session_id]
    by_model = {}
    for r in mine:
        m = by_model.setdefault(r["model"], [0, 0, 0, 0])
        for i in range(4):
            m[i] += r["v"][i]
    return {"requests": len(mine), "total": [sum(r["v"][i] for r in mine) for i in range(4)],
            "effective": round(sum(tc.effective(r["v"], r["model"]) for r in mine)), "by_model": by_model,
            "usd": round(sum(tc.list_usd(r["v"], r["model"]) or 0 for r in mine), 6),
            "efforts": sorted(set(str(r.get("effort")) for r in mine))}


def local_totals(recs=None):
    """Everything in this machine's Claude Code logs, per model: [input, cache_write, cache_read, output, effective]."""
    recs = all_records() if recs is None else recs
    out = {}
    for r in recs.values():
        m = out.setdefault(r["model"], [0, 0, 0, 0, 0.0])
        for i in range(4):
            m[i] += r["v"][i]
        m[4] += tc.effective(r["v"], r["model"])
    return dict((k, v[:4] + [round(v[4])]) for k, v in out.items())


def record_reading(event, note=""):
    """Append a plan-limit reading with the local log totals at that moment (for tokens-per-1% arithmetic)."""
    info = event.get("rate_limit_info") or {}
    row = {"ts": event.get("written_at") or now(), "note": note, "status": info.get("status"),
           "type": info.get("rateLimitType"), "resets_at": info.get("resetsAt"),
           "windows": dict((k, v.get("utilization")) for k, v in (info.get("unifiedWindows") or {}).items()),
           "local_totals": local_totals()}
    os.makedirs(os.path.dirname(READINGS), exist_ok=True)
    with open(READINGS, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, sort_keys=True) + "\n")
    return row


def run(prompt, cwd, model="haiku", effort=None, args=(), timeout=1800, save=None, kill_after=None,
        kill_when=None, note="", env=None, poll=0.5):
    """Run one `claude -p` session. Returns the parsed result plus what the harness observed.

    kill_after: seconds after which the process group is killed (SIGKILL), to simulate a hard stop.
    kill_when:  a function called about twice a second; the process is killed when it returns True.
    """
    cmd = ["claude", "-p", prompt, "--model", model, "--output-format", "stream-json", "--verbose"]
    if effort:
        cmd += ["--effort", effort]
    cmd += list(args)
    e = dict(os.environ)
    e.update(env or {})
    t0 = time.time()
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=e,
                         start_new_session=True)
    killed = False
    if kill_after is None and kill_when is None:
        try:
            out, err = p.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            out, err = p.communicate()
            killed = True
    else:
        while p.poll() is None:
            waited = time.time() - t0
            if (kill_after is not None and waited >= kill_after) or (kill_when and kill_when()) or waited > timeout:
                os.killpg(p.pid, signal.SIGKILL)
                killed = True
                break
            time.sleep(poll)
        out, err = p.communicate()
    text = out.decode("utf-8", "replace")
    if save:
        os.makedirs(os.path.dirname(save), exist_ok=True)
        with open(save, "w", encoding="utf-8") as f:
            f.write(text)
    res = {"cmd": cmd[:2] + ["<prompt>"] + cmd[3:], "cwd": cwd, "killed": killed, "exit": p.returncode,
           "seconds": round(time.time() - t0, 1), "session_id": None, "result": None, "results": [], "readings": [],
           "message_ids": [], "tools": [], "tool_results": [], "stderr": err.decode("utf-8", "replace")[-2000:]}
    for line in text.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if not isinstance(d, dict):
            continue
        res["session_id"] = d.get("session_id") or res["session_id"]
        t = d.get("type")
        if t == "rate_limit_event":
            res["readings"].append(record_reading(d, note))
        elif t == "assistant":
            m = d.get("message") or {}
            if not d.get("parent_tool_use_id") and m.get("id") and m["id"] not in res["message_ids"]:
                res["message_ids"].append(m["id"])
            for c in m.get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_use":
                    res["tools"].append({"name": c.get("name"), "sub": bool(d.get("parent_tool_use_id")),
                                         "input": json.dumps(c.get("input"))[:300]})
        elif t == "user":
            content = (d.get("message") or {}).get("content")
            for c in content if isinstance(content, list) else []:
                if isinstance(c, dict) and c.get("type") == "tool_result":
                    body = c.get("content")
                    res["tool_results"].append(body if isinstance(body, str) else "\n".join(
                        x.get("text", "") for x in body or [] if isinstance(x, dict)))
        elif t == "result":  # a run can end more than one turn (e.g. background subagents); the last is cumulative
            res["result"] = d
            res["results"].append(d)
    return res


def turn_usage(res):
    """Sum of the per-turn `usage` blocks of one run: main thread only, this run only."""
    return [sum(int((r.get("usage") or {}).get(k) or 0) for r in res["results"]) for k in KEYS]


def own_figures(result):
    """Claude Code's own totals as of a `result` event: [input, cache_write, cache_read, output], and per model.

    modelUsage is cumulative for the session: it includes subagents, and after --resume it includes the
    earlier runs of that session (measured: tests/live/counter/resume.json)."""
    mu = (result or {}).get("modelUsage") or {}
    by_model = dict((m, [int(v.get(k) or 0) for k in MODEL_KEYS]) for m, v in mu.items())
    total = [sum(v[i] for v in by_model.values()) for i in range(4)]
    return {"total": total, "by_model": by_model, "cost_usd": (result or {}).get("total_cost_usd"),
            "num_turns": (result or {}).get("num_turns")}


def slim(res):
    """The parts of a run worth keeping in a results file."""
    r = res.get("result") or {}
    return {"session_id": res["session_id"], "killed": res["killed"], "exit": res["exit"], "seconds": res["seconds"],
            "is_error": r.get("is_error"), "subtype": r.get("subtype"), "terminal_reason": r.get("terminal_reason"),
            "num_turns": r.get("num_turns"), "cost_usd": r.get("total_cost_usd"),
            "permission_denials": r.get("permission_denials"), "main_requests_seen": len(res["message_ids"]),
            "tools": [t["name"] + ("*" if t["sub"] else "") for t in res["tools"]],
            "final_text": (r.get("result") or "")[:1500]}
