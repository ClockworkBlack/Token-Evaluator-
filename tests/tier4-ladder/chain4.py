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

FAIR PROTOCOL (`--protocol fair`, work/eval-expansion/design/EXPANSION-SPEC.md sections 7, 8 and 12; the default stays
`staged`, so earlier chains report as before). Every setting runs the same SEGMENTS (FAIR_SEGMENTS, in priority order)
from the segment's first level, on the same instances (try t = rep t), with the same time limit and spending rule:
  - per level, tries 1 and 2 run side by side; try 3 (a tiebreak) runs only when exactly one of them passed; the level
    passes with 2 passed tries (the same decision as "2 of 3"); a try passes when right == Q, whatever ended the call;
  - per (setting, segment) the levels above the first failed level are not run (`skipped: stop`); the X segment of
    UNLOCK and GAME (L9-L12) is a segment of its own, so it is entered whatever happened at L1-L8;
  - a service refusal (usage limit, overload) is not a try: evaluate.py writes calls/<id>.refused-<n>.json and a rerun
    calls it again; the level is `incomplete` and a horizon resting on it is printed `>= L`;
  - money: segment by segment. A segment that has not started starts only when MEASURED spend + ESTIMATED timeout
    charges + an ESTIMATED reserve for unfinished started segments + its own ESTIMATED cost fit the budget (the estimate
    is re-made from the MEASURED calls on disk); otherwise it and every later segment are deferred for all settings.
    A segment once started runs for all of them; inside it the hard stop (`--hard-usd`, default 1.15 x the budget) marks
    the remaining levels `incomplete: budget` instead of starting a call round that could pass it;
  - levels above 8 are used only when `preverify` confirmed seeds 1-3 (family selfcheck and independent solver hooks);
    the first level that does not verify ends the segment for everyone (nothing above it is used);
  - a call on disk elsewhere (`--reuse-from DIR,...`) with the same model, effort, task id, family level, rep, time limit
    and prompt sha256 is copied in and marked `reused` (no new call, no new spend). Calls of the staged chain2 carry no
    hash: for UNLOCK and GAME L1-L8, reps 1-2 (LEGACY_REUSE) the hash is taken from manifest.json and the time limit from
    the `--timeout` of the run's command line (`<stage>/<family>.log`, or chain.log).
One evaluate.py run per level and try round: OUT/<stage>/<family>/L<k>/ with `--reps 2 --parallel 2 --levels k-k
--ladder-stop 0 --protocol fair`, then `--reps 3 --parallel 1` on a split.

  chain4.py run      --protocol fair --out DIR --budget-usd 200 [--hard-usd 230] [--segments game-x,count2]
                     [--stages a,b] [--parallel 8] [--timeout 1200] [--reuse-from DIR,...] [--dry-run]
  chain4.py plan     --protocol fair --out DIR [--budget-usd 200] [--json]    the same as run --dry-run
  chain4.py report   --protocol fair --out DIR [--json]   horizons, passes, score per level (mean, spread, agreement,
                                                          outcome kinds), accuracy, precision; speed and tokens apart
  chain4.py spent    --protocol fair --out DIR
  chain4.py preverify --out DIR [--families game,count2] [--levels 9-12] [--seeds 1-3] [--parallel 4]
