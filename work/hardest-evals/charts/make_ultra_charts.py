#!/usr/bin/env python3
"""Price per task, price per token and Ultra usage %, drawn with the token-budget-runner skill's charts.py
(custom kinds line_dot, multi_line, grouped_bar). Run from anywhere; writes ultra-usage/price-and-ultra-usage.html.

A. One chart per task: for each model, the price of its best succeeding effort on that task (the line) and the share
   of an Ultra account's weekly limit that price uses (the dot beside it). Best succeeding effort = the effort that
   passed; if more than one passed, the cheapest per pass. Price per task = all that effort's spend on the task,
   failed tries included, divided by its passes. Nine shared hard tasks (same task and level for every model),
   the two easy suites (11 tasks) and the tools suite (24 subtasks).
B. One line chart per ladder task family: $ per 1M output tokens (log) against difficulty level, a line per model and
   effort (max effort dashed), red square = an attempt at that level did not pass. Plus one summary across efforts.
C. Measured $ per 1M output tokens and measured Ultra % per 1M output tokens, per model and effort, against the
   advertised list price (and the Ultra % that list price implies); plus the plan multipliers measured vs advertised.

Ultra weekly $ of list-price usage per 1% point (make_plan_data.py, Update 2): Sonnet 20.8, Opus 25.6 (DERIVED from
MEASURED spans), Fable at least 4.85 (so Fable % are upper bounds). Corrections applied 2026-12-11 (log: "updates in
repo/Update 3"): Haiku's plan rate was never measured, so Haiku shows "not measured" instead of Sonnet's rate; the
Sonnet and Opus rates may be up to about half too high (Update 1b corrections item 6), so their % is shown as a range
from the derived figure up to 2x."""
import csv, glob, json, os, re, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "skill", "token-budget-runner", "scripts"))
import charts  # noqa: E402

P = os.path.join(ROOT, "work", "hardest-evals", "probes")
OUT = os.path.join(HERE, "ultra-usage")
MODELS = ["haiku", "sonnet", "opus", "fable"]
NAME = {"haiku": "Haiku 5.5", "sonnet": "Sonnet 5.5", "opus": "Opus 5.5", "fable": "Fable 5.2"}
SLOT = {"haiku": 0, "sonnet": 1, "opus": 2, "fable": 3}
EFFS = ["low", "medium", "high", "xhigh", "max"]
ULTRA = {"sonnet": 20.8, "opus": 25.6, "fable": 4.85}  # Haiku: never measured on any plan
LIST_OUT = {"haiku": 0.5, "sonnet": 10, "opus": 20, "fable": 40}
CEIL = {"haiku": 0.18, "sonnet": 2.58, "opus": 3.60, "fable": 6.48}  # ESTIMATED cost of a 1,200 s timeout
pct = lambda m, usd: usd / ULTRA[m] if m in ULTRA else None


def ultra(m, c):
    """Ultra fields for a price c: the dot, its range and both labels."""
    if m not in ULTRA:
        return {"value2": None, "text": "%s · Ultra %%: not measured" % usd(c), "text2": "not measured"}
    v = c / ULTRA[m]
    if m == "fable":
        return {"value2": v, "text": "%s = up to %s%% of Ultra week" % (usd(c), ptxt(v)), "text2": "up to %s%%" % ptxt(v)}
    return {"value2": v, "low2": v, "high2": 2 * v, "text": "%s = %s-%s%% of Ultra week" % (usd(c), ptxt(v), ptxt(2 * v)),
            "text2": "%s-%s%%" % (ptxt(v), ptxt(2 * v))}


def ptxt(v):
    return ("%.2g" % v) if v < 1 else ("%.3g" % v)


def usd(v):
    return "$" + (("%.3f" % v) if v < 0.1 else ("%.2f" % v))


# ---------------------------------------------------------------- measured calls (ladder: per family, level, setting)
calls, seen = [], set()
for g in glob.glob(P + "/**/grade.txt", recursive=True):
    d = os.path.dirname(g)
    m = re.match(r"tier4-claude-(haiku|sonnet|opus|fable)-\d-\d-(low|medium|high|xhigh|max)-", os.path.basename(d))
    mt = re.search(r"^TASKS (\{.*\})", open(g).read(), re.M)
    if not m or not mt:
        continue
    for tid, sc in json.loads(mt.group(1)).items():
        cf = os.path.join(d, "calls", tid + ".json")
        if not os.path.exists(cf):
            continue
        c = json.load(open(cf))
        u = c.get("usage") or {}
        if c.get("cost_usd") is None or not u.get("output_tokens"):
            continue
        key = (m.group(1), m.group(2), tid, round(c["cost_usd"], 6), u["output_tokens"])
        if key in seen:
            continue
        seen.add(key)
        calls.append({"model": m.group(1), "effort": m.group(2), "family": c["family"].upper(), "level": int(c["level"]),
                      "cost": c["cost_usd"], "out": u["output_tokens"], "passed": sc >= 1})
attempts = json.load(open(os.path.join(HERE, "page_data.json")))["attempts"]

# ---------------------------------------------------------------- A: one chart per task
cards_a = []
rows = list(csv.DictReader(open(os.path.join(P, "shared", "tokens.csv"), encoding="utf-8")))
tasks = []
for r in rows:
    t = (r["family"], int(r["level"]))
    if t not in tasks:
        tasks.append(t)
