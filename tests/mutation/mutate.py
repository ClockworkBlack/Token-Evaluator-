#!/usr/bin/env python3
"""Does the self-test notice a broken script? Plant one bug at a time in a copy and run it.

Each entry replaces one piece of source text with a wrong one. A mutation is caught when selftest.py then
reports at least one failing check. Any mutation that is not caught is a hole in the self-test.

  python3 mutate.py        writes results.json; exit 1 if a mutation survives or a pattern no longer matches
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "..", "skill", "token-budget-runner", "scripts")

MUTATIONS = [
    ("cache reads on Sonnet weighted 0.1 instead of 0.05", "token_counter.py",
     '("claude-sonnet-5-5", 0.05, 2.0)', '("claude-sonnet-5-5", 0.1, 2.0)'),
    ("Fable priced at $4 instead of $8 per million", "token_counter.py",
     '("claude-fable-5-2", 0.025, 8.0)', '("claude-fable-5-2", 0.025, 4.0)'),
    ("output weighted 4 instead of 5", "token_counter.py",
     "rate(model)[0] * cr + 5.0 * out", "rate(model)[0] * cr + 4.0 * out"),
    ("a fork's copied rows credited to the fork", "token_counter.py",
     'session = (d.get("requestSessionId") or d.get("sessionId")', 'session = (d.get("sessionId") or d.get("requestSessionId")'),
    ("streaming duplicates added up instead of merged", "token_counter.py",
     'old["v"] = [max(a, b) for a, b in zip(old["v"], v)]', 'old["v"] = [a + b for a, b in zip(old["v"], v)]'),
    ("unlogged requests never added from Claude Code's totals", "token_counter.py",
     '        if g["cum"] is None:\n            continue', '        if True:\n            continue'),
    ("probe records the fraction, not the percent", "token_counter.py",
     'round(float(w["utilization"]) * 100.0, 4)', 'round(float(w["utilization"]), 4)'),
    ("gate ignores the reserve", "tbr.py",
     'word = "GO" if need <= limit else "STOP"', 'word = "GO" if need <= budget else "STOP"'),
    ("estimate drops the growth term's +1", "tbr.py",
     "ctx = t * context + growth * t * (t + 1) / 2.0", "ctx = t * context + growth * t * t / 2.0"),
    ("measured gate uses the flat 0.1 read weight", "tbr.py",
     'read_weight=stats.get("read_weight", 0.1))', "read_weight=0.1)"),
    ("verify accepts a changed file", "tbr.py",
     "        elif sha256(path) != m.group(1):", "        elif False:"),
    ("complete does not look at the plan", "tbr.py",
     "    if left and not a.force:", "    if False:"),
    ("seal does not check which steps the handoff calls done", "tbr.py",
     'done = step_mentions(section_text(found, "Done"))', 'done = set(st["n"] for st in steps)'),
    ("status never lists files an interrupted step left behind", "tbr.py",
     "    since = last_mark(root)\n    if since is None:", "    since = None\n    if since is None:"),
    ("scheduled prompt loses the rules for an unattended run", "tbr.py",
     'prompt = resume_prompt(root) + (UNATTENDED if a.tool == "claude" else "")', "prompt = resume_prompt(root)"),
    ("schedule never says the window is far from used up", "tbr.py",
     'float(pick["used_pct"] or 0) < 90:', 'float(pick["used_pct"] or 0) < 0:'),
    ("status line does not record effort", "statusline_logger.py",
     '"effort": get(data, "effort", "level"),', '"effort": None,'),
]


def main():
    out, bad = [], 0
    for name, fname, old, new in MUTATIONS:
        work = tempfile.mkdtemp(prefix="tbr-mut-")
        try:
            dst = os.path.join(work, "scripts")
            shutil.copytree(SRC, dst, ignore=shutil.ignore_patterns("__pycache__"))
            path = os.path.join(dst, fname)
            text = open(path, encoding="utf-8").read()
            if text.count(old) != 1:
                out.append({"mutation": name, "file": fname, "error": "pattern found %d times" % text.count(old)})
                bad += 1
                print("PATTERN  %-62s found %d times in %s" % (name, text.count(old), fname))
                continue
            with open(path, "w", encoding="utf-8") as f:
                f.write(text.replace(old, new))
            r = subprocess.run([sys.executable, os.path.join(dst, "selftest.py")], stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, cwd=work)
            log = r.stdout.decode("utf-8", "replace")
            m = re.search(r"(\d+) checks, (\d+) passed, (\d+) failed", log)
            failed = int(m.group(3)) if m else None
            names = [x[6:].split("  ->")[0].strip()[:90] for x in log.splitlines() if x.startswith("FAIL")]
            caught = bool(failed) or (m is None and r.returncode != 0)
            bad += 0 if caught else 1
            out.append({"mutation": name, "file": fname, "caught": caught, "failing_checks": failed,
                        "crashed": m is None, "first_failing_checks": names[:3]})
            print("%-8s %-62s %s failing" % ("caught" if caught else "MISSED", name, failed if m else "crash"))
        finally:
            shutil.rmtree(work, ignore_errors=True)
    with open(os.path.join(HERE, "results.json"), "w", encoding="utf-8") as f:
        json.dump({"mutations": len(MUTATIONS), "caught": len(MUTATIONS) - bad, "results": out}, f, indent=1)
    print("%d of %d planted bugs caught" % (len(MUTATIONS) - bad, len(MUTATIONS)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
