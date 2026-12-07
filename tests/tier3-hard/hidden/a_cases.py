"""Hidden cases of family A (parent side). Expected values live here and never reach model code.

Each case: (id, scenario, args, expected, spec). `spec` is a sentence quoted from the package README
(or from the visible test text) that the case enforces; check3.py verifies that every spec string occurs
in the rendered prompt (check C6).
"""

D = lambda s: ["D", s]            # noqa: E731  Decimal argument
DT = lambda s: ["DT", s]          # noqa: E731  aware datetime argument
EXC = lambda n: {"exc": n}        # noqa: E731


def call(mod, fn, *args):
    return ["call", [mod, fn, list(args)]]


def utc(iso):
    """Expected form of an aware datetime that is UTC with offset 0."""
    return ["DT", iso, 0]


CASES = {}

# ---------------------------------------------------------------- A1
_a1 = []


def a1(cid, mod, fn, args, expected, spec):
    _a1.append((cid, "call", [mod, fn, list(args)], expected, spec))


R = "Exact halves go away from zero (2.5 gives 3, -2.5 gives -3)."
a1("round_pos_half", "money", "round_half_away", [D("2.5")], 3, R)
a1("round_neg_half", "money", "round_half_away", [D("-2.5")], -3, R)
a1("round_pos_down", "money", "round_half_away", [D("2.4")], 2, "round a Decimal to an int")
a1("round_neg_down", "money", "round_half_away", [D("-2.6")], -3, "round a Decimal to an int")
a1("round_small_half", "money", "round_half_away", [D("0.5")], 1, R)
a1("cents_parse", "money", "to_cents", ["12.5"], 1250, 'parse a plain decimal string with at most two decimals into integer cents ("12.5" gives 1250')
a1("cents_neg", "money", "to_cents", ["-3.07"], -307, '"-3.07" gives -307')
a1("cents_three_decimals", "money", "to_cents", ["1.234"], EXC("ValueError"), "Anything else raises ValueError.")
a1("cents_text", "money", "to_cents", ["abc"], EXC("ValueError"), "Anything else raises ValueError.")
a1("format_neg", "money", "format_cents", [-123456], "-1,234.56", '("-1,234.56" for -123456)')
a1("format_small", "money", "format_cents", [5], "0.05", "text with thousands commas and two decimals")
a1("format_million", "money", "format_cents", [100000000], "1,000,000.00", "text with thousands commas and two decimals")
H = "Exact halves go away from zero, for negative lines too."
a1("tax_half_pos", "tax", "line_tax", [250, 1], 3, H)
a1("tax_half_neg", "tax", "line_tax", [-250, 1], -3, H)
a1("tax_half_rate5", "tax", "line_tax", [50, 5], 3, H)
a1("tax_half_rate5_neg", "tax", "line_tax", [-50, 5], -3, H)
a1("tax_half_450", "tax", "line_tax", [450, 1], 5, H)
a1("tax_decimal_rate", "tax", "line_tax", [1999, D("8.25")], 165, "rounded with `money.round_half_away`")
a1("tax_decimal_rate_neg", "tax", "line_tax", [-1999, D("8.25")], -165, "rounded with `money.round_half_away`")
a1("tax_plain", "tax", "line_tax", [1000, 20], 200, "the tax on one line in cents")
a1("tax_category_reduced", "tax", "tax_for_category", [250, "reduced"], 13, "`line_tax` at the category's rate")
a1("tax_category_reduced_neg", "tax", "tax_for_category", [-250, "reduced"], -13, "`line_tax` at the category's rate")
a1("tax_category_standard", "tax", "tax_for_category", [1999, "standard"], 400, "`line_tax` at the category's rate")
a1("tax_category_unknown", "tax", "tax_for_category", [100, "bogus"], EXC("ValueError"), "an unknown name raises ValueError")
a1("tax_describe", "tax", "describe", [250, 1], "0.03 at 1%", "for example `0.03 at 1%`")
N = "the line's amount after the discount, rounded with `money.round_half_away`"
a1("net_half", "invoice", "discounted_net", [505, 10], 455, N)
NC = "A negative line (a credit note) is never discounted: its discounted net is `cents` unchanged."
a1("net_credit_exempt", "invoice", "discounted_net", [-505, 10], -505, NC)
a1("net_credit_half_exempt", "invoice", "discounted_net", [-101, 50], -101, NC)
a1("net_positive_after_credit", "invoice", "discounted_net", [1000, 50], 500, N)
a1("net_decimal_pct", "invoice", "discounted_net", [999, D("12.5")], 874, N)
a1("net_half_50", "invoice", "discounted_net", [101, 50], 51, N)
a1("breakdown_pairs", "invoice", "breakdown", [[[1999, 20], [505, 20]], 10], [[1799, 360], [455, 91]],
   "`tax` is the tax on that discounted net")
