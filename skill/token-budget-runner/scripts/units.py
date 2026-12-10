#!/usr/bin/env python3
"""Convert usage into readable units: tokens, % of your plan window, credits, dollars.

  units.py show --tokens N | --usd X | --usage-json '{...}' [--model ID] [--unit U] [--advanced]
  units.py calibrate --percent P --window 5h|week [--effective-tokens N]
  units.py credits --usd X | --tokens N --model ID
Prices come from models.json (list price). Credits are billed at API list price, so credits = USD.
"""
import argparse
import datetime
import json
import os
import statistics
import subprocess
import sys

import prefs

HERE = os.path.dirname(os.path.abspath(__file__))
WINDOWS = {"5h": "5-hour", "week": "weekly"}
W_CACHE_1H, W_CACHE_5M, W_READ, W_OUT = 2.0, 1.25, 0.1, 5.0  # same weights as tbr.py


def _num(usage, *names):
    for n in names:
        if usage.get(n):
            return float(usage[n])
    return 0.0


def split(usage):
    """Normalise a usage dict (tbr or API key names) -> input, cache_write_5m, cache_write_1h, cache_read, output."""
    u = usage.get("tokens", usage)
    cw = _num(u, "cacheWrite", "cache_creation_input_tokens")
    w1h = _num(u, "cache_write_1h")
    w5m = _num(u, "cache_write_5m")
    if not (w1h or w5m):
        w1h = cw  # tbr.py counts cache writes at the 1h weight when the split is unknown
    return {"input": _num(u, "input", "input_tokens"), "cache_write_5m": w5m, "cache_write_1h": w1h,
            "cache_read": _num(u, "cacheRead", "cache_read_input_tokens"), "output": _num(u, "output", "output_tokens")}


def read_weight(model=None):
    """What a cached input token costs relative to a fresh one on this model (0.1, 0.05 or 0.025: the price table
    in models.json); 0.1 when the model is not given or not in the table."""
    if not model:
        return W_READ
    import token_counter as tc
    return tc.rate(model)[0]


def effective_tokens(usage, model=None):
    """Cost in fresh-input-token units. Give the model: cache reads weigh 0.1 on some models and as little as
    0.025 on others, and without it the 0.1 of the oldest price card is used."""
    s = split(usage)
    return (s["input"] + W_CACHE_1H * s["cache_write_1h"] + W_CACHE_5M * s["cache_write_5m"]
            + read_weight(model) * s["cache_read"] + W_OUT * s["output"])


def load_prices():
    with open(os.path.join(HERE, "models.json"), encoding="utf-8") as f:
        return json.load(f)["models"]


def cost_usd(usage, model):
    """List-price cost in USD, or None when the model's price is unknown/null. Falls back to a reported cost."""
    prices = load_prices()
    price = (prices.get(model) or {}).get("price_per_mtok")
    if price is None and model:      # an id with a date or provider prefix: the row the price table gives it
        import token_counter as tc
        row = tc.table_id(model)
        price = (prices.get(row[0]) or {}).get("price_per_mtok") if row else None
    price = price or {}
    s = split(usage)
    if any(price.get(k) is None for k in s if s[k]):
        reported = usage.get("total_cost_usd", usage.get("cost_usd"))
        return float(reported) if reported is not None else None
    return sum(s[k] * price[k] for k in s) / 1e6


# ------------------------------------------------------------------ calibration

def calibration_path():
    return os.path.join(prefs.alltime_dir(), "calibration.json")


def read_calibration():
    try:
        with open(calibration_path(), encoding="utf-8") as f:
            return json.load(f).get("readings", [])
    except (OSError, ValueError, AttributeError):
        return []


def add_reading(percent, window, tokens):
    readings = read_calibration()
    readings.append({"time": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                     "window": window, "percent": float(percent), "effective_tokens_measured": float(tokens)})
    os.makedirs(prefs.alltime_dir(), exist_ok=True)
    with open(calibration_path(), "w", encoding="utf-8") as f:
        json.dump({"readings": readings}, f, indent=2)
    return readings


def _ratio_samples(readings):
    """Percent per effective token: deltas between consecutive readings, else each reading from zero."""
    pairs = [(r["percent"], r["effective_tokens_measured"]) for r in readings]
    deltas = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(pairs, pairs[1:]) if b[0] > a[0] and b[1] > a[1]]
    return [p / t for p, t in (deltas or pairs) if t > 0 and p > 0]