for fam, lvl in tasks:
    items, notes = [], []
    for m in MODELS:
        mine = [r for r in rows if r["family"] == fam and int(r["level"]) == lvl and r["setting"].startswith(m + "-") and r["outcome"] != "not run"]
        ok = [r for r in mine if r["passed"] == "1"]
        failed = [r for r in mine if r["passed"] != "1"]
        if ok:
            b = min(ok, key=lambda r: float(r["cost_usd"]))
            c = float(b["cost_usd"])
            items.append(dict({"label": "%s · %s" % (NAME[m], b["effort"]), "value": c, "slot": SLOT[m], "flag": bool(failed)}, **ultra(m, c)))
            for f in failed:
                notes.append("%s %s did not pass (%s)" % (NAME[m], f["effort"], "timed out" if not f["output_tokens"] else "wrong answer"))
        elif mine:
            spent = sum(float(r["cost_usd"]) if r["cost_usd"] else CEIL[m] for r in mine)
            items.append({"label": NAME[m] + " · no effort passed", "value": None, "value2": None, "slot": SLOT[m], "flag": True,
                          "text": "none passed (%s spent)" % usd(spent)})
            notes.append("%s: no effort passed" % NAME[m])
        else:
            # nearest level this model passed in the chain, clearly labelled
            near = [c for c in calls if c["model"] == m and c["family"] == fam and c["passed"]]
            if near:
                b = min(near, key=lambda c: (abs(c["level"] - lvl), c["cost"]))
                u = ultra(m, b["cost"])
                u["text"] += "*"
                items.append(dict({"label": "%s · %s, L%d*" % (NAME[m], b["effort"], b["level"]), "value": b["cost"], "slot": SLOT[m]}, **u))
                notes.append("*%s was not run on L%d (Fable usage limit); shown: its cheapest pass at the nearest level it ran, L%d" % (NAME[m], lvl, b["level"]))
            else:
                items.append({"label": NAME[m] + " · not run", "value": None, "value2": None, "slot": SLOT[m], "text": "not run (Fable usage limit)"})
    spec = {"kind": "line_dot", "unit": "$ per task passed (line)", "unit2": "% of Ultra weekly limit (dot)", "log": True,
            "label": "label", "value": "value", "value2": "value2", "text": "text", "text2": "text2", "flag": "flag", "slot": "slot", "low2": "low2", "high2": "high2",
            "takeaway": "%s level %d. Ultra account: the dot and the %% beside each price are the share of an Ultra plan's weekly limit that one passed task used. Haiku: not measured on any plan. Sonnet and Opus: a range, as their rates may be up to about half too high. Fable: an upper bound." % (fam, lvl)}
    prim, tk, _ = charts.build_custom(spec, {"rows": items})
    cards_a.append(charts.card("custom:ultra-%s-%d" % (fam.lower(), lvl), "%s L%d: price per task (best passing effort), and Ultra usage" % (fam, lvl),
                               prim, tk, "%s L%d" % (fam, lvl), tk, "Ultra account", "; ".join(notes) or "Every run setting passed."))

# suites: easy tier 1, easy tier 2 (cost per suite), tools (24 subtasks)
def suite_card(title, cid, runs, n_tasks, what):
    items, notes = [], []
    for m in MODELS:
        mine = [r for r in runs if r["model"].split("-")[1] == m]
        if not mine:
            continue
        best = max(mine, key=lambda r: (r["pass"], -r["cost_usd"] / max(r["pass"], 1)))
        c = best["cost_usd"] / best["pass"] if best["pass"] else None
        if c is None:
            items.append({"label": NAME[m] + " · none", "value": None, "value2": None, "slot": SLOT[m], "flag": True, "text": "no passes"})
            continue
        fl = best["pass"] < best["total"]
        items.append(dict({"label": "%s · %s" % (NAME[m], best["effort"]), "value": c, "slot": SLOT[m], "flag": fl}, **ultra(m, c)))
        notes.append("%s %s passed %d of %d" % (NAME[m], best["effort"], best["pass"], best["total"]))
    spec = {"kind": "line_dot", "unit": "$ per task passed (line)", "unit2": "% of Ultra weekly limit (dot)", "log": True,
            "label": "label", "value": "value", "value2": "value2", "text": "text", "text2": "text2", "flag": "flag", "slot": "slot", "low2": "low2", "high2": "high2",
            "takeaway": "%s Ultra account: the dot and the %% beside each price are the share of an Ultra plan's weekly limit per task passed. Haiku: not measured on any plan. Sonnet and Opus: a range (rates up to about half too high). Fable: an upper bound." % what}
    prim, tk, _ = charts.build_custom(spec, {"rows": items})
    return charts.card(cid, title, prim, tk, title, tk, "Ultra account", "; ".join(notes))


for suite, title in (("tier1", "Easy tier 1 (6 tasks)"), ("tier2", "Easy tier 2 (5 tasks)")):
    runs = [json.loads(l) for l in open(os.path.join(ROOT, "tests", "eval-mass", suite, "runs.jsonl")) if l.strip()]
    runs = [r for r in runs if r["model"] in ("claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5-2") and r["effort"] in EFFS]
    cards_a.append(suite_card(title + ": price of the best effort per task passed, and Ultra usage", "custom:ultra-" + suite, runs, 0,
                              "Best effort = most tasks passed, then cheapest; price = the suite's cost / tasks passed (one run per effort)."))
truns = [json.loads(l) for f in glob.glob(P + "/p3-tools-*/runs.jsonl") for l in open(f) if l.strip()]
cards_a.append(suite_card("Tools suite (24 subtasks): price of the best effort per subtask passed, and Ultra usage", "custom:ultra-tools", truns, 24,
                          "Best effort = most subtasks passed, then cheapest; price = the run's cost / subtasks passed. No run passed all 24."))

