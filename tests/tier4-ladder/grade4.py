#!/usr/bin/env python3
"""Grader for the tier4 ladder suite. Python 3.8+, standard library only.

  python3 grade4.py <folder>      folder holds meta.json ({"rep": R, "ids": [...]}) and replies/<id>.txt

Line 1: `<folder> k/n  trace-L1 ok  trace-L2 FAIL ...`; line 2: `TASKS {...}` (1.0 or 0.0 per task); line 3: `SCORE k/n`;
then one line per failed task with the reason (never an expected value). A task with no reply file is `not attempted`.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def main(argv):
    folder = argv[1] if len(argv) > 1 else "."
    name = re.sub(r"\s+", "_", os.path.basename(os.path.normpath(folder)) or "run")
    ids, rep, results, reasons = [], "1", {}, {}
    try:
        import ladder
        try:
            with open(os.path.join(folder, "meta.json"), encoding="utf-8") as f:
                meta = json.load(f)
            rep = str(meta.get("rep", "1"))
            ids = [t for t in meta.get("ids", []) if isinstance(t, str)]
        except (OSError, ValueError, AttributeError):
            m = re.search(r"-(\d+)$", name)
            rep = m.group(1) if m else "1"
        if not ids:
            ids = [ladder.task_id(f, lv) for f in ladder.available() for lv in range(1, ladder.LEVELS + 1)]
        for tid in ids:
            try:
                fam, lv = ladder.parse_id(tid)
                path = os.path.join(folder, "replies", tid + ".txt")
                if not os.path.isfile(path):
                    results[tid], reasons[tid] = 0.0, "not attempted"
                    continue
                with open(path, encoding="utf-8", errors="replace") as f:
                    reply = f.read(ladder.MAX_REPLY * 4)
                ok, why = ladder.grade_reply(fam, lv, rep, reply)
            except Exception as e:  # one bad task never stops the rest
                ok, why = False, "grading error: %s" % type(e).__name__
            results[tid] = 1.0 if ok else 0.0
            if not ok:
                reasons[tid] = why
    except Exception as e:
        results = dict((t, 0.0) for t in ids)
        reasons = {"suite": "grader could not start: %s" % type(e).__name__}
    k, n = int(sum(results.values())), len(ids)
    print("%s %d/%d  %s" % (name, k, n, "  ".join("%s %s" % (t, "ok" if results.get(t) == 1.0 else "FAIL") for t in ids)))
    print("TASKS " + json.dumps(dict((t, results.get(t, 0.0)) for t in ids), sort_keys=True))
    print("SCORE %d/%d" % (k, n))
    for t in sorted(reasons):
        print("%s: %s" % (t, reasons[t]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
