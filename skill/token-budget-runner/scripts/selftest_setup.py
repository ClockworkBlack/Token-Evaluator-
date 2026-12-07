#!/usr/bin/env python3
"""Offline checks for the session-setup cards: asked at every session load unless saved or turned off."""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PASS = FAIL = 0


def check(name, ok):
    global PASS, FAIL
    PASS += ok
    FAIL += (not ok)
    print(("ok   " if ok else "FAIL ") + name)


def tbr(env, cwd, *args):
    p = subprocess.run([sys.executable, os.path.join(HERE, "tbr.py")] + list(args), cwd=cwd, env=env,
                       capture_output=True, text=True, input="a task\n")
    return p.returncode, p.stdout + p.stderr


home, proj = tempfile.mkdtemp(), tempfile.mkdtemp()
subprocess.run(["git", "init", "-q"], cwd=proj)
env = dict(os.environ, TBR_HOME=home, CLAUDE_CONFIG_DIR=home)
env.pop("TBR_DATA_DIR", None)

rc, o = tbr(env, proj, "setup")
check("fresh: asks all five cards plus keep", rc == 0 and o.startswith("ASK") and all(
    k in o for k in ("How should this session run?", "How much may this task use", "Show numbers as", "calibration", "How much detail", "Keep these answers")))
check("fresh: never picks for the user", "Never answer for the user" in o and "Interactive (Recommended)" in o)
rc, o = tbr(env, proj, "mode")
check("fresh: mode asks, does not decide", o.startswith("ASK") and "every session" in o and "never picks" in o.lower())

# keep mode for this project: that card is no longer asked, the others still are
tbr(env, proj, "setup", "--apply", "--scope", "project", "--mode", "go")
rc, o = tbr(env, proj, "setup")
check("saved mode: mode card skipped", "How should this session run?" not in o and "Show numbers as" in o)
rc, o = tbr(env, proj, "mode")
check("saved mode: used without asking", o.startswith("DEFAULT go") and "stop being asked" in o)

# another project is not affected (project scope)
other = tempfile.mkdtemp(); subprocess.run(["git", "init", "-q"], cwd=other)
rc, o = tbr(env, other, "mode")
check("saved for this project only", o.startswith("ASK"))

# saved answers are not asked again; All Time scope applies everywhere
tbr(env, proj, "setup", "--apply", "--scope", "alltime", "--unit", "tokens", "--budget", "normal", "--calibrate", "on", "--verbosity", "less")
rc, o = tbr(env, other, "setup")
check("All Time answers skipped everywhere", "Show numbers as" not in o and "How much detail" not in o and "How should this session run?" in o)

# back to being asked
tbr(env, proj, "mode", "ask", "--project")
rc, o = tbr(env, proj, "mode")
check("mode ask goes back to asking", o.startswith("ASK"))

# never ask: no cards, interactive, undone by --ask-again
tbr(env, proj, "setup", "--apply", "--never-ask")
rc, o = tbr(env, other, "setup")
check("never ask: no cards", o.startswith("NONE") and "never to be asked" in o)
rc, o = tbr(env, other, "mode")
check("never ask: interactive, said plainly", o.startswith("DEFAULT interactive") and "never to be asked" in o)
tbr(env, proj, "setup", "--ask-again")
rc, o = tbr(env, other, "setup")
check("ask again restores the cards", o.startswith("NONE") or o.startswith("ASK"))
rc, o = tbr(env, other, "mode")
check("ask again restores the mode question", o.startswith("ASK"))

rc, o = tbr(env, other, "setup", "--json")
d = json.loads(o)
check("json lists cards with recommended first", d["ask"] and d["ask"][0]["options"][0]["label"].endswith("(Recommended)"))

# four mode options in order, new-task card, saving project/skip, never-ask fallback
rc, o = tbr(env, other, "setup", "--json")
labels = [x["label"] for x in json.loads(o)["ask"][0]["options"]]
check("mode card: two options in order", labels == ["Interactive (Recommended)", "Make It Go"])
rc, o = tbr(env, other, "setup", "--new-task")
check("new-task: only the mode card and the keep card", o.startswith("ASK") and "How should this session run?" in o
      and "Make It Go" in o and "Interactive Project" not in o and "Keep these answers" in o and "Show numbers as" not in o and "How much detail" not in o)
