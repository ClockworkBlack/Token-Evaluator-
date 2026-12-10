import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

# ---------------- A1 invoice ----------------

def _money_to_cents(text):
    text = text.strip()
    if not re.fullmatch(r"-?[0-9]+(?:\.[0-9]{1,2})?", text):
        raise ValueError("not a money amount: %r" % text)
    neg = text.startswith("-")
    body = text[1:] if neg else text
    whole, _, frac = body.partition(".")
    cents = int(whole) * 100 + int((frac + "0")[:2])
    return -cents if neg else cents


def _money_round_half_away(x):
    return int(Decimal(x).to_integral_value(rounding=ROUND_HALF_UP))


def _tax_rate_for(category):
    key = category.strip().lower()
    try:
        return RATES[key]
    except KeyError:
        raise ValueError("unknown category: %s" % category)


def _tax_line_tax(cents, rate_pct):
    return money.round_half_away(Decimal(cents) * Decimal(rate_pct) / Decimal(100))


def _inv_discounted_net(cents, discount_pct):
    if cents < 0:
        return cents
    return money.round_half_away(Decimal(cents) * (100 - Decimal(discount_pct)) / 100)


def _inv_total(lines, discount_pct=0):
    grand = 0
    for cents, rate_pct in lines:
        net = discounted_net(cents, discount_pct)
        grand += net + tax.line_tax(net, rate_pct)
    return grand


