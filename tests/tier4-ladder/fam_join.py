"""JOIN: stock position from a long warehouse event log (exact aggregation over a long record with join rules).

Levels (event lines, SKUs, warehouses): (30,6,2) (60,8,3) (110,12,3) (200,16,4) (360,24,4) (650,32,5) (1200,48,5)
(2000,64,6); beyond that the line count grows x1.7 per level (64 SKUs, 6 warehouses).
The prompt gives a SKU table (case size, reorder level), the warehouses, a UTC cutoff and the log. Event lines are
`E0412 2026-11-03T14:22:10+02:00 RECV K-117 NORTH 40` with RECV / SHIP / MOVE / COUNT / VOID; a quantity is units, or
cases when followed by `c`. Events take effect in order of their real instant (ties by file order), only events strictly
before the cutoff count (VOID lines too), on hand may go negative. Question: which SKUs end with a total on hand (all
warehouses) strictly below their reorder level. Answer: a comma separated list of SKUs, any order.

Planting: the log is generated first; reorder levels are then chosen per SKU (within NEAR units of its true total for
every planted SKU) so that each modelled mistake flips at least one SKU, which the generator asserts on the final answer:
VOIDs ignored; cases read as units; file order instead of instant order (a late-written RECV before a COUNT is planted);
cutoff judged on the local clock text (one event just before the cutoff on a positive offset and one at or just after it
on a negative offset are planted); MOVE applied to the source only and to the destination only (both asserted);
COUNT added instead of set. All of them from level 3; below that VOID, cases and at least one more. 20 to 45% of SKUs are
in the answer, at least a third end within NEAR units of their reorder level, the answer is never empty.

In the head: convert every timestamp to UTC (offsets include +05:30), sort hundreds to thousands of events by instant,
drop voided and late events, expand cases with a per-SKU table lookup, keep a running balance per SKU and warehouse
(COUNT resets one cell, MOVE touches two), then sum per SKU and compare with the table. One slip on a near SKU changes
the answer.

Two-way key: the generator's totals from its own event structures against _read_prompt(), a separate parser of the
RENDERED prompt text (its own date arithmetic and its own stable sort) that applies the rules as written; selfcheck also
re-derives every planted mistake through that parser.
"""
import datetime
import re

from rng import R, EPOCH

NAME = "join"
TITLE = "Stock position from a warehouse event log"
SKILL = "exact aggregation over a long record with join rules"
ANSWER_KIND = "line"

_SIZES = {1: (30, 6, 2), 2: (60, 8, 3), 3: (110, 12, 3), 4: (200, 16, 4), 5: (360, 24, 4), 6: (650, 32, 5),
          7: (1200, 48, 5), 8: (2000, 64, 6)}
NEAR = 5  # "within a few units" of the reorder level
_WH_NAMES = ["NORTH", "SOUTH", "EAST", "WEST", "HARBOR", "RIVER", "CENTRAL", "VALLEY"]
_POS_OFF = [60, 120, 180, 330, 480, 540]   # minutes east of UTC
_NEG_OFF = [-480, -420, -300, -240, -180]
_ZERO_OFF = [0]
_CASES = [4, 6, 8, 10, 12, 20, 24, 25]
_MISTAKES = [("void", "VOID lines ignored"), ("cases", "cases read as units"),
             ("order", "file order instead of instant order"), ("cutoff", "cutoff judged on the local clock text"),
             ("move_from", "MOVE applied to the source only"), ("move_to", "MOVE applied to the destination only"),
             ("count_add", "COUNT added instead of set")]
_EPOCH0 = datetime.datetime(1970, 1, 1)


def knobs(level):
    level = max(1, int(level))
    if level in _SIZES:
        lines, skus, whs = _SIZES[level]
    else:
        lines, skus, whs = int(round(_SIZES[8][0] * 1.7 ** (level - 8))), _SIZES[8][1], _SIZES[8][2]
    return {"lines": lines, "skus": skus, "warehouses": whs, "all_mistakes": level >= 3}


