#!/usr/bin/env python3
"""Preferences for token-budget-runner: project > All Time > built-in default.

  prefs.py get KEY | set KEY VALUE [--scope project|alltime] | list | reset KEY [--scope ...] | where
Scope words: "All Time"/"alltime", "this project"/"project". Folders: $TBR_HOME (else
~/.claude/token-budget-runner/) and <project>/.tbr/ (project = git root of cwd, else cwd).
"""
import argparse
import json
import os
import subprocess
import sys

DEFAULTS = {
    "display.unit": "usage_percent", "display.advanced": False, "display.energy": "off", "display.verbosity": "normal",
    "budget.default": "normal", "budget.reserve": "10%", "visuals.mode": "ask",
    "compare.after_task": "ask",
    "compare.models": ["claude-sonnet-5-5:medium", "claude-opus-5-5:high", "claude-haiku-5-5:low"],
    "report.summary": "on", "calibrate.auto": "on", "tips": "on", "sessions.auto_open": "ask",
    "sessions.auto_switch_model": "ask", "tests.auto": "ask", "checkin.interval": "off",
    "make_it_go": False, "handover.suggest": "on", "handover.cleanup": "on", "handover.auto_archive": "ask", "handover.auto_archive_idle_min": 10, "handover.cleanup_hours": 6, "session.hook": "ask", "handover.preflight": "on", "handover.always_card": "on", "handover.plan_warn_pct": 75, "handover.min_percent": 15, "handover.context_pct": 30, "handover.context_window": 1000000, "handover.auto_pct": 25, "handover.auto_basis": "saving", "handover.depth_limit": 8, "handover.trigger_fresh": "unknown", "setup.probe": "ask", "handover.min_tokens": 50000, "handover.action": "ask", "handover.format": "ask", "handover.location": "ask", "session.ask_setup": "always", "logs.location": "home", "plan.name": "unknown",
}
OPEN_PREFIXES = ("visuals.chart.", "x.")


def alltime_dir():
    return os.environ.get("TBR_HOME") or os.environ.get("TBR_DATA_DIR") or os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude"), "token-budget-runner")


def project_dir(cwd=None):
    cwd = os.path.abspath(cwd or os.getcwd())
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=cwd, capture_output=True,
                             text=True, timeout=10)
        if out.returncode == 0 and out.stdout.strip():
            return os.path.abspath(out.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return cwd


def normalize_scope(scope):
    s = (scope or "project").strip().lower().replace("_", " ").replace("-", " ")
    if s in ("all time", "alltime"):
        return "alltime"
    if s in ("this project", "project"):
        return "project"
    raise ValueError('scope must be "All Time" or "this project" (got %r)' % scope)


def prefs_path(scope, cwd=None):
    base = alltime_dir() if normalize_scope(scope) == "alltime" else os.path.join(project_dir(cwd), ".tbr")
    return os.path.join(base, "prefs.json")


def read_file(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_file(path, data):
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    if os.path.basename(folder) == ".tbr":
        gi = os.path.join(folder, ".gitignore")
        if not os.path.exists(gi):
            with open(gi, "w", encoding="utf-8") as f:
                f.write("*\n")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)
        f.write("\n")


def parse_value(text):
    if not isinstance(text, str):
        return text
    t = text.strip()
    if t.lower() in ("true", "false"):
        return t.lower() == "true"
    try:
        return json.loads(t) if t[:1] in "[{" or t.lstrip("-").replace(".", "", 1).isdigit() else text
    except ValueError:
        return text


def check_key(key):
    if key in DEFAULTS or key.startswith(OPEN_PREFIXES):
        return
    raise KeyError("Unknown setting %r. Known: %s (also visuals.chart.<function> and x.<anything>)"
                   % (key, ", ".join(sorted(DEFAULTS))))


def sources(cwd=None):
    """Return {key: (value, origin)} merged by precedence."""
    merged = {k: (v, "built-in") for k, v in DEFAULTS.items()}
    for scope, label in (("alltime", "All Time"), ("project", "this project")):
        for k, v in read_file(prefs_path(scope, cwd)).items():
            merged[k] = (v, label)
    return merged


def load(cwd=None):
    return {k: v for k, (v, _) in sources(cwd).items()}


def get(key, cwd=None):
    return load(cwd).get(key)


def set_(key, value, scope="project", cwd=None):
    check_key(key)
    path = prefs_path(scope, cwd)
    data = read_file(path)
    data[key] = parse_value(value)
    write_file(path, data)
    return path


def reset(key, scope="project", cwd=None):
    path = prefs_path(scope, cwd)
    data = read_file(path)
    removed = data.pop(key, None) is not None
    if removed:
        write_file(path, data)
    return removed


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", help="project folder (default: git root of cwd, else cwd)")
    ap.add_argument("--json", action="store_true", help="machine output")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("get").add_argument("key")
    s = sub.add_parser("set")
    s.add_argument("key")
    s.add_argument("value")
    r = sub.add_parser("reset")
    r.add_argument("key")
    for p in (s, r):
        p.add_argument("--scope", default="project", help='"All Time" or "this project" (default)')
    sub.add_parser("list")
    sub.add_parser("where")
    a = ap.parse_args(argv)
    cwd = a.project
    try:
        if a.cmd == "get":
            print(json.dumps(get(a.key, cwd)))
        elif a.cmd == "set":
            print("Saved %s = %s in %s" % (a.key, json.dumps(parse_value(a.value)), set_(a.key, a.value, a.scope, cwd)))
        elif a.cmd == "reset":
            print("Reset %s (%s)." % (a.key, "removed" if reset(a.key, a.scope, cwd) else "was not set there"))
        elif a.cmd == "list":
            src = sources(cwd)
            if a.json:
                print(json.dumps({k: {"value": v, "from": o} for k, (v, o) in sorted(src.items())}, indent=2))
            else:
                for k, (v, o) in sorted(src.items()):
                    print("%-28s %-30s (%s)" % (k, json.dumps(v), o))
        else:
            print("All Time:     %s" % prefs_path("alltime"))
            print("This project: %s" % prefs_path("project", cwd))
    except (KeyError, ValueError) as e:
        print(str(e.args[0]) if e.args else str(e), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
