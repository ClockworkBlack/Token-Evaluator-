# ---------- A1: invoice ----------
def a1_to_cents(text):
    import re
    text = text.strip()
    if not re.fullmatch(r"-?[0-9]+(\.[0-9]{1,2})?", text):
        raise ValueError("not a money amount: %r" % text)
    neg = text.startswith("-")
    body = text[1:] if neg else text
    whole, _, frac = body.partition(".")
    cents = int(whole) * 100 + int((frac + "00")[:2])
    return -cents if neg else cents


def a1_round_half_away(x):
    from fractions import Fraction
    f = Fraction(x)
    n, d = f.numerator, f.denominator
    q = (2 * abs(n) + d) // (2 * d)
    return -q if n < 0 else q


def a1_rate_for(category):
    key = category.strip().lower()
    try:
        return RATES[key]
    except KeyError:
        raise ValueError("unknown category: %s" % category)


def a1_line_tax(cents, rate_pct):
    from fractions import Fraction
    return money.round_half_away(Fraction(cents) * Fraction(rate_pct) / 100)


def a1_discounted_net(cents, discount_pct):
    from fractions import Fraction
    if cents < 0:
        return cents
    return money.round_half_away(Fraction(cents) * (100 - Fraction(discount_pct)) / 100)


def a1_total(lines, discount_pct=0):
    s = 0
    for cents, rate_pct in lines:
        net = discounted_net(cents, discount_pct)
        s += net + tax.line_tax(net, rate_pct)
    return s


def a1_round_total(cents, step):
    if not isinstance(step, int) or isinstance(step, bool) or step <= 0:
        raise ValueError("step must be a positive int")
    q = (2 * abs(cents) + step) // (2 * step)
    r = q * step
    return -r if cents < 0 else r


def a1_csv(lines, discount_pct=0):
    def plain(c):
        sign = "-" if c < 0 else ""
        whole, frac = divmod(abs(c), 100)
        return "%s%d.%02d" % (sign, whole, frac)
    out = ["line,net,tax,total"]
    for i, (net, t) in enumerate(invoice.breakdown(lines, discount_pct), 1):
        out.append("%d,%s,%s,%s" % (i, plain(net), plain(t), plain(net + t)))
    return "\n".join(out)