T = "the discount applies to each line's net amount before tax, and each discounted net is rounded with `money.round_half_away`"
a1("total_visible", "invoice", "total", [[[1999, 20], [505, 20]], 10], 2705, T)
a1("total_credit_note", "invoice", "total", [[[1000, 10], [-505, 10]], 0], 544, "Exact halves go away from zero, for negative lines too.")
a1("total_decimal_discount", "invoice", "total", [[[1999, 20], [505, 20]], D("12.5")], 2629, "Tax is computed per line on the discounted net.")
a1("total_empty", "invoice", "total", [[]], 0, "An empty list gives 0.")
a1("total_half_tax", "invoice", "total", [[[250, 1]], 0], 253, "The total is the sum over lines of (discounted net + tax).")
a1("total_full_discount", "invoice", "total", [[[1000, 20]], 100], 0, T)
a1("total_credit_discount", "invoice", "total", [[[-505, 10]], 10], -556, NC)
a1("total_credit_mixed", "invoice", "total", [[[1000, 10], [-505, 10]], 10], 434, NC)
a1("breakdown_credit", "invoice", "breakdown", [[[1000, 10], [-505, 10]], 10], [[900, 90], [-505, -51]], NC)
a1("total_cancelling", "invoice", "total", [[[250, 1], [-250, 1]], 0], 0, "The total is the sum over lines of (discounted net + tax).")
RK = "the rate as text with no trailing zeros and no exponent"
a1("key_int", "summary", "rate_key", [5], "5", RK)
a1("key_dec_zero", "summary", "rate_key", [D("5.0")], "5", RK)
a1("key_dec_zeros", "summary", "rate_key", [D("5.00")], "5", RK)
a1("key_frac", "summary", "rate_key", [D("8.250")], "8.25", RK)
a1("key_twenty", "summary", "rate_key", [D("20")], "20", RK)
a1("key_hundred", "summary", "rate_key", [D("100")], "100", RK)
a1("key_zero", "summary", "rate_key", [D("0.0")], "0", RK)
BR = "a dict from `rate_key` of the line's rate to `(net, tax)`"
a1("byrate_empty", "summary", "by_rate", [[]], {}, "An empty list gives `{}`.")
a1("byrate_per_line_tax", "summary", "by_rate", [[[250, 1], [250, D("1.0")], [505, 20]]],
   {"1": [500, 6], "20": [505, 101]}, "not the tax of the summed net")
a1("byrate_same_rate", "summary", "by_rate", [[[100, 5], [100, D("5.00")]]], {"5": [200, 10]},
   "Lines whose rates are equal as numbers share one entry.")
a1("byrate_discount_credit", "summary", "by_rate", [[[505, 20], [505, D("20.0")], [-505, 5]], 10],
   {"20": [910, 182], "5": [-505, -25]}, "`net` is the sum of the lines' discounted nets")
