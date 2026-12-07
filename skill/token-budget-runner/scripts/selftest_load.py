#!/usr/bin/env python3
"""First-load checks of the shipped download: unpack dist/token-budget-runner.skill (and the plugin) the way each install
path does, with a clean home, and confirm the load check, setup cards, fresh-session check and prompt hook all run."""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
ZIP = os.path.join(ROOT, "dist", "token-budget-runner.skill")
PLUGIN = os.path.join(ROOT, "plugin", "token-budget-runner")
sys.path.insert(0, HERE)
from selftest_handover import log_row  # noqa: E402

RES = []


def check(name, ok, detail=""):
    RES.append(bool(ok))
    print("%s  %s" % ("ok  " if ok else "FAIL", name) + ("" if ok else "  -> " + str(detail)[:500]))


def run(env, cwd, cmd, stdin=subprocess.DEVNULL):
    p = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=cwd, stdin=stdin, timeout=120)
    return p.stdout + p.stderr


def frontmatter_hook(skill_dir):
    with open(os.path.join(skill_dir, "SKILL.md"), encoding="utf-8") as f:
        fm = f.read().split("---")[1]
    m = re.search(r"command: '(.*)'\n", fm)
    return m.group(1) if m else ""


def scenario(name, place):
    tmp = tempfile.mkdtemp()
    try:
        home, proj = os.path.join(tmp, "home"), os.path.join(tmp, "proj")
        os.makedirs(home)
        os.makedirs(proj)
        subprocess.run(["git", "init", "-q"], cwd=proj)
        if place == "plugin":
            skill = os.path.join(tmp, "plugin", "skills", "token-budget-runner")
            shutil.copytree(os.path.join(PLUGIN), os.path.join(tmp, "plugin"))
        else:
            base = {"user": os.path.join(home, ".claude", "skills"),
                    "synced": os.path.join(home, ".claude", "skills", "synced", "abc"),
                    "project": os.path.join(proj, ".claude", "skills"),
                    "upload": os.path.join(home, "uploads", "skills")}[place]
            os.makedirs(base)
            with zipfile.ZipFile(ZIP) as z:
                z.extractall(base)
            skill = os.path.join(base, "token-budget-runner")
        env = dict(os.environ, HOME=home, TBR_HOME=os.path.join(home, ".tbr"), CLAUDE_CONFIG_DIR=os.path.join(home, ".claude"),
                   CLAUDE_SKILL_DIR=skill, CLAUDE_PROJECT_DIR=proj)
        env.pop("CLAUDE_CODE_SESSION_ID", None)
        tbr = [sys.executable, os.path.join(skill, "scripts", "tbr.py")]

        out = run(env, proj, tbr + ["begin"])
        check("%s: begin runs without an error" % name, "Traceback" not in out and "SKILL LOAD CHECK" in out, out)
        check("%s: first load asks the setup cards (mode, budget, numbers, calibration, detail, old chats, reminders, plan reading)" % name,
              "SETUP CARDS (due" in out and all(h in out for h in ("[Mode]", "[Budget]", "[Numbers]", "[Calibration]", "[Detail]",
                                                                    "[Old chats]", "[Plan reading]"))
              and (place == "plugin" or "[Reminders]" in out), out)   # a plugin's hook is always on, so it never asks to install one
        check("%s: the fresh-session check is part of the load" % name, "FRESH-SESSION CHECK" in out, out)
        if place != "plugin":
            hk = run(env, proj, ["bash", "-c", frontmatter_hook(skill)])
            check("%s: the SKILL.md prompt hook finds the install and reminds that the setup cards are due" % name,
                  "<setup-cards-due>" in hk, hk)
        else:
            hk = run(env, proj, [sys.executable, os.path.join(skill, "scripts", "handover.py"), "alert", "--hook"])
            check("%s: the plugin hook runs without an error" % name, "Traceback" not in hk, hk)
        return env, skill, proj, tbr, tmp
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise


