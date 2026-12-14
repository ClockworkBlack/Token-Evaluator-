#!/usr/bin/env python3
"""Raw tokens spent per task by each model at each effort, drawn with the token-budget-runner skill's charts.py
(line_dot, multi_line). Writes ultra-usage/tokens-per-task.html.

Raw tokens = every token a call read and wrote: input + cache writes + cache reads + output (as in RESULTS.md).
Output tokens = what the model wrote, thinking included. All MEASURED from the call records; timed-out calls
recorded no tokens and are shown as "timed out".

Tasks:
- the nine shared hard tasks (one family and level each; every model and effort that attempted that exact task,
  shared run and chain calls together), as tokens per attempt;
- the ten hard-ladder families across their levels (difficulty), tokens per attempt by level;
- the two easy suites, every model version at every effort (one call answers the whole suite);
- the tools suite (24 subtasks, one run answers all of them; older records whose tokens cover only the last loop
  are marked)."""
import collections, csv, glob, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "skill", "token-budget-runner", "scripts"))
import charts  # noqa: E402

P = os.path.join(ROOT, "work", "hardest-evals", "probes")
OUT = os.path.join(HERE, "ultra-usage")
PM = json.load(open(os.path.join(ROOT, "skill", "token-budget-runner", "scripts", "models.json")))["models"]
MODELS = ["haiku", "sonnet", "opus", "fable"]
NAME = {"haiku": "Haiku 5.5", "sonnet": "Sonnet 5.5", "opus": "Opus 5.5", "fable": "Fable 5.2"}
SLOT = {"haiku": 0, "sonnet": 1, "opus": 2, "fable": 3}
EFFS = ["default", "low", "medium", "high", "xhigh", "max"]
SET_ORDER = [(m, e) for m in MODELS for e in EFFS]
KEYS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
raw = lambda u: sum((u.get(k) or 0) for k in KEYS)
fmt = charts.fmt_num

# ---- ladder calls with raw and output tokens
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
        if not u.get("output_tokens"):
            continue
        key = (m.group(1), m.group(2), tid, round(c.get("cost_usd") or 0, 6), u["output_tokens"])
        if key in seen:
            continue
        seen.add(key)
        calls.append({"model": m.group(1), "effort": m.group(2), "family": c["family"].upper(), "level": int(c["level"]),
                      "raw": raw(u), "out": u["output_tokens"], "passed": sc >= 1})
attempts = json.load(open(os.path.join(HERE, "page_data.json")))["attempts"]
tries, fails, touts = collections.Counter(), collections.Counter(), collections.Counter()
for a in attempts:
    mm = re.match(r"([A-Z]+) L(\d+)$", a["task"])
    if mm:
        k = (mm.group(1), int(mm.group(2)), a["model"], a["effort"])
        tries[k] += 1
        fails[k] += 0 if a["passed"] else 1
        touts[k] += a["kind"] == "timeout"
tok = collections.defaultdict(lambda: [0, 0, 0])
for c in calls:
    t = tok[(c["family"], c["level"], c["model"], c["effort"])]
    t[0] += c["raw"]; t[1] += c["out"]; t[2] += 1

SPEC = {"kind": "line_dot", "log": True, "label": "label", "value": "value", "value2": "value2", "text": "text", "text2": "text2", "flag": "flag", "slot": "slot"}
U1, U2 = "raw tokens: read + written (line)", "output tokens written (dot)"
NOTE = ("MEASURED. Raw tokens = input + cache writes + cache reads + output; output = what the model wrote, thinking included. "
        "Red square = failed attempts (count beside). Timed-out calls recorded no tokens.")


