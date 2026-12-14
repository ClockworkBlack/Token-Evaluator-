#!/usr/bin/env python3
"""Staged probe chain for the tier4 ladder suite. Python 3.8+, standard library only.

The settings run cheapest first, and no setting is paid to redo what a weaker one already cleared:
  - a BASE setting starts each family a little below the level where the weaker base setting broke
    (`back` levels of overlap, as a continuity check), and climbs until it fails (the stop rule);
  - a MAX-effort setting starts at the first level the SAME model failed at its base effort, so it answers one
    question: does Max turn that failure into a pass, and how far does it then get;
  - a family whose top level a weaker setting already passed is not run again (reported as "assumed").
Levels below a setting's start level are ASSUMED passed, never measured; the report says so in every line.

Every call goes through evaluate.py (one model call per task, graded at once), so answers, costs and the resume rule
are the harness's own. One evaluate.py run per stage and family, each in its own folder:
  OUT/<stage>/<family>/          ladder levels up to 8 (the frozen, manifest-checked suite)
  OUT/<stage>/<family>-ext/      levels 9 and up (only after level 8 was passed; each instance is verified first by
                                 the family's selfcheck and its independent solver, else it is not used)

  chain4.py plan     --out DIR                    what would run now: stages, start levels, upper bound of calls
  chain4.py run      --out DIR --budget-usd B     run what is missing; never start a call that could pass B
                     [--stages a,b] [--families x,y] [--parallel 6] [--timeout 1200]
  chain4.py report   --out DIR [--json]           passes per level, horizon, fail reasons, calls and cost per setting
  chain4.py spent    --out DIR                    MEASURED cost so far, plus an ESTIMATED charge for timed-out calls
  chain4.py selftest                              offline check of the chain logic with a stand-in runner (no model)

Money: `--budget-usd` is the most the whole chain may spend at list price. Before a family run starts, the chain
needs room for the worst it could add (a ceiling per call, see CEILING below, times stop rule + 2 calls); it waits
while other runs are in flight and stops launching when nothing is in flight and the room is still missing. Each
stage also has its own cap (the plan's high estimate). A timed-out call reports no cost, so it is charged at the
ceiling and labelled ESTIMATED. Three failed runs in a row stop the chain (for example a usage limit).
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SCRIPTS = os.path.join(ROOT, "skill", "token-budget-runner", "scripts")
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import ladder  # noqa: E402

BASE_TOP = ladder.LEVELS  # 8: the manifest-checked ladder
# Highest ladder level tried per family. Above 8 only where the generator stays fast and the prompt stays affordable:
# trace 11 = 1,671 loop passes; count 12 = strings of length 1,129; order 10 = about 41k tokens of statements;
# spec 9 = 1,342 rules. join stops at 8 (5,780 log lines, about 110k tokens), logic at 8 (10 x 9 grid, the next size
# does not generate in 120 s), induce at 8 (deeper pipelines cannot be proven unique in 60 s), slide at 8 (31 moves is
# the puzzle's maximum).
# EXT: the levels above 8, as the tops of one or more segments per family. Each segment has its own folder
# (<family>-ext, then <family>-ext2, ...), so a top can be raised later without touching the runs already made.
# order 11 and 12 (added 2026-12-11: Sonnet 5.5 medium passed order 10) are about 60k and 87k tokens (ESTIMATED);
# 13 would be about 126k and leave too little of a 200k window for the answer.
EXT = {"trace": [11], "count": [12], "order": [10, 12], "spec": [9],
       # induce 9-11 = 7 and 8 step rules (family 27-29, the last that can be certified in 30 s); unlock 9 = family 10,
       # the last that generates in 30 s; game 9-12 = family 15-18 (up to 11 heaps of up to about 1,450 stones)
       "induce": [11], "unlock": [9], "game": [12]}
# Tries per level that differ from the stage's own, per family: {family: {stage name: reps}}.
REPS = {"induce": {"haiku-low": 3, "sonnet-medium": 3, "opus-high": 3, "fable-high": 2}}


def segments(fam):
    """[(lowest level, highest level)] of the base segment 1..8 and of each extension segment."""
    out, lo = [(1, BASE_TOP)], BASE_TOP + 1
    for top in EXT.get(fam) or []:
        if top >= lo:
            out.append((lo, top))
            lo = top + 1
    return out


def maxlevel(fam):
    return segments(fam)[-1][1]

# name, model, effort, reps, kind, dep, back (levels of overlap with the weaker setting), stop rule, stage cap in usd
STAGES = [
    {"name": "haiku-low", "model": "claude-haiku-5-5", "effort": "low", "reps": 2, "kind": "base", "dep": None,
     "back": 0, "stop": 2, "cap": 5.0},
    {"name": "haiku-max", "model": "claude-haiku-5-5", "effort": "max", "reps": 1, "kind": "max", "dep": "haiku-low",
     "back": 0, "stop": 1, "cap": 2.0},
    {"name": "sonnet-medium", "model": "claude-sonnet-5-5", "effort": "medium", "reps": 2, "kind": "base",
     "dep": "haiku-low", "back": 2, "stop": 1, "cap": 50.0},
    {"name": "opus-high", "model": "claude-opus-5-5", "effort": "high", "reps": 1, "kind": "base",
     "dep": "sonnet-medium", "back": 2, "stop": 1, "cap": 50.0},
    {"name": "sonnet-max", "model": "claude-sonnet-5-5", "effort": "max", "reps": 1, "kind": "max",
     "dep": "sonnet-medium", "back": 0, "stop": 1, "cap": 30.0},
    {"name": "fable-high", "model": "claude-fable-5-2", "effort": "high", "reps": 1, "kind": "base",
     "dep": "opus-high", "back": 1, "stop": 1, "cap": 90.0},
    {"name": "opus-max", "model": "claude-opus-5-5", "effort": "max", "reps": 1, "kind": "max", "dep": "opus-high",
     "back": 0, "stop": 1, "cap": 30.0},
    {"name": "fable-max", "model": "claude-fable-5-2", "effort": "max", "reps": 1, "kind": "max", "dep": "fable-high",
     "back": 0, "stop": 1, "cap": 55.0},
]

# CEILING: the most one call can cost = output tokens per second x the time limit x the output price.
# Tokens per second (thinking included), MEASURED on the calls of 240 s and more of the first chain (2026-12-11, 64
# calls): the 90th percentile per model (Haiku 298, Sonnet 215, Opus 150, Fable 135; medians 256, 166, 142, 130). The
# first chain ran with lower guesses (256, 160, 122, 113), so its ESTIMATED timeout charges were about a fifth too low.
RATE_TOK_S = {"haiku": 300.0, "sonnet": 215.0, "opus": 150.0, "fable": 135.0}
# usd per million output tokens (scripts/models.json, 2026-12-06). Haiku costs five times this on prompts above 100k
# tokens (only join L8 here); its dearest MEASURED call so far was $0.105, under the $0.154 this gives.
OUT_PRICE = {"claude-haiku-5-5": 0.5, "claude-sonnet-5-5": 10.0, "claude-opus-5-5": 20.0, "claude-fable-5-2": 40.0}
# usd per million input tokens. A long prompt is paid as a cache write (twice this), and a log of digits and time
# stamps runs at about 1.45 characters per token (MEASURED: join L7, 183 kB, was 125,843 tokens), so the per-call
# spending limit handed to the CLI adds an allowance for the prompt: Fable's join L8 call was cut off at the limit
# with no answer when the limit counted output only.
IN_PRICE = {"claude-haiku-5-5": 0.1, "claude-sonnet-5-5": 2.0, "claude-opus-5-5": 4.0, "claude-fable-5-2": 8.0}
CHARS_PER_TOKEN_MIN = 1.4


def prompt_allowance_usd(model, chars):
    """An upper estimate of what the prompt alone can cost: written to the cache once, long-context price included."""
    return chars / CHARS_PER_TOKEN_MIN / 1e6 * IN_PRICE.get(model, 8.0) * 2.0 * 2.0


def ceiling_usd(model, timeout):
    rate = next((v for k, v in RATE_TOK_S.items() if k in model), 150.0)
    return rate * float(timeout) * OUT_PRICE.get(model, 40.0) / 1e6


def _other_text(other):
    return "; ".join("%s%s" % (m, (" (%s)" % ", ".join("L%d" % x for x in lv)) if lv else "") for m, lv in sorted(other.items()))


def read_records(folder):
    """{rep: record}: the last tier4 record of each rep in folder/runs.jsonl ({} when there is none)."""
    out = {}
    try:
        with open(os.path.join(folder, "runs.jsonl"), encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict) and r.get("suite") == "tier4":
            try:
                out[int(r.get("rep") or 1)] = r
            except (TypeError, ValueError):
                pass
    return out


def seg_done(folder, reps):
    recs = read_records(folder)
    return all(rep in recs and not recs[rep].get("error") and recs[rep].get("tasks") for rep in range(1, reps + 1))


class Chain(object):
    def __init__(self, out, timeout=1200, fake=None, families=None, stages=None, log=None):
        self.out = os.path.abspath(out)
        self.timeout = int(timeout)
        self.fake = fake                      # selftest only: {"stage": {"family": threshold or [per rep]}, ...}
        self.stages = dict((s["name"], s) for s in STAGES)
        self.order = [s["name"] for s in STAGES if not stages or s["name"] in stages]
        self.fams = [f for f in ladder.FAMILIES if f in ladder.available() and (not families or f in families)]
        self.status = {}                      # (stage, family) -> "failed: why" | "stopped: why" (this run only)
        self.log = log or (lambda s: (sys.stdout.write(s + "\n"), sys.stdout.flush()))

    # ------------------------------------------------------------ files
    def folder(self, st, fam, seg=0):
        """The folder of segment `seg` of a stage and family: 0 the levels up to 8, 1 `-ext`, 2 `-ext2`, ..."""
        return os.path.join(self.out, st["name"], fam + ("" if not seg else "-ext" if seg == 1 else "-ext%d" % seg))

    def reps(self, st, fam):
        return int(REPS.get(fam, {}).get(st["name"], st["reps"]))

    def table(self, st, fam):
        """({level: {"k", "n", "why": [...], "skipped"}}, calls, measured usd, calls without a cost)."""
        levels, calls, cost, unknown = {}, 0, 0.0, 0
        for seg in range(len(segments(fam))):
            for rep, r in sorted(read_records(self.folder(st, fam, seg)).items()):
                if rep > self.reps(st, fam):
                    continue
                fails, skipped = r.get("task_fail") or {}, set(r.get("skipped") or [])
                for tid, score in sorted((r.get("tasks") or {}).items()):
                    try:
                        f2, lv = ladder.parse_id(tid)
                    except ValueError:
                        continue
                    if f2 != fam:
                        continue
                    c = levels.setdefault(lv, {"k": 0, "n": 0, "why": [], "skipped": 0})
                    c["n"] += 1
                    if score == 1.0:
                        c["k"] += 1
                    elif tid in skipped:
                        c["skipped"] += 1
                    else:
                        c["why"].append(str(fails.get(tid) or "wrong"))
                calls += int(r.get("calls") or 0)
                cost += float(r.get("cost_usd") or 0.0)
                unk = r.get("cost_unknown_calls")
                unknown += int(unk) if unk is not None else sum(1 for v in fails.values() if v == "timeout")
        return levels, calls, cost, unknown

    def served(self, st, fam):
        """{model id: [levels]} for the calls of this stage and family that a model other than the one asked for
        answered (a fallback); {} when every call ran on the stage's own model. Such a result is not the setting's."""
        other = {}
        for seg in range(len(segments(fam))):
            folder = self.folder(st, fam, seg)
            flagged = [r for rep, r in sorted(read_records(folder).items()) if rep <= self.reps(st, fam) and (
                r.get("model_mismatch") or r.get("actual_model") not in (None, st["model"]))]
            if not flagged:
                continue
            named = False
            for path in sorted(glob.glob(os.path.join(folder, "answers", "*", "calls", "*.json"))):
                try:
                    with open(path, encoding="utf-8") as f:
                        c = json.load(f)
                except (OSError, ValueError):
                    continue
                if isinstance(c, dict) and (c.get("model_mismatch") or c.get("actual_model") not in (None, st["model"])):
                    other.setdefault(str(c.get("actual_model")), []).append(int(c.get("level") or 0))
                    named = True
            if not named:  # the record says so, no call file names the level
                for r in flagged:
                    other.setdefault(str(r.get("actual_model")), [])
        return dict((m, sorted(set(lv))) for m, lv in other.items())

    # ------------------------------------------------------------ decisions
    def decide(self, st, fam):
        """{"action": "run", "start", "top"} | {"action": "skip", "code", "why"} | {"action": "wait"}."""
        top = maxlevel(fam)
        if st["dep"] is None:
            return {"action": "run", "start": 1, "top": top}
        dep = self.stages[st["dep"]]
        state = self.state(dep, fam)
        if state == "pending":
            return {"action": "wait"}
        if state in ("failed", "stopped", "nobase"):
            return {"action": "skip", "code": "nobase", "why": "no result from %s" % dep["name"]}
        h = self.horizon(dep, fam)
        if h is None:
            return {"action": "skip", "code": "nobase", "why": "no result from %s" % dep["name"]}
        if h >= top:
            return {"action": "skip", "code": "top", "why": "top of the range (L%d) already passed by %s" % (top, dep["name"])}
        if st["kind"] == "max" or h >= BASE_TOP:
            start = h + 1                     # the first level not passed; above 8 there is no overlap
        else:
            start = max(1, h - st["back"] + 1)
        return {"action": "run", "start": start, "top": top}

    def _segments_done(self, st, fam, d):
        reps = self.reps(st, fam)
        for i, (lo, hi) in enumerate(segments(fam)):
            if d["top"] < lo:
                break
            if d["start"] > hi:
                continue
            folder = self.folder(st, fam, i)
            if i == 0:
                if not seg_done(folder, reps):
                    return False
                continue
            if not (d["start"] >= lo or self._climb(st, fam, d) >= lo - 1):
                break                      # the climb ended below this segment
            if os.path.exists(os.path.join(folder, "SKIP")):
                break                      # its first level did not verify offline: nothing above is used
            if not seg_done(folder, reps):
                return False
        return True

    def state(self, st, fam):
        """done | pending | skipped (a weaker setting passed the top) | nobase | failed | stopped."""
        s = self.status.get((st["name"], fam))
        if s:
            return s.split(":")[0]
        d = self.decide(st, fam)
        if d["action"] == "wait":
            return "pending"
        if d["action"] == "skip":
            return "skipped" if d["code"] == "top" else "nobase"
        return "done" if self._segments_done(st, fam, d) else "pending"

    def _climb(self, st, fam, d):
        levels = self.table(st, fam)[0]
        h = d["start"] - 1
        for lv in range(d["start"], d["top"] + 1):
            c = levels.get(lv)
            if c and c["n"] and 2 * c["k"] >= c["n"]:
                h = lv
            else:
                break
        return h

    def horizon(self, st, fam):
        """Highest level with at least half the reps passing at every level from the start level up; the levels below
        the start are assumed. None when this setting has no result for the family."""
        state = self.state(st, fam)
        if state == "skipped":
            return maxlevel(fam)
        if state != "done":
            return None
        return self._climb(st, fam, self.decide(st, fam))

    # ------------------------------------------------------------ money
    def spent(self, only_stage=None):
        """(MEASURED usd, ESTIMATED usd for calls that reported no cost, calls)."""
        measured, guessed, calls = 0.0, 0.0, 0
        for name in [s["name"] for s in STAGES]:
            if only_stage and name != only_stage:
                continue
            st = self.stages[name]
            for fam in ladder.FAMILIES:
                _lv, c, usd, unk = self.table(st, fam)
                measured += usd
                calls += c
                guessed += unk * ceiling_usd(st["model"], self.timeout)
        return measured, guessed, calls

    def reserve(self, st, fam=None):
        return ceiling_usd(st["model"], self.timeout) * (st["stop"] + 2) * (self.reps(st, fam) if fam else st["reps"])

    # ------------------------------------------------------------ running
    def _evaluate(self, st, fam, lo, hi, seg):
        folder = self.folder(st, fam, seg)
        reps = self.reps(st, fam)
        os.makedirs(folder, exist_ok=True)
        if self.fake is not None:
            return self._fake_run(st, fam, lo, hi, folder)
        try:  # the largest prompt of the range, for the per-call spending limit
            chars = max(len(ladder.full_prompt(fam, hi, r)) for r in range(1, reps + 1))
        except Exception:
            chars = 0
        limit = 1.5 * ceiling_usd(st["model"], self.timeout) + prompt_allowance_usd(st["model"], chars)
        cmd = [sys.executable, os.path.join(SCRIPTS, "evaluate.py"), "run", "--suite", "tier4",
               "--models", st["model"], "--efforts", st["effort"], "--reps", str(reps),
               "--families", fam, "--levels", "%d-%d" % (lo, hi), "--ladder-stop", str(st["stop"]),
               "--parallel", str(reps), "--inner-parallel", "1", "--timeout", str(self.timeout),
               "--max-usd-per-run", "%.2f" % limit, "--out", folder]
        with open(folder + ".log", "a", encoding="utf-8") as logf:
            logf.write("\n$ %s\n" % " ".join(cmd))
            logf.flush()
            try:
                subprocess.run(cmd, stdout=logf, stderr=subprocess.STDOUT, cwd=ROOT,
                               timeout=(hi - lo + 1) * (self.timeout + 120) * 2 + 600)
            except subprocess.TimeoutExpired:
                logf.write("\nchain4: evaluate.py did not return in time\n")
        return seg_done(folder, reps)

    def _fake_run(self, st, fam, lo, hi, folder):
        spec = (self.fake.get(st["name"]) or {}).get(fam, 0)
        with open(os.path.join(folder, "runs.jsonl"), "a", encoding="utf-8") as f:
            for rep in range(1, self.reps(st, fam) + 1):
                thr = spec[min(rep, len(spec)) - 1] if isinstance(spec, list) else spec
                slow = (self.fake.get("_timeout") or {}).get(st["name"] + "/" + fam)
                tasks, skipped, fails, calls, row, unknown = {}, [], {}, 0, 0, 0
                for lv in range(lo, hi + 1):
                    tid = ladder.task_id(fam, lv)
                    if st["stop"] and row >= st["stop"]:
                        tasks[tid] = 0.0
                        skipped.append(tid)
                        continue
                    calls += 1
                    if lv <= thr:
                        tasks[tid], row = 1.0, 0
                    else:
                        tasks[tid], row = 0.0, row + 1
                        if slow == lv:
                            fails[tid] = "timeout"
                            unknown += 1
                rec = {"suite": "tier4", "model": st["model"], "effort": st["effort"], "rep": rep, "tasks": tasks,
                       "skipped": skipped, "task_fail": fails, "calls": calls, "error": None,
                       "cost_usd": (calls - unknown) * float((self.fake.get("_cost") or {}).get(st["name"], 0.01))}
                if unknown:
                    rec["cost_unknown_calls"] = unknown
                other = (self.fake.get("_served") or {}).get(st["name"] + "/" + fam)
                if other:
                    rec["actual_model"], rec["model_mismatch"] = other, True
                f.write(json.dumps(rec, sort_keys=True) + "\n")
        return True

    def verify(self, fam, lv, rep):
        """True when the instance of an extension level passes the family selfcheck and its independent solver."""
        if self.fake is not None and not self.fake.get("_verify_real"):
            return lv not in ((self.fake.get("_unverified") or {}).get(fam) or [])
        path = os.path.join(self.out, "verified.json")
        try:
            with open(path, encoding="utf-8") as f:
                seen = json.load(f)
        except (OSError, ValueError):
            seen = {}
        key = "%s-L%d-r%s" % (fam, lv, rep)
        if key in seen:
            return bool(seen[key])
        code = ("import sys, importlib\nsys.path.insert(0, %r); sys.path.insert(0, %r)\nimport ladder\n"
                "f, lv, rep = %r, %d, %d\n"
                "bad = ladder.family(f).selfcheck(levels=(ladder.fam_level(f, lv),), seeds=(rep,))\n"
                "v = importlib.import_module('verify_' + f)\np = ladder.full_prompt(f, lv, rep)\n"
                "ok, why = ladder.grade_reply(f, lv, rep, v.solve(p))\n"
                "if hasattr(v, 'count_solutions'): ok = ok and v.count_solutions(p, 2) == 1\n"
                "if hasattr(v, 'check_guarantee'): ok = ok and v.check_guarantee(p)[0]\n"
                "sys.exit(0 if (not bad and ok) else 1)\n") % (HERE, os.path.join(HERE, "verify"), fam, lv, int(rep))
        try:
            good = subprocess.run([sys.executable, "-c", code], cwd=HERE, timeout=1800,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
        except subprocess.TimeoutExpired:
            good = False
        seen[key] = good
        try:
            os.makedirs(self.out, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(seen, f, sort_keys=True)
        except OSError:
            pass
        return good

    def run_job(self, st, fam, d):
        """(ok, why). Runs the missing segments of one stage and family, lowest first."""
        start, top = d["start"], d["top"]
        reps = self.reps(st, fam)
        for i, (lo, hi) in enumerate(segments(fam)):
            if top < lo:
                break
            if start > hi:
                continue
            folder = self.folder(st, fam, i)
            if i == 0:
                if not seg_done(folder, reps) and not self._evaluate(st, fam, start, min(top, hi), 0):
                    return False, "evaluate.py left no complete record (see %s.log)" % folder
                continue
            if not (start >= lo or self._climb(st, fam, d) >= lo - 1):
                break
            if os.path.exists(os.path.join(folder, "SKIP")):
                break
            if seg_done(folder, reps):
                continue
            first = max(start, lo)
            good = first - 1
            for lv in range(first, min(top, hi) + 1):   # only levels whose instances verify offline are used
                if all(self.verify(fam, lv, rep) for rep in range(1, reps + 1)):
                    good = lv
                else:
                    break
            if good < first:
                os.makedirs(folder, exist_ok=True)
                with open(os.path.join(folder, "SKIP"), "w", encoding="utf-8") as f:
                    f.write("extension level L%d did not verify offline; not used\n" % first)
                break
            if not self._evaluate(st, fam, first, good, i):
                return False, "evaluate.py left no complete record (see %s.log)" % folder
        return True, ""

    def run(self, budget, parallel=6):
        running, futures, noted, fails_in_row, abort = {}, {}, set(), 0, None
        with ThreadPoolExecutor(max_workers=max(1, parallel)) as pool:
            while True:
                if not abort:
                    for name in self.order:
                        st = self.stages[name]
                        for fam in self.fams:
                            key = (name, fam)
                            if key in running or key in self.status:
                                continue
                            d = self.decide(st, fam)
                            if d["action"] == "wait":
                                continue
                            if d["action"] == "skip":
                                if key not in noted:
                                    noted.add(key)
                                    self.log("  %-13s %-7s not run: %s" % (name, fam, d["why"]))
                                continue
                            if self._segments_done(st, fam, d):
                                if key not in noted:
                                    noted.add(key)
                                    self.log("  %-13s %-7s done: horizon L%d (start L%d)" % (
                                        name, fam, self._climb(st, fam, d), d["start"]))
                                continue
                            if len(running) >= parallel:
                                continue
                            m, g, _c = self.spent()
                            sm, sg, _sc = self.spent(name)
                            need = self.reserve(st, fam)
                            in_flight = sum(running.values())
                            in_stage = sum(v for (n2, _f), v in running.items() if n2 == name)
                            over = ("budget" if m + g + in_flight + need > budget else
                                    "stage cap" if sm + sg + in_stage + need > st["cap"] else None)
                            if over:
                                waiting_on = in_flight if over == "budget" else in_stage
                                if waiting_on <= 0:
                                    self.status[key] = "stopped: %s (spent $%.2f, this run could add $%.2f)" % (
                                        over, (m + g) if over == "budget" else (sm + sg), need)
                                    self.log("  %-13s %-7s %s" % (name, fam, self.status[key]))
                                continue
                            running[key] = need
                            futures[pool.submit(self.run_job, st, fam, d)] = key
                            self.log("  %-13s %-7s start L%d..L%d" % (name, fam, d["start"], d["top"]))
                if not futures:
                    break
                done, _ = wait(list(futures), timeout=30, return_when=FIRST_COMPLETED)
                for fu in done:
                    key = futures.pop(fu)
                    running.pop(key, None)
                    try:
                        ok, why = fu.result()
                    except Exception as e:  # one broken run never takes the chain down
                        ok, why = False, "%s: %s" % (type(e).__name__, e)
                    if ok:
                        fails_in_row = 0
                        other = self.served(self.stages[key[0]], key[1])
                        if other:
                            self.log("  %-13s %-7s WARNING: answered by another model: %s" % (key[0], key[1], _other_text(other)))
                    else:
                        fails_in_row += 1
                        self.status[key] = "failed: " + why
                        self.log("  %-13s %-7s FAILED: %s" % (key[0], key[1], why))
                        if fails_in_row >= 3:
                            abort = "three runs failed in a row (a usage limit or an outage?): nothing more is started"
                            self.log("CHAIN STOPPED: " + abort)
        m, g, c = self.spent()
        self.log("chain: %d calls, MEASURED $%.2f%s" % (c, m, (", ESTIMATED +$%.2f for timed-out calls" % g) if g else ""))
        return 2 if abort else 0

    # ------------------------------------------------------------ reports
    def data(self):
        out = {"out": self.out, "timeout_s": self.timeout, "maxlevel": dict((f, maxlevel(f)) for f in self.fams),
               "stages": [], "families": {}}
        for name in self.order:
            st = self.stages[name]
            m, g, c = self.spent(name)
            out["stages"].append({"name": name, "model": st["model"], "effort": st["effort"], "reps": st["reps"],
                                  "kind": st["kind"], "dep": st["dep"], "stop": st["stop"], "calls": c,
                                  "usd_measured": round(m, 4), "usd_estimated_timeouts": round(g, 4)})
        for fam in self.fams:
            row = out["families"][fam] = {}
            for name in self.order:
                st = self.stages[name]
                d, state = self.decide(st, fam), self.state(st, fam)
                levels, calls, usd, unk = self.table(st, fam)
                cell = {"state": state, "calls": calls, "usd": round(usd, 4), "no_cost_calls": unk,
                        "horizon": self.horizon(st, fam), "levels": {}, "other_models": self.served(st, fam),
                        "reps": self.reps(st, fam)}
                if d["action"] == "run":
                    cell["start"], cell["top"] = d["start"], d["top"]
                elif d["action"] == "skip":
                    cell["why"] = d["why"]
                for lv in sorted(levels):
                    cell["levels"][str(lv)] = levels[lv]
                row[name] = cell
        flips = out["max_flips"] = {}
        for name in self.order:
            st = self.stages[name]
            if st["kind"] != "max" or st["dep"] not in self.order:
                continue
            ran = [f for f in self.fams if out["families"][f][name]["state"] == "done"]
            up = [f for f in ran if (out["families"][f][name]["horizon"] or 0) > (out["families"][f][st["dep"]]["horizon"] or 0)]
            flips[name] = {"ran": ran, "raised": up}
        m, g, c = self.spent()
        out["total"] = {"calls": c, "usd_measured": round(m, 4), "usd_estimated_timeouts": round(g, 4)}
        out["other_models"] = sorted("%s/%s" % (name, fam) for fam in self.fams for name in self.order
                                     if out["families"][fam][name]["other_models"])
        return out

    def report(self, as_json=False):
        doc = self.data()
        if as_json:
            self.log(json.dumps(doc, indent=1, sort_keys=True))
            return
        self.log("tier4 chain: %s  (time limit %d s per call; levels below a setting's start are ASSUMED passed)" % (
            self.out, self.timeout))
        for fam in self.fams:
            self.log("\n%s" % fam)
            for name in self.order:
                cell = doc["families"][fam][name]
                if cell["state"] in ("skipped", "nobase"):
                    extra = ("  horizon L%d (assumed)" % cell["horizon"]) if cell["horizon"] is not None else ""
                    self.log("  %-13s not run: %s%s" % (name, cell.get("why", ""), extra))
                    continue
                if not cell["levels"]:
                    self.log("  %-13s %s" % (name, "waiting for the weaker setting" if "start" not in cell else
                                             "not run yet (would start at L%d)" % cell["start"]))
                    continue
                bits = []
                for lv in sorted(int(x) for x in cell["levels"]):
                    c = cell["levels"][str(lv)]
                    if c["skipped"] == c["n"]:
                        continue
                    why = sorted(set(c["why"]))
                    bits.append("L%d %d/%d%s" % (lv, c["k"], c["n"], (" (%s)" % ", ".join(why)) if why and why != ["wrong"] else ""))
                self.log("  %-13s start L%d  %s | horizon L%s | %d calls $%.2f%s%s%s" % (
                    name, cell.get("start", 1), "  ".join(bits), cell["horizon"], cell["calls"], cell["usd"],
                    (" + %d without a cost" % cell["no_cost_calls"]) if cell["no_cost_calls"] else "",
                    "" if cell["state"] == "done" else "  [%s]" % cell["state"],
                    ("  ANSWERED BY ANOTHER MODEL: " + _other_text(cell["other_models"])) if cell["other_models"] else ""))
        self.log("\nHorizon by family and setting (a = assumed from a weaker setting, - = no result):")
        self.log("  %-8s %s" % ("", " ".join("%-13s" % n for n in self.order)))
        for fam in self.fams:
            cells = []
            for name in self.order:
                cell = doc["families"][fam][name]
                h = cell["horizon"]
                cells.append("%-13s" % ("-" if h is None or (cell["state"] not in ("done", "skipped")) else
                                        ("L%d%s" % (h, "a" if cell["state"] == "skipped" else ""))))
            self.log("  %-8s %s" % (fam, " ".join(cells)))
        for name, fl in sorted(doc["max_flips"].items()):
            self.log("Max effort, %s: raised the horizon in %d of %d families run%s" % (
                name, len(fl["raised"]), len(fl["ran"]), (" (" + ", ".join(fl["raised"]) + ")") if fl["raised"] else ""))
        if doc["other_models"]:
            self.log("WARNING: calls of %s were answered by a model other than the one asked for; those results are "
                     "not the named setting's." % ", ".join(doc["other_models"]))
        self.log("\nSpend by setting (list price):")
        for s in doc["stages"]:
            self.log("  %-13s %4d calls  MEASURED $%.2f%s" % (s["name"], s["calls"], s["usd_measured"],
                     ("  ESTIMATED +$%.2f (timed-out calls)" % s["usd_estimated_timeouts"]) if s["usd_estimated_timeouts"] else ""))
        t = doc["total"]
        self.log("  %-13s %4d calls  MEASURED $%.2f%s" % ("total", t["calls"], t["usd_measured"],
                 ("  ESTIMATED +$%.2f (timed-out calls)" % t["usd_estimated_timeouts"]) if t["usd_estimated_timeouts"] else ""))

    def plan(self):
        self.log("tier4 chain plan for %s (time limit %d s per call)" % (self.out, self.timeout))
        for name in self.order:
            st = self.stages[name]
            self.log("%s: %s %s, %d rep(s), stop after %d failed level(s), cap $%.0f, ceiling $%.2f per call (ESTIMATED)" % (
                name, st["model"], st["effort"], st["reps"], st["stop"], st["cap"], ceiling_usd(st["model"], self.timeout)))
            for fam in self.fams:
                d = self.decide(st, fam)
                if d["action"] == "wait":
                    self.log("  %-7s waits for %s" % (fam, st["dep"]))
                elif d["action"] == "skip":
                    self.log("  %-7s not run: %s" % (fam, d["why"]))
                elif self._segments_done(st, fam, d):
                    self.log("  %-7s done: horizon L%d" % (fam, self._climb(st, fam, d)))
                else:
                    self.log("  %-7s L%d..L%d, at most %d calls" % (fam, d["start"], d["top"], (d["top"] - d["start"] + 1) * self.reps(st, fam)))


# ---------------------------------------------------------------- selftest
def selftest():
    global EXT
    bad, n = [], [0]

    def check(name, cond):
        n[0] += 1
        if not cond:
            bad.append(name)

    tmp = tempfile.mkdtemp(prefix="chain4-")
    quiet = lambda s: None  # noqa: E731
    try:
        fams = ["trace", "count", "join", "slide", "spec", "logic"]   # slide: a family whose top is level 8
        fake = {
            "haiku-low": {"trace": [3, 4], "count": 2, "join": 0, "slide": 8, "spec": 9, "logic": [5, 2]},
            "haiku-max": {"trace": 5, "count": 2, "join": 0, "logic": 4},
            "sonnet-medium": {"trace": 6, "count": 4, "join": 2, "logic": 4},
            "opus-high": {"trace": 8, "count": 4, "join": 2, "logic": 6},
            "sonnet-max": {"trace": 6, "count": 6, "join": 2, "logic": 4},
            "fable-high": {"trace": 10, "count": 5, "join": 3, "logic": 8},
            "opus-max": {"trace": 9, "count": 4, "join": 2, "logic": 6},
            "fable-max": {"trace": 10, "count": 5, "join": 3, "logic": 8},
            "_timeout": {"fable-max/count": 6}, "_cost": {"fable-high": 1.0, "fable-max": 2.0},
        }
        c = Chain(os.path.join(tmp, "a"), fake=fake, families=fams, log=quiet)
        check("run returns 0", c.run(budget=1000.0, parallel=4) == 0)
        doc = c.data()
        F = doc["families"]
        # haiku-low: reps disagree; the horizon needs at least half the reps at every level
        check("haiku trace horizon", F["trace"]["haiku-low"]["horizon"] == 4)
        check("haiku logic horizon", F["logic"]["haiku-low"]["horizon"] == 5)
        check("haiku join horizon 0", F["join"]["haiku-low"]["horizon"] == 0)
        check("stop rule: 2 fails then skipped", F["count"]["haiku-low"]["levels"]["5"]["skipped"] == 2
              and F["count"]["haiku-low"]["levels"]["4"]["skipped"] == 0)
        check("extension reached after L8", F["spec"]["haiku-low"]["horizon"] == 9 and "9" in F["spec"]["haiku-low"]["levels"])
        check("no extension when L8 is the top", F["slide"]["haiku-low"]["horizon"] == 8 and "9" not in F["slide"]["haiku-low"]["levels"])
        # dependents of a family that passed its top are not run, and the horizon is carried as assumed
        check("top passed: sonnet not run", F["spec"]["sonnet-medium"]["state"] == "skipped" and F["spec"]["sonnet-medium"]["calls"] == 0)
        check("top passed: fable-max assumed", F["slide"]["fable-max"]["horizon"] == 8 and F["slide"]["fable-max"]["state"] == "skipped")
        # start levels: base = horizon - back + 1, max = horizon + 1
        check("sonnet start = H-1", F["trace"]["sonnet-medium"]["start"] == 3 and F["count"]["sonnet-medium"]["start"] == 1)
        check("sonnet start at 1 when H=0", F["join"]["sonnet-medium"]["start"] == 1)
        check("opus start = H-1", F["trace"]["opus-high"]["start"] == 5)
        check("fable start = H (one level back); above 8 no overlap", F["trace"]["fable-high"]["start"] == 9
              and F["logic"]["fable-high"]["start"] == 6 and F["count"]["fable-high"]["start"] == 4)
        check("max start = H+1", F["trace"]["haiku-max"]["start"] == 5 and F["count"]["sonnet-max"]["start"] == 5
              and F["logic"]["opus-max"]["start"] == 7)
        # horizons
        check("sonnet horizons", F["trace"]["sonnet-medium"]["horizon"] == 6 and F["join"]["sonnet-medium"]["horizon"] == 2)
        check("a stronger setting can end below the weaker one's horizon (reported, not hidden)",
              F["logic"]["sonnet-medium"]["horizon"] == 4 and F["logic"]["sonnet-medium"]["start"] == 4)
        check("a max setting that fails its first level keeps the base horizon",
              F["logic"]["haiku-max"]["horizon"] == 5 and F["logic"]["haiku-max"]["start"] == 6)
        check("opus reaches L8, extension L9..11 tried", F["trace"]["opus-high"]["horizon"] == 8 and "9" in F["trace"]["opus-high"]["levels"])
        check("fable above 8 starts at H+1", F["trace"]["fable-max"]["start"] == 11 and F["trace"]["fable-high"]["horizon"] == 10)
        check("logic top passed by fable-high", F["logic"]["fable-high"]["horizon"] == 8 and F["logic"]["fable-max"]["state"] == "skipped")
        # max flips
        check("haiku-max raised trace only", doc["max_flips"]["haiku-max"]["raised"] == ["trace"])
        check("sonnet-max raised count", doc["max_flips"]["sonnet-max"]["raised"] == ["count"])
        check("opus-max raised trace", doc["max_flips"]["opus-max"]["raised"] == ["trace"])
        check("fable-max raised nothing", doc["max_flips"]["fable-max"]["raised"] == [])
        # money: a timed-out call is charged at the ceiling, labelled apart
        m, g, calls = c.spent()
        check("timeout charged at the ceiling", abs(g - ceiling_usd("claude-fable-5-2", 1200)) < 1e-9)
        check("measured sum", abs(m - sum(s["usd_measured"] for s in doc["stages"])) < 1e-3 and calls == doc["total"]["calls"])
        check("timeout reason reported", F["count"]["fable-max"]["levels"]["6"]["why"] == ["timeout"])
        # resume: a second run starts nothing new
        before = calls
        c2 = Chain(os.path.join(tmp, "a"), fake=fake, families=fams, log=quiet)
        check("resume starts nothing", c2.run(budget=1000.0, parallel=4) == 0 and c2.spent()[2] == before)
        # budget: nothing is started that could pass the budget; dependents then have no base
        lines = []
        c3 = Chain(os.path.join(tmp, "b"), fake=fake, families=fams, log=lines.append)
        c3.run(budget=30.0, parallel=4)
        m3, g3, _ = c3.spent()
        check("budget respected", m3 + g3 <= 30.0)
        check("budget stop reported", any("stopped: budget" in x for x in lines))
        check("cheap stages still ran under the budget", c3.data()["families"]["trace"]["sonnet-medium"]["state"] == "done")
        d3 = c3.data()["families"]
        halted = [(f, n) for f in d3 for n in d3[f] if d3[f][n]["state"] == "stopped"]
        check("a stopped run made no call and has no horizon", bool(halted)
              and all(d3[f][n]["calls"] == 0 and d3[f][n]["horizon"] is None for f, n in halted))
        check("dependents of a stopped run do not run", all(
            d3[f][s["name"]]["calls"] == 0 for f, n in halted for s in STAGES if s["dep"] == n))
        # stage cap
        lines = []
        fake4 = dict(fake, _cost={"sonnet-medium": 9.0})
        c4 = Chain(os.path.join(tmp, "c"), fake=fake4, families=fams, log=lines.append)
        c4.run(budget=1000.0, parallel=1)
        check("stage cap stops the stage", any("sonnet-medium" in x and "stopped: stage cap" in x for x in lines)
              and c4.spent("sonnet-medium")[0] <= 50.0 + 9.0 * 8)
        # an extension level that does not verify is not used
        fake5 = dict(fake, _unverified={"spec": [9]})
        c5 = Chain(os.path.join(tmp, "d"), fake=fake5, families=["spec"], stages=["haiku-low"], log=quiet)
        c5.run(budget=1000.0, parallel=2)
        check("unverified extension not used", c5.data()["families"]["spec"]["haiku-low"]["horizon"] == 8
              and os.path.exists(os.path.join(tmp, "d", "haiku-low", "spec-ext", "SKIP")))
        # three failures in a row stop the chain
        c6 = Chain(os.path.join(tmp, "e"), fake=fake, families=fams, log=quiet)
        c6._evaluate = lambda *a, **k: False
        check("three failed runs stop the chain", c6.run(budget=1000.0, parallel=1) == 2 and c6.spent()[2] == 0)
        # the real offline verification of one extension instance (trace L9, rep 1)
        c7 = Chain(os.path.join(tmp, "f"), fake={"_verify_real": True}, log=quiet)
        check("trace L9 verifies offline", c7.verify("trace", 9, 1) is True)
        check("ceilings", 6.0 < ceiling_usd("claude-fable-5-2", 1200) < 7.0 and ceiling_usd("claude-haiku-5-5", 1200) < 1.0)
        check("prompt allowance: a 306 kB prompt on Fable is several dollars, a 2 kB prompt is cents",
              5.0 < prompt_allowance_usd("claude-fable-5-2", 306000) < 9.0
              and prompt_allowance_usd("claude-fable-5-2", 2000) < 0.06)
        check("stage table", [s["name"] for s in STAGES][:3] == ["haiku-low", "haiku-max", "sonnet-medium"]
              and all(s["dep"] is None or s["dep"] in [x["name"] for x in STAGES] for s in STAGES))
        buf = []
        Chain(os.path.join(tmp, "a"), fake=fake, families=fams, log=buf.append).report()
        check("report prints the matrix", any("Horizon by family and setting" in x for x in buf) and any("L10" in x for x in buf))
        check("no other model: nothing flagged", doc["other_models"] == [] and F["trace"]["haiku-low"]["other_models"] == {}
              and not any("ANOTHER MODEL" in x or "WARNING" in x for x in buf))
        # a call answered by another model (a fallback) is flagged in the run log, the data and the report
        lines, buf = [], []
        fake8 = dict(fake, _served={"haiku-low/trace": "claude-other-1"})
        c8 = Chain(os.path.join(tmp, "g"), fake=fake8, families=["trace", "count"], stages=["haiku-low"], log=lines.append)
        c8.run(budget=1000.0, parallel=2)
        d8 = c8.data()
        check("another model: flagged in the data", d8["other_models"] == ["haiku-low/trace"]
              and d8["families"]["trace"]["haiku-low"]["other_models"] == {"claude-other-1": []}
              and d8["families"]["count"]["haiku-low"]["other_models"] == {})
        check("another model: warned in the run log", any("trace" in x and "WARNING: answered by another model: claude-other-1" in x
                                                           for x in lines))
        Chain(os.path.join(tmp, "g"), fake=fake8, families=["trace", "count"], stages=["haiku-low"], log=buf.append).report()
        check("another model: in the report", any("ANSWERED BY ANOTHER MODEL: claude-other-1" in x for x in buf)
              and any(x.startswith("WARNING: calls of haiku-low/trace") for x in buf))
        # the level is named from the call files when they exist
        cdir = os.path.join(tmp, "g", "haiku-low", "trace", "answers", "run-1", "calls")
        os.makedirs(cdir)
        for lv, mdl, mm in ((1, "claude-haiku-5-5", False), (2, "claude-other-1", True)):
            with open(os.path.join(cdir, "trace-L%d.json" % lv), "w", encoding="utf-8") as f:
                json.dump({"id": "trace-L%d" % lv, "level": lv, "rep": "1", "actual_model": mdl, "model_mismatch": mm}, f)
        check("another model: level named from the call files",
              c8.served(c8.stages["haiku-low"], "trace") == {"claude-other-1": [2]})
        # several extension segments, and a top raised after the fact (order: 9-10, then 11-12)
        keep_ext = EXT
        try:
            EXT = dict(keep_ext, order=[10])
            fake9 = {"haiku-low": {"order": 4}, "haiku-max": {"order": 6}, "sonnet-medium": {"order": 11},
                     "opus-high": {"order": 12}, "sonnet-max": {"order": 11}, "fable-high": {"order": 12},
                     "opus-max": {"order": 12}, "fable-max": {"order": 12}}
            c9 = Chain(os.path.join(tmp, "h"), fake=fake9, families=["order"], log=quiet)
            c9.run(budget=1000.0, parallel=3)
            d9 = c9.data()["families"]["order"]
            check("one segment: sonnet reaches the old top, the stronger settings are not run",
                  d9["sonnet-medium"]["horizon"] == 10 and d9["opus-high"]["state"] == "skipped"
                  and d9["opus-high"]["calls"] == 0)
            calls_before = c9.spent()[2]
            EXT = dict(keep_ext, order=[10, 12])
            c10 = Chain(os.path.join(tmp, "h"), fake=fake9, families=["order"], log=quiet)
            c10.run(budget=1000.0, parallel=3)
            d10 = c10.data()["families"]["order"]
            check("raised top: sonnet goes on in a new folder, earlier runs untouched",
                  d10["sonnet-medium"]["horizon"] == 11
                  and os.path.isdir(os.path.join(tmp, "h", "sonnet-medium", "order-ext2"))
                  and d10["sonnet-medium"]["levels"]["12"]["k"] == 0
                  and d10["haiku-low"]["calls"] == d9["haiku-low"]["calls"])
            check("raised top: opus starts above sonnet's horizon, in the second segment only",
                  d10["opus-high"]["start"] == 12 and d10["opus-high"]["horizon"] == 12
                  and not os.path.exists(os.path.join(tmp, "h", "opus-high", "order-ext"))
                  and os.path.isdir(os.path.join(tmp, "h", "opus-high", "order-ext2")))
            check("raised top: opus passes the new top so fable is assumed; sonnet-max fails its first level",
                  d10["fable-high"]["state"] == "skipped" and d10["fable-high"]["horizon"] == 12
                  and d10["sonnet-max"]["start"] == 12 and d10["sonnet-max"]["horizon"] == 11)
            after = c10.spent()[2]
            again = Chain(os.path.join(tmp, "h"), fake=fake9, families=["order"], log=quiet)
            check("raised top: more calls were made, and a further run repeats none",
                  after > calls_before and again.run(budget=1000.0, parallel=3) == 0 and again.spent()[2] == after)
            check("segments", segments("order") == [(1, 8), (9, 10), (11, 12)] and segments("join") == [(1, 8)]
                  and maxlevel("order") == 12 and maxlevel("join") == 8)
        finally:
            EXT = keep_ext
        # tries per level that differ by family (induce: 3 for haiku-low, sonnet-medium and opus-high, 2 for fable-high)
        fake11 = {"haiku-low": {"induce": [3, 4, 2]}, "sonnet-medium": {"induce": [5, 5, 4]}, "opus-high": {"induce": 6},
                  "fable-high": {"induce": [7, 6]}, "haiku-max": {"induce": 3}, "sonnet-max": {"induce": 5},
                  "opus-max": {"induce": 6}, "fable-max": {"induce": 7}}
        c11 = Chain(os.path.join(tmp, "i"), fake=fake11, families=["induce"], log=quiet)
        c11.run(budget=1000.0, parallel=3)
        d11 = c11.data()["families"]["induce"]
        check("three tries: a level counts with 2 of 3", d11["haiku-low"]["reps"] == 3
              and d11["haiku-low"]["levels"]["3"]["n"] == 3 and d11["haiku-low"]["levels"]["3"]["k"] == 2
              and d11["haiku-low"]["levels"]["4"]["k"] == 1 and d11["haiku-low"]["horizon"] == 3)
        check("three tries: sonnet and opus horizons", d11["sonnet-medium"]["start"] == 2
              and d11["sonnet-medium"]["horizon"] == 5 and d11["opus-high"]["horizon"] == 6)
        check("two tries for fable-high, one for the max settings", d11["fable-high"]["reps"] == 2
              and d11["haiku-max"]["reps"] == 1 and d11["fable-high"]["start"] == 6
              and d11["fable-high"]["levels"]["6"]["n"] == 2 and d11["fable-high"]["horizon"] == 7)
        check("the reserve counts the tries", abs(c11.reserve(c11.stages["haiku-low"], "induce")
                                                   - 1.5 * c11.reserve(c11.stages["haiku-low"], "trace")) < 1e-9)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for name in bad:
        print("FAIL " + name)
    print("chain4 selftest: %d passed, %d failed" % (n[0] - len(bad), len(bad)))
    return 1 if bad else 0


def main(argv=None):
    p = argparse.ArgumentParser(description="staged probe chain for the tier4 ladder")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "run", "report", "spent"):
        s = sub.add_parser(name)
        s.add_argument("--out", required=True)
        s.add_argument("--timeout", type=int, default=1200)
        s.add_argument("--stages")
        s.add_argument("--families")
        if name == "run":
            s.add_argument("--budget-usd", type=float, required=True, dest="budget")
            s.add_argument("--parallel", type=int, default=6)
        if name == "report":
            s.add_argument("--json", action="store_true")
    sub.add_parser("selftest")
    a = p.parse_args(argv)
    if a.cmd == "selftest":
        return selftest()
    split = lambda t: [x.strip() for x in t.split(",") if x.strip()] if t else None  # noqa: E731
    stages = split(a.stages)
    unknown = [x for x in (stages or []) if x not in [s["name"] for s in STAGES]]
    if unknown:
        print("unknown stage: %s (stages: %s)" % (", ".join(unknown), ", ".join(s["name"] for s in STAGES)))
        return 2
    c = Chain(a.out, timeout=a.timeout, families=split(a.families), stages=stages)
    if a.cmd == "plan":
        c.plan()
        return 0
    if a.cmd == "report":
        c.report(a.json)
        return 0
    if a.cmd == "spent":
        m, g, calls = c.spent()
        print("chain spend: %d calls, MEASURED $%.2f list price%s; total to count against the budget: $%.2f" % (
            calls, m, (", ESTIMATED +$%.2f for %s" % (g, "timed-out calls")) if g else "", m + g))
        return 0
    return c.run(a.budget, a.parallel)


if __name__ == "__main__":
    sys.exit(main())
