#!/usr/bin/env python3
"""Cost per token per model against two single-task baselines, the easiest and the hardest single task, drawn with
the token-budget-runner skill's charts.py. Writes ultra-usage/baselines.html.

Data: data/baseline-10x-2026-12-runs.jsonl (copied from branch claude/eager-galileo-9g5zpo, commit b8fc529; see
data/README.md): evaluator.py bench, one task per call, Haiku 5.5, Sonnet 5.5, Opus 5.5 and Fable 5.2 at all five
efforts, 3 runs per setting, MEASURED 2026-12-10/11. The ladder's levels were set from model probes on that branch.
  Easiest single task = L1 "sum" (no tools, one request; the model writes a few tokens).
  Hardest single task = L10 "sql-engine" (write a SQL engine matching SQLite on 520 queries; many requests).
All-time models: no older version (Haiku 4.5, Sonnet 4.6 and 5, Opus 4.5 to 5, Fable 5 and 5.1) was ever run on a
single task, only on the easy suites (one call per suite), so the all-time chart lists them as "no single-task run".

Price per output token = cost / output tokens (thinking included). Price per token read and written = cost / raw
tokens (input + cache writes + cache reads + output). Advertised = list output price (models.json), drawn as a hollow
dot on the per-output-token charts. Failed runs count; Ultra %: Sonnet 5.5 and Opus 5.5 a range up to 2x, Fable 5.2 an
upper bound, every other model not measured (a conversion at the measured Ultra rates)."""
import collections, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "skill", "token-budget-runner", "scripts"))
import charts  # noqa: E402

OUT = os.path.join(HERE, "ultra-usage")
PM = json.load(open(os.path.join(ROOT, "skill", "token-budget-runner", "scripts", "models.json")))["models"]
CUR = {"haiku": "claude-haiku-5-5", "sonnet": "claude-sonnet-5-5", "opus": "claude-opus-5-5", "fable": "claude-fable-5-2"}
MODERN = list(CUR.values())
FAMS = ["Haiku", "Sonnet", "Opus", "Fable"]
EFFS = ["low", "medium", "high", "xhigh", "max"]
ULTRA = {"claude-sonnet-5-5": 20.8, "claude-opus-5-5": 25.6, "claude-fable-5-2": 4.85}
EASY, HARD = "sum", "sql-engine"
BASE = {EASY: "easiest: sum (L1)", HARD: "hardest: sql-engine (L10)"}
XL = {EASY: "sum (L1)", HARD: "sql (L10)"}
fmt = charts.fmt_num
label = lambda mid: PM[mid]["label"]
fam = lambda mid: PM[mid]["family"]
listp = lambda mid: PM[mid]["price_per_mtok"]["output"]

runs = [json.loads(l) for l in open(os.path.join(HERE, "data", "baseline-10x-2026-12-runs.jsonl")) if l.strip()]
for r in runs:
    r["mid"] = CUR[r["model_asked"]]
ALLV = sorted({m for m in PM if PM[m].get("status") in ("current", "older", "deprecated")} & set(
    json.loads(l)["model"] for s in ("tier1", "tier2") for l in open(os.path.join(ROOT, "tests", "eval-mass", s, "runs.jsonl")) if l.strip()),
    key=lambda m: (FAMS.index(fam(m)), [int(x) for x in PM[m]["revision"].split(".")]))


SUITE_EFFS = collections.defaultdict(set)
for s_ in ("tier1", "tier2"):
    for l in open(os.path.join(ROOT, "tests", "eval-mass", s_, "runs.jsonl")):
        if l.strip():
            r_ = json.loads(l)
            SUITE_EFFS[r_["model"]].add(r_["effort"])
EFF_ORDER = ["default", "low", "medium", "high", "xhigh", "max"]


def ptxt(v):
    return ("%.2g" % v) if v < 1 else ("%.3g" % v)


def ultra(mid, v):
    if mid not in ULTRA:
        return {"value2": None, "text2": "not measured"}
    x = v / ULTRA[mid]
    if mid == "claude-fable-5-2":
        return {"value2": x, "text2": "up to %s%%" % ptxt(x)}
    return {"value2": x, "low2": x, "high2": 2 * x, "text2": "%s-%s%%" % (ptxt(x), ptxt(2 * x))}


def sel(mid, task, effort=None):
    return [r for r in runs if r["mid"] == mid and r["task"] == task and (effort is None or r["effort_asked"] == effort)]