# ---------------------------------------------------------------- B: price per token vs success, effort, difficulty
SET_ORDER = [(m, e) for m in MODELS for e in EFFS]
cards_b = []
agg = collections.defaultdict(lambda: [0.0, 0, 0, 0])
for c in calls:
    a = agg[(c["family"], c["level"], c["model"], c["effort"])]
    a[0] += c["cost"]; a[1] += c["out"]; a[2] += 1; a[3] += c["passed"]
fails = collections.defaultdict(int)
tries = collections.defaultdict(int)
for a in attempts:
    mm = re.match(r"([A-Z]+) L(\d+)$", a["task"])
    if mm:
        k = (mm.group(1), int(mm.group(2)), a["model"], a["effort"])
        tries[k] += 1
        fails[k] += 0 if a["passed"] else 1
fams = ["TRACE", "COUNT", "SLIDE", "ORDER", "LOGIC", "JOIN", "SPEC", "INDUCE", "UNLOCK", "GAME"]
for fam in fams:
    levels = sorted({k[1] for k in list(agg) + list(tries) if k[0] == fam})
    data = []
    for m, e in SET_ORDER:
        if not any(k[0] == fam and k[2] == m and k[3] == e for k in tries):
            continue
        for L in levels:
            k = (fam, L, m, e)
            if k not in tries:
                continue
            a = agg.get(k)
            v = a[0] / a[1] * 1e6 if a else None
            if v is None:  # only timeouts: no cost recorded, plot at the list output price (ESTIMATED)
                v = LIST_OUT[m]
            data.append({"x": "L%d" % L, "y": round(v, 3), "series": "%s %s" % (NAME[m].split()[0], e), "slot": SLOT[m],
                         "dash": e == "max", "flag": fails[k] > 0,
                         "tip": "%s %s, %s L%d: $%s per 1M output tokens; %d of %d attempts passed%s" % (NAME[m], e, fam, L, ptxt(v), tries[k] - fails[k], tries[k], "" if a else " (timed out, price ESTIMATED)")})
    for m in MODELS:
        xs = sorted({d["x"] for d in data if d["series"].startswith(NAME[m].split()[0] + " ")}, key=lambda x: int(x[1:]))
        for x in xs:
            data.append({"x": x, "y": LIST_OUT[m], "series": NAME[m].split()[0] + " advertised", "slot": SLOT[m], "hollow": True,
                         "tip": "%s advertised list price: $%s per 1M output tokens" % (NAME[m], LIST_OUT[m])})
    data.sort(key=lambda d: int(d["x"][1:]))
    spec = {"kind": "multi_line", "unit": "$ per 1M output tokens", "log": True, "x": "x", "y": "y", "series": "series", "slot": "slot", "dash": "dash", "hollow": "hollow", "flag": "flag", "tip": "tip"}
    prim, _, _ = charts.build_custom(spec, {"rows": data})
    n_f = sum(fails[k] for k in tries if k[0] == fam)
    n_t = sum(tries[k] for k in tries if k[0] == fam)
    tk = "%s: higher level = harder. Each model's price per token stays near its list price at every level and effort; difficulty changes how many tokens and whether it passes, not the rate. %d of %d attempts failed (red squares)." % (fam, n_f, n_t)
    cards_b.append(charts.card("custom:ppt-%s" % fam.lower(), "%s: price per output token by difficulty, effort and success" % fam, prim, tk, fam, tk,
                               "MEASURED", "Lines: one per model and effort (max effort dashed). Hollow dots: each model's advertised list price per 1M output tokens. Red square: at least one attempt at that level did not pass."))

# summary: effort on x, per model; ladder + easy calls
eff_agg = collections.defaultdict(lambda: [0.0, 0])
for c in calls:
    eff_agg[(c["model"], c["effort"])][0] += c["cost"]; eff_agg[(c["model"], c["effort"])][1] += c["out"]
for suite in ("tier1", "tier2"):
    for l in open(os.path.join(ROOT, "tests", "eval-mass", suite, "runs.jsonl")):
        if l.strip():
            r = json.loads(l)
            mm = r["model"].split("-")[1]
            if r["model"] in ("claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5-2") and mm in MODELS and r["effort"] in EFFS and r.get("cost_usd") is not None and (r.get("usage") or {}).get("output_tokens"):
                eff_agg[(mm, r["effort"])][0] += r["cost_usd"]; eff_agg[(mm, r["effort"])][1] += r["usage"]["output_tokens"]
eff_fail = collections.defaultdict(lambda: [0, 0])
for a in attempts:
    if a["family"] != "TOOLS":
        eff_fail[(a["model"], a["effort"])][0] += 1; eff_fail[(a["model"], a["effort"])][1] += 0 if a["passed"] else 1
sm = []
for m, e in SET_ORDER:
    if (m, e) in eff_agg:
        c, o = eff_agg[(m, e)]
        t, f = eff_fail[(m, e)]
        sm.append({"x": e, "y": round(c / o * 1e6, 3), "series": NAME[m], "slot": SLOT[m], "flag": f > 0,
                   "tip": "%s %s: $%s per 1M output tokens over %d attempts, %d failed" % (NAME[m], e, ptxt(c / o * 1e6), t, f)})
for m in MODELS:
    for e in EFFS:
        if (m, e) in eff_agg:
            sm.append({"x": e, "y": LIST_OUT[m], "series": NAME[m] + " advertised", "slot": SLOT[m], "hollow": True,
                       "tip": "%s advertised list price: $%s per 1M output tokens" % (NAME[m], LIST_OUT[m])})