rc, o = tbr(env, other, "setup", "--new-task", "--json")
d = json.loads(o)
check("new-task json: one card plus keep", len(d["ask"]) == 1 and d["ask"][0]["key"] == "mode" and bool(d["keep"]))
tbr(env, other, "setup", "--apply", "--scope", "project", "--mode", "project")
rc, o = tbr(env, other, "mode")
check("old name project saves as interactive", o.startswith("DEFAULT interactive"))
rc, o = tbr(env, other, "setup", "--new-task")
check("new-task: saved mode means NONE", o.startswith("NONE") and "interactive" in o)
tbr(env, other, "setup", "--apply", "--scope", "project", "--mode", "skip")
rc, o = tbr(env, other, "mode")
check("old name skip saves as Make It Go", o.startswith("DEFAULT go"))
tbr(env, other, "mode", "ask", "--project")
tbr(env, proj, "setup", "--apply", "--never-ask")
rc, o = tbr(env, other, "setup", "--new-task")
check("new-task: never ask prints NONE with the mode", o.startswith("NONE") and "Mode interactive" in o)
rc, o = tbr(env, other, "setup", "--new-task", "--json")
check("new-task json: never ask is valid json", json.loads(o)["mode"] == "interactive")
tbr(env, proj, "setup", "--ask-again")

# the cards must run when due: due until recorded, hook line, init warning, hook card
env2 = dict(env, CLAUDE_CODE_SESSION_ID="sess-A", HOME=home)
fresh = tempfile.mkdtemp(); subprocess.run(["git", "init", "-q"], cwd=fresh)
rc, o = tbr(env2, fresh, "setup", "--due")
check("due: a fresh session with nothing asked is DUE (exit 4)", rc == 4 and o.startswith("DUE"))
rc, o = tbr(env2, fresh, "setup", "--due", "--hook")
check("due --hook: prints a prompt-hook reminder naming the command to run", "<setup-cards-due>" in o and "setup" in o and "AskUserQuestion" in o)
rc, o = tbr(env2, fresh, "setup")
check("the card set includes the reminder-hook card while no hook is installed", "[Reminders]" in o and "Yes, in this project (Recommended)" in o)
rc, o = tbr(env2, fresh, "init", "t1", "--mode", "interactive")
check("init before the cards were recorded warns that they were not asked", "WARNING: the setup cards were not recorded as asked" in o)
tbr(env2, fresh, "setup", "--done")
rc, o = tbr(env2, fresh, "setup", "--due")
check("after --done: NOT_DUE, and the hook line is silent", o.startswith("NOT_DUE") and tbr(env2, fresh, "setup", "--due", "--hook")[1].strip() == "")
rc, o = tbr(dict(env2, CLAUDE_CODE_SESSION_ID="sess-B"), fresh, "setup", "--due")
check("a different session is due again (asked at every load)", rc == 4)
rc, o = tbr(env2, fresh, "setup", "--apply", "--hook-choice", "project")
settings = os.path.join(fresh, ".claude", "settings.json")
check("--hook-choice project installs the prompt hook", os.path.exists(settings) and "alert --hook" in open(settings).read())
rc, o = tbr(dict(env2, CLAUDE_CODE_SESSION_ID="sess-C"), fresh, "setup")
check("once the hook is installed its card is no longer asked", "[Reminders]" not in o)
check("the card set includes the Old chats auto-archive card", "[Old chats]" in o or "Old chats" in o or "[Old chats]" in tbr(env2, fresh, "setup")[1])
rc, o = tbr(env2, fresh, "setup", "--apply", "--auto-archive", "on")
rc, o = tbr(env2, fresh, "setup")
check("--auto-archive on is saved, so the Old chats card is no longer asked", "Old chats" not in o)

rc, o = tbr(dict(env2, CLAUDE_CODE_SESSION_ID="sess-D"), proj, "setup", "--ask-again")
tbr(dict(env2, CLAUDE_CODE_SESSION_ID="sess-D"), proj, "setup", "--apply", "--hook-choice", "no")
rc, o = tbr(dict(env2, CLAUDE_CODE_SESSION_ID="sess-E"), proj, "setup")
check("'no, and do not ask again' stops the reminder card", "[Reminders]" not in o)