def agg(rs):
    return {"cost": sum(r["usd"] for r in rs), "out": sum(r["output"] for r in rs), "raw": sum(r["tokens"] for r in rs),
            "n": len(rs), "f": sum(not r["passed"] for r in rs)}


def ftxt(a):
    return " (%d/%d runs failed)" % (a["f"], a["n"]) if a["f"] else ""


def row_out(mid, rs, lab, slot):
    a = agg(rs)
    v = a["cost"] / a["out"] * 1e6
    return dict({"label": lab, "value": v, "slot": slot, "flag": a["f"] > 0, "ref": listp(mid),
                 "text": "$%s per 1M output · list $%s%s" % (ptxt(v), ptxt(listp(mid)), ftxt(a))}, **ultra(mid, v))


def row_raw(mid, rs, lab, slot):
    a = agg(rs)
    v = a["cost"] / a["raw"] * 1e6
    return dict({"label": lab, "value": v, "slot": slot, "flag": a["f"] > 0,
                 "text": "$%s per 1M read+written%s" % (ptxt(v), ftxt(a))}, **ultra(mid, v))


def row_tok(mid, rs, lab, slot):
    a = agg(rs)
    return {"label": lab, "value": a["raw"] / a["n"], "value2": a["out"] / a["n"], "slot": slot, "flag": a["f"] > 0,
            "text": "%s raw per run%s" % (fmt(a["raw"] / a["n"]), ftxt(a)), "text2": "%s out" % fmt(a["out"] / a["n"])}


def row_cost(mid, rs, lab, slot):
    a = agg(rs)
    v = a["cost"] / a["n"]
    return dict({"label": lab, "value": v, "slot": slot, "flag": a["f"] > 0, "text": "$%s per run%s" % (ptxt(v), ftxt(a))}, **ultra(mid, v))


SPEC = {"kind": "line_dot", "log": True, "label": "label", "value": "value", "value2": "value2", "text": "text", "text2": "text2",
        "flag": "flag", "slot": "slot", "low2": "low2", "high2": "high2", "ref": "ref"}


def card(cid, title, rows, take, note, u1, u2):
    prim, _, _ = charts.build_custom(dict(SPEC, unit=u1, unit2=u2), {"rows": rows})
    return charts.card(cid, title, prim, take, title, take, "MEASURED", note)


def rows(fn, by_effort=False):
    out = []
    for i, mid in enumerate(MODERN):
        for t in (EASY, HARD):
            if by_effort:
                for e in EFFS:
                    rs = sel(mid, t, e)
                    if rs:
                        out.append(fn(mid, rs, "%s · %s · %s" % (label(mid), t, e), i))
            else:
                out.append(fn(mid, sel(mid, t), "%s · %s" % (label(mid), BASE[t]), i))
    return out


def slope(metric, cid, title, take, note):
    data = []
    for i, mid in enumerate(MODERN):
        for t in (EASY, HARD):
            a = agg(sel(mid, t))
            v = a["cost"] / (a["out"] if metric == "out" else a["raw"]) * 1e6
            x = XL[t]
            data.append({"x": x, "y": round(v, 4), "series": label(mid), "slot": i, "flag": a["f"] > 0,
                         "tip": "%s on %s: $%s per 1M %s%s" % (label(mid), t, ptxt(v), "output tokens" if metric == "out" else "tokens read and written", ftxt(a))})
            if metric == "out":
                data.append({"x": x, "y": listp(mid), "series": label(mid) + " advertised", "slot": i, "hollow": True,
                             "tip": "%s advertised list price: $%s per 1M output tokens" % (label(mid), listp(mid))})
    prim, _, _ = charts.build_custom({"kind": "multi_line", "unit": "$ per 1M %s" % ("output tokens" if metric == "out" else "tokens read and written"),
                                      "log": True, "x": "x", "y": "y", "series": "series", "slot": "slot", "hollow": "hollow", "flag": "flag", "tip": "tip"}, {"rows": data})
    return charts.card(cid, title, prim, take, title, take, "MEASURED", note)


s_easy, s_hard = agg([r for r in runs if r["task"] == EASY]), agg([r for r in runs if r["task"] == HARD])
INFO = {EASY: ("L1 sum", "the easiest single task: one addition (\"What is A + B? Reply with the number only.\"), no tools, one request; the model writes about %d tokens a run" % round(s_easy["out"] / s_easy["n"]), s_easy),
        HARD: ("L10 sql-engine", "the hardest single task: write an in-memory SQL query engine (joins, grouping, NULL logic, ordering) that gives what SQLite gives on 520 hidden queries, with file tools over many requests; each run reads about %s tokens" % fmt(s_hard["raw"] / s_hard["n"]), s_hard)}