The dry run prints the upper bound of calls (levels x 3 tries x settings: no stop rule, every tiebreak) and the
ESTIMATED calls and cost of EXPANSION-SPEC 12 (FAIR_C, FAIR_P, FAIR_EST_H; labelled ESTIMATED).
"""
import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, as_completed, wait

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SCRIPTS = os.path.join(ROOT, "skill", "token-budget-runner", "scripts")
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import ladder  # noqa: E402
import rng  # noqa: E402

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
# induce 9-11 = 7 and 8 step rules (family 27-29, the last that can be certified in 30 s). UNLOCK and GAME have no staged
# extension any more (EXPANSION-SPEC 6.1): their ladder levels 9-12 are now the X segment (family 21-24 and 31-34), run
# only by the fair protocol; the old extension levels (UNLOCK family 10, GAME family 15-18) are no longer reached.
EXT = {"trace": [11], "count": [12], "order": [10, 12], "spec": [9], "induce": [11]}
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


# Families run only by the fair protocol (EXPANSION-SPEC 3-5): the staged chain leaves them out, so its earlier chains
# (probes/chain, probes/chain2) report as before.
FAIR_ONLY = ("count2", "logic2", "spec2")
STAGED_FAMILIES = [f for f in ladder.FAMILIES if f not in FAIR_ONLY]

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
        self.fams = [f for f in STAGED_FAMILIES if f in ladder.available() and (not families or f in families)]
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
            for fam in STAGED_FAMILIES:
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


# ---------------------------------------------------------------- fair protocol (EXPANSION-SPEC 7, 8, 12)
# Segments in the priority order of EXPANSION-SPEC 12 (it orders work and sets no difficulty). lo..hi are ladder levels;
# an X segment (lo > 8) is reported as X1.. (ladder L9 = X1).
FAIR_SEGMENTS = [
    {"name": "game-x", "family": "game", "lo": 9, "hi": 12},
    {"name": "count2", "family": "count2", "lo": 1, "hi": 12},
    {"name": "logic2", "family": "logic2", "lo": 1, "hi": 12},
    {"name": "unlock-x", "family": "unlock", "lo": 9, "hi": 12},
    {"name": "spec2", "family": "spec2", "lo": 1, "hi": 8},   # ladder.MANIFEST_TOP (size cap)
    {"name": "unlock-base", "family": "unlock", "lo": 1, "hi": 8},
    {"name": "game-base", "family": "game", "lo": 1, "hi": 8},
]
FAIR_FIRST, FAIR_TRIES = 2, 3      # tries 1 and 2 first; try 3 only on a split (variant 7a)
HARD_FACTOR = 1.15                 # default hard stop = 1.15 x the budget ($230 for $200, EXPANSION-SPEC 12)
# ESTIMATED cost model of EXPANSION-SPEC 12: per setting and segment 2.2 x 2c + 2.3 x f, with f = p x ceiling + (1 - p) x c.
# c (usd per finished call near the break) is the spec's design value (from M12); p is the MEASURED timeout share of
# failed calls of both earlier chains (M11). Re-made from the MEASURED calls on disk once there are some.
EST_TRIES_PASSED, EST_TRIES_BREAK = 2.2, 2.3
FAIR_C = {"haiku-low": 0.05, "haiku-max": 0.12, "sonnet-medium": 0.80, "opus-high": 1.20, "sonnet-max": 1.00,
          "fable-high": 3.50, "opus-max": 1.20, "fable-max": 2.50}
FAIR_P = {"haiku-low": 3 / 47.0, "haiku-max": 7 / 9.0, "sonnet-medium": 7 / 19.0, "opus-high": 7 / 10.0,
          "sonnet-max": 8 / 8.0, "fable-high": 6 / 8.0, "opus-max": 8 / 8.0, "fable-max": 6 / 6.0}
# ESTIMATED horizons per setting (STAGES order), only for the dry run's expected number of calls: levels run = horizon + 1
# (the failed level), at most the segment's length, times 2.2 tries. COUNT2: EXPANSION-SPEC 12 (54 levels); GAME X: a
# guess giving the spec's "about 25 levels"; the new families without a figure take COUNT2's, the X segments GAME X's,
# the base segments the MEASURED staged chain2 horizons (M5, M6). X horizons count X levels (0-4).
FAIR_EST_H = {"count2": [3, 4, 5, 6, 6, 7, 7, 8], "logic2": [3, 4, 5, 6, 6, 7, 7, 8], "spec2": [3, 4, 5, 6, 6, 7, 7, 8],
              "game-x": [0, 1, 2, 2, 3, 3, 4, 4], "unlock-x": [0, 1, 2, 2, 3, 3, 4, 4],
              "unlock-base": [3, 3, 4, 3, 5, 5, 3, 5], "game-base": [2, 5, 0, 7, 4, 7, 7, 7]}
# Calls of the staged chain2 carry no prompt hash; reused only for these families at ladder levels 1..8, reps 1-2
# (EXPANSION-SPEC 7: C0 proves those prompts unchanged since the manifest was frozen).
LEGACY_REUSE = {"unlock": 8, "game": 8}
LEGACY_REPS = (1, 2)
# UNLOCK X claims (EXPANSION-SPEC 10.2): near-unlocks at least 3 / 6 / 10 at X2 / X3 / X4 (ladder L10-L12).
X_NEAR = {10: 3, 11: 6, 12: 10}
ANSWERED = ("correct", "partial", "wrong")


def _sha256(text):
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / float(len(xs)) if xs else None


def _median(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2.0


def _evaluate_module():
    if SCRIPTS not in sys.path:
        sys.path.insert(0, SCRIPTS)
    import evaluate  # noqa: E402  (selftest only: evaluate.py in this process with a stand-in runner)
    return evaluate


PREVERIFY_CODE = r'''
import importlib, json, sys, time
sys.path.insert(0, sys.argv[1]); sys.path.insert(0, sys.argv[2])
import ladder
f, lv, seed = sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
checks, why, t0 = {}, [], time.time()
def note(name, ok, detail=""):
    checks[name] = bool(ok)
    if not ok:
        why.append(name + ((": " + str(detail)[:160]) if detail not in ("", None) else ""))
try:
    bad = ladder.family(f).selfcheck(levels=(ladder.fam_level(f, lv),), seeds=(seed,))
    note("selfcheck", not bad, "; ".join(str(x) for x in bad[:2]))
    try:
        v = importlib.import_module("verify_" + f)
    except ImportError as e:
        v = None
        note("solver", False, "no verify_%s.py (%s)" % (f, e))
    if v is not None:
        p = ladder.full_prompt(f, lv, seed)
        d = ladder.score_reply(f, lv, seed, v.solve(p))
        note("solver", d["passed"], d.get("reason"))
        if hasattr(v, "count_solutions"):
            note("count_solutions", v.count_solutions(p, 2) == 1)
        if hasattr(v, "check_guarantee"):
            note("check_guarantee", v.check_guarantee(p)[0])
        if hasattr(v, "search_class"):
            stated = (ladder.instance(f, lv, seed).get("meta") or {}).get("search_class")
            got = v.search_class(p)
            got = got[0] if isinstance(got, (tuple, list)) and got else got
            if stated is not None and got is not None:
                note("search_class", got == stated, "%s, stated %s" % (got, stated))
        if ladder.segment(f, lv) == "x" and f == "unlock":
            note("exactly one passing input", len(v.passing_inputs(p, 2)) == 1)
            need = __NEAR__.get(lv, 0)
            if need:
                n = v.near_unlocks(p)
                note("near-unlocks >= %d" % need, n >= need, n)
        if ladder.segment(f, lv) == "x" and f == "game":
            for name, ok in v.check_x_claims(lv, v.analyse_x(p)):
                note(name, ok)
except Exception as e:
    note("error", False, "%s: %s" % (type(e).__name__, e))
print(json.dumps({"ok": bool(checks) and all(checks.values()), "checks": checks, "why": "; ".join(why),
                  "seconds": round(time.time() - t0, 2)}, sort_keys=True))
'''.replace("__NEAR__", repr(X_NEAR))


def preverify_items(out, items, parallel=4, timeout=1800, log=None):
    """Runs the family selfcheck and the independent solver hooks on each (family, ladder level, seed) and records the
    result in OUT/verified.json under "items" ("<family>-L<k>-r<seed>": {ok, checks, why, seconds}). Returns that dict."""
    log = log or (lambda s: (sys.stdout.write(s + "\n"), sys.stdout.flush()))
    path = os.path.join(out, "verified.json")
    lock = threading.Lock()
    results = {}

    def one(item):
        fam, lv, seed = item
        try:
            p = subprocess.run([sys.executable, "-c", PREVERIFY_CODE, HERE, os.path.join(HERE, "verify"), fam, str(lv), str(seed)],
                               cwd=HERE, capture_output=True, text=True, timeout=timeout)
            line = next((x for x in reversed(p.stdout.splitlines()) if x.strip().startswith("{")), "")
            res = json.loads(line) if line else {"ok": False, "checks": {}, "why": "no result: " + (p.stderr or "")[-200:]}
        except subprocess.TimeoutExpired:
            res = {"ok": False, "checks": {}, "why": "did not finish in %d s" % timeout}
        except ValueError:
            res = {"ok": False, "checks": {}, "why": "unreadable result"}
        key = "%s-L%d-r%d" % (fam, lv, seed)
        with lock:
            results[key] = res
            doc = _load_json(path) or {}
            doc["schema"] = "preverify/1"
            doc.setdefault("items", {})[key] = res
            try:
                os.makedirs(out, exist_ok=True)
                tmp = path + ".%d.tmp" % threading.get_ident()
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(doc, f, indent=1, sort_keys=True)
                os.replace(tmp, path)
            except OSError:
                pass
            log("  preverify %-16s %s%s" % (key, "ok" if res.get("ok") else "NOT VERIFIED",
                                            "" if res.get("ok") else ": " + str(res.get("why"))[:160]))
        return res
    with ThreadPoolExecutor(max_workers=max(1, parallel)) as pool:
        list(pool.map(one, items))
    return results


class Fair(object):
    """The fair protocol: one job per (setting, segment), climbing level by level; everything is read back from disk, so a
    rerun resumes. `runner` (selftest only) runs evaluate.py in this process with a stand-in model runner."""

    def __init__(self, out, timeout=1200, segments=None, stages=None, families=None, log=None, runner=None,
                 reuse=None, manifest=None, verify_fn=None, table=None):
        self.out = os.path.abspath(out)
        self.timeout = int(timeout)
        self.stages = [s for s in STAGES if not stages or s["name"] in stages]
        table = table if table is not None else FAIR_SEGMENTS
        self.segs = [dict(s) for s in table if (not segments or s["name"] in segments)
                     and (not families or s["family"] in families)]
        self.log = log or (lambda s: (sys.stdout.write(s + "\n"), sys.stdout.flush()))
        self.runner = runner
        self.reuse = [os.path.abspath(d) for d in (reuse or [])]
        self.manifest = manifest or ladder.manifest_path()
        self.verify_fn = verify_fn
        self._lock = threading.Lock()
        self._inflight = 0.0
        self._manifest_doc = None
        self.abort = None
        self.fails_in_row = 0

    # ------------------------------------------------------------ files
    def folder(self, st, fam, lv):
        return os.path.join(self.out, st["name"], fam, "L%d" % int(lv))

    def keep(self, st, fam, lv, rep):
        return os.path.join(self.folder(st, fam, lv), "answers", "tier4-%s-%s-%d" % (st["model"], st["effort"], int(rep)))

    def n_refused(self, st, fam, lv, rep):
        tid = ladder.task_id(fam, lv)
        try:
            return sum(1 for x in os.listdir(os.path.join(self.keep(st, fam, lv, rep), "calls"))
                       if x.startswith(tid + ".refused-") and x.endswith(".json"))
        except OSError:
            return 0

    def _marker(self, st, fam, lv):
        return os.path.join(self.folder(st, fam, lv), "INCOMPLETE")

    def _deferred_path(self):
        return os.path.join(self.out, "fair-deferred.json")

    def deferred(self):
        return _load_json(self._deferred_path()) or {}

    def _set_deferred(self, name, entry):
        with self._lock:
            doc = self.deferred()
            if entry is None:
                if name not in doc:
                    return
                doc.pop(name)
            else:
                doc[name] = entry
            os.makedirs(self.out, exist_ok=True)
            with open(self._deferred_path(), "w", encoding="utf-8") as f:
                json.dump(doc, f, indent=1, sort_keys=True)

    # ------------------------------------------------------------ levels and verification
    def verified(self, fam, lv):
        """True / False when preverify judged all of seeds 1-3 of a level above 8; None when it has not run for all."""
        if lv <= BASE_TOP:
            return True
        if self.verify_fn is not None:
            return bool(self.verify_fn(fam, lv))
        items = (_load_json(os.path.join(self.out, "verified.json")) or {}).get("items") or {}
        got = [items.get("%s-L%d-r%d" % (fam, lv, s)) for s in (1, 2, 3)]
        if any(g is None for g in got):
            return None
        return all(bool(g.get("ok")) for g in got)

    def seg_levels(self, seg, verify=False):
        """The levels a segment uses: lo..hi, ended below the first level above 8 that did not verify. verify=True runs
        preverify for levels not yet judged (run only); otherwise an unjudged level is listed (plan and report say so)."""
        out = []
        for lv in range(seg["lo"], seg["hi"] + 1):
            ok = self.verified(seg["family"], lv)
            if ok is None and verify:
                preverify_items(self.out, [(seg["family"], lv, s) for s in (1, 2, 3)], parallel=3, log=self.log)
                ok = self.verified(seg["family"], lv)
            if ok is False or (ok is None and verify):
                break
            out.append(lv)
        return out

    def unjudged(self, seg):
        return [lv for lv in range(max(seg["lo"], BASE_TOP + 1), seg["hi"] + 1) if self.verified(seg["family"], lv) is None]

    # ------------------------------------------------------------ state, read back from disk
    def tries(self, st, fam, lv):
        """{rep: try} for the finished tries of one level (reps whose evaluate.py record is complete)."""
        tid = ladder.task_id(fam, lv)
        recs = read_records(self.folder(st, fam, lv))
        out = {}
        for rep in range(1, FAIR_TRIES + 1):
            r = recs.get(rep)
            if not r or r.get("error") or tid not in (r.get("tasks") or {}):
                continue
            c = _load_json(os.path.join(self.keep(st, fam, lv, rep), "calls", tid + ".json")) or {}
            score = (r.get("task_score") or {}).get(tid, c.get("score"))
            out[rep] = {"rep": rep, "passed": r["tasks"][tid] == 1.0, "score": score,
                        "outcome": (r.get("task_outcome") or {}).get(tid, c.get("outcome")), "call": c}
        return out

    def level_state(self, st, fam, lv):
        """{"state": passed | failed | pending | refused | error | budget, "k", "n", "need": [reps], "tries"}."""
        t = self.tries(st, fam, lv)
        first = [t[r]["passed"] for r in range(1, FAIR_FIRST + 1) if r in t]
        if len(first) < FAIR_FIRST:
            need = [r for r in range(1, FAIR_FIRST + 1) if r not in t]
        elif sum(first) == 1 and FAIR_TRIES not in t:
            need = [FAIR_TRIES]
        else:
            need = []
        k, n = sum(1 for x in t.values() if x["passed"]), len(t)
        if not need:
            state = "passed" if k >= 2 else "failed"
        else:
            recs, kinds = read_records(self.folder(st, fam, lv)), []
            for rep in need:
                err = (recs.get(rep) or {}).get("error")
                if err:
                    kinds.append("refused" if "service refusal" in str(err) else "error")
                elif self.n_refused(st, fam, lv, rep):
                    kinds.append("refused")
            if os.path.exists(self._marker(st, fam, lv)):
                kinds.append("budget")
            state = next((x for x in ("refused", "error", "budget") if x in kinds), "pending")
        return {"state": state, "k": k, "n": n, "need": need, "tries": t}

    def climb(self, st, seg, levels=None):
        """{"horizon", "status": done | incomplete, "at": level the climb waits on, "levels": {lv: state}, "ran": bool}."""
        levels = self.seg_levels(seg) if levels is None else levels
        h, rows, status, at, stopped, ran = seg["lo"] - 1, {}, "done", None, False, False
        for lv in levels:
            if stopped:
                rows[lv] = {"state": "skipped: stop"}
                continue
            if status == "incomplete":
                rows[lv] = {"state": "not run"}
                continue
            s = self.level_state(st, seg["family"], lv)
            rows[lv] = s
            ran = ran or bool(s["n"]) or s["state"] in ("refused", "error")
            if s["state"] == "passed":
                h = lv
            elif s["state"] == "failed":
                stopped = True
            else:
                status, at = "incomplete", lv
        return {"horizon": h, "status": status, "at": at, "levels": rows, "ran": ran}

    @staticmethod
    def label(seg, h, incomplete=False):
        x = seg["lo"] > BASE_TOP
        text = ("X%d" % (h - BASE_TOP)) if x else ("L%d" % h)
        return (">= " + text) if incomplete else text

    def seg_started(self, seg):
        return any(os.path.isdir(self.folder(st, seg["family"], lv)) for st in self.stages
                   for lv in range(seg["lo"], seg["hi"] + 1))

    # ------------------------------------------------------------ money
    def calls(self, stage=None, seg=None):
        """[(stage name, call record)] of the call files under OUT (service refusal files left out): of every setting and
        every family folder (the whole chain counts against the budget, whatever --stages or --segments select), or of one
        setting and / or one segment."""
        out = []
        for st in STAGES if stage is None else [s for s in STAGES if s["name"] == stage]:
            if seg is None:
                folders = sorted(glob.glob(os.path.join(self.out, st["name"], "*", "L*")))
            else:
                folders = [self.folder(st, seg["family"], lv) for lv in range(seg["lo"], seg["hi"] + 1)]
            for folder in folders:
                for path in sorted(glob.glob(os.path.join(folder, "answers", "*", "calls", "*.json"))):
                    if ".refused-" in os.path.basename(path):
                        continue
                    c = _load_json(path)
                    if c is not None:
                        out.append((st["name"], c))
        return out

    def spent(self, stage=None, seg=None):
        """(MEASURED usd, ESTIMATED usd for calls without a cost (charged at the ceiling), calls made, calls reused).
        A reused call was paid by an earlier chain and is not counted."""
        measured, guessed, made, reused = 0.0, 0.0, 0, 0
        seen = set()
        for name, c in self.calls(stage, seg):
            key = (name, c.get("id"), str(c.get("rep")))
            if key in seen:      # two segments of one family share no level, but be safe
                continue
            seen.add(key)
            if c.get("reused"):
                reused += 1
                continue
            made += 1
            if c.get("cost_usd") is not None:
                measured += float(c["cost_usd"])
            else:
                st = next(s for s in STAGES if s["name"] == name)
                guessed += ceiling_usd(st["model"], c.get("timeout_s") or self.timeout)
        return measured, guessed, made, reused

    def cost_model(self, st, measured=True):
        """{"c", "p", "f", "ceiling", "est", "source"}: the ESTIMATED cost of one setting on one segment (EXPANSION-SPEC 12),
        with c and p re-made from this setting's MEASURED calls on disk when there are any."""
        ceil = ceiling_usd(st["model"], self.timeout)
        c, p = FAIR_C.get(st["name"], ceil), FAIR_P.get(st["name"], 1.0)
        source = "EXPANSION-SPEC 12 design values"
        if measured:
            costs, failed, touts = [], 0, 0
            for _n, call in self.calls(stage=st["name"]):
                if call.get("reused"):
                    continue
                if call.get("cost_usd") is not None:
                    costs.append(float(call["cost_usd"]))
                if call.get("outcome") and not call.get("passed"):
                    failed += 1
                    touts += 1 if call.get("outcome") == "timeout" else 0
            if costs:
                c = sum(costs) / len(costs)
                source = "re-made from %d MEASURED call(s)" % len(costs)
            if failed:
                p = touts / float(failed)
        f = p * ceil + (1 - p) * c
        return {"c": c, "p": p, "f": f, "ceiling": ceil, "est": EST_TRIES_PASSED * 2 * c + EST_TRIES_BREAK * f,
                "source": source}

    def seg_estimate(self, seg, measured=True, only=None):
        return sum(self.cost_model(st, measured)["est"] for st in self.stages if only is None or st["name"] in only)

    def unfinished_reserve(self, but=None):
        """ESTIMATED reserve for the settings whose started segment is not finished (one setting's segment estimate each)."""
        usd = 0.0
        for seg in self.segs:
            if seg is but or seg["name"] == (but or {}).get("name") or not self.seg_started(seg):
                continue
            for st in self.stages:
                if self.climb(st, seg)["status"] != "done":
                    usd += self.cost_model(st)["est"]
        return usd

    def call_limit(self, st, fam, lv):
        """The per-call spending limit handed to the CLI: 1.5 x ceiling + prompt allowance, the same rule for every setting."""
        try:
            chars = max(len(ladder.full_prompt(fam, lv, r)) for r in range(1, FAIR_TRIES + 1))
        except Exception:
            chars = 0
        return 1.5 * ceiling_usd(st["model"], self.timeout) + prompt_allowance_usd(st["model"], chars)

    # ------------------------------------------------------------ reuse by sha
    def _manifest_items(self):
        if self._manifest_doc is None:
            doc = _load_json(self.manifest) or {}
            self._manifest_doc = (doc.get("items") or {}) if doc.get("epoch") == rng.EPOCH else {}
        return self._manifest_doc

    @staticmethod
    def _log_timeout(keep_dir):
        """The --timeout of the run that wrote keep_dir, from its command line (<run folder>.log, else chain.log above);
        None when absent or not one value."""
        run_folder = os.path.dirname(os.path.dirname(keep_dir))
        cands = [run_folder + ".log"]
        d = run_folder
        for _ in range(3):
            d = os.path.dirname(d)
            cands.append(os.path.join(d, "chain.log"))
        for path in cands:
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    text = f.read()
            except OSError:
                continue
            vals = set(int(x) for x in re.findall(r"(?m)^\$ .*?--timeout[ =](\d+)", text))
            if len(vals) == 1:
                return vals.pop()
            if vals:
                return None
        return None

    def reuse_reason(self, st, fam, lv, rep, path):
        """None when the call file at path may be reused for (setting, family, level, rep), else why not."""
        c = _load_json(path)
        if c is None:
            return "unreadable"
        tid = ladder.task_id(fam, lv)
        keep_dir = os.path.dirname(os.path.dirname(path))
        m = re.match(r"^tier4-(.+)-([a-z]+)-(\d+)$", os.path.basename(keep_dir))
        model = c.get("model") or (m.group(1) if m else None)
        effort = c.get("effort") or (m.group(2) if m else None)
        crep = c.get("rep") if c.get("rep") is not None else (m.group(3) if m else None)
        if (model, effort) != (st["model"], st["effort"]):
            return "another setting"
        if c.get("id", tid) != tid or str(crep) != str(rep):
            return "another task or rep"
        if c.get("outcome") == "refused" and c.get("refused_by") == "service":
            return "a service refusal"
        if not os.path.isfile(os.path.join(keep_dir, "replies", tid + ".txt")):
            return "no reply"
        if c.get("fam_level") is not None and int(c["fam_level"]) != ladder.fam_level(fam, lv):
            return "another family level"
        tmo = c.get("timeout_s") if c.get("timeout_s") is not None else self._log_timeout(keep_dir)
        if tmo is None or int(tmo) != self.timeout:
            return "time limit %s, not %d s" % (tmo, self.timeout)
        if c.get("prompt_sha256"):
            if c["prompt_sha256"] != _sha256(ladder.full_prompt(fam, lv, rep)):
                return "prompt sha256 differs"
            return None
        if lv > LEGACY_REUSE.get(fam, 0) or int(rep) not in LEGACY_REPS:
            return "no prompt hash (allowed only for %s)" % ", ".join(
                "%s L1-L%d" % (f, t) for f, t in sorted(LEGACY_REUSE.items()))
        item = self._manifest_items().get("%s-r%d" % (tid, int(rep)))
        if not item or item[0] != _sha256(ladder.instance(fam, lv, rep)["prompt"]):
            return "manifest hash differs or is missing"
        return None

    def reuse_calls(self, st, fam, lv, reps):
        """Copies a reusable call (and its reply) from the --reuse-from folders for each rep that has none; returns
        {rep: source path}."""
        tid, done = ladder.task_id(fam, lv), {}
        for rep in reps:
            keep = self.keep(st, fam, lv, rep)
            if os.path.isfile(os.path.join(keep, "calls", tid + ".json")):
                continue
            found = None
            for d in self.reuse:
                for path in sorted(glob.glob(os.path.join(d, "**", "answers", "tier4-%s-%s-%d" % (st["model"], st["effort"], rep),
                                                          "calls", tid + ".json"), recursive=True)):
                    if os.path.abspath(path).startswith(self.out + os.sep):
                        continue
                    if self.reuse_reason(st, fam, lv, rep, path) is None:
                        found = path
                        break
                if found:
                    break
            if not found:
                continue
            c = _load_json(found)
            src_keep = os.path.dirname(os.path.dirname(found))
            u = c.get("usage") or {}
            wall = c.get("wall_ms") if c.get("wall_ms") is not None else c.get("duration_ms")
            c.update({"schema": "t4rec/2", "id": tid, "family": fam, "level": int(lv), "fam_level": ladder.fam_level(fam, lv),
                      "segment": ladder.segment(fam, lv), "rep": str(rep), "try": int(rep), "tiebreak": int(rep) == FAIR_TRIES,
                      "model": st["model"], "effort": st["effort"], "epoch": rng.EPOCH,
                      "prompt_sha256": _sha256(ladder.full_prompt(fam, lv, rep)), "timeout_s": self.timeout,
                      "reused": True, "reused_from": found, "cost_ceiling_usd": ceiling_usd(st["model"], self.timeout),
                      "cost_estimated": c.get("cost_usd") is None})
            for k, v in (("parallel", None), ("max_usd", None), ("attempt", 1), ("refused_at", None), ("refused_by", None),
                         ("wall_s", round(wall / 1000.0, 3) if wall is not None else None),
                         ("api_s", round(c["duration_api_ms"] / 1000.0, 3) if c.get("duration_api_ms") is not None else None),
                         ("output_tokens", int(u.get("output_tokens") or 0)), ("thinking_tokens", int(c.get("thinking") or 0)),
                         ("input_tokens", int(u.get("input_tokens") or 0))):
                c.setdefault(k, v)
            for k in ("outcome", "score", "passed"):   # evaluate.py grades the reused reply again and fills these
                c.pop(k, None)
            for sub in ("replies", "calls"):
                os.makedirs(os.path.join(keep, sub), exist_ok=True)
            shutil.copyfile(os.path.join(src_keep, "replies", tid + ".txt"), os.path.join(keep, "replies", tid + ".txt"))
            with open(os.path.join(keep, "calls", tid + ".json"), "w", encoding="utf-8") as f:
                json.dump(c, f)
            done[rep] = found
        return done

    # ------------------------------------------------------------ running
    def _evaluate(self, st, fam, lv, reps, parallel, limit):
        folder = self.folder(st, fam, lv)
        os.makedirs(folder, exist_ok=True)
        argv = ["run", "--suite", "tier4", "--models", st["model"], "--efforts", st["effort"], "--reps", str(reps),
                "--parallel", str(parallel), "--families", fam, "--levels", "%d-%d" % (lv, lv), "--ladder-stop", "0",
                "--inner-parallel", "1", "--protocol", "fair", "--timeout", str(self.timeout),
                "--max-usd-per-run", "%.2f" % limit, "--cost-ceiling-usd", "%.4f" % ceiling_usd(st["model"], self.timeout),
                "--out", folder]
        if self.runner is not None:
            ev = _evaluate_module()
            try:
                ev.main(argv + ["--quiet"], runner=self.runner)
            except SystemExit as e:
                self.log("  evaluate.py stopped: %s" % e)
            return
        cmd = [sys.executable, os.path.join(SCRIPTS, "evaluate.py")] + argv
        with open(folder + ".log", "a", encoding="utf-8") as logf:
            logf.write("\n$ %s\n" % " ".join(cmd))
            logf.flush()
            try:
                subprocess.run(cmd, stdout=logf, stderr=subprocess.STDOUT, cwd=ROOT, timeout=(self.timeout + 120) * 2 * 2 + 600)
            except subprocess.TimeoutExpired:
                logf.write("\nchain4: evaluate.py did not return in time\n")

    def _job(self, st, seg, levels, hard):
        """(status, why) for one setting on one segment: done | refused | budget | failed | stopped."""
        fam, tried, ran = seg["family"], set(), set()
        while True:
            cl = self.climb(st, seg, levels)
            if cl["status"] == "done":
                return "done", "horizon %s" % self.label(seg, cl["horizon"])
            if self.abort:
                return "stopped", self.abort
            lv = cl["at"]
            s = cl["levels"][lv]
            key = (lv, tuple(s["need"]))
            if s["state"] == "refused" and lv in ran:   # one round per run: a usage limit is not asked again at once
                return "refused", "L%d waits on a service refusal (not a try); a rerun calls it again" % lv
            if key in tried or (s["state"] == "error" and lv in ran):
                return "failed", "L%d: evaluate.py left no complete record (see %s.log)" % (lv, self.folder(st, fam, lv))
            tried.add(key)
            ran.add(lv)
            limit = self.call_limit(st, fam, lv)
            need_usd = len(s["need"]) * limit
            with self._lock:
                m, g, _c, _r = self.spent()
                if m + g + self._inflight + need_usd > hard:
                    os.makedirs(self.folder(st, fam, lv), exist_ok=True)
                    with open(self._marker(st, fam, lv), "w", encoding="utf-8") as f:
                        f.write("budget: spent $%.2f (ESTIMATED charges included) + in flight $%.2f + this round's limit "
                                "$%.2f > hard stop $%.2f\n" % (m + g, self._inflight, need_usd, hard))
                    return "budget", "incomplete: budget at L%d (hard stop $%.2f)" % (lv, hard)
                self._inflight += need_usd
            try:
                if os.path.exists(self._marker(st, fam, lv)):
                    os.remove(self._marker(st, fam, lv))
                got = self.reuse_calls(st, fam, lv, s["need"])
                for rep, src in sorted(got.items()):
                    self.log("  %-13s %-9s L%d rep %d reused from %s" % (st["name"], seg["name"], lv, rep, src))
                self._evaluate(st, fam, lv, max(s["need"]), min(FAIR_FIRST, len(s["need"])), limit)
            finally:
                with self._lock:
                    self._inflight -= need_usd

    def _run_segment(self, seg, hard, parallel):
        levels = self.seg_levels(seg, verify=self.runner is None and self.verify_fn is None)
        if not levels:
            self.log("segment %s: no level verifies; not run" % seg["name"])
            return
        if levels[-1] < seg["hi"]:
            self.log("segment %s: L%d and above did not verify offline; the segment ends at L%d for every setting" % (
                seg["name"], levels[-1] + 1, levels[-1]))
        order = sorted(self.stages, key=lambda st: self.cost_model(st, measured=False)["est"])   # cheapest first
        self.log("segment %s (%s L%d-L%d): %s" % (seg["name"], seg["family"], levels[0], levels[-1],
                                                  ", ".join(st["name"] for st in order)))
        with ThreadPoolExecutor(max_workers=max(1, parallel)) as pool:
            futs = dict((pool.submit(self._job, st, seg, levels, hard), st) for st in order)
            for fu in as_completed(futs):
                st = futs[fu]
                try:
                    status, why = fu.result()
                except Exception as e:  # one broken job never takes the chain down
                    status, why = "failed", "%s: %s" % (type(e).__name__, e)
                with self._lock:
                    if status == "failed":
                        self.fails_in_row += 1
                        if self.fails_in_row >= 3 and not self.abort:
                            self.abort = "three jobs failed in a row (an outage?): nothing more is started"
                    elif status == "done":
                        self.fails_in_row = 0
                self.log("  %-13s %-9s %s: %s" % (st["name"], seg["name"], status, why))
        if self.abort:
            self.log("CHAIN STOPPED: " + self.abort)

    def run(self, budget, hard=None, parallel=8):
        hard = budget * HARD_FACTOR if hard is None else float(hard)
        held = None
        for seg in self.segs:
            if self.abort:
                break
            if held is None and not self.seg_started(seg):
                m, g, _c, _r = self.spent()
                res, est = self.unfinished_reserve(but=seg), self.seg_estimate(seg)
                if m + g + res + est > budget:
                    held = seg["name"]
                    self._set_deferred(seg["name"], {
                        "why": "budget: spent $%.2f (ESTIMATED charges included) + ESTIMATED reserve $%.2f + this segment's "
                               "ESTIMATED $%.2f > $%.2f" % (m + g, res, est, budget), "estimate_usd": round(est, 2)})
                    self.log("segment %s deferred for all settings: %s" % (seg["name"], self.deferred()[seg["name"]]["why"]))
                    continue
            elif held is not None and not self.seg_started(seg):
                self._set_deferred(seg["name"], {"why": "a segment of higher priority (%s) is deferred" % held,
                                                 "estimate_usd": round(self.seg_estimate(seg), 2)})
                self.log("segment %s deferred for all settings: %s" % (seg["name"], self.deferred()[seg["name"]]["why"]))
                continue
            self._set_deferred(seg["name"], None)
            self._run_segment(seg, hard, parallel)
        m, g, c, r = self.spent()
        self.log("fair chain: %d calls (%d reused), MEASURED $%.2f%s" % (
            c, r, m, (", ESTIMATED +$%.2f for calls without a cost" % g) if g else ""))
        return 2 if self.abort else 0

    # ------------------------------------------------------------ plan (dry run)
    def plan_data(self, budget, hard=None):
        hard = budget * HARD_FACTOR if hard is None else float(hard)
        m, g, made, reused = self.spent()
        doc = {"out": self.out, "timeout_s": self.timeout, "budget_usd": budget, "hard_usd": hard, "settings": [],
               "segments": [], "spent": {"usd_measured": round(m, 4), "usd_estimated": round(g, 4), "calls": made,
                                         "reused": reused}}
        for st in self.stages:
            cm = self.cost_model(st)
            doc["settings"].append(dict((k, round(v, 4) if isinstance(v, float) else v) for k, v in cm.items()))
            doc["settings"][-1].update({"name": st["name"], "model": st["model"], "effort": st["effort"]})
        projected, held = m + g, None
        for seg in self.segs:
            levels = list(range(seg["lo"], seg["hi"] + 1))
            n = len(levels)
            hs = FAIR_EST_H.get(seg["name"]) or [n - 1] * len(STAGES)
            idx = dict((s["name"], i) for i, s in enumerate(STAGES))
            lv_run = sum(min(hs[idx[st["name"]]] + 1, n) for st in self.stages)
            est = self.seg_estimate(seg)
            started = self.seg_started(seg)
            unfinished = [st["name"] for st in self.stages if self.climb(st, seg)["status"] != "done"] if started else None
            if started:
                decision = "complete" if not unfinished else "started: continues (%d setting(s) unfinished)" % len(unfinished)
                add = self.seg_estimate(seg, only=unfinished) if unfinished else 0.0
            elif held is not None:
                decision, add = "deferred: a segment of higher priority (%s) is deferred" % held, 0.0
            elif projected + est > budget:
                held = seg["name"]
                decision, add = "deferred: projected $%.2f + ESTIMATED $%.2f > budget $%.2f" % (projected, est, budget), 0.0
            else:
                decision, add = "run", est
            projected += add
            doc["segments"].append({"name": seg["name"], "family": seg["family"], "lo": seg["lo"], "hi": seg["hi"],
                                    "levels": n, "settings": len(self.stages), "upper_bound": n * FAIR_TRIES * len(self.stages),
                                    "est_levels_run": lv_run, "est_calls": round(lv_run * EST_TRIES_PASSED, 1),
                                    "est_usd": round(est, 2), "decision": decision,
                                    "runs": not decision.startswith("deferred"), "not_preverified": self.unjudged(seg)})
        runs = [s for s in doc["segments"] if s["runs"]]
        doc["upper_bound"] = sum(s["upper_bound"] for s in runs)
        doc["upper_levels"] = sum(s["levels"] for s in runs)
        doc["est_calls"] = round(sum(s["est_calls"] for s in runs), 1)
        doc["est_usd"] = round(sum(s["est_usd"] for s in runs), 2)
        doc["deferred_usd"] = round(sum(s["est_usd"] for s in doc["segments"] if not s["runs"]), 2)
        return doc

    def plan(self, budget, hard=None, as_json=False):
        doc = self.plan_data(budget, hard)
        if as_json:
            self.log(json.dumps(doc, indent=1, sort_keys=True))
            return doc
        self.log("tier4 FAIR plan for %s (dry run: no call is made)" % self.out)
        self.log("time limit %d s per call for every setting; per-call limit 1.5 x ceiling + prompt allowance; budget $%.2f, "
                 "hard stop $%.2f; spent so far MEASURED $%.2f%s" % (
                     self.timeout, doc["budget_usd"], doc["hard_usd"], doc["spent"]["usd_measured"],
                     (" + ESTIMATED $%.2f" % doc["spent"]["usd_estimated"]) if doc["spent"]["usd_estimated"] else ""))
        self.log("\nSettings (ESTIMATED per segment = 2.2 x 2c + 2.3 x f, f = p x ceiling + (1 - p) x c):")
        for s in doc["settings"]:
            self.log("  %-13s c $%.2f  p %.2f  ceiling $%.2f  f $%.2f  per segment $%.2f  (%s)" % (
                s["name"], s["c"], s["p"], s["ceiling"], s["f"], s["est"], s["source"]))
        self.log("\n  %-3s %-12s %-15s %-20s %-16s %-14s %s" % ("#", "segment", "levels", "upper bound", "ESTIMATED calls",
                                                               "ESTIMATED usd", "decision"))
        for i, s in enumerate(doc["segments"], 1):
            self.log("  %-3d %-12s %-15s %-20s %-16s %-14s %s%s" % (
                i, s["name"], "%s L%d-L%d" % (s["family"], s["lo"], s["hi"]),
                "%d x 3 x %d = %d" % (s["levels"], s["settings"], s["upper_bound"]), "about %.0f" % s["est_calls"],
                "$%.2f" % s["est_usd"], s["decision"],
                ("  [not yet preverified: %s]" % ", ".join("L%d" % x for x in s["not_preverified"])) if s["not_preverified"] else ""))
        self.log("\nUpper bound: %d calls = %d levels x 3 tries x %d settings (no stop rule, every tiebreak)" % (
            doc["upper_bound"], doc["upper_levels"], len(self.stages)))
        self.log("ESTIMATED: about %.0f calls, about $%.2f (2.2 tries per level run; ESTIMATED horizons FAIR_EST_H)" % (
            doc["est_calls"], doc["est_usd"]))
        deferred = [s for s in doc["segments"] if not s["runs"]]
        if deferred:
            self.log("Deferred for all settings until the budget is raised: %s, ESTIMATED $%.2f" % (
                ", ".join(s["name"] for s in deferred), doc["deferred_usd"]))
        return doc

    # ------------------------------------------------------------ report
    @staticmethod
    def _stats(tries):
        """Score per level: k, n, mean score, spread and agreement of tries 1-2, outcome kinds, speed apart."""
        ts = [tries[r] for r in sorted(tries)]
        first = [tries[r] for r in range(1, FAIR_FIRST + 1) if r in tries]
        scores = [t["score"] for t in ts if t["score"] is not None]
        out = {"k": sum(1 for t in ts if t["passed"]), "n": len(ts), "mean_score": _mean(scores),
               "spread": None, "agree": None, "agree_parsed": None, "outcomes": {}, "wrong_kinds": {},
               "tiebreak": FAIR_TRIES in tries,
               "reused": sum(1 for t in ts if t["call"].get("reused"))}
        if len(first) == FAIR_FIRST and all(t["score"] is not None for t in first):
            out["spread"] = max(t["score"] for t in first) - min(t["score"] for t in first)
            # Tries 1 and 2 answer different instances (try t = seed t), so "given identically" is read per sub-answer as
            # the same right / wrong verdict (`sub`); the literal comparison of the parsed values is kept as agree_parsed.
            for field, key in (("sub", "agree"), ("parsed", "agree_parsed")):
                a, b = (list(t["call"].get(field) or []) for t in first)
                width = max(len(a), len(b))
                if width:
                    out[key] = sum(1 for i in range(min(len(a), len(b))) if a[i] == b[i]) / float(width)
        for t in ts:
            kind = t["outcome"] or "unknown"
            out["outcomes"][kind] = out["outcomes"].get(kind, 0) + 1
            if kind in ("wrong", "partial", "output-limit") and t["call"].get("wrong_kind"):
                wk = t["call"]["wrong_kind"]
                out["wrong_kinds"][wk] = out["wrong_kinds"].get(wk, 0) + 1
        num = [d for t in ts for d in (t["call"].get("num") or []) if isinstance(d, dict)]
        miss = [d for d in num if d.get("within_tol") is False]
        out["tol_miss"], out["tol_close"] = len(miss), sum(1 for d in miss if d.get("close"))
        for tag, sel in (("correct", [t for t in ts if t["outcome"] == "correct"]),
                         ("other", [t for t in ts if t["outcome"] != "correct"])):
            out["wall_s_" + tag] = _median([t["call"].get("wall_s") for t in sel])
            out["thinking_" + tag] = _median([t["call"].get("thinking_tokens", t["call"].get("thinking")) for t in sel])
        return out

    def data(self):
        deferred = self.deferred()
        doc = {"out": self.out, "protocol": "fair", "timeout_s": self.timeout, "settings": [s["name"] for s in self.stages],
               "segments": []}
        for seg in self.segs:
            levels = self.seg_levels(seg)
            sd = {"name": seg["name"], "family": seg["family"], "lo": seg["lo"], "hi": seg["hi"], "levels": levels,
                  "x": seg["lo"] > BASE_TOP, "started": self.seg_started(seg), "not_preverified": self.unjudged(seg),
                  "deferred": None if self.seg_started(seg) else (deferred.get(seg["name"]) or {}).get("why"),
                  "settings": {}}
            for st in self.stages:
                cl = self.climb(st, seg, levels)
                cell = {"status": cl["status"], "ran": cl["ran"], "horizon": cl["horizon"],
                        "label": self.label(seg, cl["horizon"], cl["status"] == "incomplete") if cl["ran"] else None,
                        "at": cl["at"], "levels": {}, "tries": []}
                for lv in levels:
                    row = cl["levels"].get(lv) or {"state": "not run"}
                    lc = {"state": row["state"]}
                    if row.get("tries"):
                        lc.update(self._stats(row["tries"]))
                        for rep, t in sorted(row["tries"].items()):
                            c = t["call"]
                            cell["tries"].append({"level": lv, "rep": rep, "passed": t["passed"], "score": t["score"],
                                                  "outcome": t["outcome"], "wrong_kind": c.get("wrong_kind"),
                                                  "tiebreak": rep == FAIR_TRIES, "wall_s": c.get("wall_s"),
                                                  "thinking_tokens": c.get("thinking_tokens", c.get("thinking")),
                                                  "output_tokens": c.get("output_tokens"), "cost_usd": c.get("cost_usd"),
                                                  "reused": bool(c.get("reused")), "periodic": (c.get("diag") or {}).get("periodic")})
                    if row["state"] in ("refused", "error", "budget", "pending"):
                        lc["waiting"] = {"refused": "a service refusal (not a try; a rerun calls it again)",
                                         "error": "an infrastructure error (a rerun retries it)",
                                         "budget": "incomplete: budget (hard stop)", "pending": "not run yet"}[row["state"]]
                    cell["levels"][str(lv)] = lc
                m, g, made, reused = self.spent(stage=st["name"], seg=seg)
                cell.update({"calls": made, "reused": reused, "usd_measured": round(m, 4), "usd_estimated": round(g, 4)})
                tr = cell["tries"]
                answered = [t["score"] for t in tr if t["outcome"] in ANSWERED]
                correct = [t for t in tr if t["outcome"] == "correct"]
                spreads = [lc["spread"] for lc in cell["levels"].values() if lc.get("spread") is not None]
                agrees = [lc["agree"] for lc in cell["levels"].values() if lc.get("agree") is not None]
                cell["accuracy_all"] = {"mean": _mean([t["score"] for t in tr]), "n": len(tr)}
                cell["accuracy_answered"] = {"mean": _mean(answered), "n": len(answered)}
                cell["precision"] = {"spread_mean": _mean(spreads), "spread0_share": (
                    sum(1 for x in spreads if x == 0) / float(len(spreads))) if spreads else None, "levels": len(spreads),
                    "agree_mean": _mean(agrees), "tol_miss": sum(lc.get("tol_miss", 0) for lc in cell["levels"].values()),
                    "tol_close": sum(lc.get("tol_close", 0) for lc in cell["levels"].values())}
                cell["outcomes"] = {}
                for t in tr:
                    cell["outcomes"][t["outcome"]] = cell["outcomes"].get(t["outcome"], 0) + 1
                cell["speed"] = {"wall_s_correct": _median([t["wall_s"] for t in correct]),
                                 "wall_s_other": _median([t["wall_s"] for t in tr if t["outcome"] != "correct"]),
                                 "thinking_correct": _median([t["thinking_tokens"] for t in correct]),
                                 "thinking_other": _median([t["thinking_tokens"] for t in tr if t["outcome"] != "correct"]),
                                 "output_tokens_per_correct": (sum(t["output_tokens"] or 0 for t in tr) / float(len(correct)))
                                 if correct else None,
                                 "usd_per_correct": (sum(t["cost_usd"] or 0 for t in tr if not t["reused"]) / float(len(correct)))
                                 if correct else None}
                if seg["family"] == "game" and seg["lo"] <= BASE_TOP:   # the period-shortcut instances (M7), shown apart
                    cell["periodic_instances"] = [t for t in tr if (t["level"], t["rep"]) in ((7, 1), (8, 2))]
                sd["settings"][st["name"]] = cell
            # accuracy that compares settings: tries 1-2 of levels both (or all) ran
            def first_two(name, lv):
                return [t["score"] for t in sd["settings"][name]["tries"] if t["level"] == lv and t["rep"] <= FAIR_FIRST
                        and t["score"] is not None]
            ran = dict((n, set(lv for lv in levels if len(first_two(n, lv)) == FAIR_FIRST)) for n in sd["settings"])
            common = sorted(set.intersection(*ran.values())) if ran else []
            sd["common_levels"] = common
            sd["accuracy_common"] = dict((n, {"mean": _mean([s for lv in common for s in first_two(n, lv)]),
                                              "n": 2 * len(common)}) for n in sd["settings"])
            sd["pairwise"] = {}
            for a in sd["settings"]:
                for b in sd["settings"]:
                    if a == b:
                        continue
                    both = sorted(ran[a] & ran[b])
                    sd["pairwise"]["%s|%s" % (a, b)] = {"mean": _mean([s for lv in both for s in first_two(a, lv)]),
                                                        "levels": len(both)}
            doc["segments"].append(sd)
        m, g, made, reused = self.spent()
        doc["total"] = {"calls": made, "reused": reused, "usd_measured": round(m, 4), "usd_estimated": round(g, 4)}
        doc["by_setting"] = {}
        for st in self.stages:
            m, g, made, reused = self.spent(stage=st["name"])
            doc["by_setting"][st["name"]] = {"calls": made, "reused": reused, "usd_measured": round(m, 4),
                                             "usd_estimated": round(g, 4)}
        return doc

    def report(self, as_json=False):
        doc = self.data()
        if as_json:
            self.log(json.dumps(doc, indent=1, sort_keys=True))
            return doc
        f3 = lambda x: "-" if x is None else "%.3f" % x  # noqa: E731
        f0 = lambda x: "-" if x is None else ("%.1fk" % (x / 1000.0) if x >= 10000 else "%.0f" % x)  # noqa: E731
        self.log("tier4 FAIR chain: %s" % self.out)
        self.log("(every setting starts each segment at its first level on the same instances; tries 1 and 2, try 3 only on "
                 "a split; a level passes with 2 passed tries; time limit %d s per call. Score = right / Q per try, never "
                 "used for a horizon; seconds and tokens are shown apart and never mixed into a score. Blank = not run.)"
                 % self.timeout)
        for sd in doc["segments"]:
            name = "%s: %s L%d-L%d%s" % (sd["name"], sd["family"], sd["lo"], sd["hi"],
                                          " (X1-X%d)" % (sd["hi"] - BASE_TOP) if sd["x"] else "")
            state = ("deferred: " + sd["deferred"]) if sd["deferred"] else ("started" if sd["started"] else "not started")
            self.log("\n%s  [%s]%s" % (name, state, ("  (not yet preverified: %s)" % ", ".join(
                "L%d" % x for x in sd["not_preverified"])) if sd["not_preverified"] else ""))
            for n, cell in sd["settings"].items():
                if not cell["ran"]:
                    self.log("  %-13s not run" % n)
                    continue
                self.log("  %-13s horizon %-7s %d call(s)%s, MEASURED $%.2f%s" % (
                    n, cell["label"], cell["calls"], (" + %d reused" % cell["reused"]) if cell["reused"] else "",
                    cell["usd_measured"], ("  ESTIMATED +$%.2f (calls without a cost)" % cell["usd_estimated"])
                    if cell["usd_estimated"] else ""))
                for lv in sd["levels"]:
                    lc = cell["levels"][str(lv)]
                    tag = ("X%d" % (lv - BASE_TOP)) if sd["x"] else "L%d" % lv
                    if "n" not in lc:
                        self.log("      %-4s %s" % (tag, lc.get("waiting") or lc["state"]))
                        continue
                    kinds = ", ".join("%s %d" % (k, v) for k, v in sorted(lc["outcomes"].items()))
                    if lc["wrong_kinds"]:
                        kinds += " (" + ", ".join("%s %d" % (k, v) for k, v in sorted(lc["wrong_kinds"].items())) + ")"
                    self.log("      %-4s %d/%d  score %s  spread %s  agree %s  %s%s%s  | wall %s s / thinking %s (correct), "
                             "%s s / %s (not)" % (
                                 tag, lc["k"], lc["n"], f3(lc["mean_score"]), f3(lc["spread"]), f3(lc["agree"]), kinds,
                                 ("  tolerance misses %d (close %d)" % (lc["tol_miss"], lc["tol_close"])) if lc["tol_miss"] else "",
                                 ("  [waiting: %s]" % lc["waiting"]) if lc.get("waiting") else "",
                                 f0(lc["wall_s_correct"]), f0(lc["thinking_correct"]), f0(lc["wall_s_other"]),
                                 f0(lc["thinking_other"])))
                if cell.get("periodic_instances"):
                    self.log("      period-shortcut instances (L7 rep 1, L8 rep 2; shown apart): %s" % ", ".join(
                        "L%d r%d %s" % (t["level"], t["rep"], "pass" if t["passed"] else t["outcome"])
                        for t in cell["periodic_instances"]))
        self.log("\nHorizon by segment and setting (>= : rests on a level still incomplete; blank: not run):")
        self.log("  %-12s %s" % ("", " ".join("%-13s" % n for n in doc["settings"])))
        for sd in doc["segments"]:
            self.log("  %-12s %s" % (sd["name"], " ".join("%-13s" % (sd["settings"][n]["label"] or "")
                                                          for n in doc["settings"])))
        self.log("\nAccuracy (mean score 0-1, n tries):")
        for sd in doc["segments"]:
            if not any(c["ran"] for c in sd["settings"].values()):
                continue
            self.log("  %s" % sd["name"])
            self.log("    common levels (%s; the levels all settings ran, tries 1-2: confined to the weakest setting's "
                     "range): %s" % (", ".join("L%d" % x for x in sd["common_levels"]) or "none",
                                     "  ".join("%s %s" % (n, f3(v["mean"])) for n, v in sd["accuracy_common"].items())))
            self.log("    all tries (NOT comparable across settings: depends on the horizon): %s" % "  ".join(
                "%s %s (n %d)" % (n, f3(c["accuracy_all"]["mean"]), c["accuracy_all"]["n"])
                for n, c in sd["settings"].items() if c["ran"]))
            self.log("    answered only (correct, partial, wrong; conditional on finishing in time): %s" % "  ".join(
                "%s %s (n %d)" % (n, f3(c["accuracy_answered"]["mean"]), c["accuracy_answered"]["n"])
                for n, c in sd["settings"].items() if c["ran"]))
            for a in [n for n, c in sd["settings"].items() if c["ran"]]:
                self.log("    pairwise, %-13s (its mean on the levels both ran, tries 1-2): %s" % (a, "  ".join(
                    "vs %s %s (%d lv)" % (b, f3(v["mean"]), v["levels"]) for b, v in (
                        (k.split("|")[1], v) for k, v in sd["pairwise"].items() if k.split("|")[0] == a) if v["levels"])))
        self.log("\nPrecision (tries 1-2; agreement = share of sub-answers with the same right/wrong verdict) and outcome kinds:")
        for sd in doc["segments"]:
            for n, c in sd["settings"].items():
                if not c["ran"]:
                    continue
                p = c["precision"]
                self.log("  %-12s %-13s spread mean %s, spread 0 on %s of %d level(s); agreement %s; tolerance misses %d "
                         "(close %d) | %s" % (sd["name"], n, f3(p["spread_mean"]), f3(p["spread0_share"]), p["levels"],
                                             f3(p["agree_mean"]), p["tol_miss"], p["tol_close"],
                                             ", ".join("%s %d" % (k, v) for k, v in sorted(c["outcomes"].items()))))
        self.log("\nSpeed and cost (beside the score, never mixed): median wall s and thinking tokens, correct / not; "
                 "output tokens and usd per correct try:")
        for sd in doc["segments"]:
            for n, c in sd["settings"].items():
                if not c["ran"]:
                    continue
                s = c["speed"]
                self.log("  %-12s %-13s wall %s / %s s  thinking %s / %s  per correct: %s tokens, $%s" % (
                    sd["name"], n, f0(s["wall_s_correct"]), f0(s["wall_s_other"]), f0(s["thinking_correct"]),
                    f0(s["thinking_other"]), f0(s["output_tokens_per_correct"]),
                    "-" if s["usd_per_correct"] is None else "%.3f" % s["usd_per_correct"]))
        self.log("\nSpend by setting (list price; reused calls were paid by an earlier chain and are not counted):")
        for n, s in doc["by_setting"].items():
            self.log("  %-13s %4d calls%s  MEASURED $%.2f%s" % (n, s["calls"], (" (+%d reused)" % s["reused"]) if s["reused"] else "",
                     s["usd_measured"], ("  ESTIMATED +$%.2f (calls without a cost)" % s["usd_estimated"]) if s["usd_estimated"] else ""))
        t = doc["total"]
        self.log("  %-13s %4d calls%s  MEASURED $%.2f%s" % ("total", t["calls"], (" (+%d reused)" % t["reused"]) if t["reused"] else "",
                 t["usd_measured"], ("  ESTIMATED +$%.2f (calls without a cost)" % t["usd_estimated"]) if t["usd_estimated"] else ""))
        return doc


