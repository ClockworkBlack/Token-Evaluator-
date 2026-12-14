#!/usr/bin/env python3
"""Every model and effort recorded: price per token, price per task passed and Ultra usage, drawn with the
token-budget-runner skill's charts.py (line_dot, multi_line). Writes ultra-usage/all-models-and-efforts.html.

Data: tests/eval-mass tier1 (6 tasks) and tier2 (5 tasks), 124 runs on 14 model versions, each at every effort it
accepts (MEASURED, one run per setting; one call answers a whole suite, so prices are per suite). These are the only
runs that cover the older versions; the hard ladders ran only the four current models.

Price per token = the run's cost / the output tokens it wrote (thinking included), shown per 1M tokens.
Advertised = list output price per 1M tokens from skill/token-budget-runner/scripts/models.json (Opus 4.5 is
deprecated and has no list price there, so it has no advertised dot).
Ultra usage % is shown only for the three models whose Ultra rate was measured (Sonnet 5.5, Opus 5.5, Fable 5.2;
Sonnet and Opus as a range up to 2x, Update 1b corrections item 6; Fable an upper bound). Every other version:
"not measured" (the same rule as Haiku 5.5, Update 3)."""
import collections, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "skill", "token-budget-runner", "scripts"))
import charts  # noqa: E402

OUT = os.path.join(HERE, "ultra-usage")
PM = json.load(open(os.path.join(ROOT, "skill", "token-budget-runner", "scripts", "models.json")))["models"]
FAMS = ["Haiku", "Sonnet", "Opus", "Fable"]
FSLOT = {f: i for i, f in enumerate(FAMS)}
EFFS = ["default", "low", "medium", "high", "xhigh", "max"]
ULTRA = {"claude-sonnet-5-5": 20.8, "claude-opus-5-5": 25.6, "claude-fable-5-2": 4.85}

runs = collections.defaultdict(list)
for suite in ("tier1", "tier2"):
    for l in open(os.path.join(ROOT, "tests", "eval-mass", suite, "runs.jsonl")):
        if l.strip():
            r = json.loads(l)
            r["total"] = r.get("total") or {"tier1": 6, "tier2": 5}[suite]  # a timed-out run records no total
            runs[suite].append(r)
models = sorted({r["model"] for rs in runs.values() for r in rs if r["model"] in PM},
                key=lambda m: (FAMS.index(PM[m]["family"]), [int(x) for x in PM[m]["revision"].split(".")]))
label = lambda m: PM[m]["label"]
fam = lambda m: PM[m]["family"]
listp = lambda m: PM[m]["price_per_mtok"]["output"]


def ptxt(v):
    return ("%.2g" % v) if v < 1 else ("%.3g" % v)


def ultra(m, v):
    if m not in ULTRA:
        return {"value2": None, "text2": "not measured"}
    x = v / ULTRA[m]
    if m == "claude-fable-5-2":
        return {"value2": x, "text2": "up to %s%%" % ptxt(x)}
    return {"value2": x, "low2": x, "high2": 2 * x, "text2": "%s-%s%%" % (ptxt(x), ptxt(2 * x))}


def setting(suites, m, e):
    """(cost, output tokens, tasks, failed tasks, timed out runs) for one model and effort over the suites."""
    rs = [r for s in suites for r in runs[s] if r["model"] == m and r["effort"] == e]
    ok = [r for r in rs if r.get("cost_usd") is not None and (r.get("usage") or {}).get("output_tokens")]
    to = len(rs) - len(ok)
    return (sum(r["cost_usd"] for r in ok), sum(r["usage"]["output_tokens"] for r in ok),
            sum(r["total"] for r in rs), sum(r["total"] - (r.get("pass") or 0) for r in rs), to) if rs else None


