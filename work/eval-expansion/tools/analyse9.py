#!/usr/bin/env python3
"""Step 9 analysis of the eval expansion (third chain, fair protocol, and the shared-task run).

Reads only files already on disk (no model calls):
  - chain4.py report --protocol fair --json on work/hardest-evals/probes/chain3
  - work/hardest-evals/probes/chain3/fair-deferred.json
  - work/eval-expansion/probes/cal-x-*/probe.jsonl (step 6 X calibration, same epoch and reps)
  - work/hardest-evals/probes/shared/tokens.csv
and the skill's stats.py for pairwise tests.

Writes work/eval-expansion/analysis/: analysis.json, ANALYSIS.md, chart data and charts.
Every figure is labelled MEASURED (from a record) or ESTIMATED (a ceiling or a projection).

Usage: python3 work/eval-expansion/tools/analyse9.py [--charts]
"""
import argparse
import csv
import glob
import json
import os
import statistics
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
CHAIN = os.path.join(ROOT, "work/hardest-evals/probes/chain3")
SHARED = os.path.join(ROOT, "work/hardest-evals/probes/shared/tokens.csv")
CALX = (sorted(glob.glob(os.path.join(ROOT, "work/eval-expansion/probes/cal-x-*/probe.jsonl"))) or [""])[0]
STEP8_LOG = os.path.join(ROOT, "work/hardest-evals/probes/shared/run-step8.log")
OUT = os.path.join(ROOT, "work/eval-expansion/analysis")
SCRIPTS = os.path.join(ROOT, "skill/token-budget-runner/scripts")
CHAIN4 = os.path.join(ROOT, "tests/tier4-ladder/chain4.py")

sys.path.insert(0, os.path.dirname(CHAIN4))
import chain4  # noqa: E402  (STAGES: the eight settings in order; ceiling_usd: the ESTIMATED per-call ceiling)

STAGE_MODEL = {st["name"]: st["model"] for st in chain4.STAGES}
ORDER = [st["name"] for st in chain4.STAGES]
TIMEOUT_S = 1200


def ceiling(setting, timeout=TIMEOUT_S):
    """ESTIMATED most one call can cost (chain4.ceiling_usd: p90 tokens/s x time limit x output price)."""
    return chain4.ceiling_usd(STAGE_MODEL[setting], timeout)

DIFFICULTY_TARGET = 3  # EXPANSION-SPEC 9: horizons take >= 3 distinct values among the eight settings


def run_json(cmd):
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def stats_compare(a, b):
    return run_json([sys.executable, os.path.join(SCRIPTS, "stats.py"), "--json", "compare",
                     "--kind", "pass", "--a", ",".join(str(x) for x in a),
                     "--b", ",".join(str(x) for x in b)])


def section9_cases(seg, settings, horizons):
    """Pre-registered resize tests of EXPANSION-SPEC 9, from counts only."""
    top = seg["hi"] if not seg["x"] else seg["hi"]
    done = [s for s in settings if seg["settings"][s].get("ran")]
    cases = []
    at_top = [s for s in done if horizons[s] == top]
    if len(at_top) >= 2:
        cases.append(("topped", f"{len(at_top)} settings pass the top level"))
    below = [horizons[s] for s in done if horizons[s] < top]
    for h in set(below):
        if below.count(h) >= 6:
            cases.append(("clustered", f"{below.count(h)} settings share horizon {h} below the top"))
    failed = timeouts = 0
    for s in done:
        st = seg["settings"][s]
        brk = horizons[s] + 1 if horizons[s] < top else None
        if brk is None:
            continue
        for t in st["tries"]:
            if t["level"] == brk and not t["passed"]:
                failed += 1
                timeouts += t["outcome"] == "timeout"
    if failed and timeouts * 2 >= failed:
        cases.append(("time wall", f"{timeouts} of {failed} failed tries at the break levels are timeouts"))
    first = ORDER[0]  # the cheapest setting, the one the offsets were calibrated on
    if first in horizons and horizons[first] == 0:
        cases.append(("floor", f"{first} fails the first level"))
    return cases, {"failed_at_break": failed, "timeouts_at_break": timeouts}


def level_label(seg, lv):
    return f"X{lv - 8}" if seg["x"] else f"L{lv}"


