#!/usr/bin/env python3
"""Remove the cost of reading (input, cache writes, cache reads) from the price per output token, drawn with the
token-budget-runner skill's charts.py. Writes ultra-usage/reading-removed.html.

Every run records its tokens by kind. Priced at list rates (models.json; cache writes at the 1-hour rate), those
tokens rebuild the recorded cost exactly (median ratio 1.000 on every source below; MEASURED check printed on the
page). So each run's cost splits into
  reading = input x input price + cache writes x 1-hour write price + cache reads x read price, and
  writing = the rest (= output tokens x output price),
and the price per output token with reading removed = writing / output tokens.
Sources: the single-task ladder (data/baseline-10x-2026-12-runs.jsonl, ten levels, four modern models, five efforts,
3 runs) and the easy suites (tests/eval-mass, 14 versions). Left out: the tools suite (its token logs are undercounted,
so they do not rebuild its cost) and Opus 4.5 (no list prices)."""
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
EFFS = ["default", "low", "medium", "high", "xhigh", "max"]
fmt = charts.fmt_num
label = lambda mid: PM[mid]["label"]
fam = lambda mid: PM[mid]["family"]
price = lambda mid: PM[mid]["price_per_mtok"]


def ptxt(v):
    return ("%.2g" % v) if v < 1 else ("%.3g" % v)


def rec(mid, effort, task, cost, i, cw, cr, o, passed):
    p = price(mid)
    if p["input"] is None:
        return None
    read = (i * p["input"] + cw * p["cache_write_1h"] + cr * p["cache_read"]) / 1e6
    return {"mid": mid, "effort": effort, "task": task, "cost": cost, "read": read, "rebuilt": read + o * p["output"] / 1e6,
            "out": o, "raw": i + cw + cr + o, "passed": passed}


ladder = []
for l in open(os.path.join(HERE, "data", "baseline-10x-2026-12-runs.jsonl")):
    r = json.loads(l)
    x = rec(CUR[r["model_asked"]], r["effort_asked"], r["task"], r["usd"], r["input"], r["cache_write"], r["cache_read"], r["output"], r["passed"])
    x["level"] = r["level"]
    ladder.append(x)
easy, no_price = [], set()
for s in ("tier1", "tier2"):
    for l in open(os.path.join(ROOT, "tests", "eval-mass", s, "runs.jsonl")):
        r = json.loads(l)
        u = r.get("usage") or {}
        if r["model"] not in PM or r.get("cost_usd") is None or not u.get("output_tokens"):
            continue
        x = rec(r["model"], r["effort"], s, r["cost_usd"], u.get("input_tokens") or 0, u.get("cache_creation_input_tokens") or 0,
                u.get("cache_read_input_tokens") or 0, u["output_tokens"], r.get("pass") == r.get("total"))
        if x is None:
            no_price.add(r["model"])
            continue
        easy.append(x)


def agg(rs):
    c, rd, o = sum(r["cost"] for r in rs), sum(r["read"] for r in rs), sum(r["out"] for r in rs)
    return {"cost": c, "read": rd, "write": c - rd, "out": o, "n": len(rs), "f": sum(not r["passed"] for r in rs),
            "ratio": c / sum(r["rebuilt"] for r in rs)}


def row(mid, rs, lab, slot, unit_n="runs"):
    a = agg(rs)
    w = a["write"] / a["out"] * 1e6
    full = a["cost"] / a["out"] * 1e6
    share = 100 * a["read"] / a["cost"]
    return {"label": lab, "value": w, "value2": share, "slot": slot, "flag": a["f"] > 0, "ref": price(mid)["output"],
            "text": "$%s per 1M output, reading removed · list $%s (was $%s)%s" % (ptxt(w), ptxt(price(mid)["output"]), ptxt(full),
                                                                                    " (%d/%d %s failed)" % (a["f"], a["n"], unit_n) if a["f"] else ""),
            "text2": "%s%% reading" % ("%.1f" % share if share < 99.95 else "99.9+")}


SPEC = {"kind": "line_dot", "log": True, "label": "label", "value": "value", "value2": "value2", "text": "text", "text2": "text2", "flag": "flag", "slot": "slot", "ref": "ref"}
U1, U2 = "price per output token with reading removed: $ per 1M (line)", "share of the cost spent reading (dot)"
NOTE = ("MEASURED. Reading = input + cache writes (1-hour rate) + cache reads, priced at list rates; writing = the rest of the recorded cost. "
        "Price with reading removed = writing / output tokens; \"was\" = the price with reading included, as on the other pages. Hollow dot = advertised list output price. Red square = failed runs.")


def card(cid, title, rows, take, note=NOTE, u1=U1, u2=U2, spec=SPEC):
    prim, _, _ = charts.build_custom(dict(spec, unit=u1, unit2=u2), {"rows": rows})
    return charts.card(cid, title, prim, take, title, take, "MEASURED", note)


