#!/usr/bin/env python3
"""Install the token-budget-runner skill into Claude Code, then check it.

  python3 install.py                 all projects: ~/.claude/skills/token-budget-runner
  python3 install.py --project DIR   one project:  DIR/.claude/skills/token-budget-runner
  python3 install.py --statusline    also set the status line that records plan usage on every refresh
  python3 install.py --permissions   also let Claude Code run the skill's own scripts without asking
  python3 install.py --no-hook       skip the prompt hook (installed by default: fresh-session alerts, setup-card reminders)

An existing copy is replaced (its scripts only; your data in ~/.claude/token-budget-runner is never touched).
Python 3.8+, standard library only.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "skill", "token-budget-runner")


def claude_dir():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


def main():
    ap = argparse.ArgumentParser(description="Install the token-budget-runner skill.")
    ap.add_argument("--project", help="install into this project only")
    ap.add_argument("--statusline", action="store_true", help="set the plan-usage status line in ~/.claude/settings.json")
    ap.add_argument("--permissions", action="store_true", help="allow the skill's scripts without prompts")
    ap.add_argument("--no-hook", action="store_true", help="do not install the prompt hook (fresh-session alerts and setup-card reminders)")
    a = ap.parse_args()
    base = os.path.join(os.path.abspath(a.project), ".claude") if a.project else claude_dir()
    dest = os.path.join(base, "skills", "token-budget-runner")
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    shutil.copytree(SRC, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    print("Installed to %s" % dest)
    scripts = os.path.join(dest, "scripts")
    if a.statusline:
        path = os.path.join(claude_dir(), "settings.json")
        try:
            with open(path, encoding="utf-8") as f:
                settings = json.load(f)
        except (OSError, ValueError):
            settings = {}
        old = settings.get("statusLine")
        if old and "statusline_logger.py" not in json.dumps(old):
            print("You already have a status line; left it as it is. The top of %s shows how to chain the two."
                  % os.path.join(scripts, "statusline_logger.py"))
        else:
            settings["statusLine"] = {"type": "command", "command": '"%s" "%s"' % (
                sys.executable, os.path.join(scripts, "statusline_logger.py")), "refreshInterval": 60}
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(settings, f, indent=2)
            print("Status line set in %s" % path)
    if a.permissions:
        cmd = [sys.executable, os.path.join(scripts, "tbr.py"), "permissions", "--apply"]
        cmd += ["--project", os.path.abspath(a.project)] if a.project else ["--user"]
        subprocess.call(cmd)
    if not a.no_hook:
        cmd = [sys.executable, os.path.join(scripts, "handover.py"), "hook", "--apply"] + ([] if a.project else ["--user"])
        subprocess.call(cmd, cwd=os.path.abspath(a.project) if a.project else None)
    print("Checking the install (offline, no usage spent)...")
    r = subprocess.run([sys.executable, os.path.join(scripts, "selftest.py")], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    last = r.stdout.decode("utf-8", "replace").strip().splitlines()[-1:]
    print("  " + (last[0] if last else "no output"))
    print("\nNext, in Claude Code: ask for a task with a budget, or say \"make it go\". To label your plan and see\n"
          "what it reports: python3 \"%s\" account --plan <free|pro|max-5x|max-20x|ultra|team> --probe"
          % os.path.join(scripts, "evaluator.py"))
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