def main():
    if not os.path.exists(ZIP) or not os.path.isdir(PLUGIN):
        print("skipped: build the downloads first (python3 tools/build_dist.py)")
        return 0
    for name, place in (("user skills folder", "user"), ("synced skill", "synced"), ("project skills folder", "project"),
                        ("uploaded .skill", "upload"), ("plugin", "plugin")):
        env, skill, proj, tbr, tmp = scenario(name, place)
        shutil.rmtree(tmp, ignore_errors=True)

    # one install in depth: a big context, a second load, saved choices
    env, skill, proj, tbr, tmp = scenario("depth", "user")
    try:
        now = datetime.datetime.now(datetime.timezone.utc)
        logs = os.path.join(env["CLAUDE_CONFIG_DIR"], "projects", "-w-app")
        os.makedirs(logs)
        with open(os.path.join(logs, "s.jsonl"), "w") as f:
            f.write("\n".join(log_row(i, (now - datetime.timedelta(minutes=30 - i)).strftime("%Y-%m-%dT%H:%M:%SZ"), 450000 + 2500 * i, sid="big")
                              for i in range(12)) + "\n")
        out = run(env, proj, tbr + ["begin"])
        check("the load check tells the user `handover.py cleanup` is available", "handover.py cleanup` is available" in out, out)
        check("SKILL.md lists handover.py cleanup", "handover.py cleanup" in open(os.path.join(skill, "SKILL.md"), encoding="utf-8").read().split("## Start")[0], "")
        check("big context: preflight shows the context as a percent of the window", re.search(r"context [\d.]+% of your window", out), out)
        check("big context: the fresh-session cards ask the suggest %, window size, auto % and how long, each with a custom option",
              all(h in out for h in ("[Suggest at %]", "[Window size]", "[Saving %]", "[Auto basis]", "[Auto at %]", "[Keep it for]", "Custom percentage", "Custom amount")), out)
        check("big context: defaults are 30% suggest, 25% auto, 1,000,000-token window",
              "30% of the window" in out and "when the window is 25% full" in out and "1,000,000" in out, out)

        out = run(env, proj, tbr + ["setup", "--apply", "--scope", "project", "--auto-archive", "on"])
        settings = os.path.join(proj, ".claude", "settings.json")
        allow = json.load(open(settings)).get("permissions", {}).get("allow", []) if os.path.exists(settings) else []
        check("choosing Archive automatically saves the choice and edits no settings; the permission rules are a separate, approved step",
              "archive_session" not in json.dumps(allow) and "saved as on" in out and "permissions --apply --sessions read --archive" in out, out)
        out2 = run(env, proj, tbr + ["permissions", "--apply", "--sessions", "read", "--archive", "--project", proj])
        allow = json.load(open(settings)).get("permissions", {}).get("allow", []) if os.path.exists(settings) else []
        check("the separate permissions step adds archive_session and the read tools",
              "mcp__claude-code-remote__archive_session" in allow and "mcp__claude-code-remote__get_session" in allow, out2)
        env2 = dict(env, CLAUDE_CODE_SESSION_ID="s-load")
        run(env2, proj, tbr + ["setup", "--done"])
        out = run(env2, proj, tbr + ["begin"])
        check("second load in the same session: setup cards are not asked again", "SETUP CARDS (due" not in out, out)
        check("second load in the same session: the fresh-session check is still asked", "FRESH-SESSION CHECK" in out, out)

        env3 = dict(env, CLAUDE_CODE_SESSION_ID="s-new")
        run(env3, proj, tbr + ["setup", "--apply", "--scope", "alltime", "--mode", "interactive", "--budget", "normal", "--unit", "usage_percent",
                               "--calibrate", "on", "--verbosity", "normal", "--auto-archive", "ask", "--probe-choice", "never", "--hook-choice", "no"])
        out = run(env3, proj, tbr + ["begin"])
        check("every choice saved: a new session asks no setup cards", "SETUP CARDS (due" not in out, out)
        check("every choice saved: the fresh-session check still runs", "FRESH-SESSION CHECK" in out, out)
        run(env3, proj, tbr + ["setup", "--never-ask"])
        out = run(env3, proj, tbr + ["begin"])
        check("never ask setup: no setup cards, the check still runs", "SETUP CARDS (due" not in out and "FRESH-SESSION CHECK" in out, out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("selftest_load: %d passed, %d failed" % (sum(RES), len(RES) - sum(RES)))
    return 0 if all(RES) else 1


if __name__ == "__main__":
    sys.exit(main())