a1("byrate_frac_rate", "summary", "by_rate", [[[1999, D("8.250")], [1999, D("8.25")]]], {"8.25": [3998, 330]}, BR)
_RENDER = "\n".join([
    "LINE            NET          TAX        TOTAL",
    "1             17.99         3.60        21.59",
    "2              4.55         0.91         5.46",
    "TOTAL         22.54         4.51        27.05",
])
a1("render_rows", "report", "render", [[[1999, 20], [505, 20]], 10], _RENDER,
   "The `TOTAL` row equals `invoice.total(lines, discount_pct)`.")
CASES["a1"] = _a1

# ---------------------------------------------------------------- A2
_a2 = []


def a2(cid, mod, fn, args, expected, spec):
    _a2.append((cid, "call", [mod, fn, list(args)], expected, spec))


P = "an aware datetime in UTC for the instant `s` names"
a2("ts_plus_530", "parse", "parse_ts", ["2027-03-14T09:30:00+05:30"], utc("2027-03-14T04:00:00+00:00"), P)
a2("ts_minus_8", "parse", "parse_ts", ["2027-03-14T09:30:00-08:00"], utc("2027-03-14T17:30:00+00:00"), P)
a2("ts_utc", "parse", "parse_ts", ["2027-03-14T09:30:00+00:00"], utc("2027-03-14T09:30:00+00:00"), "Its `utcoffset()` equals `timedelta(0)`")
a2("ts_year_roll", "parse", "parse_ts", ["2027-12-31T23:30:00-05:00"], utc("2028-01-01T04:30:00+00:00"), P)
a2("line_fields", "parse", "parse_line", ["alice, 2027-03-14T09:30:00+00:00 ,FAILED"],
   {"user": "alice", "ts": "2027-03-14T09:30:00+00:00", "status": "FAILED"}, "Each field is stripped of surrounding spaces.")
a2("line_two_fields", "parse", "parse_line", ["alice,2027-03-14T09:30:00+00:00"], EXC("ValueError"),
   "A line that does not have exactly three fields raises ValueError.")
a2("line_four_fields", "parse", "parse_line", ["a,b,c,d"], EXC("ValueError"),
   "A line that does not have exactly three fields raises ValueError.")
a2("lines_skip", "parse", "parse_lines",
   ["# header\n\nalice,2027-03-14T09:30:00+00:00,FAILED\n  # note\nbob,2027-03-14T09:31:00+00:00,OK\n"],
   [{"user": "alice", "ts": "2027-03-14T09:30:00+00:00", "status": "FAILED"},
    {"user": "bob", "ts": "2027-03-14T09:31:00+00:00", "status": "OK"}],
   "blank lines and lines whose first non-space character is `#` are skipped")
S, E = DT("2027-03-14T09:00:00+00:00"), DT("2027-03-14T11:00:00+00:00")
W = "half-open, `start <= t < end`"
a2("win_start_in", "window", "in_window", [S, S, E], True, W)
a2("win_end_out", "window", "in_window", [E, S, E], False, W)
a2("win_before_end", "window", "in_window", [DT("2027-03-14T10:59:59+00:00"), S, E], True, W)
a2("win_before_start", "window", "in_window", [DT("2027-03-14T08:59:59+00:00"), S, E], False, W)
a2("win_offset_start", "window", "in_window", [DT("2027-03-14T14:30:00+05:30"), S, E], True, W)
a2("win_offset_end", "window", "in_window", [DT("2027-03-14T16:30:00+05:30"), S, E], False, W)
a2("day_window", "window", "day_window", ["2027-03-14"],
   [utc("2027-03-14T00:00:00+00:00"), utc("2027-03-15T00:00:00+00:00")],
   "the pair `(start, end)` of aware UTC datetimes at 00:00 of that day and 00:00 of the next day")
a2("day_window_year", "window", "day_window", ["2027-12-31"],
   [utc("2027-12-31T00:00:00+00:00"), utc("2028-01-01T00:00:00+00:00")],
   "the pair `(start, end)` of aware UTC datetimes at 00:00 of that day and 00:00 of the next day")
