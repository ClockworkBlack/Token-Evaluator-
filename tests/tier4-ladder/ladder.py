#!/usr/bin/env python3
"""tier4 ladder suite: registry, instance cache and command line. Python 3.8+, standard library only.

  ladder.py tasks --rep R [--families a,b] [--levels 1-8]     JSON list of tasks (id, family, level, rep, kind, prompt)
                                                              (and fam_level, segment, epoch)
  ladder.py grade-one --id trace-L3 --rep R --reply FILE      PASS or FAIL <reason>; exit 0 or 1
  ladder.py grade-one ... --json                               one JSON line: score_reply() (score, sub-answers); exit 0 or 1
  ladder.py reference --rep R --out DIR [--wrong N]           meta.json and replies/<id>.txt (reference, or the N-th wrong answer)
  ladder.py show --family F --level L [--rep R] [--answer]    one prompt (with --answer: a correct answer instead)
  ladder.py selfcheck [--family F] [--levels 1-4] [--seeds 1-2]   (ladder levels; OFFSET maps them to family levels)
  ladder.py manifest --write | --check                        sha256 of every default prompt and key
  ladder.py horizon RUNDIR                                    passes per level and the horizon, from runs.jsonl

One model call per task. An instance is a pure function of (EPOCH in rng.py, family, level, rep): every model gets the same
instances, and a new EPOCH gives a fresh suite. Keys are never printed by `tasks` or `show` (only `--answer`, for checking).
"""
import argparse
import hashlib
import importlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import rng  # noqa: E402

FAMILIES = ["trace", "count", "slide", "order", "logic", "induce", "join", "spec", "unlock", "game",
            "count2", "logic2", "spec2"]
# Re-base (step 6, BUILD-SPEC section 7.2), by size only: ladder level L is family level L + OFFSET[family]. The family
# modules keep their own level tables (see each docstring); the offsets come from the MEASURED Haiku 5.5 low probe of
# 2026-12-10 (work/hardest-evals/probes/p1*), chosen so that Haiku low breaks near ladder level 3 to 5 where the family
# can be generated that large. Instances are a function of the FAMILY level, so ladder level L reuses the verified
# instance of family level L + OFFSET.
OFFSET = {"trace": 2, "count": 4, "slide": 3, "order": 4, "logic": 7, "induce": 18, "join": 2, "spec": 4,
          "unlock": 1, "game": 6, "count2": 5, "logic2": 4, "spec2": 12}
# 2026-12-11: INDUCE moved from offset 3 (first regime, family levels 4-11: Haiku 5.5 low passed all eight) to offset 18
# (second regime with 20 more operations, family levels 19-26 = 4 to 7 steps; MEASURED calibration, probes/
# cal-induce2-haiku-low: Haiku low passes family 12-21, 1 of 2 at 22, fails 23 and 24). UNLOCK and GAME are new
# (calibrations cal-unlock-haiku-low and cal-game-haiku-low: Haiku low breaks at UNLOCK family 5 and near GAME family 12).
# 2026-12-14 (work/eval-expansion/design/EXPANSION-SPEC.md 8.3): COUNT2, LOGIC2 and SPEC2 added at offset 0 until their
# step-6 calibration sets it.
# 2026-12-15 (step 6, EXPANSION-SPEC 9: OFFSET = max(0, h - 3), h = Haiku 5.5 low's last family level of the first unbroken
# run of passes, 1 of 2 tries; MEASURED, work/eval-expansion/probes/cal-*-haiku-low*): COUNT2 h = 8 -> 5 (family 6-17);
# LOGIC2 h = 7 -> 4 (family 5-16, the table's top; its L7-L8 misses were 1,200 s timeouts); SPEC2 h = 15 -> 12
# (family 13-24; ladder levels 9-12 = family 21-24 are left out of the manifest for every setting, see MANIFEST_TOP). UNLOCK and GAME ladder levels 9-12 are the X segment (EXPANSION-SPEC 6): ladder level L >= 9
# is family level XBASE + L - 9 (UNLOCK 21-24, GAME 31-34), not L + OFFSET; their old extension levels (UNLOCK family 10,
# GAME family 15-18) are no longer reached. Ladder levels 1-8 of every family map as before.
XBASE = {"unlock": 21, "game": 31}
XFIRST = 9   # the first ladder level of an X segment
LEVELS = 8   # default levels per family (generators accept any level >= 1)
# Manifest coverage per family (ladder levels 1..MANIFEST_TOP), as additions to the LEVELS default of every other family.
MANIFEST_TOP = {"count2": 12, "logic2": 12, "spec2": 8, "unlock": 12, "game": 12}
# SPEC2 stops at ladder level 8 (family 20, prompt 185k characters MEASURED): family 21-24 grow x1.35 a level to about
# 250k-610k characters (ESTIMATED), at or past a 200k-token window at 2.2 characters a token. A size cap, the same for all.
REPS = 3     # default reps frozen in the manifest
MAX_REPLY = 2000000