# shipped hooks: frontmatter hook in SKILL.md, plugin hooks.json, marketplace, installer
skill_md = open(os.path.join(HERE, "..", "SKILL.md"), encoding="utf-8").read().split("\n---\n")[0]
check("SKILL.md frontmatter ships a UserPromptSubmit hook that never errors and finds user, synced and project installs",
      "UserPromptSubmit:" in skill_md and "alert --hook" in skill_md and "; true" in skill_md
      and "$HOME\"/.claude/skills/token-budget-runner" in skill_md and "synced/*/token-budget-runner" in skill_md and "$CLAUDE_PROJECT_DIR" in skill_md)
import re as _re
cmdline = _re.search(r"command: '(.*)'\s*$", skill_md).group(1)
fake = tempfile.mkdtemp()
def run_hook(home_dir, extra=None):
    e = {"PATH": os.environ["PATH"], "HOME": home_dir, "CLAUDE_PROJECT_DIR": os.path.join(home_dir, "proj")}
    e.update(extra or {})
    return subprocess.run(["sh", "-c", cmdline], capture_output=True, text=True, env=e, timeout=30)
r = run_hook(fake)
check("hook command with no skill installed: silent and exit 0", r.returncode == 0 and r.stdout == "" and r.stderr == "")
for where in ("user", "synced", "project"):
    h = tempfile.mkdtemp()
    sub = {"user": ".claude/skills/token-budget-runner", "synced": ".claude/skills/synced/abc_123/token-budget-runner",
           "project": "proj/.claude/skills/token-budget-runner"}[where]
    d = os.path.join(h, sub, "scripts"); os.makedirs(d)
    open(os.path.join(d, "handover.py"), "w").write("print('FOUND-%s')\n" % where)
    r = run_hook(h)
    check("hook command finds the %s install without CLAUDE_SKILL_DIR (empty in cloud sessions)" % where, r.returncode == 0 and r.stdout.strip() == "FOUND-" + where)
skill_body = open(os.path.join(HERE, "..", "SKILL.md"), encoding="utf-8").read().split("\n---\n", 1)[1]
check("SKILL.md opens with the FIRST ACTION: a load-time command that prints the cards, with a fallback to run it by hand",
      skill_body.lstrip().startswith("# Token Budget Runner") and "FIRST ACTION" in skill_body[:600]
      and "!`python3 ${CLAUDE_SKILL_DIR}/scripts/tbr.py begin`" in skill_body[:900] and "run `tbr.py begin`" in skill_body[:1200])
bz = tempfile.mkdtemp(); subprocess.run(["git", "init", "-q"], cwd=bz)
benv = dict(env2, CLAUDE_CODE_SESSION_ID="sess-begin", TBR_HOME=tempfile.mkdtemp())
rc, o = tbr(benv, bz, "begin")
check("begin: one ordered list: preflight, setup cards (due), fresh-session check, then the task",
      rc == 0 and o.index("1. PREFLIGHT") < o.index("2. SETUP CARDS (due") < o.index("3. FRESH-SESSION CHECK") < o.index("4. THEN")
      and "How should this session run?" in o and "never answer for the user" in o)
tbr(benv, bz, "setup", "--done")
rc, o = tbr(benv, bz, "begin")
check("begin on a second call in the session: the mode card is asked again when no mode is saved, the other parts still run",
      "ask the mode card again" in o and "How should this session run?" in o and "3. FRESH-SESSION CHECK" in o)
tbr(benv, bz, "setup", "--apply", "--scope", "project", "--mode", "interactive")
rc, o = tbr(benv, bz, "begin")
check("begin with a saved mode and cards recorded: nothing to ask in setup", "2. SETUP CARDS: nothing to ask" in o)
hk = subprocess.run([sys.executable, os.path.join(HERE, "handover.py"), "alert", "--hook"], input='{"prompt": "do the thing /token-budget-runner"}',
                    capture_output=True, text=True, env=dict(env2, TBR_HOME=tempfile.mkdtemp()), cwd=fresh, timeout=60)
