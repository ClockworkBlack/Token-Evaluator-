#!/usr/bin/env python3
"""Grader for the tool suite with certificate ladders (tier4tools). Python 3.8+, standard library only.

  python3 grade4t.py <work folder> [--manifest PATH]

24 tasks P1-L1 .. P4-L6. Task PN-LK passes when the work folder's `pN/levelK.json` is byte-identical to the level
file recorded at build time (sha256 in manifest.json next to this file; a changed or missing level file fails the
task) and `pN/solution_levelK.json` is accepted by the family's verify(). There is no hidden material: the planted
solutions are never stored, only certificates are checked. The model's code is never run here.

Line 1: `<folder> k/n  P1-L1 ok  P1-L2 FAIL ...`; line 2: `TASKS {...}` (1.0 or 0.0 per task); line 3: `SCORE k/n`;
then one line per failed task with the reason (never a solution). A missing, oversized (> 1 MB), non-JSON or
wrongly typed solution fails its task without a traceback. --manifest is for build4t.py selfcheck only.
"""
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

FAMILIES = 4
LEVELS = 6
MAX_BYTES = 1000000          # solution files: same limit as the harness's copy of the work folder
MAX_LEVEL_BYTES = 4000000    # a level file larger than this cannot match the manifest; do not read it
IDS = ["P%d-L%d" % (f, lv) for f in range(1, FAMILIES + 1) for lv in range(1, LEVELS + 1)]


def task_paths(tid):
    """'P2-L5' -> ('p2/level5.json', 'p2/solution_level5.json')."""
    m = re.match(r"^P(\d+)-L(\d+)$", tid)
    d, lv = "p" + m.group(1), m.group(2)
    return "%s/level%s.json" % (d, lv), "%s/solution_level%s.json" % (d, lv)


def load_manifest(path):
    with open(path, encoding="utf-8") as f:
        man = json.load(f)
    files = man["files"]
    if not isinstance(files, dict):
        raise ValueError("manifest files")
    return man


def _read_limited(path, limit):
    """Bytes of a regular file of at most limit bytes; None when missing or not a regular file; False when too big."""
    if os.path.islink(path) or not os.path.isfile(path):
        return None
    try:
        if os.path.getsize(path) > limit:
            return False
        with open(path, "rb") as f:
            data = f.read(limit + 1)
    except OSError:
        return None
    return False if len(data) > limit else data


def _one_line(s, n=200):
    s = re.sub(r"\s+", " ", str(s)).strip()
    return s[:n]


def grade_task(folder, tid, fam, man):
    """(ok, reason) for one task. Never raises for anything found in the work folder."""
    level_rel, sol_rel = task_paths(tid)
    want = man["files"].get(level_rel)
    if not isinstance(want, str):
        return False, "suite manifest has no %s" % level_rel
    data = _read_limited(os.path.join(folder, *level_rel.split("/")), MAX_LEVEL_BYTES)
    if data is None:
        return False, "level file %s is missing" % level_rel
    if data is False or hashlib.sha256(data).hexdigest() != want:
        return False, "level file %s was changed" % level_rel
    sol_path = os.path.join(folder, *sol_rel.split("/"))
    raw = _read_limited(sol_path, MAX_BYTES)
    if raw is None:
        return False, "no solution file %s" % sol_rel
    if raw is False:
        return False, "%s is over 1 MB" % sol_rel
    try:
        sol = json.loads(raw.decode("utf-8"))
    except Exception:  # bad UTF-8, bad JSON, too deep, too long an integer
        return False, "%s is not valid JSON" % sol_rel
    try:
        inst = json.loads(data.decode("utf-8"))
        res = fam.verify(inst, sol)
        ok, detail = res[0], res[1]
    except Exception as e:  # verify() must not raise; if it does, the task fails
        return False, "%s rejected (checker error %s)" % (sol_rel, type(e).__name__)
    if ok is True:
        return True, ""
    return False, "%s rejected: %s" % (sol_rel, _one_line(detail))


def grade(folder, manifest_path=None):
    """(results {id: 1.0|0.0}, reasons {key: text}) for a work folder."""
    results = dict((t, 0.0) for t in IDS)
    reasons = {}
    try:
        man = load_manifest(manifest_path or os.path.join(HERE, "manifest.json"))
        import fams
        mods = fams.load()
        by_dir = dict((m.DIR, m) for m in mods)
    except Exception as e:
        reasons["suite"] = "grader could not start: %s" % type(e).__name__
        return results, reasons
    for tid in IDS:
        d = "p" + tid[1:tid.index("-")]
        fam = by_dir.get(d)
        try:
            if fam is None:
                ok, why = False, "no family module for %s" % d
            else:
                ok, why = grade_task(folder, tid, fam, man)
        except Exception as e:  # one bad task never stops the rest
            ok, why = False, "grading error: %s" % type(e).__name__
        results[tid] = 1.0 if ok else 0.0
        if not ok:
            reasons[tid] = why
    return results, reasons


def main(argv):
    args = list(argv[1:])
    manifest_path = None
    if "--manifest" in args:
        i = args.index("--manifest")
        manifest_path = args[i + 1] if i + 1 < len(args) else None
        del args[i:i + 2]
    if len(args) != 1:
        print("usage: grade4t.py <folder> [--manifest PATH]")
        return 2
    folder = args[0]
    name = re.sub(r"\s+", "_", os.path.basename(os.path.normpath(folder)) or "run")
    results, reasons = grade(folder, manifest_path)
    k, n = int(sum(results.values())), len(IDS)
    print("%s %d/%d  %s" % (name, k, n, "  ".join("%s %s" % (t, "ok" if results[t] == 1.0 else "FAIL") for t in IDS)))
    print("TASKS " + json.dumps(results, sort_keys=True))
    print("SCORE %d/%d" % (k, n))
    for key in IDS + ["suite"]:
        if key in reasons:
            print("%s: %s" % (key, reasons[key]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