O = "True when the two half-open windows share an instant"
a2("overlap_touching", "window", "overlaps",
   [DT("2027-03-14T09:00:00+00:00"), DT("2027-03-14T10:00:00+00:00"), DT("2027-03-14T10:00:00+00:00"), DT("2027-03-14T11:00:00+00:00")], False, O)
a2("overlap_partial", "window", "overlaps",
   [DT("2027-03-14T09:00:00+00:00"), DT("2027-03-14T10:30:00+00:00"), DT("2027-03-14T10:00:00+00:00"), DT("2027-03-14T11:00:00+00:00")], True, O)
a2("overlap_inside", "window", "overlaps",
   [DT("2027-03-14T09:00:00+00:00"), DT("2027-03-14T12:00:00+00:00"), DT("2027-03-14T10:00:00+00:00"), DT("2027-03-14T11:00:00+00:00")], True, O)


def ev(user, ts, status="FAILED"):
    return {"user": user, "ts": ts, "status": status}


MG = "Returns the shortest list of disjoint non-empty windows that covers the same instants, sorted by start."


def w(a, b):
    return [DT("2027-03-14T%s:00+00:00" % a), DT("2027-03-14T%s:00+00:00" % b)]


def uw(a, b):
    return [utc("2027-03-14T%s:00+00:00" % a), utc("2027-03-14T%s:00+00:00" % b)]


a2("overlap_empty_inside", "window", "overlaps",
   [DT("2027-03-14T10:30:00+00:00"), DT("2027-03-14T10:30:00+00:00"), DT("2027-03-14T10:00:00+00:00"), DT("2027-03-14T11:00:00+00:00")],
   False, "A window whose start is not before its end is empty and overlaps nothing.")
a2("overlap_reversed", "window", "overlaps",
   [DT("2027-03-14T10:45:00+00:00"), DT("2027-03-14T10:15:00+00:00"), DT("2027-03-14T10:00:00+00:00"), DT("2027-03-14T11:00:00+00:00")],
   False, "A window whose start is not before its end is empty and overlaps nothing.")
a2("overlap_second_empty", "window", "overlaps",
   [DT("2027-03-14T10:00:00+00:00"), DT("2027-03-14T11:00:00+00:00"), DT("2027-03-14T10:30:00+00:00"), DT("2027-03-14T10:30:00+00:00")],
   False, "A window whose start is not before its end is empty and overlaps nothing.")
a2("merge_unsorted_touching", "window", "merge", [[w("10:00", "11:00"), w("09:00", "10:00")]], [uw("09:00", "11:00")], MG)
a2("merge_disjoint_unsorted", "window", "merge", [[w("12:00", "13:00"), w("09:00", "10:00")]], [uw("09:00", "10:00"), uw("12:00", "13:00")], MG)
a2("merge_gap_kept", "window", "merge", [[w("09:00", "10:00"), w("10:30", "11:00")]], [uw("09:00", "10:00"), uw("10:30", "11:00")], MG)
a2("merge_chain", "window", "merge", [[w("10:00", "11:00"), w("09:00", "10:30"), w("10:45", "11:30")]], [uw("09:00", "11:30")], MG)
a2("merge_nested", "window", "merge", [[w("09:00", "12:00"), w("10:00", "11:00")]], [uw("09:00", "12:00")], MG)
a2("merge_drops_empty", "window", "merge", [[w("09:00", "10:00"), w("10:30", "10:30"), w("10:30", "10:15")]], [uw("09:00", "10:00")],
   "Empty windows are dropped.")
a2("merge_empty_list", "window", "merge", [[]], [], MG)
FU = "the sorted list of distinct users with at least one FAILED event in the window"
_off = [ev("alice", "2027-03-14T14:30:00+05:30"), ev("bob", "2027-03-14T03:00:00-08:00"),
        ev("carol", "2027-03-14T02:30:00-08:00"), ev("dave", "2027-03-14T14:29:59+05:30")]