# ---------------------------------------------------------------- selftest
def _fair_selftest(check, tmp):
    """The fair protocol offline (EXPANSION-SPEC 10.4 C9): the real evaluate.py runs in this process with a stand-in model
    runner (no model is called); grading is the real `ladder.py grade-one --json`."""
    import contextlib
    import io
    ev = _evaluate_module()
    keep_env = dict((k, os.environ.get(k)) for k in ("TIER4_CACHE", "TBR_HOME"))
    os.environ["TIER4_CACHE"] = os.path.join(tmp, "cache")
    os.environ["TBR_HOME"] = os.path.join(tmp, "home")
    names = dict(((s["model"], s["effort"]), s["name"]) for s in STAGES)
    pmap = {}
    for fam, lvs in (("trace", range(1, 7)), ("game", range(1, 13)), ("count2", range(2, 4))):
        mod = ladder.family(fam)
        for lv in lvs:
            for rep in (1, 2, 3):
                key = ladder.instance(fam, lv, rep)["key"]
                wrongs = [w[1] for w in mod.wrong(key)]
                part = None
                if hasattr(mod, "score"):
                    part = next((w for w in wrongs if 0 < mod.score(key, w)[0] < mod.score(key, w)[1]), None)
                pmap[ladder.full_prompt(fam, lv, rep)] = (fam, lv, rep, {
                    "ref": ladder.reply_text(fam, mod.reference(key)), "bad": ladder.reply_text(fam, wrongs[0]),
                    "partial": ladder.reply_text(fam, part) if part else None})
    st8 = {"log": [], "limit": True, "cost": {}, "scen": {}}
    lk = threading.Lock()

    def act_of(name, fam, lv, rep):
        sc = st8["scen"].get((name, fam)) or {}
        a = (sc.get(lv) or {}).get(rep)
        if a is None:
            a = "ref" if lv <= sc.get("thr", 99) else "bad"
        if a == "limit?":
            a = "limit" if st8["limit"] else "ref"
        return a

    def runner(prompt, model, effort, cwd, timeout, tools=None, max_usd=None):
        fam, lv, rep, texts = pmap[prompt]
        name = names[(model, effort)]
        with lk:
            st8["log"].append((name, fam, lv, rep))
        a = act_of(name, fam, lv, rep)
        if a == "timeout":
            raise subprocess.TimeoutExpired("claude", timeout)
        text = ("You've hit your Fable limit · resets Dec 17, 5am (UTC)" if a == "limit" else texts[a])
        cost = st8["cost"].get(name, 0.01)
        return json.dumps({"type": "result", "subtype": "success", "is_error": a == "limit", "result": text,
                           "duration_ms": 1000 * lv, "duration_api_ms": 900 * lv, "total_cost_usd": cost, "num_turns": 1,
                           "usage": {"input_tokens": 100, "cache_creation_input_tokens": 5, "cache_read_input_tokens": 7,
                                     "output_tokens": 50 * lv, "output_tokens_details": {"thinking_tokens": 40 * lv}},
                           "modelUsage": {model: {"costUSD": cost}}}), 0

    def calls_of(name, fam=None, lv=None, rep=None):
        return sum(1 for x in st8["log"] if x[0] == name and (fam is None or x[1] == fam) and (lv is None or x[2] == lv)
                   and (rep is None or x[3] == rep))

    S = dict((s["name"], s) for s in STAGES)
    quiet = lambda s: None  # noqa: E731
    T6 = {"name": "t-trace", "family": "trace", "lo": 1, "hi": 6}
    C2 = {"name": "t-count2", "family": "count2", "lo": 2, "hi": 3}   # L1: seeds 1 and 2 are one instance
    GX = next(s for s in FAIR_SEGMENTS if s["name"] == "game-x")
    GB = next(s for s in FAIR_SEGMENTS if s["name"] == "game-base")
    yes = lambda f, lv: True  # noqa: E731
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            # ---- A: tiebreak, stop, timeout, service refusal, reuse by sha (4 settings, trace L1-L6; count2 L1-L2)
            st8["scen"] = {("haiku-low", "trace"): {"thr": 6, 2: {2: "bad"}, 3: {2: "bad", 3: "bad"}},
                           ("sonnet-medium", "trace"): {"thr": 2, 3: {1: "timeout"}},
                           ("opus-high", "trace"): {"thr": 6},
                           ("fable-max", "trace"): {"thr": 4, 2: {1: "limit?"}},
                           ("haiku-low", "count2"): {"thr": 3, 2: {2: "partial"}}}
            src = os.path.join(tmp, "older")
            op = S["opus-high"]
            for lv, rep, sha, tmo in ((1, 1, None, 1200), (2, 1, "0" * 64, 1200), (3, 2, None, 600)):
                kd = os.path.join(src, "opus-high", "trace", "answers", "tier4-%s-%s-%d" % (op["model"], op["effort"], rep))
                os.makedirs(os.path.join(kd, "calls"), exist_ok=True)
                os.makedirs(os.path.join(kd, "replies"), exist_ok=True)
                tid = ladder.task_id("trace", lv)
                with open(os.path.join(kd, "replies", tid + ".txt"), "w", encoding="utf-8") as f:
                    f.write(pmap[ladder.full_prompt("trace", lv, rep)][3]["ref"])
                with open(os.path.join(kd, "calls", tid + ".json"), "w", encoding="utf-8") as f:
                    json.dump({"id": tid, "family": "trace", "level": lv, "rep": str(rep), "schema": "t4rec/2",
                               "model": op["model"], "effort": op["effort"], "fam_level": ladder.fam_level("trace", lv),
                               "prompt_sha256": sha or _sha256(ladder.full_prompt("trace", lv, rep)), "timeout_s": tmo,
                               "cost_usd": 0.77, "usage": {"output_tokens": 9}, "thinking": 3, "wall_ms": 5000}, f)
            outA = os.path.join(tmp, "fairA")
            fa = Fair(outA, table=[T6, C2], stages=["haiku-low", "sonnet-medium", "opus-high", "fable-max"], log=quiet,
                      runner=runner, reuse=[src], verify_fn=yes)
            check("fair A: run returns 0", fa.run(budget=1000.0, parallel=4) == 0)
            hl, sm, oh, fm = S["haiku-low"], S["sonnet-medium"], S["opus-high"], S["fable-max"]
            l1, l2, l3 = (fa.level_state(hl, "trace", lv) for lv in (1, 2, 3))
            check("tiebreak: two passed tries, no third", l1["state"] == "passed" and (l1["k"], l1["n"]) == (2, 2)
                  and calls_of("haiku-low", "trace", 1, 3) == 0 and not os.path.exists(fa.keep(hl, "trace", 1, 3)))
            c3 = l2["tries"][3]["call"]
            check("tiebreak: a split gets a third try, marked tiebreak, which decides", l2["state"] == "passed"
                  and (l2["k"], l2["n"]) == (2, 3) and c3.get("tiebreak") is True and c3.get("try") == 3
                  and l2["tries"][1]["call"].get("tiebreak") is False)
            check("tiebreak: a split lost on the third try fails the level", l3["state"] == "failed" and (l3["k"], l3["n"]) == (1, 3))
            check("tiebreak: never on two failed tries, never when both pass", all(
                fa.level_state(oh, "trace", lv)["n"] == 2 for lv in range(1, 7))
                and fa.level_state(sm, "trace", 3)["n"] == 2 and calls_of("sonnet-medium", "trace", 3, 3) == 0)
            check("parallel recorded: 2 for tries 1-2, 1 for the tiebreak", l2["tries"][1]["call"].get("parallel") == 2
                  and c3.get("parallel") == 1)
            check("stop: nothing above the first failed level is run", calls_of("haiku-low", "trace") == 8
                  and not any(os.path.exists(fa.folder(hl, "trace", lv)) for lv in (4, 5, 6))
                  and calls_of("sonnet-medium", "trace") == 6 and fa.climb(hl, T6)["levels"][4]["state"] == "skipped: stop")
            check("horizons: split passed, stopped, top", fa.climb(hl, T6)["horizon"] == 2 and fa.climb(sm, T6)["horizon"] == 2
                  and fa.climb(oh, T6)["horizon"] == 6 and fa.climb(oh, T6)["status"] == "done")
            t1 = fa.level_state(sm, "trace", 3)["tries"][1]
            check("timeout: a failed try, score 0, null cost, outcome timeout", t1["passed"] is False and t1["score"] == 0.0
                  and t1["outcome"] == "timeout" and t1["call"].get("cost_usd") is None and t1["call"].get("cost_estimated") is True)
            m, g, made, _r = fa.spent(stage="sonnet-medium", seg=T6)
            check("timeout: charged at the ceiling as ESTIMATED", abs(g - ceiling_usd(sm["model"], 1200)) < 1e-9
                  and made == 6 and abs(m - 0.05) < 1e-9)
            f2 = fa.level_state(fm, "trace", 2)
            cl = fa.climb(fm, T6)
            check("service refusal: not a try, written apart, the level incomplete, horizon >= L1",
                  f2["state"] == "refused" and f2["n"] == 1 and f2["need"] == [1] and fa.n_refused(fm, "trace", 2, 1) == 1
                  and not os.path.exists(os.path.join(fa.keep(fm, "trace", 2, 1), "replies", "trace-L2.txt"))
                  and cl["status"] == "incomplete" and Fair.label(T6, cl["horizon"], True) == ">= L1"
                  and not os.path.exists(fa.folder(fm, "trace", 3)))
            oc = fa.level_state(oh, "trace", 1)["tries"][1]["call"]
            check("reuse by sha: a call with the same hash and time limit is copied, marked reused, not called again",
                  oc.get("reused") is True and oc.get("reused_from", "").startswith(src) and calls_of("opus-high", "trace", 1, 1) == 0
                  and oc.get("outcome") == "correct")
            check("reuse by sha: another hash or time limit is called again", calls_of("opus-high", "trace", 2, 1) == 1
                  and calls_of("opus-high", "trace", 3, 2) == 1
                  and fa.reuse_reason(oh, "trace", 2, 1, os.path.join(src, "opus-high", "trace", "answers", "tier4-%s-%s-1" % (
                      oh["model"], oh["effort"]), "calls", "trace-L2.json")) == "prompt sha256 differs")
            m, g, made, reused = fa.spent(stage="opus-high", seg=T6)
            check("reuse: not counted as spend", (made, reused) == (11, 1) and abs(m - 0.11) < 1e-9 and g == 0.0)
            c1 = fa.level_state(hl, "count2", 2)
            check("partial: a partial try fails, is scored right / Q and is broken by a tiebreak", c1["state"] == "passed"
                  and (c1["k"], c1["n"]) == (2, 3) and c1["tries"][2]["outcome"] == "partial"
                  and abs(c1["tries"][2]["score"] - 0.6667) < 1e-9)
            doc = fa.data()
            ca = doc["segments"][1]["settings"]["haiku-low"]["levels"]["2"]
            check("report: mean score, spread and agreement of tries 1-2", abs(ca["mean_score"] - (2 + 0.6667) / 3) < 1e-6
                  and abs(ca["spread"] - 0.3333) < 1e-6 and abs(ca["agree"] - 2 / 3.0) < 1e-6
                  and ca["outcomes"] == {"correct": 2, "partial": 1})
            ta = doc["segments"][0]["settings"]
            check("report: outcome kinds and labels", ta["sonnet-medium"]["levels"]["3"]["outcomes"] == {"timeout": 1, "wrong": 1}
                  and ta["haiku-low"]["label"] == "L2" and ta["opus-high"]["label"] == "L6" and ta["fable-max"]["label"] == ">= L1"
                  and ta["haiku-low"]["levels"]["5"]["state"] == "skipped: stop" and ta["opus-high"]["reused"] == 1)
            check("report: speed kept apart (median seconds and thinking)", ta["haiku-low"]["levels"]["1"]["wall_s_correct"] is not None
                  and ta["haiku-low"]["levels"]["1"]["thinking_correct"] == 40 and "score" not in str(ta["haiku-low"]["speed"]))
            check("report: common levels = the levels all four ran tries 1-2 of (fable-max waits at L2)",
                  doc["segments"][0]["common_levels"] == [1])
            buf = []
            Fair(outA, table=[T6, C2], stages=["haiku-low", "sonnet-medium", "opus-high", "fable-max"], log=buf.append,
                 verify_fn=yes).report()
            text = "\n".join(buf)
            check("report text: horizons, waiting level and skipped levels", "horizon L2" in text and ">= L1" in text
                  and "skipped: stop" in text and "service refusal" in text and "Horizon by segment and setting" in text)
            # resume: the refused call is made again, nothing else is
            before = dict((n, calls_of(n)) for n in ("haiku-low", "sonnet-medium", "opus-high"))
            st8["limit"] = False
            fa2 = Fair(outA, table=[T6, C2], stages=["haiku-low", "sonnet-medium", "opus-high", "fable-max"], log=quiet,
                       runner=runner, reuse=[src], verify_fn=yes)
            fa2.run(budget=1000.0, parallel=4)
            f2 = fa2.level_state(fm, "trace", 2)
            check("service refusal: called again on resume, then counted once", calls_of("fable-max", "trace", 2, 1) == 3
                  and f2["state"] == "passed" and (f2["k"], f2["n"]) == (2, 2) and fa2.climb(fm, T6)["horizon"] == 4)
            check("resume: no other call is repeated", all(calls_of(n) == v for n, v in before.items()))

            # ---- B: X entered after a failed L8; legacy (chain2) reuse by manifest hash and command-line time limit
            st8["scen"] = {("haiku-low", "game"): {"thr": 7, 9: {1: "ref", 2: "ref"}}}   # fails L8 and X2 (L10)
            man = {"epoch": rng.EPOCH, "items": {}}
            for d, lv, tmo, good_hash in (("c2", 1, 1200, True), ("c2b", 2, 600, True), ("c2", 3, 1200, False), ("c2", 9, 1200, True)):
                kd = os.path.join(tmp, d, "haiku-low", "game", "answers", "tier4-%s-%s-1" % (hl["model"], hl["effort"]))
                for sub in ("calls", "replies"):
                    os.makedirs(os.path.join(kd, sub), exist_ok=True)
                tid = ladder.task_id("game", lv)
                with open(os.path.join(kd, "replies", tid + ".txt"), "w", encoding="utf-8") as f:
                    f.write(pmap[ladder.full_prompt("game", lv, 1)][3]["ref"])
                with open(os.path.join(kd, "calls", tid + ".json"), "w", encoding="utf-8") as f:
                    json.dump({"id": tid, "family": "game", "level": lv, "rep": "1", "cost_usd": 0.5, "wall_ms": 100,
                               "usage": {"output_tokens": 1}, "thinking": 1}, f)
                with open(os.path.join(tmp, d, "haiku-low", "game.log"), "w", encoding="utf-8") as f:
                    f.write("\n$ python3 evaluate.py run --suite tier4 --timeout %d --out x\n" % tmo)
                man["items"]["%s-r1" % tid] = [_sha256(ladder.instance("game", lv, 1)["prompt"]) if good_hash else "f" * 64, "k", 1]
            with open(os.path.join(tmp, "manifest.json"), "w", encoding="utf-8") as f:
                json.dump(man, f)
            outB = os.path.join(tmp, "fairB")
            fb = Fair(outB, table=[GB, GX], stages=["haiku-low"], log=quiet, runner=runner,
                      reuse=[os.path.join(tmp, "c2"), os.path.join(tmp, "c2b")], manifest=os.path.join(tmp, "manifest.json"),
                      verify_fn=yes)
            fb.run(budget=1000.0, parallel=2)
            cb, cx = fb.climb(hl, GB), fb.climb(hl, GX)
            check("X entered after a failed L8", fb.level_state(hl, "game", 8)["state"] == "failed" and cb["horizon"] == 7
                  and fb.level_state(hl, "game", 9)["n"] == 2 and cx["horizon"] == 9 and Fair.label(GX, cx["horizon"]) == "X1"
                  and Fair.label(GB, cb["horizon"]) == "L7" and calls_of("haiku-low", "game", 11) == 0)
            gk = lambda lv: os.path.join(tmp, "c2", "haiku-low", "game", "answers", "tier4-%s-%s-1" % (  # noqa: E731
                hl["model"], hl["effort"]), "calls", "game-L%d.json" % lv)
            check("legacy reuse: chain2 call without a hash taken from the manifest hash and the logged time limit",
                  calls_of("haiku-low", "game", 1, 1) == 0 and fb.level_state(hl, "game", 1)["tries"][1]["call"].get("reused") is True)
            check("legacy reuse refused: other time limit, other manifest hash, an X level",
                  calls_of("haiku-low", "game", 2, 1) == 1 and calls_of("haiku-low", "game", 3, 1) == 1
                  and calls_of("haiku-low", "game", 9, 1) == 1
                  and fb.reuse_reason(hl, "game", 3, 1, gk(3)) == "manifest hash differs or is missing"
                  and (fb.reuse_reason(hl, "game", 9, 1, gk(9)) or "").startswith("no prompt hash"))
            pi = fb.data()["segments"][0]["settings"]["haiku-low"].get("periodic_instances") or []
            check("report: GAME base L7 rep 1 and L8 rep 2 shown apart", sorted((t["level"], t["rep"]) for t in pi) == [(7, 1), (8, 2)])
            check("verification: a level that does not verify ends the segment for everyone",
                  Fair(outB, table=[GX], log=quiet, verify_fn=lambda f, lv: lv < 11).seg_levels(GX) == [9, 10])

            # ---- C: segment-level deferral (all settings together), a started segment continues, the hard stop
            T3 = {"name": "t3", "family": "trace", "lo": 1, "hi": 3}
            st8["scen"] = {(n, f): {"thr": 3 if f == "trace" else 12} for n in ("haiku-low", "haiku-max") for f in ("trace", "game")}
            st8["cost"] = {"haiku-low": 0.5, "haiku-max": 0.5}
            outC = os.path.join(tmp, "fairC")
            lines = []
            fc = Fair(outC, table=[T3, GX], stages=["haiku-low", "haiku-max"], log=lines.append, runner=runner, verify_fn=yes)
            fc.run(budget=2.0, hard=100.0, parallel=2)
            hm = S["haiku-max"]
            check("deferral: the first segment fits and runs for both settings", fc.climb(hl, T3)["horizon"] == 3
                  and fc.climb(hm, T3)["horizon"] == 3)
            check("deferral: the next segment is deferred for every setting, none of them starts it",
                  not fc.seg_started(GX) and not os.path.exists(os.path.join(outC, "haiku-low", "game"))
                  and not os.path.exists(os.path.join(outC, "haiku-max", "game"))
                  and "game-x" in fc.deferred() and any("deferred for all settings" in x for x in lines)
                  and fc.data()["segments"][1]["deferred"])
            fc2 = Fair(outC, table=[T3, GX], stages=["haiku-low", "haiku-max"], log=quiet, runner=runner, verify_fn=yes)
            fc2.run(budget=100.0, hard=200.0, parallel=2)
            check("deferral: a raised budget runs it for both", fc2.climb(hl, GX)["horizon"] == 12 and fc2.climb(hm, GX)["horizon"] == 12
                  and "game-x" not in fc2.deferred())
            only = Fair(outC, table=[T3, GX], segments=["game-x"], stages=["haiku-max"], log=quiet, verify_fn=yes)
            check("money: the whole chain counts, whatever --segments and --stages select",
                  abs(only.spent()[0] - fc2.spent()[0]) < 1e-9 and only.spent()[2] == 28 and only.spent(seg=GX)[2] == 16)
            outC2 = os.path.join(tmp, "fairC2")
            Fair(outC2, table=[GX], stages=["haiku-low"], log=quiet, runner=runner, verify_fn=yes).run(budget=100.0, hard=200.0)
            fc3 = Fair(outC2, table=[GX], stages=["haiku-low", "haiku-max"], log=quiet, runner=runner, verify_fn=yes)
            fc3.run(budget=0.01, hard=200.0)
            cl3 = fc3.climb(hm, GX)
            check("deferral: a segment once started runs for all settings whatever the budget (got horizon %s, status %s, "
                  "states %s, deferred %s)" % (cl3["horizon"], cl3["status"], dict((k, v["state"]) for k, v in cl3["levels"].items()),
                                               sorted(fc3.deferred())), cl3["horizon"] == 12 and "game-x" not in fc3.deferred())
            outC3 = os.path.join(tmp, "fairC3")
            fc4 = Fair(outC3, table=[T3], stages=["haiku-low"], log=quiet, runner=runner, verify_fn=yes)
            fc4.run(budget=100.0, hard=0.9)
            s2 = fc4.level_state(hl, "trace", 2)
            d4 = fc4.data()["segments"][0]["settings"]["haiku-low"]
            check("hard stop: no round that could pass it; the level is incomplete: budget, horizon >= L1",
                  fc4.level_state(hl, "trace", 1)["state"] == "passed" and s2["state"] == "budget" and s2["n"] == 0
                  and d4["label"] == ">= L1" and "budget" in d4["levels"]["2"].get("waiting", ""))
            check("hard stop: no call made at that level", not os.path.isdir(fc4.keep(hl, "trace", 2, 1)))
            fc5 = Fair(outC3, table=[T3], stages=["haiku-low"], log=quiet, runner=runner, verify_fn=yes)
            fc5.run(budget=100.0, hard=100.0)
            check("hard stop: a later run with room finishes the segment", fc5.climb(hl, T3)["horizon"] == 3
                  and not os.path.exists(fc5._marker(hl, "trace", 2)))
    finally:
        for k, v in keep_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    # ---- D: the dry run of variant 7a (EXPANSION-SPEC 12): two segments run, five deferred
    fd = Fair(os.path.join(tmp, "fairD"), log=quiet)
    pd = fd.plan_data(200.0)
    runs = [s["name"] for s in pd["segments"] if s["runs"]]
    check("dry run: GAME X and COUNT2 run, the other five segments are deferred", runs == ["game-x", "count2"]
          and len(pd["segments"]) == 7)
    check("dry run: upper bound = levels x 3 x settings", pd["upper_bound"] == 384 and pd["upper_levels"] == 16
          and all(s["upper_bound"] == s["levels"] * 3 * 8 for s in pd["segments"]))
    check("dry run: ESTIMATED about 174 calls and about $197", round(pd["est_calls"]) == 174 and round(pd["est_usd"]) == 197
          and round(pd["deferred_usd"]) == 492)
    est = dict((s["name"], s["est"]) for s in pd["settings"])
    check("dry run: per setting the spec's table ($0.35 ... $25.90)", abs(est["haiku-low"] - 0.35) < 0.01
          and abs(est["sonnet-medium"] - 6.87) < 0.01 and abs(est["fable-high"] - 28.59) < 0.01 and abs(est["fable-max"] - 25.90) < 0.01)
    buf = []
    Fair(os.path.join(tmp, "fairD"), log=buf.append).plan(200.0)
    check("dry run: prints the upper bound and the ESTIMATED cost",
          any(x.lstrip().startswith("Upper bound: 384 calls = 16 levels x 3 tries x 8 settings") for x in buf)
          and any(x.startswith("ESTIMATED: about 174 calls, about $%.2f" % pd["est_usd"]) for x in buf))
    # ---- E: the real preverify on one X instance (UNLOCK X2, seed 1: selfcheck, solver, one passing input, near-unlocks)
    pv = preverify_items(os.path.join(tmp, "fairE"), [("unlock", 10, 1), ("nosuch", 9, 1)], parallel=2, log=quiet)
    check("preverify: UNLOCK X2 seed 1 verifies with its claims", pv["unlock-L10-r1"].get("ok") is True
          and pv["unlock-L10-r1"]["checks"].get("near-unlocks >= 3") is True
          and pv["unlock-L10-r1"]["checks"].get("exactly one passing input") is True)
    check("preverify: a broken item is not verified and is recorded", pv["nosuch-L9-r1"].get("ok") is False
          and (_load_json(os.path.join(tmp, "fairE", "verified.json")) or {}).get("items", {}).get("nosuch-L9-r1", {}).get("ok") is False)
    fe = Fair(os.path.join(tmp, "fairE"), table=[{"name": "ux", "family": "unlock", "lo": 9, "hi": 12}], log=quiet)
    check("preverify: unjudged levels are listed, judged ones used", fe.verified("unlock", 10) is None
          and fe.unjudged(fe.segs[0]) == [9, 10, 11, 12])
    check("EXT: UNLOCK and GAME have no staged extension", "unlock" not in EXT and "game" not in EXT
          and maxlevel("game") == 8 and "count2" not in STAGED_FAMILIES)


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
        try:
            _fair_selftest(check, os.path.join(tmp, "fair"))
        except Exception as e:  # a crash is a failure, never a silent pass
            import traceback
            traceback.print_exc()
            check("fair protocol selftest ran to the end (%s: %s)" % (type(e).__name__, e), False)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for name in bad:
        print("FAIL " + name)
    print("chain4 selftest: %d passed, %d failed" % (n[0] - len(bad), len(bad)))
    return 1 if bad else 0