def row(m, lab, c, t, n, f, to, slot, per_task=False):
    if not t:
        return {"label": lab, "value": None, "slot": slot, "flag": True, "text": "timed out: no tokens recorded"}
    if per_task:
        passed = n - f
        v = c / passed if passed else None
        if v is None:
            return {"label": lab, "value": None, "slot": slot, "flag": True, "text": "no task passed"}
        u = {"value2": None, "text2": "not measured"} if m not in ULTRA else ultra(m, v)
        return dict({"label": lab, "value": v, "slot": slot, "flag": f > 0,
                     "text": "$%s per task passed%s" % (ptxt(v), " (%d/%d failed)" % (f, n) if f else "")}, **u)
    v = c / t * 1e6
    lp = listp(m)
    r = dict({"label": lab, "value": v, "slot": slot, "flag": f > 0 or to > 0, "ref": lp,
              "text": "$%s per 1M%s%s%s" % (ptxt(v), " · list $%s" % ptxt(lp) if lp else " · no list price",
                                           " (%d/%d failed)" % (f, n) if f else "", " (%d timed out)" % to if to else "")}, **ultra(m, v))
    return r


SPEC = {"kind": "line_dot", "log": True, "label": "label", "value": "value", "value2": "value2", "text": "text", "text2": "text2",
        "flag": "flag", "slot": "slot", "low2": "low2", "high2": "high2", "ref": "ref"}
NOTE = ("MEASURED, one run per setting. Price per token = the run's cost / the output tokens it wrote (thinking included); $10 per 1M = $0.00001 a token. "
        "Hollow dot = advertised list price per 1M output tokens (Opus 4.5 is deprecated and has none). Ultra % only where the Ultra rate was measured "
        "(Sonnet 5.5 and Opus 5.5 as a range up to 2x, Fable 5.2 an upper bound); every other version: not measured. Red square = failed tasks or a timed-out run.")


def card(cid, title, rows, take, unit="price per token: $ per 1M output tokens (line)", unit2="Ultra % per 1M tokens (dot)", note=NOTE):
    prim, _, _ = charts.build_custom(dict(SPEC, unit=unit, unit2=unit2), {"rows": rows})
    return charts.card(cid, title, prim, take, title, take, "MEASURED · Ultra account", note)


SUITES = [("both", ["tier1", "tier2"], "Both easy suites (11 tasks)"), ("tier1", ["tier1"], "Easy tier 1 (6 tasks)"), ("tier2", ["tier2"], "Easy tier 2 (5 tasks)")]

# 1. overall average per model
sec1 = []
for key, ss, name in SUITES:
    rows = []
    for m in models:
        tot = [setting(ss, m, e) for e in EFFS]
        tot = [x for x in tot if x]
        k = len(tot)
        c, t, n, f, to = (sum(x[i] for x in tot) for i in range(5))
        rows.append(row(m, "%s · avg of %d effort%s" % (label(m), k, "s" if k > 1 else ""), c, t, n, f, to, FSLOT[fam(m)]))
    sec1.append(card("custom:all-avg-%s" % key, "%s: overall average price per token, all %d models" % (name, len(models)), rows,
                     "Every model version recorded, averaged over all its efforts (weighted by tokens). Hollow dot = advertised list price; coloured dot = Ultra usage per 1M tokens where measured."))

# 2. each effort, one chart per family and suite
sec2 = []
for key, ss, name in SUITES:
    for fm in FAMS:
        ms = [m for m in models if fam(m) == fm]
        rows = []
        for i, m in enumerate(ms):
            for e in EFFS:
                x = setting(ss, m, e)
                if x:
                    rows.append(row(m, "%s · %s" % (label(m), e), *x, slot=i))
        sec2.append((key, card("custom:all-%s-%s" % (fm.lower(), key), "%s, %s: price per token at every effort" % (name, fm), rows,
                               "%s: every %s version (%s) at every effort it accepts. Hollow dot = advertised list price; coloured dot = Ultra usage per 1M tokens where measured." % (
                                   name, fm, ", ".join(label(m) for m in ms)))))