OUT_U, RAW_U = "price per token: $ per 1M output tokens (line)", "price per token: $ per 1M tokens read and written (line)"


def note(t):
    nm, what, a = INFO[t]
    return ("MEASURED: evaluator.py bench, one task per call, 3 runs per model and effort (2026-12-10/11; data/README.md). %s is %s; %d of %d runs passed. "
            "Price per output token = cost / output tokens; $10 per 1M = $0.00001 a token. Hollow dot = advertised list output price. "
            "Ultra %%: Sonnet and Opus a range up to 2x, Fable an upper bound, Haiku not measured. Red square = failed runs." % (nm, what, a["n"] - a["f"], a["n"]))


def rows1(t, fn, by_effort=False):
    out = []
    for i, mid in enumerate(MODERN):
        if by_effort:
            for e in EFFS:
                rs = sel(mid, t, e)
                if rs:
                    out.append(fn(mid, rs, "%s · %s" % (label(mid), e), i))
        else:
            out.append(fn(mid, sel(mid, t), label(mid), i))
    return out


def ratio_txt(t):
    rs = [agg(sel(m, t))["cost"] / agg(sel(m, t))["out"] * 1e6 / listp(m) for m in MODERN]
    return "%s-%s times the advertised price" % (ptxt(min(rs)), ptxt(max(rs)))


def task_section(t):
    nm = INFO[t][0]
    why = {EASY: "With so few tokens written, each output token carries the whole cost of reading the prompt: %s." % ratio_txt(EASY),
           HARD: "Re-reading the growing context on every request keeps each output token at %s." % ratio_txt(HARD)}[t]
    m = [
        card("custom:bl-%s-out" % t, "%s: price per output token, each model" % nm, rows1(t, row_out),
             "All five efforts together. " + why + " Hollow dot = advertised list price; coloured dot = Ultra usage per 1M output tokens.", note(t), OUT_U, "Ultra % per 1M tokens (dot)"),
        card("custom:bl-%s-raw" % t, "%s: price per token read and written, each model" % nm, rows1(t, row_raw),
             "All five efforts together, every token counted (prompt, cache and output). Advertised prices differ by kind of token, so the hollow dot is on the output-token chart.", note(t), RAW_U, "Ultra % per 1M tokens (dot)"),
        card("custom:bl-%s-eff" % t, "%s: price per output token at every effort" % nm, rows1(t, row_out, True),
             "Each model at each of the five efforts (3 runs each). Hollow dot = advertised list price.", note(t), OUT_U, "Ultra % per 1M tokens (dot)"),
        card("custom:bl-%s-tok" % t, "%s: raw tokens per run at every effort" % nm, rows1(t, row_tok, True),
             "Line = raw tokens read and written per run; dot = output tokens.", note(t), "raw tokens per run (line)", "output tokens (dot)"),
        card("custom:bl-%s-cost" % t, "%s: cost of one run at every effort, and Ultra usage" % nm, rows1(t, row_cost, True),
             "What one run cost (failed runs included) and the share of an Ultra week it uses.", note(t), "$ per run (line)", "% of Ultra week per run (dot)"),
    ]
    lines = []
    for metric in ("out", "raw"):
        data = []
        for i, mid in enumerate(MODERN):
            for e in EFFS:
                a = agg(sel(mid, t, e))
                if not a["n"]:
                    continue
                v = a["cost"] / (a["out"] if metric == "out" else a["raw"]) * 1e6
                data.append({"x": e, "y": round(v, 4), "series": label(mid), "slot": i, "flag": a["f"] > 0,
                             "tip": "%s %s on %s: $%s per 1M %s%s" % (label(mid), e, nm, ptxt(v), "output tokens" if metric == "out" else "tokens read and written", ftxt(a))})
                if metric == "out":
                    data.append({"x": e, "y": listp(mid), "series": label(mid) + " advertised", "slot": i, "hollow": True,
                                 "tip": "%s advertised list price: $%s per 1M output tokens" % (label(mid), listp(mid))})
        data.sort(key=lambda d: EFFS.index(d["x"]))
        prim, _, _ = charts.build_custom({"kind": "multi_line", "unit": "$ per 1M %s" % ("output tokens" if metric == "out" else "tokens read and written"), "log": True,
                                          "x": "x", "y": "y", "series": "series", "slot": "slot", "hollow": "hollow", "flag": "flag", "tip": "tip"}, {"rows": data})
        tk = ("%s: price per %s at each effort, a line per model%s. Red square = a failed run at that effort." %
              (nm, "output token" if metric == "out" else "token read and written", "; hollow dots = advertised list price" if metric == "out" else ""))
        lines.append(charts.card("custom:bl-%s-line-%s" % (t, metric), "%s: price per %s by effort" % (nm, "output token" if metric == "out" else "token read and written"),
                                 prim, tk, nm, tk, "MEASURED", note(t)))
    m.insert(3, card("custom:bl-%s-raweff" % t, "%s: price per token read and written at every effort" % nm, rows1(t, row_raw, True),
                     "Each model at each of the five efforts, every token counted.", note(t), RAW_U, "Ultra % per 1M tokens (dot)"))
    m[3:3] = []
    fam_cards = []
    for fm in FAMS:
        vs = [v for v in ALLV if fam(v) == fm]
        rr2 = []
        for j, mid in enumerate(vs):
            effs = EFFS if mid in MODERN else [e for e in EFF_ORDER if e in SUITE_EFFS[mid]]
            for e in effs:
                rs = sel(mid, t, e) if mid in MODERN else []
                rr2.append(row_out(mid, rs, "%s · %s" % (label(mid), e), j) if rs else
                           {"label": "%s · %s" % (label(mid), e), "value": None, "slot": j, "text": "no single-task run recorded"})
        fam_cards.append(card("custom:bl-%s-all-%s" % (t, fm.lower()), "%s, every %s version at every effort: price per output token" % (nm, fm), rr2,
                              "All %s versions recorded, at every effort each accepts. Only %s has a single-task run; the older versions have suite runs only." % (fm, label([v for v in vs if v in MODERN][0])),
                              note(t), OUT_U, "Ultra % per 1M tokens (dot)"))
    rr = []
    for mid in ALLV:
        rs = sel(mid, t) if mid in MODERN else []
        rr.append(row_out(mid, rs, label(mid), FAMS.index(fam(mid))) if rs else
                  {"label": label(mid), "value": None, "slot": FAMS.index(fam(mid)), "text": "no single-task run recorded (suite runs only)"})
    a = card("custom:bl-%s-all" % t, "%s, all-time models: price per output token" % nm, rr,
             "All %d versions recorded. Only the four modern models were run on this single task; the older versions have suite runs only, so they have no %s figure yet." % (len(ALLV), nm),
             note(t) + " Advertised list price for older versions: Haiku 4.5 $5, Sonnet 4.6 $15, Sonnet 5 $10, Opus 4.6 to 5 $25, Fable 5 and 5.1 $50 (Opus 4.5 deprecated, none).",
             OUT_U, "Ultra % per 1M tokens (dot)")
    return m, a, lines, fam_cards