def analyse_segment(seg, settings):
    horizons = {s: seg["settings"][s]["horizon"] for s in settings if seg["settings"][s].get("ran")}
    labels = {s: seg["settings"][s]["label"] for s in horizons}
    distinct = sorted(set(horizons.values()))
    cases, wall = section9_cases(seg, settings, horizons)

    # Pairwise pass tests on the levels both settings ran (every try, tiebreaks included).
    tries = {s: seg["settings"][s]["tries"] for s in horizons}
    pairs = []
    names = list(horizons)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            la = {t["level"] for t in tries[a]}
            lb = {t["level"] for t in tries[b]}
            both = la & lb
            va = [int(t["passed"]) for t in tries[a] if t["level"] in both]
            vb = [int(t["passed"]) for t in tries[b] if t["level"] in both]
            if len(va) < 3 or len(vb) < 3:
                continue
            r = stats_compare(va, vb)
            pairs.append({"a": a, "b": b, "levels": len(both), "n_a": len(va), "n_b": len(vb),
                          "pass_a": sum(va), "pass_b": sum(vb), "p": r.get("p"),
                          "significant": bool(r.get("significant")),
                          "horizon_a": horizons[a], "horizon_b": horizons[b]})

    rows = {}
    for s in horizons:
        st = seg["settings"][s]
        tr = st["tries"]
        oc = st.get("outcomes", {})
        correct_levels = sorted({t["level"] for t in tr if t["outcome"] == "correct"})
        break_lv = horizons[s] + 1 if horizons[s] < seg["hi"] else None
        brk = [t for t in tr if break_lv and t["level"] == break_lv]
        brk_kinds = sorted({t["outcome"] for t in brk if not t["passed"]})
        measured = sum(t["cost_usd"] for t in tr if t["cost_usd"] is not None)
        no_cost = sum(1 for t in tr if t["cost_usd"] is None)
        ceil = ceiling(s)
        passed = sum(1 for t in tr if t["passed"])
        out_tok = sum(t["output_tokens"] or 0 for t in tr)
        rows[s] = {
            "horizon": horizons[s], "label": labels[s], "calls": len(tr),
            "outcomes": oc,
            "break_level": level_label(seg, break_lv) if break_lv else None,
            "break_outcomes": brk_kinds,
            "highest_correct": level_label(seg, correct_levels[-1]) if correct_levels else None,
            "accuracy_all": st["accuracy_all"], "accuracy_answered": st["accuracy_answered"],
            "precision": st["precision"], "speed": st["speed"],
            "usd_measured": round(measured, 4), "calls_without_cost": no_cost,
            "usd_estimated_timeouts": round(no_cost * ceil, 2),
            "passed_tries": passed,
            "usd_per_passed_try_measured": round(measured / passed, 4) if passed else None,
            "usd_per_passed_try_upper": round((measured + no_cost * ceil) / passed, 4) if passed else None,
            "output_tokens_per_passed_try": round(out_tok / passed) if passed else None,
        }
    return {
        "segment": seg["name"], "levels": [level_label(seg, l) for l in seg["levels"]],
        "horizons": labels, "distinct_horizons": len(distinct),
        "target_met": len(distinct) >= DIFFICULTY_TARGET,
        "section9_cases": [{"case": c, "why": w} for c, w in cases], "break_counts": wall,
        "accuracy_common": seg.get("accuracy_common"), "common_levels": seg.get("common_levels"),
        "pairs_tested": len(pairs), "pairs_significant": [p for p in pairs if p["significant"]],
        "pairs": pairs, "settings": rows,
    }


def calibration_vs_chain(game_seg):
    """The calibration setting on GAME X: calibration (step 6) against the chain (step 7), same epoch, levels and reps."""
    out = []
    if not os.path.exists(CALX):
        return out
    cal = [json.loads(l) for l in open(CALX) if l.strip()]
    chain = game_seg["settings"][ORDER[0]]["tries"]
    for lv in range(9, 13):
        c = [r for r in cal if r["family"] == "game" and int(r["level"]) == lv]
        ch = [t for t in chain if t["level"] == lv]
        out.append({"level": f"X{lv - 8}",
                    "calibration": {str(r["rep"]): bool(r["pass"]) for r in sorted(c, key=lambda r: str(r["rep"]))},
                    "chain": {str(t["rep"]): bool(t["passed"]) for t in ch}})
    return out


def timeout_rerun_estimate(count2):
    """ESTIMATED upper bound to re-try only the COUNT2 break levels lost to timeouts at a 2,400 s limit."""
    items, total = [], 0.0
    for s, r in count2["settings"].items():
        n = sum(1 for k in r["break_outcomes"] if k == "timeout")
        if not n:
            continue
        calls = 2  # tries 1 and 2 again at the break level (try 3 only on a split)
        usd = calls * ceiling(s, 2 * TIMEOUT_S)
        items.append({"setting": s, "break_level": r["break_level"], "calls": calls, "usd_upper": round(usd, 2)})
        total += usd
    return {"limit_s": 2400, "items": items, "usd_upper": round(total, 2),
            "note": "ESTIMATED: per-call ceiling at 1,200 s doubled; break levels only; a pass would continue the climb (more)"}