def main(argv=None):
    p = argparse.ArgumentParser(description="probe chain for the tier4 ladder (staged, or the fair protocol)")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "run", "report", "spent"):
        s = sub.add_parser(name)
        s.add_argument("--out", required=True)
        s.add_argument("--timeout", type=int, default=1200)
        s.add_argument("--stages")
        s.add_argument("--families")
        s.add_argument("--protocol", choices=["staged", "fair"], default="staged",
                       help="staged (default: the earlier chains) or fair (EXPANSION-SPEC 7)")
        s.add_argument("--segments", help="fair: segments to use, in their fixed priority order (default: all; %s)" % ", ".join(
            x["name"] for x in FAIR_SEGMENTS))
        if name in ("run", "plan"):
            s.add_argument("--budget-usd", type=float, required=(name == "run"), default=200.0, dest="budget")
            s.add_argument("--hard-usd", type=float, dest="hard", help="fair: hard stop inside a segment (default 1.15 x budget)")
        if name == "run":
            s.add_argument("--parallel", type=int, default=None, help="runs at once (staged default 6; fair: settings, default 8)")
            s.add_argument("--reuse-from", dest="reuse", help="fair: folders of earlier chains whose calls may be reused by sha")
            s.add_argument("--dry-run", action="store_true", help="print the plan, the upper bound and the ESTIMATED cost; no call")
        if name in ("report", "plan"):
            s.add_argument("--json", action="store_true")
    pv = sub.add_parser("preverify", help="fair: selfcheck and solver hooks on every level above 8, seeds 1-3 -> verified.json")
    pv.add_argument("--out", required=True)
    pv.add_argument("--families")
    pv.add_argument("--levels", default="9-12")
    pv.add_argument("--seeds", default="1-3")
    pv.add_argument("--parallel", type=int, default=4)
    pv.add_argument("--item-timeout", type=int, default=1800, dest="item_timeout")
    sub.add_parser("selftest")
    a = p.parse_args(argv)
    if a.cmd == "selftest":
        return selftest()
    split = lambda t: [x.strip() for x in t.split(",") if x.strip()] if t else None  # noqa: E731
    if a.cmd == "preverify":
        fams, lvs, seeds = split(a.families), ladder.parse_range(a.levels, range(9, 13)), ladder.parse_range(a.seeds, (1, 2, 3))
        items = []
        for seg in FAIR_SEGMENTS:
            if fams and seg["family"] not in fams:
                continue
            for lv in range(max(seg["lo"], BASE_TOP + 1), seg["hi"] + 1):
                for sd in seeds:
                    if lv in lvs and (seg["family"], lv, sd) not in items:
                        items.append((seg["family"], lv, sd))
        if not items:
            print("nothing to preverify (families %s, levels %s)" % (a.families or "all", a.levels))
            return 2
        res = preverify_items(os.path.abspath(a.out), items, parallel=a.parallel, timeout=a.item_timeout)
        bad = sorted(k for k, v in res.items() if not v.get("ok"))
        print("preverify: %d of %d verified%s; written to %s" % (len(res) - len(bad), len(res),
              (" (NOT verified: %s)" % ", ".join(bad)) if bad else "", os.path.join(os.path.abspath(a.out), "verified.json")))
        return 1 if bad else 0
    stages = split(a.stages)
    unknown = [x for x in (stages or []) if x not in [s["name"] for s in STAGES]]
    if unknown:
        print("unknown stage: %s (stages: %s)" % (", ".join(unknown), ", ".join(s["name"] for s in STAGES)))
        return 2
    if a.protocol == "fair":
        segs = split(a.segments)
        bad = [x for x in (segs or []) if x not in [s["name"] for s in FAIR_SEGMENTS]]
        if bad:
            print("unknown segment: %s (segments: %s)" % (", ".join(bad), ", ".join(s["name"] for s in FAIR_SEGMENTS)))
            return 2
        fc = Fair(a.out, timeout=a.timeout, segments=segs, stages=stages, families=split(a.families),
                  reuse=split(getattr(a, "reuse", None)))
        if not fc.segs or not fc.stages:
            print("no segment or no setting selected")
            return 2
        if a.cmd == "plan" or (a.cmd == "run" and a.dry_run):
            fc.plan(a.budget, a.hard, as_json=getattr(a, "json", False))
            return 0
        if a.cmd == "report":
            fc.report(a.json)
            return 0
        if a.cmd == "spent":
            m, g, calls, reused = fc.spent()
            print("fair chain spend: %d calls (%d reused, not counted), MEASURED $%.2f list price%s; total to count against "
                  "the budget: $%.2f" % (calls, reused, m, (", ESTIMATED +$%.2f for calls without a cost" % g) if g else "", m + g))
            return 0
        return fc.run(a.budget, a.hard, a.parallel or 8)
    if a.segments or getattr(a, "reuse", None) or getattr(a, "hard", None) is not None:
        print("--segments, --reuse-from and --hard-usd belong to --protocol fair")
        return 2
    c = Chain(a.out, timeout=a.timeout, families=split(a.families), stages=stages)
    if a.cmd == "plan" or (a.cmd == "run" and a.dry_run):
        if getattr(a, "json", False):
            print("--json: the staged plan has no JSON form")
            return 2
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
    return c.run(a.budget, a.parallel or 6)


if __name__ == "__main__":
    sys.exit(main())