def row(lab, slot, r, o, n_priced, n, f, to, per_attempt=True, extra="", per="per attempt", what="failed"):
    if not n_priced:
        return {"label": lab, "value": None, "slot": slot, "flag": f > 0, "text": ("timed out: no tokens recorded" if to else "no tokens recorded") + extra}
    rr, oo = (r / n_priced, o / n_priced) if per_attempt else (r, o)
    fl = []
    if f:
        fl.append("%d/%d %s" % (f, n, what))
    if to:
        fl.append("%d timed out" % to)
    return {"label": lab, "value": rr, "value2": oo, "slot": slot, "flag": f > 0,
            "text": "%s raw%s%s" % (fmt(rr), " " + per if per_attempt else "", (" (%s)" % ", ".join(fl)) if fl else "") + extra,
            "text2": "%s out" % fmt(oo)}


def card(cid, title, rows, take, note=NOTE, badge="MEASURED"):
    prim, _, _ = charts.build_custom(dict(SPEC, unit=U1, unit2=U2), {"rows": rows})
    return charts.card(cid, title, prim, take, title, take, badge, note)


# ---- 1. the nine shared hard tasks
shared = []
srows = list(csv.DictReader(open(os.path.join(P, "shared", "tokens.csv"), encoding="utf-8")))
tasks = []
for r in srows:
    t = (r["family"], int(r["level"]))
    if t not in tasks:
        tasks.append(t)
for fam, lvl in tasks:
    rows = []
    for m, e in SET_ORDER:
        k = (fam, lvl, m, e)
        if k not in tries:
            continue
        r_, o_, np_ = tok.get(k, (0, 0, 0))
        rows.append(row("%s · %s" % (NAME[m], e), SLOT[m], r_, o_, np_, tries[k], fails[k], touts[k]))
    for m in MODELS:
        if not any((fam, lvl, m, e) in tries for e in EFFS):
            rows.append({"label": NAME[m] + " · not run", "value": None, "slot": SLOT[m], "text": "not run on this task" + (" (Fable usage limit)" if m == "fable" else "")})
    rows.sort(key=lambda x: MODELS.index([m for m in MODELS if x["label"].startswith(NAME[m])][0]))
    shared.append(card("custom:raw-%s-%d" % (fam.lower(), lvl), "%s L%d: raw tokens per attempt, each model at each effort" % (fam, lvl), rows,
                       "%s level %d, the same task for every model: tokens one attempt used, averaged over that setting's attempts (failed ones included). Line = raw tokens read and written; dot = output tokens written." % (fam, lvl)))

# ---- 2. each ladder family by level
fams = ["TRACE", "COUNT", "SLIDE", "ORDER", "LOGIC", "JOIN", "SPEC", "INDUCE", "UNLOCK", "GAME"]
by_level = []
for fam in fams:
    data = []
    for m, e in SET_ORDER:
        for (f_, L, mm, ee), (r_, o_, np_) in tok.items():
            if (f_, mm, ee) == (fam, m, e) and np_:
                k = (f_, L, mm, ee)
                data.append({"x": "L%d" % L, "y": round(r_ / np_), "series": "%s %s" % (NAME[m].split()[0], e), "slot": SLOT[m], "dash": e == "max",
                             "flag": fails[k] > 0, "tip": "%s %s, %s L%d: %s raw tokens per attempt (%s output); %d of %d attempts passed" % (
                                 NAME[m], e, fam, L, fmt(r_ / np_), fmt(o_ / np_), tries[k] - fails[k], tries[k])})
    data.sort(key=lambda d: int(d["x"][1:]))
    prim, _, _ = charts.build_custom({"kind": "multi_line", "unit": "raw tokens per attempt", "log": True, "x": "x", "y": "y", "series": "series",
                                      "slot": "slot", "dash": "dash", "flag": "flag", "tip": "tip"}, {"rows": data})
    tk = "%s across its difficulty levels: raw tokens one attempt used, a line per model and effort (max dashed). Red square = an attempt at that level failed. Timed-out attempts recorded no tokens and have no point." % fam
    by_level.append(charts.card("custom:raw-lv-%s" % fam.lower(), "%s: raw tokens per attempt by level, each model and effort" % fam, prim, tk, fam, tk, "MEASURED", ""))