# 3. lines by effort per family, with advertised hollow dots
sec3 = []
for fm in FAMS:
    data = []
    ms = [m for m in models if fam(m) == fm]
    for i, m in enumerate(ms):
        for e in EFFS:
            x = setting(["tier1", "tier2"], m, e)
            if not x or not x[1]:
                continue
            c, t, n, f, to = x
            data.append({"x": e, "y": round(c / t * 1e6, 4), "series": label(m), "slot": i, "flag": f > 0 or to > 0,
                         "tip": "%s %s: $%s per 1M output tokens; %d of %d tasks failed" % (label(m), e, ptxt(c / t * 1e6), f, n)})
            if listp(m):
                data.append({"x": e, "y": listp(m), "series": label(m) + " advertised", "slot": i, "hollow": True,
                             "tip": "%s advertised list price: $%s per 1M output tokens" % (label(m), listp(m))})
    data.sort(key=lambda d: EFFS.index(d["x"]))
    prim, _, _ = charts.build_custom({"kind": "multi_line", "unit": "$ per 1M output tokens", "log": True, "x": "x", "y": "y", "series": "series",
                                      "slot": "slot", "hollow": "hollow", "flag": "flag", "tip": "tip"}, {"rows": data})
    tk = "%s versions, both easy suites: price per output token at each effort (lines) against each version's advertised list price (hollow dots). Red square = that setting failed a task or timed out." % fm
    sec3.append(charts.card("custom:all-lines-%s" % fm.lower(), "%s: price per token by effort, every version" % fm, prim, tk, fm, tk, "MEASURED", ""))

# 4. price per task passed, best effort per model, with Ultra usage
sec4 = []
for key, ss, name in SUITES[1:]:
    rows = []
    for m in models:
        cand = [(e, setting(ss, m, e)) for e in EFFS]
        cand = [(e, x) for e, x in cand if x and x[1] and x[2] - x[3] > 0]
        if not cand:
            rows.append({"label": label(m), "value": None, "slot": FSLOT[fam(m)], "flag": True, "text": "no task passed"})
            continue
        e, x = max(cand, key=lambda ex: (ex[1][2] - ex[1][3], -ex[1][0] / (ex[1][2] - ex[1][3])))
        rows.append(row(m, "%s · %s" % (label(m), e), *x, slot=FSLOT[fam(m)], per_task=True))
    sec4.append(card("custom:all-task-%s" % key, "%s: price per task passed at each model's best effort, and Ultra usage" % name, rows,
                     "Best effort = most tasks passed, then cheapest. Price per task passed = the run's cost / tasks passed. Coloured dot = Ultra usage of one passed task, where measured.",
                     unit="$ per task passed (line)", unit2="% of Ultra week (dot)",
                     note=NOTE.replace("Hollow dot = advertised list price per 1M output tokens (Opus 4.5 is deprecated and has none). ", "")))

g = lambda cards, w=640: '<div class="grid3" style="grid-template-columns:repeat(auto-fit,minmax(min(100%%,%dpx),1fr))">%s</div>' % (w, "".join(cards))
h2 = lambda t, s: '<h2 style="margin:28px 0 4px;font-size:21px">%s</h2><p class="sub">%s</p>' % (charts.esc(t), charts.esc(s))
body = (h2("1. Overall average price per token of every model", "All %d model versions recorded (%s), each averaged over every effort it ran." % (len(models), ", ".join(label(m) for m in models)))
        + g(sec1, 760)
        + h2("2. Price per token at every effort, by family", "One chart per family and suite: each version at each effort, with its advertised price (hollow dot) and Ultra usage where measured.")
        + "".join('<h3 style="margin:18px 0 4px;font-size:18px">%s</h3>' % n + g([c for k, c in sec2 if k == key]) for key, _, n in SUITES)
        + h2("3. Price per token by effort, lines per version", "Both easy suites together. Lines = MEASURED; hollow dots = advertised list price.")
        + g(sec3)
        + h2("4. Price per task passed at each model's best effort, with Ultra usage", "Per suite; failed tasks are counted in the cost.")
        + g(sec4, 760))
os.makedirs(OUT, exist_ok=True)
charts.write_out(os.path.join(OUT, "all-models-and-efforts.html"), charts.page("All models and efforts", body,
                 "Every model version and effort recorded in this repo (the two easy suites, 124 runs on %d versions): price per token against the advertised price, price per task passed, and Ultra usage where measured. MEASURED, one run per setting." % len(models)))
print(len(models), "models;", len(sec1) + len(sec2) + len(sec3) + len(sec4), "charts")
