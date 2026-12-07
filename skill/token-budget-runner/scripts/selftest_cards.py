#!/usr/bin/env python3
"""Every question the skill asks is a card: each topic of `tbr.py cards` is a well-formed card, and no document or script
message tells the model to ask the user something without saying it is a card."""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
TBR = os.path.join(HERE, "tbr.py")
RES = []


def check(name, ok, detail=""):
    RES.append(bool(ok))
    print("%s  %s" % ("ok  " if ok else "FAIL", name) + ("" if ok else "  -> " + str(detail)[:400]))


def tbr(*args):
    p = subprocess.run([sys.executable, TBR] + list(args), capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return p.returncode, p.stdout + p.stderr


def main():
    rc, out = tbr("cards")
    topics = [t.strip() for t in out.split(":", 1)[1].split("\n")[0].split(",")] if ":" in out else []
    check("tbr.py cards lists the topics", rc == 0 and {"reading", "import", "scope", "verdict", "chart", "switch", "plan", "keep"} <= set(topics), out)
    for t in topics:
        rc, out = tbr("cards", t, "--json")
        try:
            c = json.loads(out)["ask"][0]
        except (ValueError, KeyError, IndexError):
            check("cards %s is JSON with one card" % t, False, out)
            continue
        opts = c["options"]
        check("cards %s: a question, a short header, 2 to 4 options" % t,
              c["question"].endswith("?") and 0 < len(c["header"]) <= 13 and 2 <= len(opts) <= 4, c)
        check("cards %s: every option has a label and a description" % t, all(o["label"] and o["description"] for o in opts), c)
        check("cards %s: the first option is the recommended one (or the card says which)" % t,
              "Recommended" in opts[0]["label"] or t in ("plan", "keep"), c)
    rc, out = tbr("cards", "nonsense")
    check("an unknown topic is refused and lists the topics", rc != 0 and "Topics" in out, out)

    # document lint: an instruction to ask the user must say it is a card (or a hook-printed card list)
    bad = []
    pat = re.compile(r"\b(ask the user|ask for a|ask for `|ask which|ask a short|Ask the user)\b", re.I)
    files = [os.path.join(SKILL, "SKILL.md")] + [os.path.join(SKILL, "references", f) for f in sorted(os.listdir(os.path.join(SKILL, "references")))
                                                  if f.endswith(".md")]
    for fp in files:
        for i, line in enumerate(open(fp, encoding="utf-8"), 1):
            if pat.search(line) and not re.search(r"do not ask|never ask|asks nothing|ask nothing", line, re.I) \
                    and "card" not in line.lower() and "numbered list" not in line.lower():
                bad.append("%s:%d: %s" % (os.path.basename(fp), i, line.strip()[:120]))
    check("every 'ask the user' in the docs says it is a card", not bad, "\n".join(bad))
    n, ok = len(RES), sum(RES)
    print("selftest_cards: %d passed, %d failed" % (ok, n - ok))
    return 0 if ok == n else 1


if __name__ == "__main__":
    sys.exit(main())