g = lambda cards, w=640: '<div class="grid3" style="grid-template-columns:repeat(auto-fit,minmax(min(100%%,%dpx),1fr))">%s</div>' % (w, "".join(cards))
h2 = lambda t, s: '<h2 style="margin:28px 0 4px;font-size:21px">%s</h2><p class="sub">%s</p>' % (charts.esc(t), charts.esc(s))
h3 = lambda t: '<h3 style="margin:18px 0 4px;font-size:18px">%s</h3>' % charts.esc(t)
body = ""
for n_, t in enumerate((EASY, HARD), 1):
    m, a, lines, fam_cards = task_section(t)
    nm, what, ag = INFO[t]
    body += (h2("%d. %s task: %s" % (n_, "Easiest" if t == EASY else "Hardest", nm), "%s. %d of %d runs passed." % (what[0].upper() + what[1:], ag["n"] - ag["f"], ag["n"]))
             + h3("Modern models (Haiku 5.5, Sonnet 5.5, Opus 5.5, Fable 5.2): all efforts together") + g(m[:2])
             + h3("Modern models at each effort (low, medium, high, xhigh, max)") + g(lines) + g(m[2:4]) + g(m[4:])
             + h3("All-time models (all %d versions recorded): all efforts together" % len(ALLV)) + g([a], 760)
             + h3("All-time models at every effort each version accepts") + g(fam_cards))
os.makedirs(OUT, exist_ok=True)
charts.write_out(os.path.join(OUT, "baselines.html"), charts.page("Easiest and hardest single-task baselines", body,
                 "Separate charts for the easiest single task (L1 sum) and the hardest single task (L10 sql-engine): cost per token of each model against the advertised price, tokens, cost per run and Ultra usage, for the modern models and every version recorded. MEASURED."))
print("modern", len(MODERN), "all-time", len(ALLV), "| sum", s_easy, "| sql", s_hard)