def split_bar(cid, title, rs_by_label, take):
    data = []
    for lab, rs in rs_by_label:
        a = agg(rs)
        data.append({"x": lab, "series": "reading (input + cache)", "y": round(a["read"] / a["n"], 6)})
        data.append({"x": lab, "series": "writing (output)", "y": round(a["write"] / a["n"], 6)})
    prim, _, _ = charts.build_custom({"kind": "stacked_bar", "unit": "$", "x": "x", "y": "y", "series": "series"}, {"rows": data})
    return charts.card(cid, title, prim, take, title, take, "MEASURED", "Average cost of one run, split into what reading and writing cost at list rates.")


# ---- check: list prices rebuild the recorded cost
chk = []
for name, rs in (("single-task ladder", ladder), ("easy suites", easy)):
    for mid in sorted({r["mid"] for r in rs}, key=lambda m: (FAMS.index(fam(m)), PM[m]["revision"])):
        mine = [r["cost"] / r["rebuilt"] for r in rs if r["mid"] == mid]
        med = sorted(mine)[len(mine) // 2]
        chk.append({"label": "%s · %s" % (label(mid), name), "value": med, "slot": FAMS.index(fam(mid)),
                    "text": "%.3f median (%.3f-%.3f, %d runs)" % (med, min(mine), max(mine), len(mine)), "value2": None, "text2": ""})
check_card = card("custom:rr-check", "Check: list prices rebuild the recorded cost", chk,
                  "Recorded cost divided by the cost rebuilt from the token counts at list prices: 1.000 for every model and source, so the split below is exact.",
                  NOTE, "recorded cost / list-price rebuild (line)", "", dict(SPEC, log=False))

# ---- easiest and hardest single task, separately
sections = []
for t, nm, what in (("sum", "L1 sum (easiest single task)", "one addition, no tools, one request"),
                    ("sql-engine", "L10 sql-engine (hardest single task)", "write an in-memory SQL engine matching SQLite on 520 hidden queries, file tools, many requests")):
    rs = [r for r in ladder if r["task"] == t]
    a = agg(rs)
    avg_rows = [row(mid, [r for r in rs if r["mid"] == mid], label(mid), i) for i, mid in enumerate(MODERN)]
    eff_rows = [row(mid, [r for r in rs if r["mid"] == mid and r["effort"] == e], "%s · %s" % (label(mid), e), i)
                for i, mid in enumerate(MODERN) for e in EFFS if any(r["mid"] == mid and r["effort"] == e for r in rs)]
    gap = [agg([r for r in rs if r["mid"] == m])["write"] / agg([r for r in rs if r["mid"] == m])["out"] * 1e6 / price(m)["output"] - 1 for m in MODERN]
    cs = [card("custom:rr-%s-avg" % t, "%s: price per output token with reading removed, each model" % nm, avg_rows,
               "%s (%s). With reading removed every model is within %+.0f%% to %+.0f%% of its advertised price; reading was %.1f%% of the whole cost." % (nm.split(" (")[0], what, 100 * min(gap), 100 * max(gap), 100 * a["read"] / a["cost"])),
          split_bar("custom:rr-%s-split" % t, "%s: cost of one run, reading vs writing" % nm, [(label(m), [r for r in rs if r["mid"] == m]) for m in MODERN],
                    "What one run cost at list rates, split into reading the prompt and context, and writing the answer."),
          card("custom:rr-%s-eff" % t, "%s: price per output token with reading removed, at every effort" % nm, eff_rows,
               "Each model at each of the five efforts (3 runs each). The dot is the share of the cost spent reading.")]
    sections.append((nm, what, cs))

# ---- all ten levels: reading share and reading-removed price by difficulty
lv = []
lp = []
for i, mid in enumerate(MODERN):
    for L in range(1, 11):
        rs = [r for r in ladder if r["mid"] == mid and r["level"] == L]
        if not rs:
            continue
        a = agg(rs)
        task = rs[0]["task"]
        lv.append({"x": "L%d" % L, "y": round(100 * a["read"] / a["cost"], 2), "series": label(mid), "slot": i, "flag": a["f"] > 0,
                   "tip": "%s, L%d %s: %.1f%% of the cost was reading" % (label(mid), L, task, 100 * a["read"] / a["cost"])})
        for series, v, hollow in (("%s, reading removed" % label(mid), a["write"] / a["out"] * 1e6, False), ("%s advertised" % label(mid), price(mid)["output"], True)):
            lp.append({"x": "L%d" % L, "y": round(v, 4), "series": series, "slot": i, "hollow": hollow, "flag": a["f"] > 0 and not hollow,
                       "tip": "%s, L%d %s: $%s per 1M output tokens%s" % (label(mid), L, task, ptxt(v), "" if hollow else " with reading removed (was $%s)" % ptxt(a["cost"] / a["out"] * 1e6))})
ML = {"kind": "multi_line", "log": False, "x": "x", "y": "y", "series": "series", "slot": "slot", "hollow": "hollow", "flag": "flag", "tip": "tip"}
prim, _, _ = charts.build_custom(dict(ML, unit="% of the cost spent reading"), {"rows": lv})
tk = ("The reading share follows the task, not the model: almost all of the cost on L1 sum and L2 sort-words (a few tokens written), from about a third to over three quarters on the tool tasks "
      "that re-read their context (L4 definition, L5 bugfix, L6 csv-merge, L8 longest-regex, L10 sql-engine), and small where the model writes a long answer in one request (L3 explain, L7 ledger, L9 inventory).")
lv_card = charts.card("custom:rr-levels-share", "Share of the cost spent reading, by difficulty level", prim, tk, "levels share", tk, "MEASURED",
                      "L1 sum, L2 sort-words, L3 explain, L4 definition, L5 bugfix, L6 csv-merge, L7 ledger, L8 longest-regex, L9 inventory, L10 sql-engine. Red square = failed runs.")
prim, _, _ = charts.build_custom(dict(ML, unit="$ per 1M output tokens, reading removed", log=True), {"rows": lp})
allgap = [a_["write"] / a_["out"] * 1e6 / price(m)["output"] - 1 for m in MODERN for L in range(1, 11) for a_ in [agg([r for r in ladder if r["mid"] == m and r["level"] == L])]]
tk = ("With reading removed, the price per output token is flat at the advertised price on every level, for every model (within %+.0f%% to %+.0f%%): "
      "difficulty changes how much is read, not what writing costs." % (100 * min(allgap), 100 * max(allgap)))
lp_card = charts.card("custom:rr-levels-price", "Price per output token with reading removed, by difficulty level", prim, tk, "levels price", tk, "MEASURED",
                      "Lines = MEASURED price with reading removed; hollow dots = advertised list price (they overlap).")

# ---- all-time models on the easy suites
vers = sorted({r["mid"] for r in easy}, key=lambda m: (FAMS.index(fam(m)), [int(x) for x in PM[m]["revision"].split(".")]))
at_rows = [row(mid, [r for r in easy if r["mid"] == mid], label(mid), FAMS.index(fam(mid)), "suites") for mid in vers]
at_rows += [{"label": label(m), "value": None, "slot": FAMS.index(fam(m)), "text": "no list prices (deprecated): cannot split"} for m in sorted(no_price)]
at_card = card("custom:rr-alltime", "All-time models (easy suites): price per output token with reading removed", at_rows,
               "Every version recorded, both easy suites, all efforts together. With reading removed each version is within %+.1f%% to %+.1f%% of its own advertised price." % tuple(
                   100 * f(agg([r for r in easy if r["mid"] == m])["write"] / agg([r for r in easy if r["mid"] == m])["out"] * 1e6 / price(m)["output"] - 1 for m in vers) for f in (min, max)))
fam_cards = []
for fm in FAMS:
    vs = [v for v in vers if fam(v) == fm]
    rr = [row(mid, [r for r in easy if r["mid"] == mid and r["effort"] == e], "%s · %s" % (label(mid), e), j, "suites")
          for j, mid in enumerate(vs) for e in EFFS if any(r["mid"] == mid and r["effort"] == e for r in easy)]
    fam_cards.append(card("custom:rr-alltime-%s" % fm.lower(), "%s versions at every effort: price per output token with reading removed" % fm, rr,
                          "Each %s version at each effort it ran, both easy suites." % fm))

g = lambda cards, w=640: '<div class="grid3" style="grid-template-columns:repeat(auto-fit,minmax(min(100%%,%dpx),1fr))">%s</div>' % (w, "".join(cards))
h2 = lambda t, s: '<h2 style="margin:28px 0 4px;font-size:21px">%s</h2><p class="sub">%s</p>' % (charts.esc(t), charts.esc(s))
body = (h2("How reading is removed", "Each run's cost is split by token kind at list prices. The check shows that list prices rebuild every recorded cost exactly, so nothing is estimated: what is left after reading is exactly the writing.")
        + g([check_card], 760))
for k, (nm, what, cs) in enumerate(sections, 1):
    body += h2("%d. %s" % (k, nm), "%s. Four modern models, five efforts, 3 runs each." % what[0].upper() + what[1:] + ".") + g(cs[:2]) + g(cs[2:], 760)
body += (h2("3. All ten single-task levels", "From easiest (L1) to hardest (L10), the four modern models.") + g([lv_card, lp_card])
         + h2("4. All-time models", "The easy suites are the only runs that cover every version (Opus 4.5 has no list prices, so it cannot be split).") + g([at_card], 760) + g(fam_cards))
os.makedirs(OUT, exist_ok=True)
charts.write_out(os.path.join(OUT, "reading-removed.html"), charts.page("Price per token with reading removed", body,
                 "The price per output token after removing what re-reading the prompt and context cost (input and cache tokens at list prices), against the advertised price. MEASURED."))
print("ladder", len(ladder), "easy", len(easy), "no price", sorted(no_price))