check("prompt hook: a prompt that calls /token-budget-runner anywhere gets a 'run tbr.py begin now' instruction",
      "<skill-invoked>" in hk.stdout and "tbr.py" in hk.stdout and "begin" in hk.stdout and "every prompt that calls the skill" in hk.stdout)
hk = subprocess.run([sys.executable, os.path.join(HERE, "handover.py"), "alert", "--hook"], input='{"prompt": "no skill here"}',
                    capture_output=True, text=True, env=dict(env2, TBR_HOME=tempfile.mkdtemp()), cwd=fresh, timeout=60)
check("prompt hook: an ordinary prompt gets no skill-invoked instruction", "<skill-invoked>" not in hk.stdout)
build = os.path.join(HERE, "..", "..", "..", "tools", "build_dist.py")
if os.path.exists(build):
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_dist", build)
    bd = importlib.util.module_from_spec(spec); spec.loader.exec_module(bd)
    md = open(os.path.join(HERE, "..", "SKILL.md"), encoding="utf-8").read()
    stripped = bd.strip_frontmatter_hooks(md)
    check("plugin copy of SKILL.md drops the frontmatter hook (the plugin hook is always on) and keeps the rest",
          "hooks:" not in stripped.split("\n---\n")[0] and stripped.split("\n---\n", 1)[1] == md.split("\n---\n", 1)[1] and "description:" in stripped.split("\n---\n")[0])
    hj = json.load(open(os.path.join(bd.PLUGIN, "hooks", "hooks.json")))
    h0 = hj["hooks"]["UserPromptSubmit"][0]["hooks"][0]
    check("plugin hooks.json runs handover.py alert --hook from the plugin root",
          h0["command"] == "python3" and h0["args"][0].startswith("${CLAUDE_PLUGIN_ROOT}/skills/token-budget-runner/scripts/handover.py") and h0["args"][1:] == ["alert", "--hook"])
    pj = json.load(open(os.path.join(bd.PLUGIN, ".claude-plugin", "plugin.json")))
    mk = json.load(open(bd.MARKET))
    check("marketplace lists the plugin at the directory that holds it", pj["name"] == "token-budget-runner" and mk["plugins"][0]["source"] == "./plugin/token-budget-runner"
          and os.path.isdir(os.path.join(bd.ROOT, "plugin", "token-budget-runner", "skills", "token-budget-runner", "scripts")))
    same = all(open(os.path.join(bd.PLUGIN, "skills", "token-budget-runner", "scripts", n), "rb").read() == open(os.path.join(bd.SRC, "scripts", n), "rb").read()
               for n in ("handover.py", "tbr.py", "prefs.py"))
    check("the plugin's scripts match skill/ (rebuild with tools/build_dist.py when they differ)", same)
    plug_env = dict(env2, TBR_HOME=tempfile.mkdtemp())
    p = subprocess.run([sys.executable, os.path.join(bd.PLUGIN, "skills", "token-budget-runner", "scripts", "tbr.py"), "setup"], cwd=fresh, env=plug_env, capture_output=True, text=True)
    check("installed as a plugin, the Reminders card is not asked (its hook is already on)", "[Reminders]" not in p.stdout and "[Mode]" in p.stdout)
inst = tempfile.mkdtemp()
ip = os.path.join(HERE, "..", "..", "..", "install.py")
if os.path.exists(ip):
    r = subprocess.run([sys.executable, ip, "--project", inst], capture_output=True, text=True, env=dict(env2, CLAUDE_CONFIG_DIR=os.path.join(inst, "cfg")), timeout=300)
    cfgp = os.path.join(inst, ".claude", "settings.json")
    check("install.py installs the prompt hook by default", os.path.exists(cfgp) and "alert --hook" in open(cfgp).read())
    inst2 = tempfile.mkdtemp()
    subprocess.run([sys.executable, ip, "--project", inst2, "--no-hook"], capture_output=True, text=True, env=dict(env2, CLAUDE_CONFIG_DIR=os.path.join(inst2, "cfg")), timeout=300)
    check("install.py --no-hook leaves settings alone", not os.path.exists(os.path.join(inst2, ".claude", "settings.json")))

print("selftest_setup: %d passed, %d failed" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