def shared_summary():
    rows = list(csv.DictReader(open(SHARED)))
    by = {}
    for r in rows:
        by.setdefault(r["setting"], []).append(r)
    out = {}
    for s, rs in by.items():
        p = sum(int(r["passed"]) for r in rs)
        cost = sum(float(r["cost_usd"] or 0) for r in rs)
        timeouts = sum(1 for r in rs if not r["outcome"])
        tok = sum(int(r["output_tokens"] or 0) for r in rs)
        secs = [float(r["seconds"]) for r in rs if int(r["passed"])]
        out[s] = {"tasks": len(rs), "passed": p, "timeouts": timeouts,
                  "wrong": len(rs) - p - timeouts,
                  "usd_measured": round(cost, 2),
                  "usd_estimated_timeouts": round(timeouts * ceiling(s), 2),
                  "usd_per_task_passed": round(cost / p, 3) if p else None,
                  "output_tokens_per_task_passed": round(tok / p) if p else None,
                  "median_s_passed": round(statistics.median(secs)) if secs else None}
    tasks = {}
    for r in rows:
        tasks.setdefault(r["task"], []).append(r)
    all_pass = sorted(t for t, rs in tasks.items() if all(int(r["passed"]) for r in rs))
    step8 = set()
    if os.path.exists(STEP8_LOG):
        for line in open(STEP8_LOG):
            parts = line.split()
            if len(parts) == 3 and parts[0] == "done":
                step8.add((parts[1], parts[2]))
    s8 = [r for r in rows if (r["setting"], r["task"]) in step8]
    return {"settings": out, "tasks_passed_by_all": all_pass, "tasks": len(tasks), "rows": len(rows),
            "step8_calls": len(s8), "step8_usd_measured": round(sum(float(r["cost_usd"] or 0) for r in s8), 2)}