prim, _, _ = charts.build_custom({"kind": "multi_line", "unit": "$ per 1M output tokens", "log": True, "x": "x", "y": "y", "series": "series", "slot": "slot", "hollow": "hollow", "flag": "flag", "tip": "tip"}, {"rows": sm})
tk = "Across all ladder and easy tasks, effort barely moves the price per token; the model sets it. Hollow dot = the model's advertised list price. Red square = that effort failed at least one task."
cards_b.insert(0, charts.card("custom:ppt-effort", "All tasks: price per output token by effort", prim, tk, "by effort", tk, "MEASURED", ""))

# ---------------------------------------------------------------- T: price per token at every effort run, one chart per task
def ultra_tok(m, v):
    """Ultra fields for a price per 1M tokens v."""
    if m not in ULTRA:
        return {"value2": None, "text2": "not measured", "u": "Ultra %: not measured"}
    x = v / ULTRA[m]
    if m == "fable":
        return {"value2": x, "text2": "up to %s%%" % ptxt(x), "u": "up to %s%% of Ultra week" % ptxt(x)}
    return {"value2": x, "low2": x, "high2": 2 * x, "text2": "%s-%s%%" % (ptxt(x), ptxt(2 * x)), "u": "%s-%s%% of Ultra week" % (ptxt(x), ptxt(2 * x))}


def tok_rows(entries):
    """entries: (model, effort, cost, tokens, tries, failed, note) -> line_dot rows, one per model and effort."""
    out = []
    for m, e, cost, tok, n, f, note in entries:
        lab = "%s · %s" % (NAME[m], e)
        if not tok:
            out.append({"label": lab, "value": None, "slot": SLOT[m], "text": note or "no tokens recorded", "flag": f > 0})
            continue
        v = cost / tok * 1e6
        u = ultra_tok(m, v)
        out.append({"label": lab, "value": v, "slot": SLOT[m], "flag": f > 0, "value2": u["value2"], "low2": u.get("low2"), "high2": u.get("high2"),
                    "ref": LIST_OUT[m], "text": "$%s per 1M · list $%s%s" % (ptxt(v), ptxt(LIST_OUT[m]), "" if not f else " (%d/%d failed)" % (f, n)), "text2": u["text2"]})
    return out


TOK_SPEC = {"kind": "line_dot", "log": True, "label": "label", "value": "value", "value2": "value2", "text": "text", "text2": "text2",
            "flag": "flag", "slot": "slot", "low2": "low2", "high2": "high2", "ref": "ref"}
cards_t = []
for fam, lvl in tasks:
    ent = []
    for m, e in SET_ORDER:
        k = (fam, lvl, m, e)
        if k not in tries:
            continue
        a = agg.get(k)
        ent.append((m, e, a[0] if a else 0, a[1] if a else 0, tries[k], fails[k], None if a else "timed out: no tokens recorded"))
    for m in MODELS:
        if not any(x[0] == m for x in ent):
            ent.append((m, "not run", 0, 0, 0, 0, "not run on this task (Fable usage limit)" if m == "fable" else "not run on this task"))
    ent.sort(key=lambda x: MODELS.index(x[0]))
    prim, _, _ = charts.build_custom(dict(TOK_SPEC, unit="price per token: $ per 1M output tokens (line)", unit2="Ultra % per 1M tokens (dot)"), {"rows": tok_rows(ent)})
    tk = ("Price per token on %s level %d, for every model and effort that ran it: all the cost of its attempts divided by the output tokens it wrote "
          "(thinking included). $10 per 1M tokens = $0.00001 a token. The hollow dot on each line is the model's advertised list price per 1M output tokens; the coloured dot is what 1M of those tokens uses of an Ultra account's weekly limit." % (fam, lvl))
    cards_t.append(charts.card("custom:tok-%s-%d" % (fam.lower(), lvl), "%s L%d: price per token at each effort, and Ultra usage" % (fam, lvl), prim, tk, "%s L%d per token" % (fam, lvl), tk,
                               "MEASURED · Ultra account", "Ladder tasks ran at two efforts per model (Haiku low and max, Sonnet medium and max, Opus high and max, Fable high and max). Red square = that effort failed at least one attempt here. Sonnet and Opus Ultra % is a range (their rates may be up to about half too high); Fable's is an upper bound; Haiku's plan rate was never measured."))