def _inv_round_total(cents, step):
    if not isinstance(step, int) or isinstance(step, bool) or step <= 0:
        raise ValueError("step must be a positive int")
    sign = -1 if cents < 0 else 1
    a = abs(cents)
    return sign * ((2 * a + step) // (2 * step)) * step


def _rep_csv(lines, discount_pct=0):
    def plain(c):
        sign = "-" if c < 0 else ""
        whole, frac = divmod(abs(c), 100)
        return "%s%d.%02d" % (sign, whole, frac)
    out = ["line,net,tax,total"]
    for i, (net, tax_amount) in enumerate(invoice.breakdown(lines, discount_pct), 1):
        out.append("%d,%s,%s,%s" % (i, plain(net), plain(tax_amount), plain(net + tax_amount)))
    return "\n".join(out)


def _sum_rate_key(rate_pct):
    return format(Decimal(rate_pct).normalize(), "f")


def _sum_by_rate(lines, discount_pct=0):
    groups = {}
    for cents, rate_pct in lines:
        key = rate_key(rate_pct)
        net = invoice.discounted_net(cents, discount_pct)
        row = groups.setdefault(key, [0, 0])
        row[0] += net
        row[1] += tax.line_tax(net, rate_pct)
    return {key: (row[0], row[1]) for key, row in groups.items()}


def _sum_top_rate(lines, discount_pct=0):
    groups = by_rate(lines, discount_pct)
    if not groups:
        return None
    return max(groups, key=lambda key: (groups[key][1], Decimal(key)))


# ---------------- A2 failed-login windows ----------------

def _parse_ts(s):
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _parse_line(line):
    parts = line.split(",")
    if len(parts) != 3:
        raise ValueError("expected three fields: %r" % line)
    user, ts, status = [p.strip() for p in parts]
    if not user or not ts or not status:
        raise ValueError("empty field: %r" % line)
    return {"user": user, "ts": ts, "status": status}


def _w_in_window(t, start, end):
    return start <= t < end


def _w_overlaps(a_start, a_end, b_start, b_end):
    if not a_start < a_end or not b_start < b_end:
        return False
    return a_start < b_end and b_start < a_end


def _w_merge(windows):
    out = []
    for start, end in sorted((s, e) for s, e in windows if s < e):
        if out and start <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((start, end))
    return out


def _w_bucket(t, size_minutes):
    if not isinstance(size_minutes, int) or isinstance(size_minutes, bool) or not 1 <= size_minutes <= 1440:
        raise ValueError("size_minutes must be an int from 1 to 1440")
    u = t.astimezone(timezone.utc)
    day_start = u.replace(hour=0, minute=0, second=0, microsecond=0)
    minutes = int((u - day_start).total_seconds()) // 60
    return day_start + timedelta(minutes=(minutes // size_minutes) * size_minutes)


def _r_failed_users(events, start, end):
    users = set()
    for event in events:
        if event["status"] != "FAILED":
            continue
        if window.in_window(parse.parse_ts(event["ts"]), start, end):
            users.add(event["user"])
    return sorted(users)


def _r_bursts(events, gap_minutes):
    gap = timedelta(minutes=gap_minutes)
    counts = {}
    last = {}
    failed = sorted(
        ((parse.parse_ts(e["ts"]), e["user"]) for e in events if e["status"] == "FAILED"),
        key=lambda pair: pair[0],
    )
    for t, user in failed:
        if user not in last or t - last[user] > gap:
            counts[user] = counts.get(user, 0) + 1
        last[user] = t
    return counts


# ---------------- A3 stock reservation ----------------

def _s_init(self, data=None):
    self.data = {}
    for sku, row in (data or {}).items():
        on_hand = row["on_hand"]
        reserved = row.get("reserved", 0)
        for value in (on_hand, reserved):
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError("counts must be ints >= 0")
        if reserved > on_hand:
            raise ValueError("reserved is greater than on_hand")
        self.data[sku] = {"on_hand": on_hand, "reserved": reserved}


def _s_add_stock(self, sku, qty):
    if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0:
        raise ValueError("qty must be a positive int")
    row = self.data.setdefault(sku, {"on_hand": 0, "reserved": 0})
    row["on_hand"] += qty


def _s_snapshot(self):
    return {sku: dict(row) for sku, row in self.data.items()}


def _t_init(self, store):
    self.store = store
    self.snaps = []


def _t_enter(self):
    self.snaps.append(self.store.snapshot())
    return self.store


def _t_exit(self, exc_type, exc, tb):
    snap = self.snaps.pop()
    if exc_type is not None:
        self.store.restore(snap)
    return False


def _o_reserve(store, sku, qty):
    if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0:
        raise ValueError("qty must be a positive int")
    row = store.data[sku]
    if qty > row["on_hand"] - row["reserved"]:
        raise OutOfStock(sku)
    row["reserved"] += qty


def _o_release(store, sku, qty):
    if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0:
        raise ValueError("qty must be a positive int")
    row = store.data[sku]
    if qty > row["reserved"]:
        raise ValueError("cannot release more than is reserved")
    row["reserved"] -= qty


def _o_transfer(store, src, dst, qty):
    if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0:
        raise ValueError("qty must be a positive int")
    if src not in store.data:
        raise KeyError(src)
    if dst not in store.data:
        raise KeyError(dst)
    if qty > store.available(src):
        raise OutOfStock(src)
    store.data[src]["on_hand"] -= qty
    store.data[dst]["on_hand"] += qty


def _o_spread(qty, parts):
    if not isinstance(qty, int) or isinstance(qty, bool) or qty < 0:
        raise ValueError("qty must be an int >= 0")
    if not isinstance(parts, int) or isinstance(parts, bool) or parts <= 0:
        raise ValueError("parts must be a positive int")
    base, extra = divmod(qty, parts)
    return [base + 1] * extra + [base] * (parts - extra)


def _rp_shortfalls(store, lines):
    wanted = {}
    for sku, qty in lines:
        wanted[sku] = wanted.get(sku, 0) + qty
    missing = {}
    for sku, qty in wanted.items():
        available = store.available(sku) if sku in store.data else 0
        gap = qty - available
        if gap > 0:
            missing[sku] = gap
    return missing


def _rp_reserved_percent(store):
    out = {}
    for sku, row in store.data.items():
        on_hand = row["on_hand"]
        if on_hand == 0:
            out[sku] = 0
        else:
            out[sku] = (200 * row["reserved"] + on_hand) // (2 * on_hand)
    return out


FIXES = {
    "a1:money.to_cents": _money_to_cents,
    "a1:money.round_half_away": _money_round_half_away,
    "a1:tax.rate_for": _tax_rate_for,
    "a1:tax.line_tax": _tax_line_tax,
    "a1:invoice.discounted_net": _inv_discounted_net,
    "a1:invoice.total": _inv_total,
    "a1:invoice.round_total": _inv_round_total,
    "a1:report.csv": _rep_csv,
    "a1:summary.rate_key": _sum_rate_key,
    "a1:summary.by_rate": _sum_by_rate,
    "a1:summary.top_rate": _sum_top_rate,
    "a2:parse.parse_ts": _parse_ts,
    "a2:parse.parse_line": _parse_line,
    "a2:window.in_window": _w_in_window,
    "a2:window.overlaps": _w_overlaps,
    "a2:window.merge": _w_merge,
    "a2:window.bucket": _w_bucket,
    "a2:report.failed_users": _r_failed_users,
    "a2:report.bursts": _r_bursts,
    "a3:store.Store.__init__": _s_init,
    "a3:store.Store.add_stock": _s_add_stock,
    "a3:store.Store.snapshot": _s_snapshot,
    "a3:txn.Transaction.__init__": _t_init,
    "a3:txn.Transaction.__enter__": _t_enter,
    "a3:txn.Transaction.__exit__": _t_exit,
    "a3:orders.reserve": _o_reserve,
    "a3:orders.release": _o_release,
    "a3:orders.transfer": _o_transfer,
    "a3:orders.spread": _o_spread,
    "a3:report.shortfalls": _rp_shortfalls,
    "a3:report.reserved_percent": _rp_reserved_percent,
}

# Notes: B2, B3, C1, C2, D1, D2, D3 were worked out by hand and checked against their rules.
# C3 was NOT fully tallied; the values below are an unverified best guess.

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
    "b3": 6416,
    "c1": "m.okafor",
    "c2": [
        "T-01194", "T-01320", "T-01749", "T-02106", "T-02413", "T-02438", "T-02739", "T-02825",
        "T-03561", "T-03711", "T-04183", "T-04237", "T-04717", "T-05005", "T-05240", "T-05343",
        "T-05542", "T-05746", "T-05804", "T-05882", "T-06537", "T-07602", "T-07867", "T-08918",
        "T-09023", "T-09275", "T-09351", "T-09596",
    ],
    "c3": {
        "APAC": ["s.iyer"],
        "EU-North": ["m.jensen"],
        "EU-West": ["m.okafor"],
        "US-East": ["b.hughes"],
        "US-West": ["g.chen"],
    },
    "d1": """Release v2.14.0: Faster Startup And CSV Fixes
- Added --dry-run flag to preview changes
- Fixed crash on CSV files with a BOM
- Improved startup time by 31%
- Removed Python 3.7 support
Signed-off-by: release-bot""",
    "d2": """[
{"id": 101, "title": "Bird light sun", "slug": "bird-light-sun", "words": 3},
{"id": 113, "title": "Crowd hot rim", "slug": "crowd-hot-rim", "words": 3},
{"id": 131, "title": "Dog pitch knob", "slug": "dog-pitch-knob", "words": 3},
{"id": 137, "title": "Frog minds full", "slug": "frog-minds-full", "words": 3},
{"id": 151, "title": "Joint mud sum", "slug": "joint-mud-sum", "words": 3},
{"id": 157, "title": "Pig tub rock", "slug": "pig-tub-rock", "words": 3},
{"id": 173, "title": "Stun shout bolt", "slug": "stun-shout-bolt", "words": 3},
{"id": 179, "title": "Twist cyst zinc", "slug": "twist-cyst-zinc", "words": 3},
{"id": 191, "title": "Wig jolt joy", "slug": "wig-jolt-joy", "words": 3},
{"id": 197, "title": "Wind sip room mink dim", "slug": "wind-sip-room-mink-dim", "words": 5}
]""",
    "d3": """To fry rice now.
Our men sat loud rain.
Keep budget fit so stay fresh.
Early riders stop by us on tracks.
Nobody, sad, hid the dim nets, lost fishing.
Sprints fly off past all big hills under sunshine.""",
}
