#!/usr/bin/env python3
"""tier4 ladder suite: registry, instance cache and command line. Python 3.8+, standard library only.

  ladder.py tasks --rep R [--families a,b] [--levels 1-8]     JSON list of tasks (id, family, level, rep, kind, prompt)
  ladder.py grade-one --id trace-L3 --rep R --reply FILE      PASS or FAIL <reason>; exit 0 or 1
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

FAMILIES = ["trace", "count", "slide", "order", "logic", "induce", "join", "spec", "unlock", "game"]
# Re-base (step 6, BUILD-SPEC section 7.2), by size only: ladder level L is family level L + OFFSET[family]. The family
# modules keep their own level tables (see each docstring); the offsets come from the MEASURED Haiku 5.5 low probe of
# 2026-12-10 (work/hardest-evals/probes/p1*), chosen so that Haiku low breaks near ladder level 3 to 5 where the family
# can be generated that large. Instances are a function of the FAMILY level, so ladder level L reuses the verified
# instance of family level L + OFFSET.
OFFSET = {"trace": 2, "count": 4, "slide": 3, "order": 4, "logic": 7, "induce": 18, "join": 2, "spec": 4,
          "unlock": 1, "game": 6}
# 2026-12-11: INDUCE moved from offset 3 (first regime, family levels 4-11: Haiku 5.5 low passed all eight) to offset 18
# (second regime with 20 more operations, family levels 19-26 = 4 to 7 steps; MEASURED calibration, probes/
# cal-induce2-haiku-low: Haiku low passes family 12-21, 1 of 2 at 22, fails 23 and 24). UNLOCK and GAME are new
# (calibrations cal-unlock-haiku-low and cal-game-haiku-low: Haiku low breaks at UNLOCK family 5 and near GAME family 12).
LEVELS = 8   # default levels per family (generators accept any level >= 1)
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
    """The family's own level for ladder level `level`."""
    return int(level) + OFFSET.get(fam, 0)


def task_id(fam, level):
    return "%s-L%d" % (fam, int(level))


def parse_id(tid):
    m = re.match(r"^([a-z]+)-L(\d+)$", tid or "")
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


def reply_text(fam, answer):
    """Wrap an answer the way a model would give it."""
    if family(fam).ANSWER_KIND == "code":
        return "```python\n%s\n```\n" % answer.rstrip("\n")
    return "Working omitted.\n\nANSWER: %s\n" % answer


def task_list(rep, fams=None, levels=None):
    fams = [f for f in (fams or available()) if f in available()]
    return [{"id": task_id(f, lv), "family": f, "level": lv, "rep": rep, "kind": family(f).ANSWER_KIND,
             "prompt": full_prompt(f, lv, rep)} for f in fams for lv in (levels or range(1, LEVELS + 1))]


# ---------------------------------------------------------------- manifest
def manifest_items(fresh=True):
    items = {}
    for f in available():
        for lv in range(1, LEVELS + 1):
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
            print("FAIL no reply file")
            return 1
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
            print("manifest %s (%d items, epoch %s)" % ("OK" if not diff else "DIFFERS: " + ", ".join(diff[:12]), len(doc["items"]), doc["epoch"]))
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
