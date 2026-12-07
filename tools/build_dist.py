#!/usr/bin/env python3
"""Build every download from skill/token-budget-runner (the one source of truth):

  dist/token-budget-runner.skill                   the skill zip (hook in SKILL.md frontmatter: runs once the skill is invoked)
  plugin/token-budget-runner/                      a Claude Code plugin: the same skill plus an always-on prompt hook
  .claude-plugin/marketplace.json                  lets `/plugin marketplace add OWNER/REPO` install that plugin

Run it after any change under skill/ (python3 tools/build_dist.py).
"""
import json
import os
import re
import shutil
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "skill", "token-budget-runner")
SKILL_OUT = os.path.join(ROOT, "dist", "token-budget-runner.skill")
PLUGIN = os.path.join(ROOT, "plugin", "token-budget-runner")
MARKET = os.path.join(ROOT, ".claude-plugin", "marketplace.json")
NAME = "token-budget-runner"


def files(base):
    for r, d, fs in os.walk(base):
        d[:] = sorted(x for x in d if x != "__pycache__")
        for f in sorted(fs):
            if not f.endswith(".pyc"):
                yield os.path.join(r, f)


def build_skill():
    os.makedirs(os.path.dirname(SKILL_OUT), exist_ok=True)
    with zipfile.ZipFile(SKILL_OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files(SRC):
            z.write(p, os.path.join(NAME, os.path.relpath(p, SRC)))


def strip_frontmatter_hooks(text):
    """The plugin's own hooks/hooks.json is always on; the frontmatter hook would only fire the reminder twice."""
    head, rest = text.split("\n---\n", 1)
    head = re.sub(r"\nhooks:\n(?:[ \t]+[^\n]*\n?)+", "\n", head + "\n").rstrip("\n")
    return head + "\n---\n" + rest


def build_plugin():
    if os.path.isdir(PLUGIN):
        shutil.rmtree(PLUGIN)
    dest = os.path.join(PLUGIN, "skills", NAME)
    for p in files(SRC):
        out = os.path.join(dest, os.path.relpath(p, SRC))
        os.makedirs(os.path.dirname(out), exist_ok=True)
        if p == os.path.join(SRC, "SKILL.md"):
            with open(p, encoding="utf-8") as f, open(out, "w", encoding="utf-8") as g:
                g.write(strip_frontmatter_hooks(f.read()))
        else:
            shutil.copy2(p, out)
    os.makedirs(os.path.join(PLUGIN, ".claude-plugin"))
    os.makedirs(os.path.join(PLUGIN, "hooks"))
    with open(os.path.join(PLUGIN, ".claude-plugin", "plugin.json"), "w", encoding="utf-8") as f:
        json.dump({"name": NAME, "version": "1.0.0",
                   "description": "Run tasks inside a token or plan-usage budget; fresh-session alerts and setup-card reminders before every prompt.",
                   "author": {"name": "ClockworkBlack"}}, f, indent=2)
        f.write("\n")
    hook = {"hooks": {"UserPromptSubmit": [{"hooks": [{
        "type": "command", "command": "python3",
        "args": ["${CLAUDE_PLUGIN_ROOT}/skills/%s/scripts/handover.py" % NAME, "alert", "--hook"], "timeout": 20}]}]}}
    with open(os.path.join(PLUGIN, "hooks", "hooks.json"), "w", encoding="utf-8") as f:
        json.dump(hook, f, indent=2)
        f.write("\n")
    os.makedirs(os.path.dirname(MARKET), exist_ok=True)
    with open(MARKET, "w", encoding="utf-8") as f:
        json.dump({"name": "token-evaluator", "owner": {"name": "ClockworkBlack"},
                   "plugins": [{"name": NAME, "source": "./plugin/%s" % NAME,
                                "description": "Token budgets, handoffs, fresh-session alerts and model evaluation, with an always-on prompt hook."}]},
                  f, indent=2)
        f.write("\n")


def main():
    build_skill()
    build_plugin()
    print("built %s, %s and %s" % (os.path.relpath(SKILL_OUT, ROOT), os.path.relpath(PLUGIN, ROOT), os.path.relpath(MARKET, ROOT)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
