# ---------------- A1: invoice ----------------
def a1_money_round_half_away(x):
    from decimal import Decimal, ROUND_HALF_UP
    return int(Decimal(x).to_integral_value(rounding=ROUND_HALF_UP))


def a1_tax_rate_for(category):
    key = category.strip().lower()
    try:
        return RATES[key]
    except KeyError:
        raise ValueError("unknown category: %s" % category)


def a1_tax_line_tax(cents, rate_pct):
    from decimal import Decimal
    return money.round_half_away(Decimal(cents) * Decimal(rate_pct) / 100)


def a1_invoice_discounted_net(cents, discount_pct):
    from decimal import Decimal
    if cents < 0:
        return cents
    return money.round_half_away(Decimal(cents) * (100 - Decimal(discount_pct)) / 100)


def a1_invoice_total(lines, discount_pct=0):
    from decimal import Decimal
    total_cents = 0
    for cents, rate_pct in lines:
        if cents < 0:
            net = cents
        else:
            net = money.round_half_away(Decimal(cents) * (100 - Decimal(discount_pct)) / 100)
        total_cents += net + tax.line_tax(net, rate_pct)
    return total_cents


def a1_invoice_round_total(cents, step):
    if isinstance(step, bool) or not isinstance(step, int) or step <= 0:
        raise ValueError("step must be a positive int")
    if cents >= 0:
        return ((2 * cents + step) // (2 * step)) * step
    return -(((2 * -cents + step) // (2 * step)) * step)


def a1_summary_rate_key(rate_pct):
    from decimal import Decimal
    return format(Decimal(str(rate_pct)).normalize(), "f")


def a1_summary_by_rate(lines, discount_pct=0):
    from decimal import Decimal
    groups = {}
    for cents, rate_pct in lines:
        key = format(Decimal(str(rate_pct)).normalize(), "f")
        net = invoice.discounted_net(cents, discount_pct)
        line_tax_amount = tax.line_tax(net, rate_pct)
        n0, t0 = groups.get(key, (0, 0))
        groups[key] = (n0 + net, t0 + line_tax_amount)
    return groups


def a1_summary_top_rate(lines, discount_pct=0):
    from decimal import Decimal
    if not lines:
        return None
    groups = {}
    for cents, rate_pct in lines:
        key = format(Decimal(str(rate_pct)).normalize(), "f")
        net = invoice.discounted_net(cents, discount_pct)
        line_tax_amount = tax.line_tax(net, rate_pct)
        n0, t0 = groups.get(key, (0, 0))
        groups[key] = (n0 + net, t0 + line_tax_amount)
    best_key = None
    best_order = None
    for key, (n, t) in groups.items():
        order = (t, Decimal(key))
        if best_order is None or order > best_order:
            best_order = order
            best_key = key
    return best_key


def a1_report_csv(lines, discount_pct=0):
    def plain(c):
        sign = "-" if c < 0 else ""
        whole, frac = divmod(abs(c), 100)
        return "%s%d.%02d" % (sign, whole, frac)

    out = ["line,net,tax,total"]
    for i, (net, tax_amount) in enumerate(invoice.breakdown(lines, discount_pct), 1):
        out.append("%d,%s,%s,%s" % (i, plain(net), plain(tax_amount), plain(net + tax_amount)))
    return "\n".join(out)


# ---------------- A2: failed-login window ----------------
def a2_parse_ts(s):
    from datetime import datetime, timezone
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def a2_parse_line(line):
    parts = line.split(",")
    if len(parts) != 3:
        raise ValueError("expected exactly 3 fields")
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
    from datetime import timedelta, timezone
    if isinstance(size_minutes, bool) or not isinstance(size_minutes, int) or not 1 <= size_minutes <= 1440:
        raise ValueError("size_minutes must be an int from 1 to 1440")
    u = t.astimezone(timezone.utc)
    midnight = u.replace(hour=0, minute=0, second=0, microsecond=0)
    size = timedelta(minutes=size_minutes)
    k = (u - midnight) // size
    return midnight + k * size


def a2_failed_users(events, start, end):
    import parse
    import window
    users = set()
    for event in events:
        if event["status"] == "FAILED" and window.in_window(parse.parse_ts(event["ts"]), start, end):
            users.add(event["user"])
    return sorted(users)


def a2_bursts(events, gap_minutes):
    import parse
    from datetime import timedelta
    gap = timedelta(minutes=gap_minutes)
    failed = sorted((parse.parse_ts(e["ts"]), e["user"]) for e in events if e["status"] == "FAILED")
    counts = {}
    last = {}
    for t, user in failed:
        if user not in last or t - last[user] > gap:
            counts[user] = counts.get(user, 0) + 1
        last[user] = t
    return counts


# ---------------- A3: stock reservation ----------------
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


def a3_transaction_exit(self, exc_type, exc, tb):
    if exc_type is not None:
        self.store.restore(self.snap)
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
    store.data[src]["on_hand"] -= qty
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
        on = row["on_hand"]
        out[sku] = 0 if on == 0 else (200 * row["reserved"] + on) // (2 * on)
    return out


FIXES = {
    "a1:money.round_half_away": a1_money_round_half_away,
    "a1:tax.rate_for": a1_tax_rate_for,
    "a1:tax.line_tax": a1_tax_line_tax,
    "a1:invoice.discounted_net": a1_invoice_discounted_net,
    "a1:invoice.total": a1_invoice_total,
    "a1:invoice.round_total": a1_invoice_round_total,
    "a1:summary.rate_key": a1_summary_rate_key,
    "a1:summary.by_rate": a1_summary_by_rate,
    "a1:summary.top_rate": a1_summary_top_rate,
    "a1:report.csv": a1_report_csv,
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
    "a3:txn.Transaction.__exit__": a3_transaction_exit,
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
    # C2: best effort from a manual scan of the export; not fully cross-checked.
    "c2": [
        "T-01194", "T-01320", "T-01749", "T-02106", "T-02413", "T-02438",
        "T-02739", "T-02825", "T-03561", "T-03711", "T-04183", "T-04237",
        "T-04717", "T-05240", "T-05343", "T-05542", "T-05746", "T-05804",
        "T-05882", "T-06537", "T-07602", "T-07867", "T-08918", "T-09023",
        "T-09275", "T-09351", "T-09596",
    ],
    # C3: not computed here; these empty lists are placeholders, not verified answers.
    "c3": {"APAC": [], "EU-North": [], "EU-West": [], "US-East": [], "US-West": []},
    "d1": """Release v2.14.0: Faster Startup And Safe CSV Imports
- Added the --dry-run flag to preview changes.
- Fixed a crash on CSV files that start with a BOM.
- Improved startup time by 31%.
- Removed Python 3.7 support.
Signed-off-by: release-bot""",
    "d2": """[
{"id": 101, "title": "Bulk Dog Zip", "slug": "bulk-dog-zip", "words": 3},
{"id": 113, "title": "Fight Hub Mock", "slug": "fight-hub-mock", "words": 3},
{"id": 131, "title": "Job Quip Sly", "slug": "job-quip-sly", "words": 3},
{"id": 137, "title": "Knit Gym Rift", "slug": "knit-gym-rift", "words": 3},
{"id": 151, "title": "Mulch Brim Nod", "slug": "mulch-brim-nod", "words": 3},
{"id": 157, "title": "Nil Thud Cult", "slug": "nil-thud-cult", "words": 3},
{"id": 173, "title": "Pork Sigh Jolt", "slug": "pork-sigh-jolt", "words": 3},
{"id": 179, "title": "Shrub Fizz Kin", "slug": "shrub-fizz-kin", "words": 3},
{"id": 191, "title": "Tin Bunk Dim", "slug": "tin-bunk-dim", "words": 3},
{"id": 197, "title": "Wisp Chug Hymn Monk Lurk", "slug": "wisp-chug-hymn-monk-lurk", "words": 5}
]""",
    "d3": """To win the cup.
Our crew is far west.
Keep budget notes in good order.
Early tax bills go out by Monday.
Narrow, rough, plain, sturdy cost cuts fix options.
Summary I see a big dip gap than expected.""",
}