a2("failed_offsets", "report", "failed_users", [_off, S, E], ["alice", "carol"], FU)
a2("failed_visible", "report", "failed_users",
   [[ev("alice", "2027-03-14T10:00:00+00:00"), ev("bob", "2027-03-14T11:00:00+00:00"), ev("carol", "2027-03-14T10:30:00+00:00", "OK")], S, E],
   ["alice"], FU)
a2("failed_sorted", "report", "failed_users",
   [[ev("alice", "2027-03-14T10:00:00+00:00"), ev("Bob", "2027-03-14T10:01:00+00:00"), ev("Zed", "2027-03-14T10:02:00+00:00")], S, E],
   ["Bob", "Zed", "alice"], 'so `"Zed"` comes before `"alice"`')
a2("failed_distinct", "report", "failed_users",
   [[ev("alice", "2027-03-14T10:00:00+00:00"), ev("alice", "2027-03-14T10:05:00+00:00")], S, E], ["alice"], FU)
a2("failed_status_exact", "report", "failed_users",
   [[ev("alice", "2027-03-14T10:00:00+00:00", "failed"), ev("bob", "2027-03-14T10:00:00+00:00", "OK")], S, E], [],
   "`status` is compared exactly: only the text `FAILED` is a failure")
_ea = [ev("alice", "2027-03-14T10:00:00+00:00")]
_eb = [ev("bob", "2027-03-14T10:30:00+00:00")]
_a2.append(("failed_independent", "seq",
            [[["report", "failed_users", [_ea, S, E]], ["report", "failed_users", [_eb, S, E]]]],
            [["alice"], ["bob"]], "Each call is independent of every earlier call."))
a2("counts_basic", "report", "failure_counts",
   [[ev("alice", "2027-03-14T10:00:00+00:00"), ev("alice", "2027-03-14T14:30:00+05:30"), ev("bob", "2027-03-14T10:30:00+00:00"),
     ev("bob", "2027-03-14T11:00:00+00:00"), ev("carol", "2027-03-14T10:00:00+00:00", "OK")], S, E],
   {"alice": 2, "bob": 1}, "a dict of user to the number of FAILED events in the window")
_top = ([ev("bob", "2027-03-14T10:0%d:00+00:00" % i) for i in range(3)]
        + [ev("Zed", "2027-03-14T10:1%d:00+00:00" % i) for i in range(2)]
        + [ev("alice", "2027-03-14T10:2%d:00+00:00" % i) for i in range(2)]
        + [ev("carl", "2027-03-14T10:30:00+00:00")])
a2("top_default", "report", "top_users", [_top, S, E], ["bob", "Zed", "alice"],
   "users with equal counts are ordered by name in plain code-point order")
a2("top_one", "report", "top_users", [_top, S, E, 1], ["bob"], "the `n` users with the most FAILED events in the window, most first")
a2("top_four", "report", "top_users", [_top, S, E, 4], ["bob", "Zed", "alice", "carl"], "the `n` users with the most FAILED events in the window, most first")
_days = [ev("nora", "2027-03-15T01:00:00+05:30"), ev("omar", "2027-03-14T22:00:00-05:00"),
         ev("pia", "2027-03-15T00:00:00+00:00"), ev("quin", "2027-03-14T23:59:59+00:00")]
_a2.append(("day_pair", "seq",
            [[["report", "failed_on_day", [_days, "2027-03-14"]], ["report", "failed_on_day", [_days, "2027-03-15"]]]],
            [["nora", "quin"], ["omar", "pia"]], "`failed_users` for the UTC day `day` (`YYYY-MM-DD`)"))
CASES["a2"] = _a2