HEADER = ("You have no tools in this conversation and cannot run code: work everything out yourself, as carefully as "
          "the task needs.\nA script grades the reply. It reads only the LAST line that starts with `ANSWER:` (for a "
          "coding task: the last ```python block instead). Everything else is ignored, and an answer in any other "
          "place or form counts as wrong.\n\n# Task\n\n")

_mods = {}
_mem = {}


def available():
    return [f for f in FAMILIES if os.path.exists(os.path.join(HERE, "fam_%s.py" % f))]


def family(name):
    if name not in _mods:
        if name not in available():
            raise KeyError("no such family: %s" % name)
        _mods[name] = importlib.import_module("fam_" + name)
    return _mods[name]


def fam_level(fam, level):
    """The family's own level for ladder level `level` (an X level of UNLOCK or GAME: XBASE + level - 9)."""
    if fam in XBASE and int(level) >= XFIRST:
        return XBASE[fam] + int(level) - XFIRST
    return int(level) + OFFSET.get(fam, 0)


def segment(fam, level):
    """'x' for the X segment of UNLOCK and GAME (ladder level 9 and up), else 'base'."""
    return "x" if fam in XBASE and int(level) >= XFIRST else "base"


def manifest_top(fam):
    return max(LEVELS, MANIFEST_TOP.get(fam, LEVELS))


def task_id(fam, level):
    return "%s-L%d" % (fam, int(level))


def parse_id(tid):
    m = re.match(r"^([a-z][a-z0-9]*)-L(\d+)$", tid or "")
    if not m or m.group(1) not in FAMILIES:
        raise ValueError("bad task id: %r" % (tid,))
    return m.group(1), int(m.group(2))


def parse_range(text, default):
    """'1-8', '3', '1,2,5' or '1-3,6' -> sorted list of ints."""
    if not text:
        return list(default)
    out = set()
    for part in str(text).split(","):
        part = part.strip()
        if not part:
            continue
        a, _, b = part.partition("-")
        lo, hi = int(a), int(b or a)
        out.update(range(lo, hi + 1))
    return sorted(x for x in out if x >= 1)


def _source_tag(name):
    h = hashlib.sha256()
    for f in ("rng.py", "fam_%s.py" % name):
        with open(os.path.join(HERE, f), "rb") as fh:
            h.update(fh.read())
    return h.hexdigest()[:12]