def md(an):
    L = []
    a = L.append
    a("# Step 9 analysis: third chain (fair protocol) and the shared-task run")
    a("")
    a("Generated by `work/eval-expansion/tools/analyse9.py` from records on disk. MEASURED = from a call record;")
    a("ESTIMATED = a per-call ceiling or a projection. Seconds and tokens are never mixed into a score.")
    for seg in an["segments"]:
        if not seg["settings"]:
            continue
        a("")
        a(f"## {seg['segment']} (levels {seg['levels'][0]}-{seg['levels'][-1]})")
        a("")
        a(f"- Distinct horizons among the eight settings: {seg['distinct_horizons']} (target >= {DIFFICULTY_TARGET}): "
          f"{'met' if seg['target_met'] else 'NOT met'} (MEASURED).")
        for c in seg["section9_cases"]:
            a(f"- Section 9 case `{c['case']}`: {c['why']} (MEASURED counts).")
        if not seg["section9_cases"]:
            a("- No section 9 resize case applies.")
        sig = seg["pairs_significant"]
        a(f"- Pairs tested with stats.py (pass per try on the levels both ran, n >= 3 a side): {seg['pairs_tested']}; "
          f"significant at p < 0.05: {len(sig)}" + (": " + ", ".join(f"{p['a']} vs {p['b']} (p {p['p']:.3f})" for p in sig) if sig else "") + ".")
        a("")
        a("| setting | horizon | break level: outcome | highest correct | outcomes (all tries) | accuracy answered (n) | spread mean | agreement | tolerance misses (close) |")
        a("|---|---|---|---|---|---|---|---|---|")
        for s in ORDER:
            r = seg["settings"].get(s)
            if not r:
                continue
            oc = ", ".join(f"{k} {v}" for k, v in sorted(r["outcomes"].items()))
            aa = r["accuracy_answered"]
            aas = f"{aa['mean']:.2f} ({aa['n']})" if aa["mean"] is not None else f"- ({aa['n']})"
            pr = r["precision"]
            a(f"| {s} | {r['label']} | {r['break_level'] or 'top passed'}: {', '.join(r['break_outcomes']) or '-'} | "
              f"{r['highest_correct']} | {oc} | {aas} | {pr['spread_mean']:.2f} | {pr['agree_mean']:.2f} | {pr['tol_miss']} ({pr['tol_close']}) |")
        a("")
        a("Speed and cost, beside the score (MEASURED; upper bound adds timed-out calls at the ESTIMATED 1,200 s ceiling):")
        a("")
        a("| setting | median wall s correct / not | median thinking correct | output tokens per passed try | usd per passed try MEASURED | upper bound |")
        a("|---|---|---|---|---|---|")
        for s in ORDER:
            r = seg["settings"].get(s)
            if not r:
                continue
            sp = r["speed"]
            def f(x, d=0):
                return "-" if x is None else (f"{x:,.{d}f}")
            a(f"| {s} | {f(sp.get('wall_s_correct'))} / {f(sp.get('wall_s_other'))} | {f(sp.get('thinking_correct'))} | "
              f"{f(r['output_tokens_per_passed_try'])} | {f(r['usd_per_passed_try_measured'], 3)} | {f(r['usd_per_passed_try_upper'], 3)} |")
    a("")
    a("## Deferred segments (not run; ESTIMATED)")
    a("")
    d = an["deferred"]
    a(f"- chain4's own per-segment estimate: ${d['per_segment_usd']:.2f} each, {len(d['segments'])} segments, "
      f"${d['chain_estimate_usd']:.2f} (re-made from the first segment's MEASURED cost).")
    a(f"- EXPANSION-SPEC 12 estimate with the 7a rule: about $98 each, about ${d['spec_estimate_usd']} for the five.")
    a("")
    a(f"## GAME X, {ORDER[0]}: calibration (step 6) against the chain (step 7), same epoch, levels and reps")
    a("")
    a("| level | calibration rep 1, 2 | chain rep 1, 2 (3) |")
    a("|---|---|---|")
    for c in an["game_x_cal_vs_chain"]:
        cal = ", ".join("pass" if v else "fail" for _, v in sorted(c["calibration"].items()))
        ch = ", ".join("pass" if v else "fail" for _, v in sorted(c["chain"].items()))
        a(f"| {c['level']} | {cal} | {ch} |")
    a("")
    t = an["count2_timeout_rerun"]
    a("## COUNT2: re-trying only the timed-out break levels at 2,400 s (proposal, not run)")
    a("")
    for i in t["items"]:
        a(f"- {i['setting']} at {i['break_level']}: {i['calls']} calls, up to ${i['usd_upper']:.2f} (ESTIMATED)")
    a(f"- Total upper bound ${t['usd_upper']:.2f} ({t['note']}).")
    a("")
    sh = an["shared"]
    a("## Shared-task run: nine hard tasks, one call per task and setting (MEASURED)")
    a("")
    a(f"{sh['rows']} rows; passed by all eight settings: {len(sh['tasks_passed_by_all'])} of {sh['tasks']} "
      f"({', '.join(sh['tasks_passed_by_all'])}). Step 8's {sh['step8_calls']} calls: ${sh['step8_usd_measured']:.2f} MEASURED.")
    a("")
    a("| setting | passed | wrong | timeout | usd MEASURED | usd per task passed | output tokens per task passed | median s (passed) |")
    a("|---|---|---|---|---|---|---|---|")
    for s in ORDER:
        r = sh["settings"].get(s)
        if not r:
            continue
        a(f"| {s} | {r['passed']}/{r['tasks']} | {r['wrong']} | {r['timeouts']} | {r['usd_measured']:.2f} | "
          f"{r['usd_per_task_passed']:.3f} | {r['output_tokens_per_task_passed']:,} | {r['median_s_passed']} |")
    a("")
    return "\n".join(L) + "\n"


def short(setting):
    """A short axis label: first letter of the model and the first three of the effort."""
    m, e = setting.split("-", 1)
    return f"{m[:1].upper()} {e if len(e) <= 4 else e[:3]}"


