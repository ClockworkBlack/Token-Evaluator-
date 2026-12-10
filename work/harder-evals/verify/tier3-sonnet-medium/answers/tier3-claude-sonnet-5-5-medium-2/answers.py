# ---------------- A1: invoice package ----------------
def fix_to_cents(text):
    import re
    import sys
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)
    if not isinstance(text, str):
        raise ValueError("not a money amount")
    t = text.strip()
    m = re.fullmatch(r"(-?)([0-9]+)(?:\.([0-9]{1,2}))?", t)
    if not m:
        raise ValueError("not a money amount: %r" % text)
    sign, whole, frac = m.group(1), m.group(2), m.group(3) or ""
    v = int(whole + frac.ljust(2, "0"))
    return -v if sign else v


def fix_round_half_away(x):
    from decimal import Decimal
    if not isinstance(x, Decimal):
        x = Decimal(x)
    n, d = abs(x).as_integer_ratio()
    q, r = divmod(n, d)
    if 2 * r >= d:
        q += 1
    return -q if x < 0 else q


def fix_rate_for(category):
    if not isinstance(category, str):
        raise ValueError("unknown category: %r" % (category,))
    key = category.strip().lower()
    try:
        return RATES[key]
    except KeyError:
        raise ValueError("unknown category: %s" % category)


def fix_line_tax(cents, rate_pct):
    from decimal import Decimal, localcontext
    c = Decimal(cents)
    r = Decimal(rate_pct)
    with localcontext() as ctx:
        ctx.prec = len(c.as_tuple().digits) + len(r.as_tuple().digits) + 30
        x = c * r / 100
    return money.round_half_away(x)


def fix_discounted_net(cents, discount_pct):
    from decimal import Decimal, localcontext
    if cents < 0:
        return cents
    c = Decimal(cents)
    d = Decimal(discount_pct)
    with localcontext() as ctx:
        ctx.prec = len(c.as_tuple().digits) + len(d.as_tuple().digits) + 30
        x = c * (100 - d) / 100
    return money.round_half_away(x)


def fix_total(lines, discount_pct=0):
    s = 0
    for cents, rate_pct in lines:
        net = discounted_net(cents, discount_pct)
        s += net + tax.line_tax(net, rate_pct)
    return s


def fix_round_total(cents, step):
    if isinstance(step, bool) or not isinstance(step, int) or step <= 0:
        raise ValueError("step must be a positive int")
    q, r = divmod(abs(cents), step)
    if 2 * r >= step:
        q += 1
    v = q * step
    return -v if cents < 0 else v


def fix_csv(lines, discount_pct=0):
    def plain(c):
        sign = "-" if c < 0 else ""
        w, f = divmod(abs(c), 100)
        return "%s%d.%02d" % (sign, w, f)
    out = ["line,net,tax,total"]
    for i, (net, t) in enumerate(invoice.breakdown(lines, discount_pct), 1):
        out.append("%d,%s,%s,%s" % (i, plain(net), plain(t), plain(net + t)))
    return "\n".join(out)


def fix_rate_key(rate_pct):
    from decimal import Decimal, localcontext
    d = Decimal(rate_pct)
    with localcontext() as ctx:
        ctx.prec = len(d.as_tuple().digits) + 5
        n = d.normalize()
    s = format(n, "f")
    if s == "-0":
        s = "0"
    return s


def fix_by_rate(lines, discount_pct=0):
    groups = {}
    for cents, rate_pct in lines:
        net = invoice.discounted_net(cents, discount_pct)
        t = tax.line_tax(net, rate_pct)
        row = groups.setdefault(rate_key(rate_pct), [0, 0])
        row[0] += net
        row[1] += t
    return dict((k, tuple(v)) for k, v in groups.items())


def fix_top_rate(lines, discount_pct=0):
    from decimal import Decimal
    groups = by_rate(lines, discount_pct)
    if not groups:
        return None
    return max(groups, key=lambda k: (groups[k][1], Decimal(k)))


# ---------------- A2: failed-login window ----------------
def fix_parse_ts(s):
    from datetime import datetime, timezone
    s = s.strip()
    if s.endswith(("Z", "z")):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def fix_parse_line(line):
    parts = [p.strip() for p in line.strip().split(",")]
    if len(parts) != 3 or any(not p for p in parts):
        raise ValueError("bad line: %r" % line)
    return {"user": parts[0], "ts": parts[1], "status": parts[2]}


def fix_in_window(t, start, end):
    return start <= t < end


def fix_overlaps(a_start, a_end, b_start, b_end):
    if not (a_start < a_end and b_start < b_end):
        return False
    return a_start < b_end and b_start < a_end