def cache_dir():
    base = os.environ.get("TIER4_CACHE")
    if not base:
        home = os.environ.get("TBR_HOME") or os.path.join(
            os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude"), "token-budget-runner")
        base = os.path.join(home, "cache", "tier4")
    return os.path.join(base, rng.EPOCH)


def instance(fam, level, rep, fresh=False):
    """{'prompt', 'key', 'meta'} for one task. Cached in memory and on disk (the file name carries a hash of the
    generator source, so an edited family is never served from an old file). Always JSON-round-tripped."""
    k = (fam, int(level), str(rep))
    if not fresh and k in _mem:
        return _mem[k]
    path = None
    if not fresh:
        try:
            path = os.path.join(cache_dir(), "%s-L%d-r%s-%s.json" % (fam, fam_level(fam, level), rep, _source_tag(fam)))
            with open(path, encoding="utf-8") as f:
                inst = json.load(f)
            if set(inst) >= {"prompt", "key", "meta"}:
                _mem[k] = inst
                return inst
        except (OSError, ValueError):
            pass
    inst = json.loads(json.dumps(family(fam).generate(fam_level(fam, level), rep)))
    if not fresh:
        _mem[k] = inst
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = "%s.%d.tmp" % (path, os.getpid())
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(inst, f)
            os.replace(tmp, path)
        except OSError:
            pass
    return inst


def full_prompt(fam, level, rep):
    return HEADER + instance(fam, level, rep)["prompt"].rstrip("\n") + "\n"


_ANSWER_RE = re.compile(r"^[ \t>*`_~#-]*ANSWER[ \t]*:[ \t]*(.*?)[ \t]*$", re.M)
_CODE_RE = re.compile(r"```(?:python|py)?[ \t]*\n(.*?)```", re.S)


def extract(kind, reply):
    """The graded part of a reply: the last ANSWER: line, or the last python block that defines a function."""
    reply = reply or ""
    if len(reply) > MAX_REPLY:
        reply = reply[-MAX_REPLY:]
    if kind == "code":
        blocks = _CODE_RE.findall(reply)
        good = [b for b in blocks if "def " in b]
        return good[-1] if good else None
    found = _ANSWER_RE.findall(reply)
    if not found:
        return None
    ans = found[-1].strip()
    while len(ans) >= 2 and ans[0] in "`*" and ans[-1] == ans[0]:
        ans = ans[1:-1].strip()
    return ans.rstrip("`*").strip()


def grade_reply(fam, level, rep, reply):
    """(passed, reason). Never raises; the reason never holds an expected value."""
    try:
        mod = family(fam)
        ans = extract(mod.ANSWER_KIND, reply)
        if ans is None:
            return False, ("no python block with a function" if mod.ANSWER_KIND == "code" else "no ANSWER line")
        ok, detail = mod.check(instance(fam, level, rep)["key"], ans)
        return bool(ok), str(detail)[:200]
    except Exception as e:
        return False, "grading error: %s" % type(e).__name__


SCORE_FIELDS = ("sub", "parsed", "wrong_kind", "num", "diag")
CLOSE_REL = 1e-3   # EXPANSION-SPEC 8.2: a numeric sub-answer is `close` when rel_err <= 1e-3


def _plain(x, depth=0):
    """x as plain JSON data (dicts with str keys, lists, str, int, float, bool, None); anything else becomes its str."""
    if depth > 8:
        return None
    if x is None or isinstance(x, (bool, str)):
        return x
    if isinstance(x, int):
        return int(x)
    if isinstance(x, float):
        return x if x == x and x not in (float("inf"), float("-inf")) else None
    if isinstance(x, dict):
        return dict((str(k), _plain(v, depth + 1)) for k, v in x.items())
    if isinstance(x, (list, tuple)):
        return [_plain(v, depth + 1) for v in x]
    return str(x)


def score_reply(fam, level, rep, reply):
    """The graded reply as a dict (EXPANSION-SPEC 8.1-8.3). Never raises; never holds an expected value.

    Keys: id, family, level, fam_level, segment, rep, passed (right == Q), reason, score (right / Q, 4 decimals), sub_right,
    sub_total (Q), sub, parsed, wrong_kind, num, diag, readable (an ANSWER line or a code block was found), graded_by
    ('score': the family's score(); 'check': a family without score(), right = 1 if check() passes, Q = 1; 'error').
    A reply with no ANSWER line (code: no python block with a function) is right 0 with wrong_kind 'unreadable'; Q then
    comes from the family's score() on an empty answer."""
    out = {"id": None, "family": fam, "level": None, "fam_level": None, "segment": None, "rep": str(rep),
           "passed": False, "reason": "", "score": 0.0, "sub_right": 0, "sub_total": 1, "sub": [0], "parsed": [],
           "wrong_kind": None, "num": [], "diag": {}, "readable": False, "graded_by": "error"}
    try:
        lv = int(level)
        out.update({"id": task_id(fam, lv), "level": lv, "fam_level": fam_level(fam, lv), "segment": segment(fam, lv)})
        mod = family(fam)
        key = instance(fam, lv, rep)["key"]
        ans = extract(mod.ANSWER_KIND, reply)
        out["readable"] = ans is not None
        scorer = getattr(mod, "score", None)
        if callable(scorer):
            right, q, detail = scorer(key, "" if ans is None else ans)
            right, q = int(right), int(q)
            if q < 1 or not 0 <= right <= q:
                raise ValueError("score() out of range")
            detail = detail if isinstance(detail, dict) else {}
            out["graded_by"] = "score"
            for f in SCORE_FIELDS:
                if f in detail:
                    out[f] = _plain(detail[f])
            if ans is None:
                right = 0
                out["sub"] = [0] * q if isinstance(out["sub"], list) and len(out["sub"]) == q else out["sub"]
                out["wrong_kind"] = "unreadable"
        else:
            if ans is None:
                right, q = 0, 1
                out["wrong_kind"] = "unreadable"
            else:
                ok, detail = mod.check(key, ans)
                right, q = (1 if ok else 0), 1
                out["reason"] = str(detail)[:200] if not ok else ""
                out["wrong_kind"] = None if ok else "check-failed"
            out["sub"] = [right]
            out["graded_by"] = "check"
        if right == q:
            out["wrong_kind"] = None
        elif out["wrong_kind"] is None:
            out["wrong_kind"] = "wrong"
        nums = []
        for d in out["num"] if isinstance(out["num"], list) else []:
            if isinstance(d, dict) and isinstance(d.get("rel_err"), (int, float)) and "close" not in d:
                d = dict(d, close=bool(d["rel_err"] <= CLOSE_REL))
            nums.append(d)
        out["num"] = nums
        out.update({"passed": right == q, "sub_right": right, "sub_total": q, "score": round(right / float(q), 4)})
        if not out["passed"] and not out["reason"]:
            out["reason"] = ("no python block with a function" if mod.ANSWER_KIND == "code" else "no ANSWER line") \
                if ans is None else "%d/%d sub-answers right (%s)" % (right, q, out["wrong_kind"])
    except Exception as e:
        out.update({"passed": False, "score": 0.0, "sub_right": 0, "graded_by": "error", "wrong_kind": "grading-error",
                    "reason": "grading error: %s" % type(e).__name__})
    return out


def work_of(fam, level, rep):
    """The family's work(key) for one instance, or None when the family has no work()."""
    fn = getattr(family(fam), "work", None)
    return int(fn(instance(fam, level, rep)["key"])) if callable(fn) else None


def reply_text(fam, answer):
    """Wrap an answer the way a model would give it."""
    if family(fam).ANSWER_KIND == "code":
        return "```python\n%s\n```\n" % answer.rstrip("\n")
    return "Working omitted.\n\nANSWER: %s\n" % answer


def task_list(rep, fams=None, levels=None):
    fams = [f for f in (fams or available()) if f in available()]
    return [{"id": task_id(f, lv), "family": f, "level": lv, "rep": rep, "kind": family(f).ANSWER_KIND,
             "prompt": full_prompt(f, lv, rep), "fam_level": fam_level(f, lv), "segment": segment(f, lv), "epoch": rng.EPOCH}
            for f in fams for lv in (levels or range(1, LEVELS + 1))]


# ---------------------------------------------------------------- manifest
def manifest_items(fresh=True):
    items = {}
    for f in available():
        for lv in range(1, manifest_top(f) + 1):
            for rep in range(1, REPS + 1):
                inst = instance(f, lv, rep, fresh=fresh)
                items["%s-r%d" % (task_id(f, lv), rep)] = [
                    hashlib.sha256(inst["prompt"].encode("utf-8")).hexdigest(),
                    hashlib.sha256(json.dumps(inst["key"], sort_keys=True).encode("utf-8")).hexdigest(),
                    len(inst["prompt"])]
    return {"epoch": rng.EPOCH, "levels": LEVELS, "reps": REPS, "families": available(), "items": items}


def manifest_path():
    return os.path.join(HERE, "manifest.json")


# ---------------------------------------------------------------- horizon
def horizon_of(per_level):
    """per_level: {level: (passed, attempts)}. Highest L with at least half passed at every level 1..L (0 if none)."""
    h = 0
    for lv in sorted(per_level):
        k, n = per_level[lv]
        if lv != h + 1 or n == 0 or 2 * k < n:
            break
        h = lv
    return h


def horizon_rows(records):
    """[(model, effort, family, {level: (k, n)}, horizon)] from runs.jsonl records of a ladder suite (last record per key wins)."""
    last = {}
    for r in records:
        if r.get("tasks") and not r.get("error"):
            last[(r.get("suite"), r.get("model"), r.get("effort"), r.get("rep"))] = r
    table = {}
    for (suite, model, effort, _rep), r in last.items():
        for tid, score in r["tasks"].items():
            try:
                fam, lv = parse_id(tid)
            except ValueError:
                continue
            k, n = table.setdefault((model, effort, fam), {}).get(lv, (0, 0))
            table[(model, effort, fam)][lv] = (k + (1 if score == 1.0 else 0), n + 1)
    return [(m, e, f, lv, horizon_of(lv)) for (m, e, f), lv in sorted(table.items())]


def print_horizon(records):
    rows = horizon_rows(records)
    if not rows:
        print("No ladder results found.")
        return
    cur = None
    for model, effort, fam, per, h in rows:
        if (model, effort) != cur:
            cur = (model, effort)
            tot = [per2 for (m2, e2, _f, per2, _h) in rows if (m2, e2) == cur]
            k = sum(v[0] for p in tot for v in p.values())
            n = sum(v[1] for p in tot for v in p.values())
            hs = [h2 for (m2, e2, _f, _p, h2) in rows if (m2, e2) == cur]
            print("\n%s %s: %d/%d tasks passed, mean horizon %.2f" % (model, effort, k, n, sum(hs) / float(len(hs))))
        cells = " ".join("%d/%d" % per[lv] for lv in sorted(per))
        print("  %-7s L1..L%d  %s   horizon L%d" % (fam, max(per), cells, h))


# ---------------------------------------------------------------- command line
def main(argv=None):
    p = argparse.ArgumentParser(description="tier4 ladder suite")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("tasks")
    s.add_argument("--rep", default="1"), s.add_argument("--families"), s.add_argument("--levels")
    s = sub.add_parser("grade-one")
    s.add_argument("--id", required=True), s.add_argument("--rep", default="1"), s.add_argument("--reply", required=True)
    s.add_argument("--json", action="store_true", help="print score_reply() as one JSON line")
    s = sub.add_parser("reference")
    s.add_argument("--rep", default="1"), s.add_argument("--out", required=True)
    s.add_argument("--wrong", type=int), s.add_argument("--families"), s.add_argument("--levels")
    s = sub.add_parser("show")
    s.add_argument("--family", required=True), s.add_argument("--level", type=int, required=True)
    s.add_argument("--rep", default="1"), s.add_argument("--answer", action="store_true")
    s = sub.add_parser("selfcheck")
    s.add_argument("--family"), s.add_argument("--levels", default="1-4"), s.add_argument("--seeds", default="1-2")
    s = sub.add_parser("manifest")
    s.add_argument("--write", action="store_true"), s.add_argument("--check", action="store_true")
    s = sub.add_parser("horizon")
    s.add_argument("dir")
    a = p.parse_args(argv)

    def fams_of(text):
        return [x.strip() for x in text.split(",") if x.strip()] if text else None

    if a.cmd == "tasks":
        print(json.dumps(task_list(a.rep, fams_of(a.families), parse_range(a.levels, range(1, LEVELS + 1)))))
        return 0
    if a.cmd == "grade-one":
        fam, lv = parse_id(a.id)
        try:
            with open(a.reply, encoding="utf-8", errors="replace") as f:
                reply = f.read(MAX_REPLY * 4)
        except OSError:
            if a.json:
                d = score_reply(fam, lv, a.rep, "")
                d.update({"passed": False, "score": 0.0, "sub_right": 0, "wrong_kind": "unreadable", "readable": False,
                          "reason": "no reply file"})
                print(json.dumps(d, sort_keys=True))
                return 1
            print("FAIL no reply file")
            return 1
        if a.json:
            d = score_reply(fam, lv, a.rep, reply)
            print(json.dumps(d, sort_keys=True))
            return 0 if d["passed"] else 1
        ok, why = grade_reply(fam, lv, a.rep, reply)
        print("PASS" if ok else "FAIL " + why)
        return 0 if ok else 1
    if a.cmd == "reference":
        tasks = task_list(a.rep, fams_of(a.families), parse_range(a.levels, range(1, LEVELS + 1)))
        os.makedirs(os.path.join(a.out, "replies"), exist_ok=True)
        for t in tasks:
            mod, key = family(t["family"]), instance(t["family"], t["level"], a.rep)["key"]
            if a.wrong is None:
                ans = mod.reference(key)
            else:
                ws = mod.wrong(key)
                ans = ws[a.wrong % len(ws)][1]
            with open(os.path.join(a.out, "replies", t["id"] + ".txt"), "w", encoding="utf-8") as f:
                f.write(reply_text(t["family"], ans))
        with open(os.path.join(a.out, "meta.json"), "w", encoding="utf-8") as f:
            json.dump({"rep": a.rep, "ids": [t["id"] for t in tasks], "epoch": rng.EPOCH}, f)
        print("wrote %d replies to %s" % (len(tasks), a.out))
        return 0
    if a.cmd == "show":
        if a.answer:
            print(family(a.family).reference(instance(a.family, a.level, a.rep)["key"]))
        else:
            sys.stdout.write(full_prompt(a.family, a.level, a.rep))
        return 0
    if a.cmd == "selfcheck":
        bad = 0
        for f in ([a.family] if a.family else available()):
            fails = family(f).selfcheck(levels=tuple(fam_level(f, lv) for lv in parse_range(a.levels, (1, 2, 3, 4))),
                                        seeds=tuple(parse_range(a.seeds, (1, 2))))
            print("%-7s %s" % (f, "OK" if not fails else "FAILED"))
            for line in fails:
                print("    " + line)
            bad += len(fails)
        return 1 if bad else 0
    if a.cmd == "manifest":
        doc = manifest_items(fresh=True)
        if a.write:
            with open(manifest_path(), "w", encoding="utf-8") as f:
                json.dump(doc, f, indent=0, sort_keys=True)
                f.write("\n")
            print("wrote %d items for %s" % (len(doc["items"]), ", ".join(doc["families"])))
            return 0
        try:
            with open(manifest_path(), encoding="utf-8") as f:
                old = json.load(f)
        except (OSError, ValueError):
            print("manifest.json missing or unreadable")
            return 1
        diff = sorted(k for k in set(old.get("items", {})) | set(doc["items"]) if old.get("items", {}).get(k) != doc["items"].get(k))
        if a.check:
            new = [k for k in diff if k not in old.get("items", {})]
            gone = [k for k in diff if k not in doc["items"]]
            print("manifest %s (%d items, epoch %s)%s" % ("OK" if not diff else "DIFFERS: " + ", ".join(diff[:12]), len(doc["items"]), doc["epoch"],
                  "" if not diff else "; changed %d, new %d (not yet written), removed %d" % (len(diff) - len(new) - len(gone), len(new), len(gone))))
            return 1 if diff else 0
        print(json.dumps(doc)[:400])
        return 0
    if a.cmd == "horizon":
        path = a.dir if a.dir.endswith(".jsonl") else os.path.join(a.dir, "runs.jsonl")
        recs = []
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        recs.append(json.loads(line))
                    except ValueError:
                        pass
        print_horizon(recs)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