# ---------------------------------------------------------------- A3
_a3 = []
D0 = {"A": {"on_hand": 5, "reserved": 2}, "B": {"on_hand": 4, "reserved": 0}}


def a3(cid, scen, args, expected, spec):
    _a3.append((cid, scen, args, expected, spec))


def op(mod, fn, data, *args):
    return [data, mod, fn, list(args)]


def st(a_res, b_res=0, a_hand=5, b_hand=4):
    return {"A": {"on_hand": a_hand, "reserved": a_res}, "B": {"on_hand": b_hand, "reserved": b_res}}


def res(ret=None, exc=None, data=None):
    return {"ret": ret, "exc": exc, "data": data}


RV = "reserving exactly the available units is allowed"
a3("reserve_exact", "a3_op", op("orders", "reserve", D0, "A", 3), res(None, None, st(5)), RV)
a3("reserve_over", "a3_op", op("orders", "reserve", D0, "A", 4), res(None, "OutOfStock", st(2)),
   "Raises `OutOfStock` if `qty` is greater than the units available")
a3("reserve_all_of_b", "a3_op", op("orders", "reserve", D0, "B", 4), res(None, None, st(2, 4)), RV)
a3("reserve_zero", "a3_op", op("orders", "reserve", D0, "A", 0), res(None, "ValueError", st(2)), "`qty` must be a positive int, otherwise ValueError")
a3("reserve_float", "a3_op", op("orders", "reserve", D0, "A", 1.5), res(None, "ValueError", st(2)), "`qty` must be a positive int, otherwise ValueError")
a3("reserve_unknown", "a3_op", op("orders", "reserve", D0, "Z", 1), res(None, "KeyError", st(2)), "An unknown sku raises KeyError.")
a3("release_ok", "a3_op", op("orders", "release", D0, "A", 2), res(None, None, st(0)), "subtracts `qty` from `reserved`")
QV = "`qty` must be a positive int, otherwise ValueError (checked before the sku, as in `reserve`)"
a3("release_zero", "a3_op", op("orders", "release", D0, "A", 0), res(None, "ValueError", D0), QV)
a3("release_negative", "a3_op", op("orders", "release", D0, "A", -1), res(None, "ValueError", D0), QV)
a3("release_float", "a3_op", op("orders", "release", D0, "A", 1.5), res(None, "ValueError", D0), QV)
a3("release_bad_qty_unknown_sku", "a3_op", op("orders", "release", D0, "Z", 0), res(None, "ValueError", D0), QV)
a3("release_unknown_sku", "a3_op", op("orders", "release", D0, "Z", 1), res(None, "KeyError", D0), "an unknown sku raises KeyError")
a3("cancel_bad_qty_whole", "a3_op", op("orders", "cancel", D0, [["A", 1], ["A", 0]]), res(None, "ValueError", D0),
   "releases every line inside one Transaction, all or nothing")
a3("release_too_many", "a3_op", op("orders", "release", D0, "A", 3), res(None, "ValueError", st(2)),
   "Releasing more than is reserved raises ValueError and changes nothing.")
a3("place_ok", "a3_op", op("orders", "place", D0, [["A", 2], ["B", 4]]), res(6, None, st(4, 4)),
   "Returns the total number of units reserved (0 for no lines).")
a3("place_second_fails", "a3_op", op("orders", "place", D0, [["A", 1], ["B", 5]]), res(None, "OutOfStock", D0),
   "all or nothing: if any line fails, no line stays reserved and the exception propagates to the caller")
a3("place_third_fails", "a3_op", op("orders", "place", D0, [["A", 1], ["B", 2], ["A", 5]]), res(None, "OutOfStock", D0),
   "all or nothing: if any line fails, no line stays reserved and the exception propagates to the caller")
a3("place_unknown_second", "a3_op", op("orders", "place", D0, [["A", 1], ["Z", 1]]), res(None, "KeyError", D0),
   "all or nothing: if any line fails, no line stays reserved and the exception propagates to the caller")
