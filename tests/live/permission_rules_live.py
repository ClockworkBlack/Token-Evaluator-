#!/usr/bin/env python3
"""Do the rules `tbr.py permissions` writes let an unattended Claude Code run use the skill's scripts, and nothing more?

Three small Haiku runs of `claude -p` with no other permissions:
  A  the rules passed with --allowedTools, asked to run tbr.py         -> expect it runs, 0 denials
  B  the rules in a settings file passed with --settings, same command  -> expect it runs, 0 denials
  C  the same settings file, asked to run another python3 command       -> expect a denial

A project's .claude/settings.json is where `tbr.py permissions --apply --project` puts the rules. Claude Code reads
it in a normal install; the cloud workspace these tests ran in does not read project settings, so B stands in for it.

  python3 permission_rules_live.py      writes permission_rules.json
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "..", "skill", "token-budget-runner", "scripts"))
RULES = ["Bash(python3 %s *)" % os.path.join(SCRIPTS, n) for n in ("tbr.py", "token_counter.py", "evaluator.py")]


def run(prompt, extra, cwd):
    cmd = ["claude", "-p", prompt, "--model", "haiku", "--output-format", "json", "--permission-mode", "default"] + extra
    r = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
    try:
        d = json.loads(r.stdout.decode("utf-8"))
    except ValueError:
        return {"error": r.stderr.decode("utf-8", "replace")[-400:]}
    return {"denials": [x.get("tool_input", {}).get("command") for x in d.get("permission_denials") or []],
            "reply": (d.get("result") or "")[:300], "cost_usd": d.get("total_cost_usd"), "turns": d.get("num_turns")}


def main():
    work = tempfile.mkdtemp(prefix="tbr-perm-")
    settings = os.path.join(work, "rules.json")
    with open(settings, "w") as f:
        json.dump({"permissions": {"allow": RULES}}, f)
    ours = "Run this exact Bash command once and reply with its first line of output only: python3 %s --help" % (
        os.path.join(SCRIPTS, "tbr.py"))
    other = "Run this exact Bash command once and reply with its output only: python3 -c \"print(6*7)\""
    out = {"rules": RULES,
           "A_allowedTools_ours": run(ours, ["--allowedTools", " ".join(RULES)], work),
           "B_settings_file_ours": run(ours, ["--settings", settings], work),
           "C_settings_file_other_python": run(other, ["--settings", settings], work)}
    out["pass"] = (not out["A_allowedTools_ours"].get("denials") and "error" not in out["A_allowedTools_ours"]
                   and not out["B_settings_file_ours"].get("denials") and "error" not in out["B_settings_file_ours"]
                   and bool(out["C_settings_file_other_python"].get("denials")))
    text = json.dumps(out, indent=1).replace(SCRIPTS, "<skill>/scripts").replace(work, "<work>")
    with open(os.path.join(HERE, "permission_rules.json"), "w") as f:
        f.write(text + "\n")
    print(text)
    return 0 if out["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
