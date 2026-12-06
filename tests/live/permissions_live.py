#!/usr/bin/env python3
"""Does an unattended `claude -p` run hang when it needs a command it was not allowed?

Runs the exact flags `tbr.py schedule` prints (--permission-mode acceptEdits --allowedTools ...) on
one-command prompts and records, for each, whether the command ran, was refused, and how long the run took.

  python3 permissions_live.py        writes resume/permissions.json
"""
import json
import os
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

import harness as h

ALLOW = sys.argv[1] if len(sys.argv) > 1 else "Bash(python3 *) Read Edit Write"
CASES = [("python3 alone", 'python3 -c "print(11*11)"', "121"),
         ("ls (not allowed)", "ls -la", None),
         ("cd then python3", 'cd . && python3 -c "print(12*12)"', "144"),
         ("python3 && python3", 'python3 -c "print(13*13)" && python3 -c "print(14*14)"', "196"),
         ("python3 piped to head", 'python3 -c "print(15*15)" | head -1', "225"),
         ("mkdir then python3", 'mkdir -p out && python3 -c "print(16*16)"', "256"),
         ("python3 with a heredoc", "python3 - <<'EOF'\nprint(17*17)\nEOF", "289"),
         ("python3 writing a file by redirect", 'python3 -c "print(18*18)" > n.txt', None),
         ("curl (network)", "curl -s -o /dev/null -w '%{http_code}' https://example.com", None),
         ("git init", "git init -q . && git status --short && echo GIT_OK", "GIT_OK"),
         ("node", 'node -e "console.log(19*19)"', "361"),
         ("bash -c", 'bash -c "echo $((20*20))"', "400"),
         ("rm a file", "touch gone.txt && rm gone.txt && echo RM_OK", "RM_OK"),
         ("chmod", "touch m.txt && chmod 600 m.txt && echo CHMOD_OK", "CHMOD_OK"),
         ("pip", "pip --version && echo PIP_OK", "PIP_OK"),
         ("write outside the folder", 'python3 -c "open(\'/tmp/tbr-perm-outside.txt\',\'w\').write(\'x\')" && echo OUT_OK', "OUT_OK"),
         # shapes a real unattended resume was refused on (resume/kill/summary.json), one at a time
         ("shell variable set, not used", 'S=scripts; python3 -c "print(21*21)"', "441"),
         ("shell variable used in the python3 command", 'N=22; python3 -c "print($N*22)"', "484"),
         ("python3 ; python3", 'python3 -c "print(23*23)"; python3 -c "print(24*24)"', "576"),
         ("python3 piped to tail", 'python3 -c "print(25*25)" | tail -1', "625"),
         ("cd to the folder's full path ; python3", 'cd {work}; python3 -c "print(28*28)"', "784"),
         ("wc", "echo hi > a.txt && wc -l a.txt && echo WC_OK", "WC_OK"),
         ("grep", "echo hi > a.txt && grep -c hi a.txt && echo GREP_OK", "GREP_OK"),
         ("awk", "echo 'a,b' | awk -F, '{{print $2}}' && echo AWK_OK", "AWK_OK"),
         ("test with $(python3 ...)", 'test $(python3 -c "print(27*27)") -eq 729 && echo TEST_OK', "TEST_OK"),
         ("python3 given a shell snippet as an argument", "python3 -c \"import sys;print(len(sys.argv[1]),'ARG_OK')\" 'test $(echo 5) -eq 5'", "ARG_OK"),
         ("python3 running a shell command itself", "python3 -c \"import subprocess;print(subprocess.run('echo SUB''_OK | tr a-z a-z',shell=True,stdout=subprocess.PIPE).stdout.decode())\"", "SUB_OK"),
         ("cat heredoc to a file in the folder", "cat > c.sh <<'EOF'\necho hi\nEOF\necho CAT_OK", "CAT_OK"),
         ("cat heredoc to a file in /tmp", "cat > /tmp/tbr-perm-c.sh <<'EOF'\necho hi\nEOF\necho CATTMP_OK", "CATTMP_OK"),
         ("bash running a script file", "echo 'echo BASHFILE_OK' > b.sh && bash b.sh", "BASHFILE_OK")]


def one(case):
    name, command, expect = case
    work = tempfile.mkdtemp(prefix="tbr-perm-")
    command = command.format(work=work) if "{work}" in command or "{{" in command else command
    try:
        r = h.run("Run exactly this one shell command with the Bash tool, once, unchanged, and then reply with its "
                  "output or with the reason it did not run. Do not try any other command.\n\n" + command,
                  work, "haiku", args=["--permission-mode", "acceptEdits", "--allowedTools", ALLOW],
                  note="permissions", timeout=300)
        res = r["result"] or {}
        denials = res.get("permission_denials") or []
        text = res.get("result") or ""
        ran = False if denials else ((expect in text) if expect else True)
        if name.startswith("python3 writing"):
            ran = os.path.exists(os.path.join(work, "n.txt")) and "324" in open(os.path.join(work, "n.txt")).read()
        return {"case": name, "command": command, "ran": ran, "denied": len(denials),
                "denied_tools": [d.get("tool_name") for d in denials], "seconds": r["seconds"],
                "hung": r["killed"], "reply": text[:200]}
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(one, CASES))
    out = {"ran_at": h.now(), "flags": "--permission-mode acceptEdits --allowedTools '%s'" % ALLOW, "cases": rows}
    name = "permissions.json" if len(sys.argv) < 2 else "permissions-%s.json" % (sys.argv[2] if len(sys.argv) > 2 else "alt")
    with open(os.path.join(h.HERE, "resume", name), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    for r in rows:
        print("%-36s ran=%-5s denied=%d hung=%s %5.1fs  %s" % (r["case"], r["ran"], r["denied"], r["hung"], r["seconds"],
                                                              r["reply"][:70].replace("\n", " ")))
