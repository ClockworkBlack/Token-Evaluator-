"""Independent solver for the tier4 `join` family (warehouse stock ledger).

Written only from the prompt text printed by `ladder.py show` / `ladder.py tasks`.
It parses the SKU table, the cutoff and the event log, then applies the rules
exactly as the prompt states them:

- every timestamp is converted to UTC; events take effect in order of that
  instant, ties broken by file order;
- only lines whose instant is strictly before the cutoff count (VOID lines too);
- a counted VOID removes the named event entirely, wherever it sits in time;
- qty ending in `c` is cases (times the SKU's case size);
- RECV adds, SHIP subtracts, MOVE subtracts at `from` and adds at `to`,
  COUNT sets the on-hand of that SKU at that warehouse;
- answer: SKUs whose total on hand over all warehouses is strictly below the
  reorder level.

Stdlib only, Python 3.8 syntax, deterministic, prints nothing at import.
"""

import re
from datetime import datetime, timedelta, timezone

_TS = re.compile(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:([+-])(\d{2}):(\d{2})|Z)$")


def _utc(ts):
    m = _TS.match(ts.strip())
    if not m:
        raise ValueError("bad timestamp %r" % ts)
    y, mo, d, h, mi, s = (int(m.group(i)) for i in range(1, 7))
    local = datetime(y, mo, d, h, mi, s, tzinfo=timezone.utc)
    if m.group(7):
        off = timedelta(hours=int(m.group(8)), minutes=int(m.group(9)))
        if m.group(7) == "+":
            local -= off
        else:
            local += off
    return local


def _parse(prompt):
    lines = prompt.split("\n")
    skus = {}
    cutoff = None
    events = []  # (file_index, id, instant, type, fields)
    in_table = False
    in_log = False
    for ln in lines:
        s = ln.strip()
        if s.startswith("SKU") and "case_size" in s and "reorder_level" in s:
            in_table = True
            continue
        if in_table:
            if s.startswith("```"):
                if skus:
                    in_table = False
                continue
            parts = s.split()
            if len(parts) == 3:
                skus[parts[0]] = (int(parts[1]), int(parts[2]))
            continue
        if s.startswith("Cutoff:"):
            cutoff = _utc(s[len("Cutoff:"):].split()[0])
            continue
        if s.startswith("Event log"):
            in_log = True
            continue
        if in_log:
            if s.startswith("```"):
                if events:
                    in_log = False
                continue
            if not s:
                continue
            parts = s.split()
            events.append((len(events), parts[0], _utc(parts[1]), parts[2].upper(), parts[3:]))
    if not skus or cutoff is None or not events:
        raise ValueError("could not parse prompt")
    return skus, cutoff, events


def _qty(skus, sku, q):
    q = q.strip()
    if q.lower().endswith("c"):
        return int(q[:-1]) * skus[sku][0]
    return int(q)


def compute(prompt):
    skus, cutoff, events = _parse(prompt)
    counted = [e for e in events if e[2] < cutoff]
    voided = set()
    for e in counted:
        if e[3] == "VOID":
            voided.add(e[4][0])
    live = [e for e in counted if e[3] != "VOID" and e[1] not in voided]
    live.sort(key=lambda e: (e[2], e[0]))
    onhand = {}
    for _, _eid, _t, typ, f in live:
        if typ == "RECV":
            k = (f[0], f[1])
            onhand[k] = onhand.get(k, 0) + _qty(skus, f[0], f[2])
        elif typ == "SHIP":
            k = (f[0], f[1])
            onhand[k] = onhand.get(k, 0) - _qty(skus, f[0], f[2])
        elif typ == "MOVE":
            q = _qty(skus, f[0], f[3])
            a, b = (f[0], f[1]), (f[0], f[2])
            onhand[a] = onhand.get(a, 0) - q
            onhand[b] = onhand.get(b, 0) + q
        elif typ == "COUNT":
            onhand[(f[0], f[1])] = _qty(skus, f[0], f[2])
        else:
            raise ValueError("unknown event type %r" % typ)
    totals = {}
    for (sku, _wh), v in onhand.items():
        totals[sku] = totals.get(sku, 0) + v
    below = [s for s in sorted(skus) if totals.get(s, 0) < skus[s][1]]
    return below, totals


def solve(prompt_text):
    below, totals = compute(prompt_text)
    return ("Total on hand per SKU at the cutoff, compared with its reorder level.\n"
            "SKUs strictly below: %d\n\nANSWER: %s\n" % (len(below), ", ".join(below)))
