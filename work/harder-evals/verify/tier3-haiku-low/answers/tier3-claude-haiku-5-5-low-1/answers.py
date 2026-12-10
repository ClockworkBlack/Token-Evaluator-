import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP, localcontext

# ---------------- A1: invoice package ----------------

def a1_to_cents(text):
    if not isinstance(text, str):
        raise ValueError("not a money amount")
    s = text.strip()
    m = re.fullmatch(r"(-?)([0-9]+)(?:\.([0-9]{1,2}))?", s)
    if m is None:
        raise ValueError("not a money amount: %r" % s)
    whole = int(m.group(2))
    frac = int(((m.group(3) or "") + "00")[:2])
    cents = whole * 100 + frac
    return -cents if m.group(1) else cents


def a1_round_half_away(x):
    return int(Decimal(x).to_integral_value(rounding=ROUND_HALF_UP))


def a1_rate_for(category):
    key = category.strip().lower() if isinstance(category, str) else None
    if key not in RATES:
        raise ValueError("unknown category: %s" % (category,))
    return RATES[key]


def a1_line_tax(cents, rate_pct):
    with localcontext() as ctx:
        ctx.prec = 600
        exact = Decimal(cents) * Decimal(rate_pct) / 100
    return money.round_half_away(exact)


def a1_discounted_net(cents, discount_pct):
    if cents < 0:
        return cents
    with localcontext() as ctx:
        ctx.prec = 600
        exact = Decimal(cents) * (100 - Decimal(discount_pct)) / 100
    return money.round_half_away(exact)


def a1_total(lines, discount_pct=0):
    grand = 0
    for cents, rate_pct in lines:
        net = discounted_net(cents, discount_pct)
        grand += net + tax.line_tax(net, rate_pct)
    return grand


def a1_round_total(cents, step):
    if isinstance(step, bool) or not isinstance(step, int) or step <= 0:
        raise ValueError("step must be a positive int")
    sign = -1 if cents < 0 else 1
    q, r = divmod(abs(cents), step)
    if 2 * r >= step:
        q += 1
    return sign * q * step


def a1_rate_key(rate_pct):
    d = Decimal(rate_pct)
    if d == 0:
        return "0"
    return format(d.normalize(), "f")


def a1_by_rate(lines, discount_pct=0):
    groups = {}
    for cents, rate_pct in lines:
        key = rate_key(rate_pct)
        net = invoice.discounted_net(cents, discount_pct)
        row = groups.setdefault(key, [0, 0])
        row[0] += net
        row[1] += tax.line_tax(net, rate_pct)
    return {key: (row[0], row[1]) for key, row in groups.items()}


def a1_top_rate(lines, discount_pct=0):
    groups = by_rate(lines, discount_pct)
    if not groups:
        return None
    return max(groups, key=lambda k: (groups[k][1], Decimal(k)))


def a1_csv(lines, discount_pct=0):
    def plain(c):
        sign = "-" if c < 0 else ""
        whole, frac = divmod(abs(c), 100)
        return "%s%d.%02d" % (sign, whole, frac)

    out = ["line,net,tax,total"]
    for i, (net, tax_amount) in enumerate(invoice.breakdown(lines, discount_pct), 1):
        out.append("%d,%s,%s,%s" % (i, plain(net), plain(tax_amount), plain(net + tax_amount)))
    return "\n".join(out)


# ---------------- A2: failed-login window package ----------------

def a2_parse_ts(s):
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def a2_parse_line(line):
    parts = line.split(",")
    if len(parts) != 3:
        raise ValueError("expected user,ts,status")
    user, ts, status = [p.strip() for p in parts]
    if not user or not ts or not status:
        raise ValueError("empty field")
    return {"user": user, "ts": ts, "status": status}


def a2_in_window(t, start, end):
    return start <= t < end


def a2_overlaps(a_start, a_end, b_start, b_end):
    if not a_start < a_end or not b_start < b_end:
        return False
    return a_start < b_end and b_start < a_end