def suite_tok(runs, title, cid, all_tokens, how, need=None):
    per = collections.OrderedDict()
    for m, e in SET_ORDER:
        mine = [r for r in runs if r["model"].split("-")[1] == m and r["effort"] == e and r.get("cost_usd") is not None]
        if not mine:
            continue
        if need and not any(k in r for r in mine for k in [need]):
            per[(m, e)] = (m, e, 0, 0, 0, 0, "older record: tokens cover the last loop only")
            continue
        mine = [r for r in mine if not need or need in r]
        cost = sum(r["cost_usd"] for r in mine)
        u = [r["usage"] for r in mine]
        tok = sum(sum((x.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")) if all_tokens else x["output_tokens"] for x in u)
        n = sum(r["total"] for r in mine)
        f = n - sum(r["pass"] for r in mine)
        per[(m, e)] = (m, e, cost, tok, n, f, None)
    unit = "price per token: $ per 1M tokens read and written (line)" if all_tokens else "price per token: $ per 1M output tokens (line)"
    prim, _, _ = charts.build_custom(dict(TOK_SPEC, unit=unit, unit2="Ultra % per 1M tokens (dot)"), {"rows": tok_rows(list(per.values()))})
    tk = how + " $10 per 1M tokens = $0.00001 a token. Hollow dot = the advertised list price per 1M output tokens; coloured dot = what 1M of those tokens uses of an Ultra account's weekly limit."
    return charts.card(cid, title, prim, tk, title, tk, "MEASURED · Ultra account",
                       "Red square = that effort failed at least one task (count beside the price). Sonnet and Opus Ultra % is a range (rates may be up to about half too high); Fable's is an upper bound; Haiku's plan rate was never measured.")


easy_runs = {}
for suite in ("tier1", "tier2"):
    rr = [json.loads(l) for l in open(os.path.join(ROOT, "tests", "eval-mass", suite, "runs.jsonl")) if l.strip()]
    easy_runs[suite] = [r for r in rr if r["model"] in ("claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5-2") and r["effort"] in EFFS]
for suite, title in (("tier1", "Easy tier 1 (6 tasks)"), ("tier2", "Easy tier 2 (5 tasks)")):
    cards_t.append(suite_tok(easy_runs[suite], title + ": price per token at each effort, and Ultra usage", "custom:tok-" + suite, False,
                             "Price per token on the suite, for all 20 model and effort settings (one call answers the whole suite): its cost divided by the output tokens it wrote, thinking included."))
cards_t.append(suite_tok(truns, "Tools suite (24 subtasks): price per token at each effort, and Ultra usage", "custom:tok-tools", True,
                         "Price per token on the tools suite: the run's cost divided by every token it read and wrote (input, cache and output). Tool runs log too few output tokens for a per-output price, and most of their tokens are cheap cache reads, so this price sits far below the list output price. Haiku low and Sonnet medium are older records whose tokens cover only the last loop (RESULTS.md section 14), so no price per token is given for them.", need="result_events"))

# ---------------------------------------------------------------- C: measured vs advertised
lab = lambda m, e: "%s %s" % (m[0].upper(), {"medium": "med"}.get(e, e))
c1, c2 = [], []
for m, e in SET_ORDER:
    if (m, e) not in eff_agg:
        continue
    c, o = eff_agg[(m, e)]
    v = c / o * 1e6
    t, f = eff_fail[(m, e)]
    c1.append({"x": lab(m, e), "y": round(v, 3), "series": NAME[m] + " measured", "slot": SLOT[m], "flag": f > 0,
               "tip": "%s %s: MEASURED $%s per 1M output tokens; %d of %d attempts failed" % (NAME[m], e, ptxt(v), f, t)})
    c1.append({"x": lab(m, e), "y": LIST_OUT[m], "series": NAME[m] + " advertised", "slot": SLOT[m], "hollow": True,
               "tip": "%s list output price: $%s per 1M" % (NAME[m], LIST_OUT[m])})
    if m not in ULTRA:
        continue
    c2.append({"x": lab(m, e), "y": round(pct(m, v), 4), "series": NAME[m] + " measured", "slot": SLOT[m], "flag": f > 0,
               "tip": "%s %s: %s%% of Ultra week per 1M output tokens (MEASURED cost / Ultra $ per point)" % (NAME[m], e, ptxt(pct(m, v)))})
    c2.append({"x": lab(m, e), "y": round(pct(m, LIST_OUT[m]), 4), "series": NAME[m] + " at list price", "slot": SLOT[m], "hollow": True,
               "tip": "%s: %s%% of Ultra week per 1M output tokens if only the list output price were charged" % (NAME[m], ptxt(pct(m, LIST_OUT[m])))})
spec = {"kind": "multi_line", "log": True, "x": "x", "y": "y", "series": "series", "slot": "slot", "dash": "dash", "hollow": "hollow", "flag": "flag", "tip": "tip"}
cards_c = []
prim, _, _ = charts.build_custom(dict(spec, unit="$ per 1M output tokens"), {"rows": c1})
over = {m: [r["y"] / LIST_OUT[m] for r in c1 if r["series"] == NAME[m] + " measured"] for m in MODELS}
tk = "Measured price per output token is %s above the advertised list output price for every model and effort (input and cache tokens add the rest)." % (
    "%d%%-%d%%" % (round(min(min(v) for v in over.values()) * 100 - 100), round(max(max(v) for v in over.values()) * 100 - 100)))
cards_c.append(charts.card("custom:measured-vs-list", "Measured $ per output token vs advertised list price, per model and effort", prim, tk, "measured vs list", tk,
                           "MEASURED vs published", "Solid = MEASURED (all cost / output tokens, ladder + easy tasks). Hollow dots = advertised list output price. Red square = that setting failed at least one task. H/S/O/F = Haiku/Sonnet/Opus/Fable."))
prim, _, _ = charts.build_custom(dict(spec, unit="% of Ultra weekly limit per 1M output tokens"), {"rows": c2})
mx = {m: pct(m, eff_agg[(m, "max")][0] / eff_agg[(m, "max")][1] * 1e6) for m in ULTRA}
tk = "On an Ultra account, 1M output tokens at max effort use about %s-%s%% of the week on Sonnet, %s-%s%% on Opus and up to %s%% on Fable. Haiku: not measured on any plan." % (
    ptxt(mx["sonnet"]), ptxt(2 * mx["sonnet"]), ptxt(mx["opus"]), ptxt(2 * mx["opus"]), ptxt(mx["fable"]))
cards_c.append(charts.card("custom:ultra-per-mtok", "Ultra usage per 1M output tokens: measured vs at the advertised price", prim, tk, "Ultra per Mtok", tk,
                           "Ultra account", "Ultra $ per weekly point: Sonnet 20.8, Opus 25.6 (DERIVED from MEASURED spans; may be up to about half too high, so the Sonnet and Opus lines are lower bounds and the true % may be up to 2x: Update 1b corrections item 6), Fable at least 4.85 (so Fable values are upper bounds). Haiku 5.5: no line, its plan rate was never measured."))
mult = [{"x": "Max vs Pro (weekly)", "series": "advertised", "y": 5}, {"x": "Max vs Pro (weekly)", "series": "measured", "y": 5.2},
        {"x": "Ultra vs Pro (weekly)", "series": "advertised", "y": 10}, {"x": "Ultra vs Pro (weekly)", "series": "measured", "y": 14.3},
        {"x": "Ultra vs Max (Opus)", "series": "advertised", "y": 2}, {"x": "Ultra vs Max (Opus)", "series": "measured", "y": 2.12},
        {"x": "Ultra vs Max (Sonnet)", "series": "advertised", "y": 2}, {"x": "Ultra vs Max (Sonnet)", "series": "measured", "y": 2.36}]
prim, _, _ = charts.build_custom({"kind": "grouped_bar", "unit": "x times the smaller plan", "x": "x", "y": "y", "series": "series"}, {"rows": mult})
tk = "Ultra gives about 2.1-2.4x Max's weekly usage (advertised 2x) and Max about 5.2x Pro's (advertised 5x); Ultra vs Pro measured about 14x against 10x advertised."
cards_c.append(charts.card("custom:plan-mult", "How much usage each plan gives: measured vs advertised", prim, tk, "plan multipliers", tk, "DERIVED vs published",
                           "Measured: Opus high agent = 2 Pro weekly points vs 0.37-0.4 Max vs 0.14 Ultra (Update 1, ESTIMATED per agent); Ultra vs Max from $ per point (Opus 25.6/12.1, Sonnet 20.8/8.8)."))


# ---------------------------------------------------------------- tiers page: most basic, hardest, Easy / Medium / Hard / Extreme
task_pr = collections.defaultdict(lambda: [0, 0])
timeouts = collections.defaultdict(int)
for a in attempts:
    mm = re.match(r"([A-Z]+) L(\d+)$", a["task"])
    if mm:
        k = (mm.group(1), int(mm.group(2)))
        task_pr[k][0] += 1
        task_pr[k][1] += a["passed"]
        if a["kind"] == "timeout":
            timeouts[k + (a["model"], a["effort"])] += 1
prate = {k: v[1] / v[0] for k, v in task_pr.items()}
TIER_RULE = [("Medium", 0.75, 1.01), ("Hard", 0.25, 0.75), ("Extreme", -1, 0.25)]
tier_of = {k: next(n for n, lo, hi in TIER_RULE if lo <= r < hi) for k, r in prate.items()}


def ladder_entries(keys, by_model=False):
    """(model, effort-label, cost, tokens, tries, failed, note) over the given (family, level) tasks."""
    acc = collections.OrderedDict()
    for m, e in SET_ORDER:
        c = t = n = f = to = 0
        for fl in keys:
            k = fl + (m, e)
            if k in tries:
                n += tries[k]; f += fails[k]; to += timeouts.get(k, 0)
                a = agg.get(k)
                if a:
                    c += a[0]; t += a[1]
        if n:
            acc[(m, e)] = [c, t, n, f, to]
    return collapse(acc, by_model)


def collapse(acc, by_model):
    out = []
    for m in MODELS:
        mine = [(e, v) for (mm, e), v in acc.items() if mm == m]
        if not mine:
            out.append((m, "not run at this difficulty", 0, 0, 0, 0, "not run"))
            continue
        groups = [(("avg of " + "/".join(e for e, _ in mine)) if len(mine) <= 2 else "avg of %d efforts" % len(mine), [v for _, v in mine])] if by_model else [(e, [v]) for e, v in mine]
        for lab, vs in groups:
            c, t, n, f, to = (sum(v[i] for v in vs) for i in range(5))
            out.append((m, lab, c, t, n, f, ("timed out: no tokens recorded" if to else "no tokens recorded") if not t else None))
    return out


def easy_entries(suites, by_model=False):
    acc = collections.OrderedDict()
    for m, e in SET_ORDER:
        mine = [r for s_ in suites for r in easy_runs[s_] if r["model"].split("-")[1] == m and r["effort"] == e and r.get("cost_usd") is not None]
        if mine:
            acc[(m, e)] = [sum(r["cost_usd"] for r in mine), sum(r["usage"]["output_tokens"] for r in mine), sum(r["total"] for r in mine),
                           sum(r["total"] - r["pass"] for r in mine), 0]
    return collapse(acc, by_model)


def tok_card(cid, title, entries, take, note):
    prim, _, _ = charts.build_custom(dict(TOK_SPEC, unit="price per token: $ per 1M output tokens (line)", unit2="Ultra % per 1M tokens (dot)"), {"rows": tok_rows(entries)})
    tk = take + " Hollow dot = advertised list price; coloured dot = Ultra usage per 1M tokens."
    return charts.card(cid, title, prim, tk, title, tk, "MEASURED · Ultra account", note)


NOTE_U = ("Price per token = all cost of the attempts / output tokens written (thinking included), failed attempts included; $10 per 1M = $0.00001 a token. "
          "Ultra %: Sonnet and Opus a range up to 2x (rates may be up to about half too high), Fable an upper bound, Haiku not measured on any plan. "
          "Red square = failed attempts (count beside the price). Timed-out calls record no tokens, so they add no price.")
tier_cards = []
tier_cards.append(tok_card("custom:basic-avg", "Most basic task (Easy tier 1): overall average price per token of each model", easy_entries(["tier1"], True),
                           "Easy tier 1 is the simplest suite every model ran at every effort (6 tasks answered in one call, so its price is per suite). Average over the five efforts, weighted by tokens.", NOTE_U))
all4 = [k for k in task_pr if {m for (f_, l_, m, e) in tries if (f_, l_) == k} == set(MODELS)]
priced = [k for k in all4 if all(any(agg.get(k + (m, e)) for e in EFFS) for m in MODELS)]
hardest_any = min(all4, key=lambda k: (prate[k], -k[1]))
hardest = min(priced, key=lambda k: (prate[k], -k[1]))
hard_n, hard_p = task_pr[hardest]
skip_note = ""
if hardest_any != hardest:
    to_m = sorted({NAME[m].split()[0] for (f_, l_, m, e), v in timeouts.items() if (f_, l_) == hardest_any})
    skip_note = (" %s L%d was harder (%d of %d attempts passed), but %s timed out on every attempt there, so no tokens and no price per token were recorded;"
                 " the chart uses the hardest task where every model recorded tokens." % (hardest_any + tuple(task_pr[hardest_any][::-1]) + (", ".join(to_m),)))
tier_cards.append(tok_card("custom:hardest-avg", "Hardest task recorded (%s L%d): overall average price per token of each model, passed or not" % hardest,
                           ladder_entries([hardest], True),
                           "%s level %d is the hardest task all four models attempted and recorded tokens on: %d of %d attempts passed. Every attempt counts, passed or failed." % (hardest + (hard_p, hard_n)), NOTE_U + skip_note))
tier_cards.append(tok_card("custom:hardest-each", "Hardest task recorded (%s L%d): price per token at each effort" % hardest, ladder_entries([hardest]),
                           "The same task by model and effort.", NOTE_U))
summary, tier_blocks = [], []
TIERS = [("Easy", None)] + [(n, [k for k in task_pr if tier_of[k] == n]) for n, _, _ in TIER_RULE]
for name, keys in TIERS:
    ea = easy_entries(["tier1", "tier2"], True) if keys is None else ladder_entries(keys, True)
    ee = easy_entries(["tier1", "tier2"]) if keys is None else ladder_entries(keys)
    for m, lab, c, t, n, f, note in ea:
        if t:
            summary.append({"x": name, "y": round(c / t * 1e6, 3), "series": NAME[m], "slot": SLOT[m], "flag": f > 0,
                            "tip": "%s, %s tier: $%s per 1M output tokens, %d of %d attempts failed" % (NAME[m], name, ptxt(c / t * 1e6), f, n)})
            summary.append({"x": name, "y": LIST_OUT[m], "series": NAME[m] + " advertised", "slot": SLOT[m], "hollow": True,
                            "tip": "%s advertised list price: $%s per 1M output tokens" % (NAME[m], LIST_OUT[m])})
    if keys is None:
        what = "Easy: the two easy suites (11 tasks; tier 1 and tier 2), every model at all five efforts."
        lst = ""
    else:
        lo, hi = next((lo, hi) for n, lo, hi in TIER_RULE if n == name)
        what = "%s: %d hard-ladder tasks where %s of all attempts passed (%d attempts)." % (
            name, len(keys), {"Medium": "75% or more", "Hard": "25% up to 75%", "Extreme": "under 25%"}[name], sum(task_pr[k][0] for k in keys))
        lst = ", ".join("%s L%d (%d/%d)" % (k + (task_pr[k][1], task_pr[k][0])) for k in sorted(keys))
    c1 = tok_card("custom:tier-%s-avg" % name.lower(), "%s tier: overall average price per token of each model" % name, ea, what + " Average over the efforts each model ran, weighted by tokens.", NOTE_U)
    c2 = tok_card("custom:tier-%s-each" % name.lower(), "%s tier: price per token at each effort" % name, ee, what, NOTE_U + (" Tasks (passed/attempts): " + lst if lst else ""))
    tier_blocks.append((name, what, c1, c2))
prim, _, _ = charts.build_custom({"kind": "multi_line", "unit": "$ per 1M output tokens", "log": True, "x": "x", "y": "y", "series": "series", "slot": "slot",
                                  "hollow": "hollow", "flag": "flag", "tip": "tip"}, {"rows": summary})
ratio = collections.defaultdict(dict)
for r in summary:
    if not r.get("hollow"):
        ratio[r["x"]][r["series"]] = r["y"] / LIST_OUT[[m for m in MODELS if NAME[m] == r["series"]][0]] - 1
upto = [v for t_ in ("Easy", "Medium", "Hard") for v in ratio[t_].values()]
ext = {k: v for k, v in ratio["Extreme"].items() if k != NAME["haiku"]}
ext_calls = collections.Counter(c["model"] for c in calls if tier_of.get((c["family"], c["level"])) == "Extreme" and c["model"] != "haiku")
tk = ("From Easy to Hard, each model's average price per output token is within %d%% of its advertised list price (%d%% to %d%% above). "
      "At Extreme, Sonnet, Opus and Fable are %d%% to %d%% above, but on only %s priced calls each, and those tasks have large prompts (ORDER L11, JOIN L7), "
      "so reading the prompt adds more per output token (INFERRED)." % (round(max(upto) * 100), round(min(upto) * 100), round(max(upto) * 100),
                                                                       round(min(ext.values()) * 100), round(max(ext.values()) * 100),
                                                                       "%d to %d" % (min(ext_calls.values()), max(ext_calls.values()))))
tier_summary = charts.card("custom:tier-summary", "Average price per token by difficulty tier", prim, tk, "by tier", tk, "MEASURED",
                           "Solid line and dots = MEASURED average price per 1M output tokens; hollow dots = advertised list price. Red square = that model failed attempts in that tier.")

# ---------------------------------------------------------------- page
def section(title, sub, cards, cols=640):
    return '<h2 style="margin:28px 0 4px;font-size:21px">%s</h2><p class="sub">%s</p><div class="grid3" style="grid-template-columns:repeat(auto-fit,minmax(min(100%%,%dpx),1fr))">%s</div>' % (
        charts.esc(title), charts.esc(sub), cols, "".join(cards))


names = ["%s level %d" % t for t in tasks] + ["Easy tier 1 (6 tasks)", "Easy tier 2 (5 tasks)", "Tools suite (24 subtasks)"]
blocks = []
for i, nm in enumerate(names):
    blocks.append('<h3 style="margin:22px 0 2px;font-size:19px">Task %d of %d: %s</h3><p class="sub">These two charts illustrate, for this one task: '
                  '<b>left</b>, the price of one finished task for each model at its best passing effort; <b>right</b>, the <b>price per token</b> '
                  'at every effort each model ran here. Next to each price, the dot and its label give the <b>usage</b>: the share of an '
                  '<b>Ultra account\'s</b> weekly limit that the task (left) or 1M tokens (right) uses.</p><div class="grid3" style="grid-template-columns:'
                  'repeat(auto-fit,minmax(min(100%%,640px),1fr))">%s%s</div>' % (i + 1, len(names), charts.esc(nm), cards_a[i], cards_t[i]))
body = ('<h2 style="margin:28px 0 4px;font-size:21px">A. Each task: price per task, price per token, and Ultra usage</h2><p class="sub">'
        'Two charts per task (%d tasks). Price per token is shown per 1M tokens: $10 per 1M tokens = $0.00001 a token. Usage is for an Ultra account '
        '(weekly limit, all models): Sonnet and Opus as a range up to 2x (their rates may be up to about half too high), Fable as an upper bound, '
        'Haiku not measured on any plan. Red square = failed attempts. Log scales.</p>' % len(names) + "".join(blocks)
        + section("B. Price per token vs success, effort and difficulty", "One chart per ladder task family across its levels, plus a summary by effort. Watch how little the price per token moves with level and effort, while red squares (failures) gather at the higher levels and lower efforts.", cards_b)
        + section("C. Measured vs advertised", "Measured price per output token and Ultra usage against the published list price and plan multipliers.", cards_c))
os.makedirs(OUT, exist_ok=True)
charts.write_out(os.path.join(OUT, "price-and-ultra-usage.html"), charts.page("Price per task, price per token and Ultra usage", body,
                 "Four models (Haiku 5.5, Sonnet 5.5, Opus 5.5, Fable 5.2), every effort run, over the repo's MEASURED runs. Each task has its own pair of charts: price per task and price per token, each with the Ultra usage it takes. Labels: MEASURED, DERIVED, ESTIMATED."))
print(len(cards_a), len(cards_t), len(cards_b), len(cards_c), "charts;", len(calls), "calls")

tb = "".join('<h3 style="margin:22px 0 2px;font-size:19px">%s tier</h3><p class="sub">%s Left: each model\'s overall average price per token. Right: the price per token at each effort.</p>'
             '<div class="grid3" style="grid-template-columns:repeat(auto-fit,minmax(min(100%%,640px),1fr))">%s%s</div>' % (n, charts.esc(w), c1, c2) for n, w, c1, c2 in tier_blocks)
rule = ("Difficulty tiers are MEASURED, not guessed: for each hard-ladder task, the share of all attempts (every model and effort) that passed. "
        "Medium = 75% or more passed, Hard = 25% up to 75%, Extreme = under 25%. Easy = the two easy suites, which almost every setting passed. "
        "The tools suite is left out of the tiers (its token logs differ).")
body2 = ('<h2 style="margin:28px 0 4px;font-size:21px">1. Most basic task</h2><p class="sub">Overall average price per token of each model on the simplest task.</p>'
         '<div style="max-width:820px">%s</div>' % tier_cards[0]
         + '<h2 style="margin:28px 0 4px;font-size:21px">2. Hardest task recorded</h2><p class="sub">Overall average price per token of each model on the hardest task every model attempted, whether it passed or not.</p>'
         '<div class="grid3" style="grid-template-columns:repeat(auto-fit,minmax(min(100%%,640px),1fr))">%s%s</div>' % (tier_cards[1], tier_cards[2])
         + '<h2 style="margin:28px 0 4px;font-size:21px">3. Easy, Medium, Hard and Extreme tiers</h2><p class="sub">%s</p>' % charts.esc(rule)
         + '<div style="max-width:820px">%s</div>' % tier_summary + tb)
charts.write_out(os.path.join(OUT, "price-per-token-by-tier.html"), charts.page("Price per token by difficulty", body2,
                 "Average price per token of each model (Haiku 5.5, Sonnet 5.5, Opus 5.5, Fable 5.2) on the most basic task, on the hardest task recorded, and in four difficulty tiers, "
                 "each against the advertised list price (hollow dot) and with Ultra account usage. MEASURED from the repo's runs."))
print("tiers:", [(n, len(k) if k else 11) for n, k in TIERS], "hardest:", hardest, task_pr[hardest])
