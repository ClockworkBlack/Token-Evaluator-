#!/usr/bin/env python3
"""Does the packaged skill work where the Claude apps run it?

In the Claude apps (chat on web, desktop and mobile) an uploaded skill runs in a code-execution sandbox: Python is
there, but there are no Claude Code logs, no `claude` command and, between conversations, no saved files. This
test installs dist/token-budget-runner.skill into an empty folder, with an empty home folder and a PATH holding
only Python, and runs what the skill tells Claude to run there. Every command must finish without a traceback, and
the figures must be what the inputs imply.

  python3 apps_sim.py            prints each step; writes apps_sim.json; exit 1 if any step fails
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.join(HERE, "..", "..", "dist", "token-budget-runner.skill")


def main():
    root = tempfile.mkdtemp(prefix="tbr-apps-")
    results = []
    try:
        with zipfile.ZipFile(PKG) as z:
            names = z.namelist()
            z.extractall(os.path.join(root, "skills"))
        skill = os.path.join(root, "skills", "token-budget-runner")
        S = os.path.join(skill, "scripts")
        home = os.path.join(root, "home")
        work = os.path.join(root, "work")
        os.makedirs(home)
        os.makedirs(work)
        pybin = os.path.dirname(sys.executable)
        env = {"HOME": home, "PATH": pybin, "LANG": "C.UTF-8"}

        def run(label, args, stdin=None, expect=(0,), want=(), cwd=work):
            r = subprocess.run([sys.executable] + args, input=stdin, cwd=cwd, env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600)
            out, err = r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")
            missing = [w for w in want if w not in out + err]
            good = r.returncode in expect and "Traceback" not in err and not missing
            results.append({"step": label, "exit": r.returncode, "passed": good, "missing": missing,
                            "output": (out + err).strip()[-600:]})
            print("%s  %s (exit %d)%s" % ("PASS" if good else "FAIL", label, r.returncode,
                                          "" if good else "\n    missing %s\n    %s" % (missing, (out + err)[-800:])))
            return out

        print("package: %d files: %s" % (len(names), ", ".join(sorted(names))))
        run("offline self-test", [os.path.join(S, "selftest.py")], want=("0 failed",))
        run("mode: first use asks, with the full explanation", [os.path.join(S, "tbr.py"), "mode"],
            want=("ASK the user", "Make It Go", "Interactive"))
        run("mode: saved as the default", [os.path.join(S, "tbr.py"), "mode", "interactive"], want=("Default mode is now",))
        run("mode: the default is used without asking", [os.path.join(S, "tbr.py"), "mode"], want=("DEFAULT interactive",))
        run("init without any Claude Code logs", [os.path.join(S, "tbr.py"), "init", "apps task"],
            stdin=b"Summarise the three attached reports.", want=("Mode: interactive",))
        run("estimate from text length (no logs)", [os.path.join(S, "tbr.py"), "estimate", "--turns", "4",
                                                    "--context-chars", "27800", "--output", "600"],
            want=("27,800 characters at 2.78", "10,000 tokens"))
        snap1 = json.dumps({"requests": 3, "tokens": {"input": 300, "cacheWrite": 9000, "cacheRead": 20000, "output": 900}})
        snap2 = json.dumps({"requests": 6, "tokens": {"input": 600, "cacheWrite": 12000, "cacheRead": 70000, "output": 1800}})
        run("estimate from two explain-usage snapshots", [os.path.join(S, "tbr.py"), "estimate", "--turns", "3",
                                                         "--usage", snap1, "--usage", snap2], want=("MEASURED from 2 usage snapshots",))
        run("gate with a given spend", [os.path.join(S, "tbr.py"), "gate", "--budget", "500k", "--spent", "120k",
                                        "--next", "60k", "--step", "1"], want=("GO",))
        run("check and log a step", [os.path.join(S, "tbr.py"), "check", "1", "--", sys.executable, "-c", "print('ok')"])
        run("log", [os.path.join(S, "tbr.py"), "log", "1", "done", "ESTIMATED 60k"])
        run("plan reading from Settings > Usage", [os.path.join(S, "evaluator.py"), "reading", "37", "--window",
                                                   "five_hour", "--platform", "claude.ai"], want=("37",))
        run("limits without logs reads the manual reading", [os.path.join(S, "token_counter.py"), "limits"],
            want=("37% used",))
        run("enter a calibrated figure by hand", [os.path.join(S, "evaluator.py"), "calibration", "add", "--window",
                                                  "five_hour", "--usd-per-point", "0.80", "--plan", "pro"],
            want=("five_hour $0.80",))
        run("the calibration model is built", [os.path.join(S, "evaluator.py"), "model"], want=("five_hour: one point = $0.80",))
        run("budget explained, with the calibrated point", [os.path.join(S, "tbr.py"), "budget"],
            want=("cap on how much of your plan", "Percent of your 5-hour limit", "at least $0.80"))
        run("custom budget in percent, converted to dollars", [os.path.join(S, "tbr.py"), "budget", "5%",
                                                               "--window", "five_hour"], want=("= $4.00 at list price",))
        run("gate with the task's budget (no --budget)", [os.path.join(S, "tbr.py"), "gate", "--spent", "2", "--next", "1"],
            want=("GO",))
        run("gate a plan-percent budget in dollars", [os.path.join(S, "tbr.py"), "gate", "--unit", "points", "--window",
                                                      "five_hour", "--budget", "10", "--spent", "2", "--next", "1.5"],
            want=("budget 10 points = $8.00", "GO"))
        run("characters per token, built in where no logs exist", [os.path.join(S, "token_counter.py"), "textrate"],
            want=("2.78", "built in"))
        run("platforms", [os.path.join(S, "evaluator.py"), "platforms"], want=("Claude apps",))
        run("account without Claude Code", [os.path.join(S, "evaluator.py"), "account", "--plan", "pro"],
            want=("Plan label        pro",))
        run("sessions without logs", [os.path.join(S, "evaluator.py"), "sessions"])
        run("report", [os.path.join(S, "tbr.py"), "report", "--verdict", "accepted"], want=("REPORT",))
        run("complete in interactive mode asks for the report", [os.path.join(S, "tbr.py"), "complete", "--force"],
            want=("mandatory",))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    passed = sum(r["passed"] for r in results)
    with open(os.path.join(HERE, "apps_sim.json"), "w", encoding="utf-8") as f:
        json.dump({"steps": len(results), "passed": passed, "python": sys.version.split()[0], "results": results}, f, indent=1)
    print("%d of %d steps passed" % (passed, len(results)))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