def a1_rate_key(rate_pct):
    from decimal import Decimal
    s = format(Decimal(rate_pct), "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    if s in ("", "-", "-0"):
        s = "0"
    return s


def a1_by_rate(lines, discount_pct=0):
    groups = {}
    for cents, rate_pct in lines:
        net = invoice.discounted_net(cents, discount_pct)
        t = tax.line_tax(net, rate_pct)
        row = groups.setdefault(rate_key(rate_pct), [0, 0])
        row[0] += net
        row[1] += t
    return dict((k, tuple(v)) for k, v in groups.items())


def a1_top_rate(lines, discount_pct=0):
    from decimal import Decimal
    groups = by_rate(lines, discount_pct)
    if not groups:
        return None
    return max(groups, key=lambda k: (groups[k][1], Decimal(k)))


# ---------- A2: failed-login window ----------
def a2_parse_ts(s):
    from datetime import datetime, timezone
    s = s.strip()
    if s[-1:] in ("Z", "z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None or dt.utcoffset() is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def a2_parse_line(line):
    parts = [p.strip() for p in line.strip().split(",")]
    if len(parts) != 3 or any(not p for p in parts):
        raise ValueError("bad line: %r" % line)
    user, ts, status = parts
    return {"user": user, "ts": ts, "status": status}


def a2_in_window(t, start, end):
    return start <= t < end


def a2_overlaps(a_start, a_end, b_start, b_end):
    return (a_start < a_end and b_start < b_end
            and a_start < b_end and b_start < a_end)


def a2_merge(windows):
    items = sorted((w for w in windows if w[0] < w[1]), key=lambda w: w[0])
    out = []
    for s, e in items:
        if out and s <= out[-1][1]:
            if e > out[-1][1]:
                out[-1] = (out[-1][0], e)
        else:
            out.append((s, e))
    return out


def a2_bucket(t, size_minutes):
    from datetime import timedelta, timezone
    if (not isinstance(size_minutes, int) or isinstance(size_minutes, bool)
            or not (1 <= size_minutes <= 1440)):
        raise ValueError("size_minutes must be an int from 1 to 1440")
    u = t.astimezone(timezone.utc)
    minutes = u.hour * 60 + u.minute
    start = u.replace(hour=0, minute=0, second=0, microsecond=0)
    return start + timedelta(minutes=(minutes // size_minutes) * size_minutes)


def a2_failed_users(events, start, end):
    seen = set()
    for event in events:
        if event["status"] != "FAILED":
            continue
        if window.in_window(parse.parse_ts(event["ts"]), start, end):
            seen.add(event["user"])
    return sorted(seen)


def a2_bursts(events, gap_minutes):
    from datetime import timedelta
    failed = [(parse.parse_ts(e["ts"]), e["user"]) for e in events if e["status"] == "FAILED"]
    failed.sort(key=lambda x: x[0])
    gap = timedelta(minutes=gap_minutes)
    counts = {}
    last = {}
    for t, user in failed:
        if user not in last or t - last[user] > gap:
            counts[user] = counts.get(user, 0) + 1
        last[user] = t
    return counts


# ---------- A3: stock reservation ----------
def a3_store_init(self, data=None):
    def ok(v):
        return isinstance(v, int) and not isinstance(v, bool) and v >= 0
    new = {}
    for sku, row in (data or {}).items():
        on_hand = row.get("on_hand")
        reserved = row.get("reserved", 0)
        if not ok(on_hand) or not ok(reserved) or reserved > on_hand:
            raise ValueError("bad stock row for %r" % (sku,))
        new[sku] = {"on_hand": on_hand, "reserved": reserved}
    self.data = new


def a3_add_stock(self, sku, qty):
    if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0:
        raise ValueError("qty must be a positive int")
    row = self.data.setdefault(sku, {"on_hand": 0, "reserved": 0})
    row["on_hand"] += qty


def a3_snapshot(self):
    return {sku: dict(row) for sku, row in self.data.items()}


def a3_enter(self):
    if not hasattr(self, "_snaps"):
        self._snaps = []
    self._snaps.append(self.store.snapshot())
    return self.store


def a3_exit(self, exc_type, exc, tb):
    snap = self._snaps.pop()
    if exc_type is not None:
        self.store.restore(snap)
    return False


def _a3_bad_qty(qty):
    return not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0


def a3_reserve(store, sku, qty):
    if _a3_bad_qty(qty):
        raise ValueError("qty must be a positive int")
    row = store.data[sku]
    if qty > row["on_hand"] - row["reserved"]:
        raise OutOfStock(sku)
    row["reserved"] += qty


def a3_release(store, sku, qty):
    if _a3_bad_qty(qty):
        raise ValueError("qty must be a positive int")
    row = store.data[sku]
    if qty > row["reserved"]:
        raise ValueError("cannot release more than is reserved")
    row["reserved"] -= qty


def a3_transfer(store, src, dst, qty):
    if _a3_bad_qty(qty):
        raise ValueError("qty must be a positive int")
    s = store.data[src]
    d = store.data[dst]
    if qty > s["on_hand"] - s["reserved"]:
        raise OutOfStock(src)
    s["on_hand"] -= qty
    d["on_hand"] += qty


def a3_spread(qty, parts):
    if (not isinstance(qty, int) or isinstance(qty, bool) or qty < 0
            or not isinstance(parts, int) or isinstance(parts, bool) or parts <= 0):
        raise ValueError("bad arguments")
    base, rem = divmod(qty, parts)
    return [base + 1] * rem + [base] * (parts - rem)


def a3_shortfalls(store, lines):
    wanted = {}
    for sku, qty in lines:
        wanted[sku] = wanted.get(sku, 0) + qty
    missing = {}
    for sku, qty in wanted.items():
        row = store.data.get(sku)
        avail = row["on_hand"] - row["reserved"] if row is not None else 0
        gap = qty - avail
        if gap > 0:
            missing[sku] = gap
    return missing


def a3_reserved_percent(store):
    out = {}
    for sku, row in store.data.items():
        oh = row["on_hand"]
        out[sku] = 0 if oh == 0 else (200 * row["reserved"] + oh) // (2 * oh)
    return out


FIXES = {
    "a1:money.to_cents": a1_to_cents,
    "a1:money.round_half_away": a1_round_half_away,
    "a1:tax.rate_for": a1_rate_for,
    "a1:tax.line_tax": a1_line_tax,
    "a1:invoice.discounted_net": a1_discounted_net,
    "a1:invoice.total": a1_total,
    "a1:invoice.round_total": a1_round_total,
    "a1:report.csv": a1_csv,
    "a1:summary.rate_key": a1_rate_key,
    "a1:summary.by_rate": a1_by_rate,
    "a1:summary.top_rate": a1_top_rate,
    "a2:parse.parse_ts": a2_parse_ts,
    "a2:parse.parse_line": a2_parse_line,
    "a2:window.in_window": a2_in_window,
    "a2:window.overlaps": a2_overlaps,
    "a2:window.merge": a2_merge,
    "a2:window.bucket": a2_bucket,
    "a2:report.failed_users": a2_failed_users,
    "a2:report.bursts": a2_bursts,
    "a3:store.Store.__init__": a3_store_init,
    "a3:store.Store.add_stock": a3_add_stock,
    "a3:store.Store.snapshot": a3_snapshot,
    "a3:txn.Transaction.__enter__": a3_enter,
    "a3:txn.Transaction.__exit__": a3_exit,
    "a3:orders.reserve": a3_reserve,
    "a3:orders.release": a3_release,
    "a3:orders.transfer": a3_transfer,
    "a3:orders.spread": a3_spread,
    "a3:report.shortfalls": a3_shortfalls,
    "a3:report.reserved_percent": a3_reserved_percent,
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
    "d1": """Release v2.14.0: Faster Startup And Dry Runs
- Added a --dry-run flag to preview changes
- Fixed a crash on CSV files with a BOM
- Improved startup speed, now 31% faster
- Removed support for Python 3.7
Signed-off-by: release-bot""",
    "d2": """[
{"id": 101, "title": "Blob Lock Rush", "slug": "blob-lock-rush", "words": 3},
{"id": 113, "title": "Crisp Rooms Wind", "slug": "crisp-rooms-wind", "words": 3},
{"id": 131, "title": "Dig Cold Flip", "slug": "dig-cold-flip", "words": 3},
{"id": 137, "title": "Fund Soil Burn", "slug": "fund-soil-burn", "words": 3},
{"id": 151, "title": "Ghost Town Plows", "slug": "ghost-town-plows", "words": 3},
{"id": 157, "title": "Hum Mist Quirk", "slug": "hum-mist-quirk", "words": 3},
{"id": 173, "title": "Jolt Pink Dust", "slug": "jolt-pink-dust", "words": 3},
{"id": 179, "title": "Light Strong Wolf", "slug": "light-strong-wolf", "words": 3},
{"id": 191, "title": "Mud Sky Pork", "slug": "mud-sky-pork", "words": 3},
{"id": 197, "title": "Norm Vivid Zinc Tough Gold", "slug": "norm-vivid-zinc-tough-gold", "words": 5}
]""",
    "d3": """To aim is fun.
Our team sets the goal.
Keep a budget in plain sight.
Every bill must be paid by Friday.
Nobody wants new debt, risk, fees, and arrears.
Someone you know can see how funds get reviewed.""",
}