# ---- 3. easy suites, every version recorded
easy = collections.defaultdict(list)
for suite in ("tier1", "tier2"):
    for l in open(os.path.join(ROOT, "tests", "eval-mass", suite, "runs.jsonl")):
        if l.strip():
            r = json.loads(l)
            if r["model"] in PM:
                r["total"] = r.get("total") or {"tier1": 6, "tier2": 5}[suite]
                easy[suite].append(r)
FAMS = ["Haiku", "Sonnet", "Opus", "Fable"]
vers = sorted({r["model"] for rs in easy.values() for r in rs}, key=lambda m: (FAMS.index(PM[m]["family"]), [int(x) for x in PM[m]["revision"].split(".")]))
easy_cards = []
for suite, nm in (("tier1", "Easy tier 1 (6 tasks)"), ("tier2", "Easy tier 2 (5 tasks)")):
    for fm in FAMS:
        rows = []
        for i, m in enumerate([v for v in vers if PM[v]["family"] == fm]):
            for e in EFFS:
                for r in [r for r in easy[suite] if r["model"] == m and r["effort"] == e]:
                    u = r.get("usage") or {}
                    f = r["total"] - (r.get("pass") or 0)
                    rows.append(row("%s · %s" % (PM[m]["label"], e), i, raw(u), u.get("output_tokens") or 0, 1 if u.get("output_tokens") else 0,
                                    r["total"], f, 0 if u.get("output_tokens") else 1, per_attempt=False))
        easy_cards.append(card("custom:raw-%s-%s" % (suite, fm.lower()), "%s, %s: raw tokens for the suite, each version at each effort" % (nm, fm), rows,
                               "%s: one call answers every task, so this is the whole suite's tokens; divide by %d for a per-task average. Line = raw tokens read and written; dot = output tokens written." % (
                                   nm, 6 if suite == "tier1" else 5)))

# ---- 4. tools suite
truns = [json.loads(l) for f in glob.glob(P + "/p3-tools-*/runs.jsonl") for l in open(f) if l.strip()]
rows = []
for m, e in SET_ORDER:
    mine = [r for r in truns if r["model"].split("-")[1] == m and r["effort"] == e]
    if not mine:
        continue
    good = [r for r in mine if "result_events" in r]
    n = sum(r["total"] for r in mine)
    f = n - sum(r["pass"] for r in mine)
    if not good:
        rows.append({"label": "%s · %s" % (NAME[m], e), "value": None, "slot": SLOT[m], "text": "older record: tokens cover the last loop only"})
        continue
    rows.append(row("%s · %s" % (NAME[m], e), SLOT[m], sum(raw(r["usage"]) for r in good), sum(r["usage"]["output_tokens"] for r in good),
                    len(good), n, f, 0, per="per run", what="subtasks failed"))
tools_card = card("custom:raw-tools", "Tools suite (24 subtasks): raw tokens per run, each model at each effort", rows,
                  "One run answers all 24 subtasks with file tools; raw tokens are mostly cache reads of the growing conversation. Output tokens in tool logs are undercounted (thinking is not in them), so read the line, not the dot.",
                  NOTE + " Haiku low and Sonnet medium are older records whose tokens cover only the last loop.")

# ---- 5. summary: average raw tokens per task by effort (easy suites, the four current models), and per shared task
summ = []
cur = {"claude-haiku-5-5": "haiku", "claude-sonnet-5-5": "sonnet", "claude-opus-5-5": "opus", "claude-fable-5-2": "fable"}
for mid, m in cur.items():
    for e in EFFS:
        rs = [r for s in ("tier1", "tier2") for r in easy[s] if r["model"] == mid and r["effort"] == e and (r.get("usage") or {}).get("output_tokens")]
        if rs:
            n = sum(r["total"] for r in rs)
            f = n - sum(r.get("pass") or 0 for r in rs)
            v = sum(raw(r["usage"]) for r in rs) / n
            summ.append({"x": e, "y": round(v), "series": NAME[m], "slot": SLOT[m], "flag": f > 0,
                         "tip": "%s %s: %s raw tokens per easy task (%s output); %d of %d tasks failed" % (NAME[m], e, fmt(v), fmt(sum(r["usage"]["output_tokens"] for r in rs) / n), f, n)})