def _fmt_off(m):
    return "%s%02d:%02d" % ("+" if m >= 0 else "-", abs(m) // 60, abs(m) % 60)


def _stamp(utc, off):
    """Local clock text with its offset for a UTC instant (seconds since 1970) and an offset in minutes."""
    return (_EPOCH0 + datetime.timedelta(seconds=utc + off * 60)).strftime("%Y-%m-%dT%H:%M:%S") + _fmt_off(off)


def _qtext(e):
    return "%dc" % e["q"] if e["c"] else str(e["q"])


# ---------------------------------------------------------------- log generation
def _build(level, r):
    """One candidate log: (events in file order, cutoff, skus, case sizes, warehouses), or None to retry."""
    kn = knobs(level)
    n_lines, n_sku, n_wh = kn["lines"], kn["skus"], kn["warehouses"]
    skus = sorted("K-%03d" % x for x in r.sample(range(100, 1000), n_sku))
    case = dict((s, r.choice(_CASES)) for s in skus)
    whs = r.sample(_WH_NAMES, n_wh)
    offs = [r.choice(_POS_OFF), r.choice(_NEG_OFF)]
    rest = [o for o in _POS_OFF + _NEG_OFF + _ZERO_OFF if o not in offs]
    offs += r.sample(rest, n_wh - 2)
    r.shuffle(offs)
    off = dict(zip(whs, offs))
    start = int((datetime.datetime(2026, 10, 1) - _EPOCH0).total_seconds()) + r.below(50) * 86400 + r.below(86400)
    span = 86400 * (2 + n_lines // 120)
    cutoff = start + span * r.between(84, 91) // 100
    cutoff -= cutoff % 900

    n_void = max(2, n_lines // 20)
    n_order = 1 if n_lines < 200 else 2
    n_tie = 1 if level >= 3 else 0
    n_base = n_lines - n_void - n_order - n_tie - 2

    sim = {}
    events = []
    for i, t in enumerate(sorted(start + r.below(span) for _ in range(n_base))):
        s, w = r.choice(skus), r.choice(whs)
        st = sim.get((s, w), 0)
        roll = r.below(100)
        e = {"s": s, "w": w, "w2": None, "c": False, "utc": t, "seq": i, "prot": False,
             "rep": t + (r.between(60, 6 * 3600) if r.below(100) < 15 else 0)}
        if st < 15 or roll < 32:
            e["k"] = "RECV"
            if r.chance(35, 100):
                e["q"], e["c"] = r.between(1, 6), True
            else:
                e["q"] = r.between(5, 80)
            sim[(s, w)] = st + e["q"] * (case[s] if e["c"] else 1)
        elif roll < 66 or n_wh < 2 or roll >= 90:
            e["k"] = "SHIP"
            if st >= case[s] and r.chance(25, 100):
                e["q"], e["c"] = r.between(1, min(4, st // case[s])), True
            else:
                e["q"] = r.between(1, min(40, st))
            sim[(s, w)] = st - e["q"] * (case[s] if e["c"] else 1)
        elif roll < 80:
            e["k"] = "MOVE"
            e["w2"] = r.choice([x for x in whs if x != w])
            if st >= 2 * case[s] and r.chance(20, 100):
                e["q"], e["c"] = r.between(1, st // (2 * case[s])), True
            else:
                e["q"] = r.between(1, max(1, st // 2))
            u = e["q"] * (case[s] if e["c"] else 1)
            sim[(s, w)] = st - u
            sim[(s, e["w2"])] = sim.get((s, e["w2"]), 0) + u
        else:
            e["k"] = "COUNT"
            q = max(0, st + r.between(-4, 3))
            if st >= case[s] and r.chance(15, 100):
                e["q"], e["c"] = st // case[s], True
                q = e["q"] * case[s]
            else:
                e["q"] = q
            sim[(s, w)] = q
        events.append(e)

    # plant: a RECV written to the file after a COUNT on the same cell, although it happened before that COUNT
    counts = [e for e in events if e["k"] == "COUNT" and start + 4 * 3600 < e["utc"] < cutoff - 2 * 3600]
    if len(counts) < n_order + n_tie:
        return None
    picks = r.sample(counts, n_order + n_tie)
    if len(set((c["s"], c["w"]) for c in picks)) < len(picks):
        return None
    for j, c in enumerate(picks[:n_order]):
        c["prot"] = True
        t = c["utc"] - r.between(600, 3 * 3600)
        events.append({"k": "RECV", "s": c["s"], "w": c["w"], "w2": None, "q": r.between(6, 40), "c": False,
                       "utc": t, "rep": c["rep"] + r.between(30, 3 * 3600), "seq": c["seq"] + 0.25, "prot": True})
    # plant: a MOVE into a counted cell at exactly the COUNT's instant (written in the source's offset); file order decides
    for c in picks[n_order:]:
        c["prot"] = True
        w2 = r.choice([x for x in whs if x != c["w"]])
        events.append({"k": "MOVE", "s": c["s"], "w": w2, "w2": c["w"], "q": r.between(3, 20), "c": False,
                       "utc": c["utc"], "rep": c["rep"], "seq": c["seq"] + (0.5 if r.chance(1, 2) else -0.5),
                       "prot": True})
    # plant: one event just before the cutoff on a positive offset, one at or just after it on a negative offset
    wp = r.choice([w for w in whs if off[w] > 0])
    wn = r.choice([w for w in whs if off[w] < 0])
    tp = cutoff - r.between(1, off[wp] * 60)
    tn = cutoff + r.between(0, -off[wn] * 60 - 1)
    for j, (w, t, k) in enumerate(((wp, tp, "RECV"), (wn, tn, r.choice(["RECV", "SHIP"])))):
        events.append({"k": k, "s": r.choice(skus), "w": w, "w2": None, "q": r.between(5, 40), "c": False,
                       "utc": t, "rep": t, "seq": n_base + 10 + j, "prot": True})
    # VOIDs, each written after the event it names
    cands = [e for e in events if not e["prot"]]
    for j, tg in enumerate(r.sample(cands, n_void)):
        t = tg["rep"] + r.between(60, 12 * 3600)
        events.append({"k": "VOID", "tgt": tg, "w": tg["w"], "utc": t, "rep": t, "seq": n_base + 100 + j,
                       "prot": True})

    events.sort(key=lambda e: (e["rep"], e["seq"]))
    nid = r.between(100, 900)
    for e in events:
        e["off"] = off[e["w"]]
        e["id"] = nid
        nid += 1 + (r.between(1, 3) if r.below(4) == 0 else 0)
    width = max(4, len(str(nid)))
    for e in events:
        e["name"] = "E%0*d" % (width, e["id"])
    assert len(events) == n_lines
    return {"events": events, "cutoff": cutoff, "skus": skus, "case": case, "whs": whs, "off": off}


def _totals(log, mistake=None):
    """Totals per SKU from the generator's structures, with at most one modelled mistake applied."""
    cutoff, case = log["cutoff"], log["case"]
    if mistake == "cutoff":
        counts = lambda e: e["utc"] + e["off"] * 60 < cutoff  # noqa: E731
    else:
        counts = lambda e: e["utc"] < cutoff  # noqa: E731
    voided = set()
    if mistake != "void":
        voided = set(e["tgt"]["id"] for e in log["events"] if e["k"] == "VOID" and counts(e))
    live = [(e["utc"], i, e) for i, e in enumerate(log["events"])
            if e["k"] != "VOID" and e["id"] not in voided and counts(e)]
    if mistake != "order":
        live.sort(key=lambda t: (t[0], t[1]))
    oh = {}
    for _, _, e in live:
        u = e["q"] * (case[e["s"]] if e["c"] and mistake != "cases" else 1)
        a, b = (e["s"], e["w"]), (e["s"], e["w2"])
        if e["k"] == "RECV":
            oh[a] = oh.get(a, 0) + u
        elif e["k"] == "SHIP":
            oh[a] = oh.get(a, 0) - u
        elif e["k"] == "COUNT":
            oh[a] = oh.get(a, 0) + u if mistake == "count_add" else u
        else:
            if mistake != "move_to":
                oh[a] = oh.get(a, 0) - u
            if mistake != "move_from":
                oh[b] = oh.get(b, 0) + u
    return dict((s, sum(oh.get((s, w), 0) for w in log["whs"])) for s in log["skus"])


def _below(totals, reorder):
    return sorted(s for s in totals if totals[s] < reorder[s])


# ---------------------------------------------------------------- reorder levels
def _reorder(r, skus, T, M, required, optional):
    """Reorder levels such that every required mistake (and as many optional ones as fit) flips some SKU."""
    n = len(skus)
    lo, hi = (n * 20 + 99) // 100, n * 45 // 100
    asg = {}  # sku -> [direction, low, high]: the reorder level L must satisfy low < L <= high

    def plant(k):
        cands = [s for s in skus if M[k][s] != T[s]]
        n_in = sum(1 for v in asg.values() if v[0] == "in")
        shared, free = [], []
        for s in cands:
            d = "in" if M[k][s] > T[s] else "out"
            if s in asg:
                if asg[s][0] == d:
                    shared.append(s)
            elif (d == "out" and T[s] >= 1) or (d == "in" and n_in < hi and M[k][s] >= 1):
                free.append(s)
        if shared and (not free or r.chance(1, 2)):
            s = r.choice(shared)
        elif free:
            s = r.choice(free)
            asg[s] = ["in", T[s], M[k][s]] if M[k][s] > T[s] else ["out", M[k][s], T[s]]
            return True
        else:
            return False
        if asg[s][0] == "in":
            asg[s][2] = min(asg[s][2], M[k][s])
        else:
            asg[s][1] = max(asg[s][1], M[k][s])
        return True

    planted = []
    for k in required:
        if not plant(k):
            return None
        planted.append(k)
    for k in optional:
        if plant(k):
            planted.append(k)
    L = {}
    for s in sorted(asg):
        d, a, b = asg[s]
        if d == "in":
            low, high = max(T[s] + 1, 1, a + 1), min(T[s] + NEAR, b)
        else:
            low, high = max(a + 1, 1, T[s] - NEAR), T[s]
        if low > high:
            return None
        L[s] = r.between(low, high)
    n_in = sum(1 for s in L if T[s] < L[s])
    free = [s for s in skus if s not in L]
    if n_in > hi or n_in + len(free) < lo:
        return None
    want = r.between(max(lo, n_in), min(hi, n_in + len(free)))
    ins = set(r.sample(free, want - n_in))
    need_near = max(0, (n + 2) // 3 - len(L))
    near = set(r.sample(free, max(need_near, r.between(len(free) // 3, len(free) * 2 // 3))))
    for s in free:
        t = T[s]
        if s in ins:
            L[s] = max(1, t + (r.between(1, NEAR) if s in near else r.between(NEAR + 1, NEAR + 6 + abs(t) // 3)))
        else:
            if t < 1:
                return None
            if s in near or t - NEAR - 1 < 1:
                L[s] = t - r.between(0, min(NEAR, t - 1))
            else:
                L[s] = t - r.between(NEAR + 1, max(NEAR + 1, min(t - 1, NEAR + 6 + t // 3)))
    return L, planted


# ---------------------------------------------------------------- prompt
def _render(log, reorder):
    ev, whs = log["events"], log["whs"]
    out = ["A warehouse system logs stock events for %d SKUs in %d warehouses (%s). Work out the stock position at a "
           "cutoff time." % (len(log["skus"]), len(whs), ", ".join(whs)),
           "",
           "SKU table (case size = units in one case; reorder level in units):",
           "",
           "```",
           "SKU    case_size  reorder_level"]
    for s in log["skus"]:
        out.append("%-6s %9d  %13d" % (s, log["case"][s], reorder[s]))
    out += ["```",
            "",
            "Every warehouse holds 0 units of every SKU before the first event.",
            "",
            "Each log line is `<id> <timestamp> <type> <fields>`. A timestamp is a local clock time followed by its "
            "offset from UTC (ISO 8601): `2025-01-31T23:40:00+05:30` is 2025-01-31T18:10:00 UTC and "
            "`2025-01-31T23:40:00-05:00` is 2025-02-01T04:40:00 UTC. Event types:",
            "",
            "- `RECV sku wh qty`: warehouse wh receives qty of the SKU (its on hand goes up by qty).",
            "- `SHIP sku wh qty`: warehouse wh ships qty of the SKU (its on hand goes down by qty).",
            "- `MOVE sku from to qty`: qty of the SKU moves from warehouse `from` to warehouse `to` (on hand at `from` "
            "goes down by qty and on hand at `to` goes up by qty).",
            "- `COUNT sku wh qty`: a stock count; on hand of the SKU at wh becomes exactly qty at that instant, "
            "whatever it was before.",
            "- `VOID id`: the event with that id never happened; leave it out completely. A VOID always names an "
            "earlier line, and never another VOID.",
            "",
            "`qty` is a number of units, or a number of cases when it ends in `c`: `3c` means 3 times the SKU's case "
            "size, in units.",
            "",
            "Rules:",
            "1. Events take effect in the order of their real instant (convert each timestamp to UTC), not in file "
            "order. Events at the same instant take effect in file order (top to bottom).",
            "2. Only events whose instant is strictly before the cutoff count; all other lines are ignored. This "
            "applies to VOID lines too: a VOID at or after the cutoff cancels nothing.",
            "3. On hand may go negative; use the numbers as they are.",
            "",
            "Cutoff: %s (UTC)" % _stamp(log["cutoff"], 0),
            "",
            "Question: which SKUs have a total on hand, summed over all warehouses, that is strictly below their "
            "reorder level at the cutoff? At least one SKU does.",
            "",
            "Event log (%d lines, in file order):" % len(ev),
            "",
            "```"]
    for e in ev:
        if e["k"] == "VOID":
            body = "VOID %s" % e["tgt"]["name"]
        elif e["k"] == "MOVE":
            body = "MOVE %s %s %s %s" % (e["s"], e["w"], e["w2"], _qtext(e))
        else:
            body = "%s %s %s %s" % (e["k"], e["s"], e["w"], _qtext(e))
        out.append("%s %s %s" % (e["name"], _stamp(e["utc"], e["off"]), body))
    out += ["```",
            "",
            "Finish with one line that lists those SKUs separated by commas, in any order, for example: "
            "`ANSWER: K-012, K-034`"]
    return "\n".join(out) + "\n"


def _instance(level, seed):
    root = R("tier4", EPOCH, NAME, level, seed)
    kn = knobs(level)
    keys = [k for k, _ in _MISTAKES]
    for attempt in range(500):
        r = root.child("try", attempt)
        log = _build(level, r)
        if log is None:
            continue
        T = _totals(log)
        if min(T.values()) < 1:
            continue
        M = dict((k, _totals(log, k)) for k in keys)
        rr = root.child("reorder", attempt)
        if kn["all_mistakes"]:
            required, optional = keys, []
        else:
            rest = rr.shuffle([k for k in keys if k not in ("void", "cases")])
            required, optional = ["void", "cases", rest[0]], rest[1:]
        got = _reorder(rr, log["skus"], T, M, required, optional)
        if got is None:
            continue
        reorder, planted = got
        answer = _below(T, reorder)
        flips = dict((k, _below(M[k], reorder)) for k in keys)
        n = len(log["skus"])
        # planted mistakes MUST change the answer
        for k in required:
            assert flips[k] != answer, "join: mistake %s does not change the answer" % k
        assert n * 20 <= len(answer) * 100 <= n * 45 and answer, "join: answer size out of range"
        assert sum(1 for s in log["skus"] if abs(T[s] - reorder[s]) <= NEAR) * 3 >= n, "join: too few near SKUs"
        if flips["void"] == flips["cases"]:
            continue
        drop_r = root.child("drop", attempt)
        opts = [s for s in answer if [x for x in answer if x != s] not in (flips["void"], flips["cases"])]
        drop = drop_r.choice(opts or answer)
        changed = [k for k in keys if flips[k] != answer]
        return log, T, reorder, answer, flips, drop, changed, attempt
    raise RuntimeError("join: no instance for level %s seed %s" % (level, seed))


def generate(level, seed):
    log, T, reorder, answer, flips, drop, changed, attempt = _instance(level, seed)
    prompt = _render(log, reorder)
    key = {"skus": list(log["skus"]), "answer": answer,
           "wrong": [["VOID lines ignored", ", ".join(flips["void"])],
                     ["cases read as units", ", ".join(flips["cases"])],
                     ["one SKU missing", ", ".join(s for s in answer if s != drop)]]}
    near = sum(1 for s in log["skus"] if abs(T[s] - reorder[s]) <= NEAR)
    meta = dict(knobs(level), chars=len(prompt), answer_size=len(answer), near=near, mistakes_changing=changed,
                voids=sum(1 for e in log["events"] if e["k"] == "VOID"),
                after_cutoff=sum(1 for e in log["events"] if e["utc"] >= log["cutoff"]), attempt=attempt)
    return {"prompt": prompt, "key": key, "meta": meta}


# ---------------------------------------------------------------- grading
_SKU_RE = re.compile(r"K\s*-?\s*(\d{1,4})", re.I)


def _parse_answer(text):
    """Set of SKU names, or an error string."""
    t = str(text)
    found = ["K-%03d" % int(m.group(1)) for m in _SKU_RE.finditer(t)]
    rest = _SKU_RE.sub(" ", t)
    rest = re.sub(r"(?i)\band\b", " ", rest)
    if re.search(r"[^\s,;\[\]()'\"`.]", rest):
        return "the answer line must hold only SKU names separated by commas"
    if not found:
        return "no SKU named"
    return set(found)


def check(key, answer):
    try:
        got = _parse_answer(answer)
        if isinstance(got, str):
            return False, got
        if not got <= set(key["skus"]):
            return False, "names a SKU that is not in the table"
        ok = got == set(key["answer"])
        return ok, ("ok" if ok else "wrong set of SKUs (%d named)" % len(got))
    except Exception as e:  # never raise
        return False, "unreadable answer (%s)" % type(e).__name__


def reference(key):
    return ", ".join(key["answer"])


def wrong(key):
    return [(lab, ans) for lab, ans in key["wrong"]]


# ---------------------------------------------------------------- second way: the rendered text, the rules as written
def _days(y, m, d):
    """Days since 1970-01-01 of a proleptic Gregorian date (civil-from-days inverse, no datetime)."""
    y -= 1 if m <= 2 else 0
    era = (y if y >= 0 else y - 399) // 400
    yoe = y - era * 400
    doy = (153 * (m - 3 if m > 2 else m + 9) + 2) // 5 + d - 1
    return era * 146097 + yoe * 365 + yoe // 4 - yoe // 100 + doy - 719468


_TS = r"(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)([+-])(\d\d):(\d\d)"


def _clock(g):
    """(UTC seconds, local clock seconds) from the nine regex groups of a timestamp."""
    y, mo, d, h, mi, se = (int(x) for x in g[:6])
    local = _days(y, mo, d) * 86400 + h * 3600 + mi * 60 + se
    sign = 1 if g[6] == "+" else -1
    return local - sign * (int(g[7]) * 3600 + int(g[8]) * 60), local


def _read_prompt(text, mistake=None):
    """Totals per SKU and the answer, from the prompt text alone. `mistake` re-applies one modelled slip."""
    table = dict((m.group(1), (int(m.group(2)), int(m.group(3))))
                 for m in re.finditer(r"^(K-\d{3}) +(\d+) +(-?\d+)$", text, re.M))
    whs = re.search(r"in \d+ warehouses \(([A-Z, ]+)\)", text).group(1).split(", ")
    cut = _clock(re.search(r"^Cutoff: " + _TS + r" \(UTC\)$", text, re.M).groups())[0]
    block = re.search(r"^Event log \(.*?\n```\n(.*?)\n```\n", text, re.M | re.S).group(1)
    rows = []
    for line in block.split("\n"):
        m = re.match(r"^(E\d+) " + _TS + r" (RECV|SHIP|MOVE|COUNT|VOID) (.+)$", line)
        utc, local = _clock(m.groups()[1:10])
        rows.append((m.group(1), utc, local, m.group(11), m.group(12).split(" ")))
    when = (lambda row: row[2]) if mistake == "cutoff" else (lambda row: row[1])
    kept = [row for row in rows if when(row) < cut]
    gone = [] if mistake == "void" else [row[4][0] for row in kept if row[3] == "VOID"]
    kept = [row for row in kept if row[3] != "VOID" and row[0] not in gone]
    if mistake != "order":
        kept = sorted(kept, key=lambda row: row[1])  # stable: ties stay in file order
    stock = dict((s, dict((w, 0) for w in whs)) for s in table)
    for _, _, _, kind, f in kept:
        q = f[-1]
        units = int(q[:-1]) * (1 if mistake == "cases" else table[f[0]][0]) if q.endswith("c") else int(q)
        cell = stock[f[0]]
        if kind == "RECV":
            cell[f[1]] += units
        elif kind == "SHIP":
            cell[f[1]] -= units
        elif kind == "COUNT":
            cell[f[1]] = cell[f[1]] + units if mistake == "count_add" else units
        elif kind == "MOVE":
            if mistake != "move_to":
                cell[f[1]] -= units
            if mistake != "move_from":
                cell[f[2]] += units
    totals = dict((s, sum(stock[s].values())) for s in table)
    return totals, sorted(s for s in table if totals[s] < table[s][1]), len(rows)


def selfcheck(levels=(1, 2, 3, 4), seeds=(1, 2)):
    fails = []
    for level in levels:
        for seed in seeds:
            tag = "%s L%s s%s" % (NAME, level, seed)
            try:
                a, b = generate(level, seed), generate(level, seed)
                log, T, reorder, answer, flips, drop, changed, _ = _instance(level, seed)
            except Exception as e:
                fails.append(tag + ": generate failed (%s: %s)" % (type(e).__name__, e))
                continue
            if a != b:
                fails.append(tag + ": not deterministic")
            p, key = a["prompt"], a["key"]
            totals, ans2, n_rows = _read_prompt(p)
            if totals != T:
                fails.append(tag + ": totals from the rendered text disagree with the generator")
            if ans2 != key["answer"]:
                fails.append(tag + ": answer from the rendered text disagrees with the key")
            if n_rows != knobs(level)["lines"]:
                fails.append(tag + ": %d log lines, expected %d" % (n_rows, knobs(level)["lines"]))
            need = [k for k, _ in _MISTAKES] if level >= 3 else ["void", "cases"]
            moved = [k for k, _ in _MISTAKES if _read_prompt(p, k)[1] != ans2]
            for k in need:
                if k not in moved:
                    fails.append(tag + ": mistake %s does not change the answer (rendered text)" % k)
            if len(moved) < 3:
                fails.append(tag + ": fewer than three mistakes change the answer")
            for k, lab in _MISTAKES[:2]:
                wa = _parse_answer(dict(key["wrong"])[lab])
                if _read_prompt(p, k)[1] != (sorted(wa) if isinstance(wa, set) else []):
                    fails.append(tag + ": wrong answer '%s' disagrees with the rendered text" % lab)
            n = len(key["skus"])
            if not (key["answer"] and n * 20 <= len(key["answer"]) * 100 <= n * 45):
                fails.append(tag + ": answer size %d of %d SKUs" % (len(key["answer"]), n))
            if a["meta"]["near"] * 3 < n:
                fails.append(tag + ": fewer than a third of SKUs near their reorder level")
            if min(reorder.values()) < 1:
                fails.append(tag + ": reorder level below 1")
            ref = reference(key)
            if not check(key, ref)[0]:
                fails.append(tag + ": reference rejected")
            forms = [ref.lower(), ";".join(reversed(key["answer"])), "`%s`" % ref, "[%s]" % ref.replace(" ", ""),
                     " ".join(s.replace("-", "") for s in key["answer"]), "  ,  ".join(key["answer"]) + "."]
            for f in forms:
                if not check(key, f)[0]:
                    fails.append(tag + ": harmless form rejected: %r" % f)
            ws = wrong(key)
            if len(ws) < 3:
                fails.append(tag + ": fewer than 3 wrong answers")
            extra = [s for s in key["skus"] if s not in key["answer"]][0]
            for lab, ans in ws + [("superset", ref + ", " + extra), ("empty", ""), ("none", "none"),
                                  ("words", ref + " (maybe)"), ("unknown", ref + ", K-001")]:
                if check(key, ans)[0]:
                    fails.append(tag + ": wrong answer accepted (%s)" % lab)
            for junk in (None, 12, "ANSWER:", "x" * 100000, ["K-1"]):
                ok, det = check(key, junk)
                if ok:
                    fails.append(tag + ": junk accepted")
            for lab, ans in [("ref", ref)] + ws:
                for s in key["answer"]:
                    if check(key, ans)[1].find(s) >= 0:
                        fails.append(tag + ": check detail reveals a SKU")
            if ref in p:
                fails.append(tag + ": the answer occurs in the prompt")
            if any(ord(ch) > 126 or (ord(ch) < 32 and ch != "\n") for ch in p):
                fails.append(tag + ": prompt is not plain ASCII")
            if any(line != line.rstrip() for line in p.split("\n")):
                fails.append(tag + ": trailing spaces in the prompt")
            last = p.rstrip("\n").split("\n")[-1]
            if not last.startswith("Finish with one line") or "ANSWER: K-012, K-034" not in last:
                fails.append(tag + ": prompt does not end with the answer format line")
            if "K-012" in key["skus"] or "K-034" in key["skus"]:
                fails.append(tag + ": example SKU exists in the table")
    return fails


if __name__ == "__main__":
    f = selfcheck()
    print("selfcheck %s: %s" % (NAME, "OK" if not f else "; ".join(f)))
    raise SystemExit(1 if f else 0)