a3("place_last_unit", "a3_op", op("orders", "place", D0, [["B", 1], ["A", 3]]), res(4, None, st(5, 1)), RV)
a3("place_empty", "a3_op", op("orders", "place", D0, []), res(0, None, D0), "(0 for no lines)")
a3("cancel_ok", "a3_op", op("orders", "cancel", D0, [["A", 1], ["A", 1]]), res(2, None, st(0)),
   "Returns the total number of units released.")
a3("cancel_fails_whole", "a3_op", op("orders", "cancel", D0, [["A", 1], ["B", 1]]), res(None, "ValueError", D0),
   "releases every line inside one Transaction, all or nothing")
a3("snapshot_independent", "a3_snapshot", [D0, "A", 1], {"before": D0, "after": D0},
   "Later changes to the store, including changes to `reserved` counts, never change a snapshot.")
a3("restore_independent", "a3_restore", [D0], {"snap": D0, "mid": st(2, 2), "again": D0},
   "The snapshot stays independent and can be restored again.")
a3("store_init_copy", "a3_init", [{"A": {"on_hand": 1}}], {"data": {"A": {"on_hand": 1, "reserved": 1}}, "given": {"A": {"on_hand": 1}}},
   "The store keeps its own copy of what it was given.")
a3("store_add_stock", "a3_basic", [D0], {"data": {"A": {"on_hand": 8, "reserved": 2}, "B": {"on_hand": 4, "reserved": 0},
                                            "C": {"on_hand": 7, "reserved": 0}}, "avail": [6, 7]},
   "adds `qty` to `on_hand`, creating the sku if needed")
a3("txn_runtime_error", "a3_txn", [D0, "RuntimeError"], {"exc": "RuntimeError", "data": D0},
   "restores the snapshot and lets the exception propagate to the caller, whatever its type")
a3("txn_key_error", "a3_txn", [D0, "KeyError"], {"exc": "KeyError", "data": D0},
   "restores the snapshot and lets the exception propagate to the caller, whatever its type")
a3("txn_out_of_stock", "a3_txn", [D0, "OutOfStock"], {"exc": "OutOfStock", "data": D0},
   "restores the snapshot and lets the exception propagate to the caller, whatever its type")
a3("txn_reuse", "a3_reuse", [D0], {"kept": st(3), "final": st(3)},
   "A Transaction object can be used again.")
a3("txn_exit_values", "a3_exit", [D0], [False, False],
   "lets the exception propagate to the caller, whatever its type")
a3("short_sum", "a3_op", op("report", "shortfalls", D0, [["A", 5], ["B", 2], ["A", 1]]), res({"A": 3}, None, D0),
   "the qty summed per sku, minus the units available")
a3("short_unknown_sku", "a3_op", op("report", "shortfalls", D0, [["A", 5], ["Z", 2]]), res({"A": 2, "Z": 2}, None, D0),
   "A sku the store does not know has 0 units available, so its whole quantity is short.")
a3("short_unknown_only", "a3_op", op("report", "shortfalls", D0, [["Z", 1], ["Z", 1]]), res({"Z": 2}, None, D0),
   "A sku the store does not know has 0 units available, so its whole quantity is short.")
a3("low_three", "a3_op", op("report", "low_stock", D0, 3), res(["A"], None, D0),
   "the sorted list of skus whose available units are at most `threshold`")
a3("low_four", "a3_op", op("report", "low_stock", D0, 4), res(["A", "B"], None, D0),
   "the sorted list of skus whose available units are at most `threshold`")
a3("low_zero", "a3_op", op("report", "low_stock", D0, 0), res([], None, D0),
   "the sorted list of skus whose available units are at most `threshold`")
CASES["a3"] = _a3


def wire(task):
    """Cases in the form the child receives (no expected values)."""
    return [{"id": c[0], "scen": c[1], "args": c[2]} for c in CASES[task]]