def fix_merge(windows):
    items = sorted((s, e) for s, e in windows if s < e)
    out = []
    for s, e in items:
        if out and s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1] = (out[-1][0], e)
        else:
            out.append((s, e))
    return out


def fix_bucket(t, size_minutes):
    from datetime import timedelta, timezone
    if isinstance(size_minutes, bool) or not isinstance(size_minutes, int) or not 1 <= size_minutes <= 1440:
        raise ValueError("size_minutes must be an int from 1 to 1440")
    u = t.astimezone(timezone.utc)
    midnight = u.replace(hour=0, minute=0, second=0, microsecond=0)
    mins = u.hour * 60 + u.minute
    return midnight + timedelta(minutes=(mins // size_minutes) * size_minutes)


def fix_failed_users(events, start, end):
    seen = set()
    for event in events:
        if event["status"] != "FAILED":
            continue
        if window.in_window(parse.parse_ts(event["ts"]), start, end):
            seen.add(event["user"])
    return sorted(seen)


def fix_bursts(events, gap_minutes):
    from datetime import timedelta
    per = {}
    for event in events:
        if event["status"] == "FAILED":
            per.setdefault(event["user"], []).append(parse.parse_ts(event["ts"]))
    gap = timedelta(minutes=gap_minutes)
    counts = {}
    for user, ts in per.items():
        ts.sort()
        n = 1
        for prev, cur in zip(ts, ts[1:]):
            if cur - prev > gap:
                n += 1
        counts[user] = n
    return counts


# ---------------- A3: stock reservation ----------------
def fix_store_init(self, data=None):
    new = {}
    for sku, row in (data or {}).items():
        on = row.get("on_hand")
        res = row.get("reserved", 0)
        for v in (on, res):
            if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                raise ValueError("bad stock row for %r" % (sku,))
        if res > on:
            raise ValueError("reserved exceeds on_hand for %r" % (sku,))
        new[sku] = {"on_hand": on, "reserved": res}
    self.data = new


def fix_add_stock(self, sku, qty):
    if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
        raise ValueError("qty must be a positive int")
    row = self.data.setdefault(sku, {"on_hand": 0, "reserved": 0})
    row["on_hand"] += qty


def fix_snapshot(self):
    return {sku: dict(row) for sku, row in self.data.items()}


def fix_txn_exit(self, exc_type, exc, tb):
    if exc_type is not None:
        self.store.restore(self.snap)
    return False


def fix_reserve(store, sku, qty):
    if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
        raise ValueError("qty must be a positive int")
    row = store.data[sku]
    if qty > row["on_hand"] - row["reserved"]:
        raise OutOfStock(sku)
    row["reserved"] += qty


def fix_release(store, sku, qty):
    if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
        raise ValueError("qty must be a positive int")
    row = store.data[sku]
    if qty > row["reserved"]:
        raise ValueError("cannot release more than is reserved")
    row["reserved"] -= qty


def fix_transfer(store, src, dst, qty):
    if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
        raise ValueError("qty must be a positive int")
    s = store.data[src]
    d = store.data[dst]
    if qty > s["on_hand"] - s["reserved"]:
        raise OutOfStock(src)
    s["on_hand"] -= qty
    d["on_hand"] += qty


def fix_spread(qty, parts):
    if isinstance(qty, bool) or not isinstance(qty, int) or qty < 0:
        raise ValueError("bad qty")
    if isinstance(parts, bool) or not isinstance(parts, int) or parts <= 0:
        raise ValueError("bad parts")
    q, r = divmod(qty, parts)
    return [q + 1] * r + [q] * (parts - r)


def fix_shortfalls(store, lines):
    wanted = {}
    for sku, qty in lines:
        wanted[sku] = wanted.get(sku, 0) + qty
    missing = {}
    for sku, qty in wanted.items():
        row = store.data.get(sku)
        avail = (row["on_hand"] - row["reserved"]) if row is not None else 0
        gap = qty - avail
        if gap > 0:
            missing[sku] = gap
    return missing


def fix_reserved_percent(store):
    out = {}
    for sku, row in store.data.items():
        oh = row["on_hand"]
        if oh == 0:
            out[sku] = 0
        else:
            out[sku] = (200 * row["reserved"] + oh) // (2 * oh)
    return out


FIXES = {
    "a1:money.to_cents": fix_to_cents,
    "a1:money.round_half_away": fix_round_half_away,
    "a1:tax.rate_for": fix_rate_for,
    "a1:tax.line_tax": fix_line_tax,
    "a1:invoice.discounted_net": fix_discounted_net,
    "a1:invoice.total": fix_total,
    "a1:invoice.round_total": fix_round_total,
    "a1:report.csv": fix_csv,
    "a1:summary.rate_key": fix_rate_key,
    "a1:summary.by_rate": fix_by_rate,
    "a1:summary.top_rate": fix_top_rate,
    "a2:parse.parse_ts": fix_parse_ts,
    "a2:parse.parse_line": fix_parse_line,
    "a2:window.in_window": fix_in_window,
    "a2:window.overlaps": fix_overlaps,
    "a2:window.merge": fix_merge,
    "a2:window.bucket": fix_bucket,
    "a2:report.failed_users": fix_failed_users,
    "a2:report.bursts": fix_bursts,
    "a3:store.Store.__init__": fix_store_init,
    "a3:store.Store.add_stock": fix_add_stock,
    "a3:store.Store.snapshot": fix_snapshot,
    "a3:txn.Transaction.__exit__": fix_txn_exit,
    "a3:orders.reserve": fix_reserve,
    "a3:orders.release": fix_release,
    "a3:orders.transfer": fix_transfer,
    "a3:orders.spread": fix_spread,
    "a3:report.shortfalls": fix_shortfalls,
    "a3:report.reserved_percent": fix_reserved_percent,
}

ANSWERS = {
    "b1": "2.25",
    "b2": {
        "billing": [
            "2028-01-31", "2028-03-02", "2028-03-30", "2028-05-02",
            "2028-05-30", "2028-06-30", "2028-07-31", "2028-08-30",
            "2028-10-02", "2028-10-30", "2028-11-30", "2029-01-03",
        ],
        "due": [
            "2028-02-14", "2028-03-16", "2028-04-13", "2028-05-16",
            "2028-06-13", "2028-07-17", "2028-08-14", "2028-09-14",
            "2028-10-16", "2028-11-13", "2028-12-14", "2029-01-17",
        ],
        "empty_months": ["2028-02", "2028-04", "2028-09", "2028-12"],
        "business_days": 250,
    },
    "b3": 6416,
    "c1": "m.okafor",
    "c2": [
        "T-01194", "T-01320", "T-01749", "T-02106", "T-02413", "T-02438",
        "T-02739", "T-02825", "T-03561", "T-03711", "T-04183", "T-04237",
        "T-04717", "T-05005", "T-05240", "T-05343", "T-05542", "T-05746",
        "T-05804", "T-05882", "T-06537", "T-07602", "T-07867", "T-08918",
        "T-09023", "T-09275", "T-09351", "T-09596",
    ],
    "c3": {
        "APAC": ["d.kim", "h.nguyen", "j.lee", "p.wong", "s.iyer"],
        "EU-North": ["a.nowak", "j.li", "m.jensen", "o.larsen", "t.virtanen"],
        "EU-West": ["a.novak", "l.moreau", "m.okafor", "p.silva", "s.murphy"],
        "US-East": ["b.hughes", "d.carter", "m.okoye", "t.rivera", "w.grant"],
        "US-West": ["e.stone", "g.chan", "g.chen", "r.young", "t.riviera"],
    },
    "d1": """Release v2.14.0: Faster Startup And Fewer Crashes
- Added a --dry-run flag
- Fixed a crash on CSV files with a BOM
- Improved startup time, now 31% faster
- Removed Python 3.7 support
Signed-off-by: release-bot""",
    "d2": """[
{"id": 101, "title": "Bold Lily Toy", "slug": "bold-lily-toy", "words": 3},
{"id": 113, "title": "Brush Sky Tiny", "slug": "brush-sky-tiny", "words": 3},
{"id": 131, "title": "Cod Wind Rug", "slug": "cod-wind-rug", "words": 3},
{"id": 137, "title": "Dust Mix Sunk", "slug": "dust-mix-sunk", "words": 3},
{"id": 151, "title": "Folly Fun Jump", "slug": "folly-fun-jump", "words": 3},
{"id": 157, "title": "Gum Nut Zip", "slug": "gum-nut-zip", "words": 3},
{"id": 173, "title": "Hill Rich Quilt", "slug": "hill-rich-quilt", "words": 3},
{"id": 179, "title": "Knobs Dry Lump", "slug": "knobs-dry-lump", "words": 3},
{"id": 191, "title": "Mop Pull Ruby", "slug": "mop-pull-ruby", "words": 3},
{"id": 197, "title": "Pork Ugly Soft Vim Rock", "slug": "pork-ugly-soft-vim-rock", "words": 5}
]""",
    "d3": """To cut any tax.
Our team sets one plan.
Keep each budget in mind daily.
Every day we also open the ledger.
Nobody likes debt, fees, or risk, so reserve.
Several now say his big pay came from planning.""",
}