def a2_merge(windows):
    items = sorted((s, e) for s, e in windows if s < e)
    out = []
    for s, e in items:
        if out and s <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out


def a2_bucket(t, size_minutes):
    if isinstance(size_minutes, bool) or not isinstance(size_minutes, int) or not 1 <= size_minutes <= 1440:
        raise ValueError("size_minutes must be an int from 1 to 1440")
    u = t.astimezone(timezone.utc)
    day_start = u.replace(hour=0, minute=0, second=0, microsecond=0)
    size_s = size_minutes * 60
    seconds = u.hour * 3600 + u.minute * 60 + u.second
    return day_start + timedelta(seconds=(seconds // size_s) * size_s)


def a2_failed_users(events, start, end):
    seen = set()
    for event in events:
        if event["status"] != "FAILED":
            continue
        if window.in_window(parse.parse_ts(event["ts"]), start, end):
            seen.add(event["user"])
    return sorted(seen)


def a2_bursts(events, gap_minutes):
    gap = timedelta(minutes=gap_minutes)
    timed = sorted(
        ((parse.parse_ts(e["ts"]), e) for e in events if e["status"] == "FAILED"),
        key=lambda pair: pair[0],
    )
    counts = {}
    last = {}
    for t, event in timed:
        user = event["user"]
        if user not in last or t - last[user] > gap:
            counts[user] = counts.get(user, 0) + 1
        last[user] = t
    return counts


# ---------------- A3: stock reservation package ----------------

def a3_store_init(self, data=None):
    self.data = {}
    for sku, row in (data or {}).items():
        on_hand = row["on_hand"]
        reserved = row.get("reserved", 0)
        for v in (on_hand, reserved):
            if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                raise ValueError("counts must be ints >= 0")
        if reserved > on_hand:
            raise ValueError("reserved greater than on_hand")
        self.data[sku] = {"on_hand": on_hand, "reserved": reserved}


def a3_add_stock(self, sku, qty):
    if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
        raise ValueError("qty must be a positive int")
    row = self.data.setdefault(sku, {"on_hand": 0, "reserved": 0})
    row["on_hand"] += qty


def a3_snapshot(self):
    return {sku: dict(row) for sku, row in self.data.items()}


def a3_txn_init(self, store):
    self.store = store
    self.stack = []


def a3_txn_enter(self):
    self.stack.append(self.store.snapshot())
    return self.store


def a3_txn_exit(self, exc_type, exc, tb):
    snap = self.stack.pop()
    if exc_type is not None:
        self.store.restore(snap)
    return False


def a3_reserve(store, sku, qty):
    if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
        raise ValueError("qty must be a positive int")
    row = store.data[sku]
    if qty > row["on_hand"] - row["reserved"]:
        raise OutOfStock(sku)
    row["reserved"] += qty


def a3_release(store, sku, qty):
    if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
        raise ValueError("qty must be a positive int")
    row = store.data[sku]
    if qty > row["reserved"]:
        raise ValueError("cannot release more than is reserved")
    row["reserved"] -= qty


def a3_transfer(store, src, dst, qty):
    if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
        raise ValueError("qty must be a positive int")
    if src not in store.data:
        raise KeyError(src)
    if dst not in store.data:
        raise KeyError(dst)
    s = store.data[src]
    if qty > s["on_hand"] - s["reserved"]:
        raise OutOfStock(src)
    s["on_hand"] -= qty
    store.data[dst]["on_hand"] += qty


def a3_spread(qty, parts):
    if isinstance(qty, bool) or not isinstance(qty, int) or qty < 0:
        raise ValueError("qty must be an int >= 0")
    if isinstance(parts, bool) or not isinstance(parts, int) or parts <= 0:
        raise ValueError("parts must be a positive int")
    q, r = divmod(qty, parts)
    return [q + 1] * r + [q] * (parts - r)


def a3_shortfalls(store, lines):
    wanted = {}
    for sku, qty in lines:
        wanted[sku] = wanted.get(sku, 0) + qty
    missing = {}
    for sku, qty in wanted.items():
        avail = store.available(sku) if sku in store.data else 0
        gap = qty - avail
        if gap > 0:
            missing[sku] = gap
    return missing


def a3_reserved_percent(store):
    out = {}
    for sku, row in store.data.items():
        on_hand = row["on_hand"]
        if on_hand == 0:
            out[sku] = 0
        else:
            out[sku] = (200 * row["reserved"] + on_hand) // (2 * on_hand)
    return out


FIXES = {
    "a1:money.to_cents": a1_to_cents,
    "a1:money.round_half_away": a1_round_half_away,
    "a1:tax.rate_for": a1_rate_for,
    "a1:tax.line_tax": a1_line_tax,
    "a1:invoice.discounted_net": a1_discounted_net,
    "a1:invoice.total": a1_total,
    "a1:invoice.round_total": a1_round_total,
    "a1:summary.rate_key": a1_rate_key,
    "a1:summary.by_rate": a1_by_rate,
    "a1:summary.top_rate": a1_top_rate,
    "a1:report.csv": a1_csv,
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
    "a3:txn.Transaction.__init__": a3_txn_init,
    "a3:txn.Transaction.__enter__": a3_txn_enter,
    "a3:txn.Transaction.__exit__": a3_txn_exit,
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
            "2028-01-31", "2028-03-02", "2028-03-30", "2028-05-02", "2028-05-30", "2028-06-30",
            "2028-07-31", "2028-08-30", "2028-10-02", "2028-10-30", "2028-11-30", "2029-01-03",
        ],
        "due": [
            "2028-02-14", "2028-03-16", "2028-04-13", "2028-05-16", "2028-06-13", "2028-07-17",
            "2028-08-14", "2028-09-14", "2028-10-16", "2028-11-13", "2028-12-14", "2029-01-17",
        ],
        "empty_months": ["2028-02", "2028-04", "2028-09", "2028-12"],
        "business_days": 250,
    },
    # NOT COMPUTED: placeholder, no verified value.
    "b3": 0,
    "c1": "m.okafor",
    # NOT COMPUTED: placeholder, no verified value (820-line export not tallied).
    "c2": [],
    # NOT COMPUTED: placeholder, no verified value.
    "c3": {"APAC": [], "EU-North": [], "EU-West": [], "US-East": [], "US-West": []},
    "d1": """Release v2.14.0: Faster Startup And Import Fixes
- Added a --dry-run flag to preview changes.
- Fixed a crash on CSV files with a BOM.
- Improved startup speed, now 31% faster.
- Removed Python 3.7 support.
Signed-off-by: release-bot""",
    "d2": """[
{"id": 101, "title": "Bird Hush Lint", "slug": "bird-hush-lint", "words": 3},
{"id": 113, "title": "Ghoul Tops Crumb", "slug": "ghoul-tops-crumb", "words": 3},
{"id": 131, "title": "Kin Dogs Hymn", "slug": "kin-dogs-hymn", "words": 3},
{"id": 137, "title": "Pull Sunk Joint", "slug": "pull-sunk-joint", "words": 3},
{"id": 151, "title": "Rhino Still Brush", "slug": "rhino-still-brush", "words": 3},
{"id": 157, "title": "Tub Fob Mill", "slug": "tub-fob-mill", "words": 3},
{"id": 173, "title": "Unit Grip Moth", "slug": "unit-grip-moth", "words": 3},
{"id": 179, "title": "Vinyl Stick Pond", "slug": "vinyl-stick-pond", "words": 3},
{"id": 191, "title": "Wry Jugs Crypt", "slug": "wry-jugs-crypt", "words": 3},
{"id": 197, "title": "Yolk Imps Plonk Hitch Kiln", "slug": "yolk-imps-plonk-hitch-kiln", "words": 5}
]""",
    "d3": """To run in now.
Our crew is at home.
Keep a budget lean and clear.
Every team often reads that new report.
Nobody, sad, quit, soon, hats glow calm outward.
Stories say of shy owls roll past wet pastures.""",
}
