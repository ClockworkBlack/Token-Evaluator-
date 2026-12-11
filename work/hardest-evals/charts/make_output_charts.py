#!/usr/bin/env python3
"""Raw output tokens: how many tokens each model writes (answer and thinking), each model at each effort, drawn with
the token-budget-runner skill's charts.py. Writes ultra-usage/output-tokens.html.

Output tokens = the output_tokens Claude Code recorded (thinking included). Writing cost = output tokens x the
advertised list output price; reading-removed pages show that this is exactly what writing costs. Sources: the
single-task ladder (data/baseline-10x-2026-12-runs.jsonl: ten levels, four modern models, five efforts, 3 runs) and
the easy suites (tests/eval-mass: 14 versions, one call per suite per effort). All MEASURED."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "skill", "token-budget-runner", "scripts"))
import charts  # noqa: E402

OUT = os.path.join(HERE, "ultra-usage")
PM = json.load(open(os.path.join(ROOT, "skill", "token-budget-runner", "scripts", "models.json")))["models"]
CUR = {"haiku": "claude-haiku-5-5", "sonnet": "claude-sonnet-5-5", "opus": "claude-opus-5-5", "fable": "claude-fable-5-2"}
MODERN = list(CUR.values())
FAMS = ["Haiku", "Sonnet", "Opus", "Fable"]
EFFS = ["default", "low", "medium", "high", "xhigh", "max"]
TASKS = {1: "sum", 2: "sort-words", 3: "explain", 4: "definition", 5: "bugfix", 6: "csv-merge", 7: "ledger", 8: "longest-regex", 9: "inventory", 10: "sql-engine"}
fmt = charts.fmt_num
label = lambda m: PM[m]["label"]
fam = lambda m: PM[m]["family"]
lpo = lambda m: PM[m]["price_per_mtok"]["output"]


def money(v):
    import math
    if v >= 0.01:
        return "%.2f" % v
    return ("%%.%df" % (-int(math.floor(math.log10(v))) + 1)) % v


def ptxt(v):
    return ("%.2g" % v) if v < 1 else ("%.3g" % v)


ladder = []
for l in open(os.path.join(HERE, "data", "baseline-10x-2026-12-runs.jsonl")):
    r = json.loads(l)
    ladder.append({"mid": CUR[r["model_asked"]], "effort": r["effort_asked"], "task": r["task"], "level": r["level"], "out": r["output"], "passed": r["passed"]})
easy = []
for s in ("tier1", "tier2"):
    for l in open(os.path.join(ROOT, "tests", "eval-mass", s, "runs.jsonl")):
        r = json.loads(l)
        u = r.get("usage") or {}
        if r["model"] in PM and u.get("output_tokens"):
            easy.append({"mid": r["model"], "effort": r["effort"], "task": s, "out": u["output_tokens"], "passed": r.get("pass") == r.get("total")})


def row(mid, rs, lab, slot, per="per run"):
    n = len(rs)
    o = sum(r["out"] for r in rs) / n
    f = sum(not r["passed"] for r in rs)
    p = lpo(mid)
    return {"label": lab, "value": o, "value2": o * p / 1e6 if p else None, "slot": slot, "flag": f > 0,
            "text": "%s output tokens %s%s" % (fmt(o), per, " (%d/%d failed)" % (f, n) if f else ""),
            "text2": ("$%s to write" % money(o * p / 1e6)) if p else "no list price"}


SPEC = {"kind": "line_dot", "log": True, "label": "label", "value": "value", "value2": "value2", "text": "text", "text2": "text2", "flag": "flag", "slot": "slot"}
U1, U2 = "raw output tokens written (line)", "what writing them costs at the advertised price (dot)"
NOTE = ("MEASURED. Output tokens = what the model wrote, thinking included, as Claude Code recorded it. Writing cost = output tokens x advertised list output price "
        "(exactly what writing costs: see reading-removed.html). Red square = failed runs.")


def card(cid, title, rows, take, note=NOTE):
    prim, _, _ = charts.build_custom(dict(SPEC, unit=U1, unit2=U2), {"rows": rows})
    return charts.card(cid, title, prim, take, title, take, "MEASURED", note)


def lines(cid, title, data, take, unit, xs):
    data.sort(key=lambda d: xs.index(d["x"]))
    prim, _, _ = charts.build_custom({"kind": "multi_line", "unit": unit, "log": True, "x": "x", "y": "y", "series": "series", "slot": "slot", "flag": "flag", "tip": "tip"}, {"rows": data})
    return charts.card(cid, title, prim, take, title, take, "MEASURED", "Red square = a failed run at that point.")


sections = []
for t, nm, what in (("sum", "L1 sum (easiest single task)", "one addition, no tools, one request"),
                    ("sql-engine", "L10 sql-engine (hardest single task)", "write an in-memory SQL engine matching SQLite on 520 hidden queries, file tools, many requests")):
    rs = [r for r in ladder if r["task"] == t]
    avg = [row(m, [r for r in rs if r["mid"] == m], label(m), i) for i, m in enumerate(MODERN)]
    eff = [row(m, [r for r in rs if r["mid"] == m and r["effort"] == e], "%s · %s" % (label(m), e), i)
           for i, m in enumerate(MODERN) for e in EFFS if any(r["mid"] == m and r["effort"] == e for r in rs)]
    data = []
    for i, m in enumerate(MODERN):
        for e in EFFS:
            x = [r for r in rs if r["mid"] == m and r["effort"] == e]
            if x:
                o = sum(r["out"] for r in x) / len(x)
                data.append({"x": e, "y": round(o, 1), "series": label(m), "slot": i, "flag": any(not r["passed"] for r in x),
                             "tip": "%s %s: %s output tokens per run" % (label(m), e, fmt(o))})
    lo = min(a["value"] for a in avg)
    hi = max(a["value"] for a in avg)
    sections.append((nm, what, [
        card("custom:ot-%s-avg" % t, "%s: raw output tokens per run, each model" % nm, avg,
             "All five efforts together (15 runs per model): from %s to %s output tokens a run. The dot is what writing them costs at the advertised price." % (fmt(lo), fmt(hi))),
        lines("custom:ot-%s-line" % t, "%s: raw output tokens by effort" % nm, data,
              "Output tokens per run at each effort, a line per model.", "output tokens per run", [e for e in EFFS if e != "default"]),
        card("custom:ot-%s-eff" % t, "%s: raw output tokens per run at every effort" % nm, eff,
             "Each model at each of the five efforts (3 runs each)."),
    ]))

lv = []
for i, m in enumerate(MODERN):
    for L in range(1, 11):
        x = [r for r in ladder if r["mid"] == m and r["level"] == L]
        if x:
            o = sum(r["out"] for r in x) / len(x)
            lv.append({"x": "L%d" % L, "y": round(o, 1), "series": label(m), "slot": i, "flag": any(not r["passed"] for r in x),
                       "tip": "%s, L%d %s: %s output tokens per run (all efforts)" % (label(m), L, TASKS[L], fmt(o))})
spread = {}
for L in range(1, 11):
    vals = {m: sum(r["out"] for r in ladder if r["mid"] == m and r["level"] == L) / max(1, len([r for r in ladder if r["mid"] == m and r["level"] == L])) for m in MODERN}
    spread[L] = (max(vals.values()) / min(vals.values()), max(vals, key=vals.get))
wide = [L for L in spread if spread[L][0] >= 4]
l1 = [r["out"] for r in ladder if r["level"] == 1]
l10 = [r["out"] for r in ladder if r["level"] == 10]
tk_lv = ("From easiest (L1 sum, %s output tokens a run on average) to hardest (L10 sql-engine, %s), all efforts together: about %dx more. "
         "At most levels the four models write within about 3x of each other; the widest gaps are %s." % (
             fmt(sum(l1) / len(l1)), fmt(sum(l10) / len(l10)), round(sum(l10) / len(l10) / (sum(l1) / len(l1)), -3),
             ", ".join("L%d %s (%s writes %.1fx as much as the lowest)" % (L, TASKS[L], label(spread[L][1]), spread[L][0]) for L in wide)))
lv_card = lines("custom:ot-levels", "Raw output tokens per run across all ten levels", lv, tk_lv,
                "output tokens per run (all efforts)", ["L%d" % L for L in range(1, 11)])
lvl_rows = [row(m, [r for r in ladder if r["mid"] == m and r["level"] == L], "%s · L%d %s" % (label(m), L, TASKS[L]), i)
            for L in range(1, 11) for i, m in enumerate(MODERN)]
lvl_card = card("custom:ot-levels-rows", "Raw output tokens per run at every level, each model", lvl_rows,
                "Every level and model, all efforts together; the dot is the writing cost at the advertised price.")

vers = sorted({r["mid"] for r in easy}, key=lambda m: (FAMS.index(fam(m)), [int(x) for x in PM[m]["revision"].split(".")]))
at_card = card("custom:ot-alltime", "All-time models (easy suites): raw output tokens per suite run", [row(m, [r for r in easy if r["mid"] == m], label(m), FAMS.index(fam(m)), "per suite run") for m in vers],
               "Every version recorded, both easy suites (one call answers a whole suite), all efforts together.")
fam_cards = []
for fm in FAMS:
    vs = [v for v in vers if fam(v) == fm]
    rr = [row(m, [r for r in easy if r["mid"] == m and r["effort"] == e], "%s · %s" % (label(m), e), j, "per suite run")
          for j, m in enumerate(vs) for e in EFFS if any(r["mid"] == m and r["effort"] == e for r in easy)]
    fam_cards.append(card("custom:ot-alltime-%s" % fm.lower(), "%s versions at every effort: raw output tokens per suite run" % fm, rr,
                          "Each %s version at each effort it ran, both easy suites (2 runs per setting: tier 1 and tier 2)." % fm))
    data = []
    for j, m in enumerate(vs):
        for e in EFFS:
            x = [r for r in easy if r["mid"] == m and r["effort"] == e]
            if x:
                o = sum(r["out"] for r in x) / len(x)
                data.append({"x": e, "y": round(o), "series": label(m), "slot": j, "flag": any(not r["passed"] for r in x),
                             "tip": "%s %s: %s output tokens per suite run" % (label(m), e, fmt(o))})
    fam_cards.append(lines("custom:ot-alltime-line-%s" % fm.lower(), "%s versions: raw output tokens by effort" % fm, data,
                           "Output tokens per suite run at each effort, a line per %s version." % fm, "output tokens per suite run", EFFS))

g = lambda cards, w=640: '<div class="grid3" style="grid-template-columns:repeat(auto-fit,minmax(min(100%%,%dpx),1fr))">%s</div>' % (w, "".join(cards))
h2 = lambda t, s: '<h2 style="margin:28px 0 4px;font-size:21px">%s</h2><p class="sub">%s</p>' % (charts.esc(t), charts.esc(s))
body = ""
for k, (nm, what, cs) in enumerate(sections, 1):
    body += h2("%d. %s" % (k, nm), what[0].upper() + what[1:] + ". Four modern models, five efforts, 3 runs each.") + g(cs[:2]) + g(cs[2:], 760)
body += (h2("3. All ten single-task levels", "L1 sum, L2 sort-words, L3 explain, L4 definition, L5 bugfix, L6 csv-merge, L7 ledger, L8 longest-regex, L9 inventory, L10 sql-engine.")
         + g([lv_card], 760) + g([lvl_card], 760)
         + h2("4. All-time models", "The easy suites, the only runs that cover every version.") + g([at_card], 760) + g(fam_cards))
os.makedirs(OUT, exist_ok=True)
charts.write_out(os.path.join(OUT, "output-tokens.html"), charts.page("Raw output tokens", body,
                 "How many tokens each model writes (answer and thinking), each model at each effort, with what writing them costs at the advertised price. MEASURED."))
print("ladder", len(ladder), "easy", len(easy))