def usage_ratio(window=None):
    """Return {'window','ratio' (percent per token),'limit_tokens','n'} or None. Prefers the 5h window."""
    readings = read_calibration()
    for w in ([window] if window else ["5h", "week"]):
        samples = _ratio_samples([r for r in readings if r.get("window") == w])
        if samples:
            ratio = statistics.median(samples)
            return {"window": w, "ratio": ratio, "limit_tokens": 100.0 / ratio, "n": len(samples),
                    "low": min(samples), "high": max(samples)}
    return None


# ------------------------------------------------------------------ measured priors

def measured_prior():
    """defaults/measured.json: what this repo's own runs measured (dollars per weekly point and so on), or {}."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "defaults", "measured.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def prior_percent_range(usd):
    """(low %, high %) of the weekly limit that `usd` of list-price usage used in the measured runs, or None."""
    p = measured_prior().get("weekly_usd_per_point")
    if not p or not usd or usd <= 0:
        return None
    return usd / p["high"], usd / p["low"]


# ------------------------------------------------------------------ display

def human(n):
    n = float(n)
    for div, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(n) >= div:
            return ("%.1f" % (n / div)).rstrip("0").rstrip(".") + suffix
    return "%d" % round(n)


def usd_text(x):
    return "$%.2f" % x if x >= 0.01 else "$%.4f" % x


def _unit(pref):
    return (pref or {}).get("display.unit", "usage_percent")


def show(amount, kind="tokens", pref=None, model=None, advanced=None):
    """Readable text. amount: effective tokens (kind 'tokens'), USD (kind 'usd'), or a usage dict (kind 'usage')."""
    pref = pref if pref is not None else prefs.load()
    advanced = pref.get("display.advanced", False) if advanced is None else advanced
    usage = amount if kind == "usage" else None
    tokens = effective_tokens(usage, model) if usage else (float(amount) if kind == "tokens" else None)
    usd = cost_usd(usage, model) if usage and model else (float(amount) if kind == "usd" else None)
    unit, cal = _unit(pref), usage_ratio()
    if tokens is not None and cal and unit in ("usage_percent", "percent"):
        w = WINDOWS[cal["window"]]
        text = "about %s%% of your %s limit (≈ %s tokens)" % (_pct(tokens * cal["ratio"]), w, human(tokens))
    elif unit in ("credits", "dollars") and usd is not None:
        text = ("about %s credits (≈ %s at API list price)" % (_credits(usd), usd_text(usd))) if unit == "credits" \
            else usd_text(usd) + " at API list price"
    elif unit in ("credits", "dollars") and tokens is not None:
        text = "%s tokens (price unknown, so no %s figure)" % (human(tokens), unit)
    elif usd is not None and unit in ("usage_percent", "percent") and prior_percent_range(usd):
        lo, hi = prior_percent_range(usd)
        text = ("about %s to %s%% of your weekly limit (ESTIMATED from %d earlier readings on one account, ±1 point rounding; "
                "add one /usage reading with units.py calibrate to use your own)" % (_pct(lo), _pct(hi), measured_prior()["weekly_usd_per_point"]["n"]))
        if tokens is not None:
            text += " (≈ %s tokens)" % human(tokens)
    elif tokens is not None and unit in ("usage_percent", "percent"):
        text = "%s tokens — add one /usage reading (units.py calibrate) to see this as a %%" % human(tokens)
    elif tokens is not None:
        text = "%s tokens" % human(tokens)
    else:
        text = usd_text(usd)
    if advanced and usage:
        text += "\n" + _advanced(usage, tokens, cal, model)
    return text


def _pct(x):
    return ("%.0f" % x) if x >= 10 else ("%.1f" % x).rstrip("0").rstrip(".")


def _credits(usd):
    return ("%.0f" % usd) if usd >= 10 else ("%.2f" % usd)


def _advanced(usage, tokens, cal, model=None):
    s = split(usage)
    lines = ["  raw: input %s, cache write 5m %s, 1h %s, cache read %s, output %s" % tuple(
        human(s[k]) for k in ("input", "cache_write_5m", "cache_write_1h", "cache_read", "output")),
        "  weights: input 1, cache write 1h %g / 5m %g, cache read %g, output %g; effective %s" % (
            W_CACHE_1H, W_CACHE_5M, read_weight(model), W_OUT, human(tokens))]
    if cal:
        lines.append("  ratio: %.3g%% per 1M effective tokens (%s window, %d reading(s), range %.3g-%.3g)" % (
            cal["ratio"] * 1e6, cal["window"], cal["n"], cal["low"] * 1e6, cal["high"] * 1e6))
    else:
        lines.append("  ratio: none yet (no calibration readings)")
    return "\n".join(lines)


def credits_needed(cost_usd_, tokens_total, remaining_percent=0.0):
    """Credits to buy for a goal of tokens_total effective tokens costing cost_usd_, given remaining plan %."""
    cal = usage_ratio()
    if not cal or not tokens_total or remaining_percent <= 0:
        return max(0.0, cost_usd_)
    covered_tokens = min(tokens_total, remaining_percent / cal["ratio"])
    return max(0.0, cost_usd_ * (1 - covered_tokens / tokens_total))


# ------------------------------------------------------------------ CLI

def measured_tokens(window):
    since = "5h" if window == "5h" else "7d"
    try:
        out = subprocess.run([sys.executable, os.path.join(HERE, "token_counter.py"), "--effective", "--since", since,
                              "--json"], capture_output=True, text=True, timeout=120)
        data = json.loads(out.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return _find_effective(data)


def _find_effective(node):
    """Sum 'effective' values found in token_counter JSON output (shape-tolerant)."""
    if isinstance(node, dict):
        if isinstance(node.get("effective"), (int, float)) and not isinstance(node.get("effective"), bool):
            return float(node["effective"])
        parts = [_find_effective(v) for v in node.values()]
    elif isinstance(node, list):
        parts = [_find_effective(v) for v in node]
    else:
        return None
    parts = [p for p in parts if p is not None]
    return sum(parts) if parts else None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true", help="machine output")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("show")
    s.add_argument("--tokens")
    s.add_argument("--usd", type=float)
    s.add_argument("--usage-json")
    s.add_argument("--model")
    s.add_argument("--unit", choices=["usage_percent", "tokens", "credits", "dollars"])
    s.add_argument("--advanced", action="store_true")
    c = sub.add_parser("calibrate")
    c.add_argument("--percent", type=float, required=True)
    c.add_argument("--window", choices=list(WINDOWS), required=True)
    c.add_argument("--effective-tokens", type=float)
    k = sub.add_parser("credits")
    k.add_argument("--usd", type=float)
    k.add_argument("--tokens")
    k.add_argument("--model")
    a = ap.parse_args(argv)
    if a.cmd == "calibrate":
        tokens = a.effective_tokens if a.effective_tokens is not None else measured_tokens(a.window)
        if not tokens:
            print("Could not measure tokens automatically; pass --effective-tokens N.", file=sys.stderr)
            return 2
        add_reading(a.percent, a.window, tokens)
        cal = usage_ratio(a.window)
        print("Saved: %s%% of the %s limit = %s effective tokens. Estimated full limit ≈ %s tokens." % (
            _pct(a.percent), WINDOWS[a.window], human(tokens), human(cal["limit_tokens"])))
        return 0
    pref = prefs.load()
    if a.cmd == "show":
        if a.unit:
            pref["display.unit"] = a.unit
        if a.usage_json:
            print(show(json.loads(a.usage_json), "usage", pref, a.model, a.advanced or None))
        elif a.usd is not None:
            print(show(a.usd, "usd", pref, a.model, a.advanced or None))
        elif a.tokens is not None:
            from tbr import amount
            print(show(amount(a.tokens), "tokens", pref, a.model, a.advanced or None))
        else:
            ap.error("give --tokens, --usd or --usage-json")
        return 0
    # credits
    usd = a.usd
    if usd is None and a.tokens is not None and a.model:
        from tbr import amount
        n = amount(a.tokens)
        usd = cost_usd({"input": n}, a.model)  # tokens treated as input tokens (lower bound)
    if usd is None:
        print("Price unknown for %s: give --usd from a reported cost." % a.model, file=sys.stderr)
        return 2
    print("about %s credits (≈ %s at API list price)" % (_credits(usd), usd_text(usd)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