prim, _, _ = charts.build_custom({"kind": "multi_line", "unit": "raw tokens per task", "log": True, "x": "x", "y": "y", "series": "series", "slot": "slot", "flag": "flag", "tip": "tip"}, {"rows": summ})
tk = "Easy suites (11 tasks), the four current models: average raw tokens per task at each effort (the suite's tokens / its tasks). Red square = that effort failed a task."
sum_easy = charts.card("custom:raw-summary-easy", "Average raw tokens per task by effort, easy tasks", prim, tk, "summary easy", tk, "MEASURED", "")
hrows = []
for m, e in SET_ORDER:
    ks = [(f_, l_, m, e) for f_, l_ in tasks if (f_, l_, m, e) in tok]
    kt = [(f_, l_, m, e) for f_, l_ in tasks if (f_, l_, m, e) in tries]
    if not kt:
        continue
    n = sum(tries[k] for k in kt)
    fl = sum(fails[k] for k in kt)
    to = sum(touts[k] for k in kt)
    if not ks:
        hrows.append(row("%s · %s" % (NAME[m], e), SLOT[m], 0, 0, 0, n, fl, to))
        continue
    r_ = sum(tok[k][0] / tok[k][2] for k in ks) / len(ks)
    o_ = sum(tok[k][1] / tok[k][2] for k in ks) / len(ks)
    hrows.append(row("%s · %s" % (NAME[m], e), SLOT[m], r_, o_, 1, n, fl, to, per="per attempt", extra=" · %d of 9 tasks" % len(ks)))
for m in MODELS:
    if not any(r["label"].startswith(NAME[m]) for r in hrows):
        hrows.append({"label": NAME[m] + " · not run", "value": None, "slot": SLOT[m], "text": "not run"})
sum_hard = card("custom:raw-summary-hard", "Average raw tokens per task by effort, hard tasks", hrows,
                "The nine shared hard tasks: raw tokens per attempt at each effort each model ran (each task's per-attempt average, then the mean over the tasks it has tokens for). Ladder tasks ran two efforts per model; Fable 5.2 ran only UNLOCK L3 here (usage limit). Line = raw tokens; dot = output tokens.")

g = lambda cards, w=640: '<div class="grid3" style="grid-template-columns:repeat(auto-fit,minmax(min(100%%,%dpx),1fr))">%s</div>' % (w, "".join(cards))
h2 = lambda t, s: '<h2 style="margin:28px 0 4px;font-size:21px">%s</h2><p class="sub">%s</p>' % (charts.esc(t), charts.esc(s))
body = (h2("1. Overall: average raw tokens per task by effort", "Two summaries: the easy suites and the nine shared hard tasks, a line per model across its efforts.")
        + g([sum_easy, sum_hard])
        + h2("2. One chart per hard task: raw tokens per attempt, each model at each effort", "The nine shared hard tasks (the same task and level for every model). Line = raw tokens read and written; dot = output tokens written.")
        + g(shared)
        + h2("3. One chart per easy suite and family: every version at every effort", "Tokens for the whole suite (one call answers every task).")
        + g(easy_cards)
        + h2("4. Tools suite", "One run answers all 24 subtasks.")
        + g([tools_card], 760)
        + h2("5. Each hard-ladder task across its difficulty levels", "Raw tokens per attempt by level, a line per model and effort.")
        + g(by_level))
os.makedirs(OUT, exist_ok=True)
charts.write_out(os.path.join(OUT, "tokens-per-task.html"), charts.page("Tokens per task", body,
                 "Raw number of tokens spent per task by each model at each effort, with the output tokens written. MEASURED from the repo's call records."))
print(len(shared), len(by_level), len(easy_cards), "charts +3;", len(calls), "calls")