def charts(an):
    os.makedirs(os.path.join(OUT, "charts"), exist_ok=True)
    ch = os.path.join(SCRIPTS, "charts.py")
    made = []
    # 1. COUNT2 horizon and highest correct level per setting.
    c2 = next(s for s in an["segments"] if s["segment"] == "count2")
    rows = []
    for s in ORDER:
        r = c2["settings"][s]
        hc = int(r["highest_correct"][1:]) if r["highest_correct"] else 0
        rows.append({"setting": short(s), "measure": "fair horizon (2 of 3 at every level)", "level": r["horizon"]})
        rows.append({"setting": short(s), "measure": "highest level with a correct try", "level": hc})
    data = {"rows": rows}
    spec = {"name": "count2-horizons", "kind": "grouped_bar", "title": "COUNT2: fair horizon and highest correct level (MEASURED)",
            "unit": "ladder level", "rows": "rows", "x": "setting", "y": "level", "series": "measure",
            "takeaway": "Six distinct horizons; above L3 most breaks are 1,200 s timeouts, so max effort sits below high."}
    made.append(_custom(ch, "count2-horizons", spec, data))
    # 2. COUNT2 outcome kinds per setting (all tries).
    rows = []
    for s in ORDER:
        oc = c2["settings"][s]["outcomes"]
        for k in ("correct", "partial", "wrong", "timeout"):
            rows.append({"setting": short(s), "outcome": k, "tries": oc.get(k, 0)})
    spec = {"name": "count2-outcomes", "kind": "stacked_bar", "title": "COUNT2: outcome of every try (MEASURED)",
            "unit": "tries", "rows": "rows", "x": "setting", "y": "tries", "series": "outcome",
            "takeaway": "Wrong answers come from the weaker settings; the stronger settings fail by timing out."}
    made.append(_custom(ch, "count2-outcomes", spec, {"rows": rows}))
    # 3. Shared run: pass rate and cost per task passed (model x effort heatmap).
    cells = []
    for s, r in an["shared"]["settings"].items():
        m, e = s.split("-")
        cells.append({"model": m, "effort": e, "pass_rate": r["passed"] / r["tasks"],
                      "cost": r["usd_per_task_passed"], "n": r["tasks"]})
    data = {"unit": "usd per task passed (list price)", "cells": cells,
            "title": "Nine hard shared tasks: passes and cost per task passed (MEASURED)",
            "takeaway": "The tasks were picked from ones the cheapest setting passed, so its 100% is by selection; "
                        "max effort on the smallest model lost 3 of 9 to the 1,200 s limit."}
    p = os.path.join(OUT, "charts", "shared-eval.json")
    json.dump(data, open(p, "w"), indent=1)
    out = os.path.join(OUT, "charts", "shared-eval.html")
    subprocess.run([sys.executable, ch, "render", "--function", "model_effort_eval", "--data", p, "--out", out],
                   check=True, capture_output=True, text=True)
    made.append(os.path.relpath(out, ROOT))
    return made


def _custom(ch, name, spec, data):
    d = os.path.join(OUT, "charts")
    sp, dp, out = (os.path.join(d, f"{name}.spec.json"), os.path.join(d, f"{name}.json"), os.path.join(d, f"{name}.html"))
    json.dump(spec, open(sp, "w"), indent=1)
    json.dump(data, open(dp, "w"), indent=1)
    subprocess.run([sys.executable, ch, "custom", "--spec", sp, "--data", dp, "--out", out],
                   check=True, capture_output=True, text=True)
    return os.path.relpath(out, ROOT)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--charts", action="store_true", help="also draw the charts with charts.py")
    args = ap.parse_args()
    rep = run_json([sys.executable, CHAIN4, "report", "--out", CHAIN, "--protocol", "fair", "--json"])
    segs = []
    for seg in rep["segments"]:
        if seg.get("started"):
            segs.append(analyse_segment(seg, [s for s in ORDER if s in seg["settings"]]))
        else:
            segs.append({"segment": seg["name"], "deferred": seg.get("deferred"), "settings": {}})
    deferred = json.load(open(os.path.join(CHAIN, "fair-deferred.json")))
    per = sorted({v["estimate_usd"] for v in deferred.values()})
    game = next(s for s in rep["segments"] if s["name"] == "game-x")
    an = {
        "source": "chain4.py report --protocol fair (chain3), tokens.csv (shared), step 6 X calibration",
        "chain_total": rep["total"],
        "segments": segs,
        "deferred": {"segments": sorted(deferred), "per_segment_usd": per[-1],
                     "chain_estimate_usd": round(sum(v["estimate_usd"] for v in deferred.values()), 2),
                     "spec_estimate_usd": 492},
        "game_x_cal_vs_chain": calibration_vs_chain(game),
        "shared": shared_summary(),
    }
    an["count2_timeout_rerun"] = timeout_rerun_estimate(next(s for s in segs if s["segment"] == "count2"))
    os.makedirs(OUT, exist_ok=True)
    if args.charts:
        an["charts"] = charts(an)
    json.dump(an, open(os.path.join(OUT, "analysis.json"), "w"), indent=1, sort_keys=True)
    open(os.path.join(OUT, "ANALYSIS.md"), "w").write(md(an))
    for seg in segs:
        if seg["settings"]:
            print(f"{seg['segment']}: {seg['distinct_horizons']} distinct horizons, target "
                  f"{'met' if seg['target_met'] else 'NOT met'}; cases {[c['case'] for c in seg['section9_cases']]}; "
                  f"significant pairs {len(seg['pairs_significant'])} of {seg['pairs_tested']}")
    print("wrote", os.path.relpath(OUT, ROOT))


if __name__ == "__main__":
    main()
