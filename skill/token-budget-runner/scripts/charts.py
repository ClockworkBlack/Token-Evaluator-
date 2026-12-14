#!/usr/bin/env python3
"""charts.py - standalone charts (inline SVG in one HTML page) for token-budget-runner.

Python 3.8+ standard library only. Output is self-contained HTML: no JavaScript,
no network, no libraries. It opens in any browser, the Claude desktop/web artifact
viewer, or as a file on a phone. Light and dark mode follow the viewer
(prefers-color-scheme). Every chart has a plain-English takeaway line above it,
direct labels, readable numbers (1.4M, 12%) and a "View as table" fallback.

Values must already be in the user's display unit; every input carries a "unit"
label string ("% of 5-hour limit", "tokens", "credits", "$" ...). Charts never
assume dollars.

CLI
  charts.py render --function F [--chart ID] --data f.json --out f.html [--title T]
  charts.py preview --function F --data f.json --out gallery.html [--all]
  charts.py types [--function F]
  charts.py sample --function F --out f.json
  charts.py shapes [--function F]
  charts.py custom --spec spec.json --data f.json --out f.html
  charts.py save-default --function F --chart ID --scope project|alltime
  charts.py save-default --function F --spec spec.json [--name N] --scope ...
Add --json for machine output and --advanced for file paths / technical detail.

FUNCTIONS (default first) AND JSON INPUT SHAPES
  Every input may also carry "title" and "takeaway" (overrides the generated sentence).

  spend_over_time: line | stacked_area | bars
    {"unit": "% of weekly limit",
     "points": [{"label": "Mon", "value": 12.5,
                 "by_model": {"claude-opus-5-5": 8, "claude-sonnet-5-5": 4.5}}]}
    "value" optional when by_model is given (the sum is used). by_model needed for stacked_area.

  model_whatif: hbar_sorted | dot_range | grouped_effort
    {"unit": "% of 5-hour limit",
     "items": [{"model": "claude-sonnet-5-5", "effort": "medium", "value": 4.2,
                "low": 3.1, "high": 5.6}]}
    "name" optional (defaults to "model - effort"); low/high optional (range of the estimate).

  model_effort_eval: heatmap | scatter_pareto | small_multiples
    {"unit": "% of 5-hour limit",
     "cells": [{"model": "claude-haiku-5-5", "effort": "low", "pass_rate": 0.62,
                "cost": 0.8, "n": 20}]}
    pass_rate is 0..1; cost is per task in the unit.

  budget_status: bullet | donut | burndown
    {"unit": "% of 5-hour limit", "budget": 40, "reserve": 4, "used": 22,
     "burn": [{"label": "step 1", "used": 5}, {"label": "step 2", "used": 12}]}
    budget = allowed to spend; reserve = part of it kept unspent; burn = cumulative used (optional).

  estimate_vs_actual: paired_bars | scatter_diag | error_line
    {"unit": "tokens",
     "tasks": [{"name": "Refactor parser", "estimate": 1200000, "actual": 1450000, "when": "2026-05-01"}]}

  usage_by_project: hbar | treemap | stacked_weeks
    {"unit": "tokens",
     "projects": [{"name": "my-app", "value": 3400000,
                   "weeks": {"W19": 900000, "W20": 1100000}}]}
    "weeks" per project needed for stacked_weeks.

  energy_comparison: hbar | dot | grouped
    {"unit": "Wh", "note": "Rough estimates",
     "items": [{"model": "claude-opus-5-5", "effort": "high", "value": 12.0, "low": 8, "high": 18}]}

CUSTOM CHART (charts.py custom): spec JSON
  {"name": "my-chart", "kind": "bar", "title": "...", "unit": "tokens", "rows": "items",
   "x": "field", "y": "field", "series": "field", "label": "field", "value": "field",
   "row": "field", "col": "field", "low": "field", "high": "field", "target": "field",
   "takeaway": "optional sentence"}
  kind is one of: line, area, bar, hbar, grouped_bar, stacked_bar, scatter, dot, heatmap,
  donut, treemap, bullet. "rows" names the list in the data file (default "rows", else the
  first list found). Fields used per kind:
    line/area: x, y, [series]      bar: x, y             hbar: label, value
    grouped_bar/stacked_bar: x, y, series                scatter: x, y, [label]
    dot: label, value, [low, high] heatmap: row, col, value
    line_dot: label, value, value2, [text, text2, flag, slot, low2, high2, ref]; spec "unit2", "log": true
      (value null = no line, the row's text only, red with a square when flag is true; low2-high2 = a range
      behind the dot; value2 null with text2 = the text alone, e.g. "not measured"; ref = a hollow
      dot on the line's scale, e.g. an advertised price)
    multi_line: x, y, series, [flag, dash, hollow, slot, tip]; spec "log": true (y null = gap,
      flag true = red square at that point, dash true = dashed series, hollow true = hollow dots
      and no line, e.g. an advertised price; slot 0-7 = color)
    donut/treemap: label, value    bullet: label, value, target
"""
import argparse
import html
import json
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

W = 520
EFFORTS = ["low", "medium", "high", "xhigh", "max"]

CATALOG = {
    "spend_over_time": ("Spend over time", [
        ("line", "Line", "One line showing how much you spent in each period."),
        ("stacked_area", "Stacked area by model", "Colored bands stacked up, one per model, so you see who used what."),
        ("bars", "Bars per span", "One bar for each period, easy to compare side by side."),
    ]),
    "model_whatif": ("Model what-if comparison", [
        ("hbar_sorted", "Sorted horizontal bars", "Every model and effort level as a bar, cheapest at the top."),
        ("dot_range", "Dot plot with range", "A dot per option with a line showing the low-to-high range."),
        ("grouped_effort", "Grouped bars by effort", "Models side by side, with bars for each effort level."),
    ]),
    "model_effort_eval": ("Model x effort evaluation", [
        ("heatmap", "Heatmap", "A grid of models and efforts, darker means more tests passed, with cost written in each cell."),
        ("scatter_pareto", "Cost vs pass scatter", "Each option as a dot (cost across, pass rate up) with a line through the best trade-offs."),
        ("small_multiples", "Small-multiple bars", "One small bar chart per model, bars for each effort level."),
    ]),
    "budget_status": ("Budget status", [
        ("bullet", "Progress bar", "How much of your budget you have used, with the reserve marked."),
        ("donut", "Donut", "A ring split into used, held in reserve, and still free."),
        ("burndown", "Burn-down line", "What is left over time compared with an even pace."),
    ]),
    "estimate_vs_actual": ("Estimate vs actual", [
        ("paired_bars", "Paired bars", "For each task, a bar for what was estimated and one for what was used."),
        ("scatter_diag", "Predicted vs actual scatter", "Each task as a dot; dots on the diagonal line were estimated perfectly."),
        ("error_line", "Error over time", "How far off the estimates were, task by task, in percent."),
    ]),
    "usage_by_project": ("Usage by project", [
        ("hbar", "Horizontal bars", "Projects ranked by how much they used."),
        ("treemap", "Treemap", "Projects as tiles; bigger tile means more usage."),
        ("stacked_weeks", "Stacked bars by week", "One bar per week, split by project."),
    ]),
    "energy_comparison": ("Energy comparison (rough estimate)", [
        ("hbar", "Horizontal bars", "Rough energy per option as bars, lowest at the top."),
        ("dot", "Dot plot", "A dot per option with its low-to-high range."),
        ("grouped", "Grouped bars", "Models side by side, bars for each effort level."),
    ]),
}
CUSTOM_KINDS = ["line", "area", "bar", "hbar", "grouped_bar", "stacked_bar", "scatter", "dot",
                "heatmap", "donut", "treemap", "bullet", "line_dot", "multi_line"]
CUSTOM_DESC = {
    "line": "Lines over an ordered x axis", "area": "Filled lines over an ordered x axis",
    "bar": "Vertical bars", "hbar": "Horizontal bars, ranked", "grouped_bar": "Bars grouped side by side",
    "stacked_bar": "Bars split into stacked parts", "scatter": "Dots on two numeric axes",
    "dot": "Dot per item with optional range", "heatmap": "Grid colored by value",
    "donut": "Ring split into shares", "treemap": "Tiles sized by value", "bullet": "Progress against a target",
    "line_dot": "A line per row on one scale and a dot beside it on a second scale",
    "multi_line": "Lines with gaps, marked points and an optional log scale",
}


class ChartError(ValueError):
    pass


# --------------------------------------------------------------------------- formatting
def esc(s):
    return html.escape(str(s), quote=True)


def fmt_num(v):
    a = abs(v)
    if a >= 1e9:
        s, suf = v / 1e9, "B"
        t = ("%.1f" % s).rstrip("0").rstrip(".")
        return t + suf
    if a >= 1e6:
        return ("%.1f" % (v / 1e6)).rstrip("0").rstrip(".") + "M"
    if a >= 1e4:
        return "%.0fk" % (v / 1e3)
    if a >= 1e3:
        return ("%.1f" % (v / 1e3)).rstrip("0").rstrip(".") + "k"
    if a >= 100:
        return "%.0f" % v
    if a >= 10:
        return ("%.1f" % v).rstrip("0").rstrip(".")
    if a >= 1:
        return ("%.2f" % v).rstrip("0").rstrip(".")
    if a == 0:
        return "0"
    return "%.3g" % v


def unit_kind(unit):
    u = (unit or "").strip().lower()
    if "%" in u or "percent" in u:
        return "pct"
    if u in ("$", "usd", "dollar", "dollars"):
        return "usd"
    return "plain"


def fmt_val(v, unit):
    k = unit_kind(unit)
    if k == "pct":
        return fmt_num(v) + "%"
    if k == "usd":
        return ("-$" + fmt_num(-v)) if v < 0 else "$" + fmt_num(v)
    return fmt_num(v)


def fmt_frac(v):
    return "%.0f%%" % (v * 100)


def short_model(m):
    m = str(m)
    return m[7:] if m.startswith("claude-") else m


def trunc(s, n):
    s = str(s)
    return s if len(s) <= n else s[:n - 1] + "…"


def txt_w(s, size=14):
    return len(str(s)) * size * 0.56


def nice_step(raw):
    if raw <= 0:
        return 1.0
    e = math.floor(math.log10(raw))
    f = raw / 10 ** e
    for m in (1, 2, 2.5, 5, 10):
        if f <= m + 1e-9:
            return m * 10 ** e
    return 10 ** (e + 1)


def nice_range(lo, hi, n=4):
    if hi <= lo:
        hi = lo + 1
    step = nice_step((hi - lo) / n)
    return math.floor(lo / step + 1e-9) * step, math.ceil(hi / step - 1e-9) * step, step


def spread(ys, gap, lo, hi):
    order = sorted(range(len(ys)), key=lambda i: ys[i])
    out = list(ys)
    prev = None
    for i in order:
        if prev is not None and out[i] < out[prev] + gap:
            out[i] = out[prev] + gap
        prev = i
    if order and out[order[-1]] > hi:
        shift = out[order[-1]] - hi
        for i in order:
            out[i] -= shift
    for i in order:
        out[i] = max(out[i], lo)
    return out


def num(x, what="value"):
    try:
        v = float(x)
    except (TypeError, ValueError):
        raise ChartError("%s must be a number, got %r" % (what, x))
    if v != v or v in (float("inf"), float("-inf")):
        raise ChartError("%s must be a finite number" % what)
    return v


def need_list(data, key, fn):
    v = data.get(key)
    if not isinstance(v, list) or not v:
        raise ChartError("%s needs a non-empty list under %r (run: charts.py shapes --function %s)" % (fn, key, fn))
    return v


# --------------------------------------------------------------------------- primitives
def T(x, y, s, cls="tx", anchor="start", extra=""):
    return '<text x="%.1f" y="%.1f" class="%s" text-anchor="%s"%s>%s</text>' % (x, y, cls, anchor, extra, esc(s))


def sc(i):
    return min(i, 7) + 1


class Prim:
    def __init__(self, body, h, table, w=W):
        self.body, self.h, self.table, self.w = body, h, table, w


def wrap_svg(prim, title, desc):
    return ('<svg class="chart" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" role="img" '
            'aria-labelledby="t d"><title id="t">%s</title><desc id="d">%s</desc>%s</svg>'
            % (prim.w, prim.h, esc(title), esc(desc), prim.body))


def legend(names, x0, y0, maxw=W - 8, idx=None):
    """Swatch + name row(s). Returns (svg, height used)."""
    out, x, y = [], x0, y0
    for k, n in enumerate(names):
        i = idx[k] if idx else k
        w = 22 + txt_w(n, 14) + 14
        if x + w > maxw and x > x0:
            x, y = x0, y + 22
        cls = "o" if i < 0 else "f%d" % sc(i)
        out.append('<rect x="%.1f" y="%.1f" width="12" height="12" rx="3" class="%s"/>' % (x, y - 11, cls))
        out.append(T(x + 18, y, n, "tx"))
        x += w
    return "".join(out), y - y0 + 22


def yaxis_v(parts, lo, hi, step, y_of, L, R, unit):
    v = lo
    while v <= hi + step * 1e-6:
        y = y_of(v)
        parts.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" class="%s"/>'
                     % (L, W - R, y, y, "axis" if abs(v) < 1e-9 else "grid"))
        parts.append(T(L - 8, y + 5, fmt_val(v, unit) if unit_kind(unit) != "pct" else fmt_num(v) + "%", "ts", "end"))
        v += step


def xticks(cats, n_max=6):
    n = len(cats)
    step = max(1, math.ceil(n / n_max))
    idx = list(range(0, n, step))
    if (n - 1) not in idx and (n - 1) - idx[-1] >= max(1, step * 0.6):
        idx.append(n - 1)
    return idx


def unit_title(unit):
    return T(4, 16, unit, "ts") if unit else ""


def line_chart(cats, series, unit, mode="line", label_peak=True):
    """series: list of (name, vals, dashed, slot) ; mode line|area|stacked."""
    n = len(cats)
    multi = len(series) > 1
    L, R, Tp, B, H = 50, (104 if multi else 40), 34, 34, 320
    allv = [v for _, vals, _, _ in series for v in vals]
    if mode == "stacked":
        tops = [sum(s[1][i] for s in series) for i in range(n)]
        hi, lo = max(tops), 0
    else:
        hi, lo = max(allv), min(0, min(allv))
    lo, hi, step = nice_range(lo, hi * 1.05 if hi > 0 else 1, 4)
    pw, ph = W - L - R, H - Tp - B

    def xo(i):
        return L + (pw / 2 if n == 1 else i * pw / (n - 1))

    def yo(v):
        return Tp + ph - (v - lo) / (hi - lo) * ph
    p = [unit_title(unit)]
    yaxis_v(p, lo, hi, step, yo, L, R, unit)
    for i in xticks(cats):
        p.append(T(xo(i), H - 10, cats[i], "ts", "middle"))
    ends = []
    if mode == "stacked":
        base = [0.0] * n
        for k, (name, vals, _, slot) in enumerate(series):
            top = [base[i] + vals[i] for i in range(n)]
            pts = ["%.1f,%.1f" % (xo(i), yo(top[i])) for i in range(n)]
            pts += ["%.1f,%.1f" % (xo(i), yo(base[i])) for i in range(n - 1, -1, -1)]
            p.append('<polygon points="%s" class="f%d band"><title>%s</title></polygon>' % (" ".join(pts), sc(slot) if slot >= 0 else 0, esc(name)))
            ends.append((yo((base[-1] + top[-1]) / 2), name, slot))
            base = top
    else:
        for k, (name, vals, dashed, slot) in enumerate(series):
            pts = " ".join("%.1f,%.1f" % (xo(i), yo(vals[i])) for i in range(n))
            if mode == "area" and k == 0:
                p.append('<polygon points="%s %.1f,%.1f %.1f,%.1f" class="f%d area"/>' % (pts, xo(n - 1), yo(max(lo, 0)), xo(0), yo(max(lo, 0)), sc(slot)))
            p.append('<polyline points="%s" fill="none" class="k%d ln%s"/>' % (pts, sc(slot), " dash" if dashed else ""))
            ends.append((yo(vals[-1]), name, slot))
            for i in range(n):
                p.append('<circle cx="%.1f" cy="%.1f" r="9" class="hit"><title>%s, %s: %s</title></circle>'
                         % (xo(i), yo(vals[i]), esc(name), esc(cats[i]), esc(fmt_val(vals[i], unit))))
    if multi:
        ys = spread([e[0] + 5 for e in ends], 17, Tp + 6, H - B)
        for (y0, name, slot), y in zip(ends, ys):
            p.append(T(W - R + 8, y, trunc(short_model(name), 13), "tx"))
    else:
        name, vals, _, slot = series[0]
        li = n - 1
        pk = max(range(n), key=lambda i: vals[i])
        for i, tag in ((li, "last"), (pk, "peak")):
            if tag == "peak" and (pk == li or not label_peak):
                continue
            x, y = xo(i), yo(vals[i])
            p.append('<circle cx="%.1f" cy="%.1f" r="5" class="f%d ring"/>' % (x, y, sc(slot)))
            anchor = "end" if i > n * 0.8 and tag == "peak" else "middle"
            if tag == "last":
                p.append(T(x + 9, y + 5, fmt_val(vals[i], unit), "tv"))
            else:
                p.append(T(x, y - 11, fmt_val(vals[i], unit), "tv", anchor))
    if mode == "stacked":
        ys = spread([e[0] + 5 for e in ends], 17, Tp + 6, H - B)
        for (y0, name, slot), y in zip(ends, ys):
            p.append(T(W - R + 8, y, trunc(short_model(name), 13), "tx"))
    table = (["", ] + [s[0] for s in series], [[cats[i]] + [fmt_val(s[1][i], unit) for s in series] for i in range(n)])
    return Prim("".join(p), H, table)


def rtop(x, y, w, h, r=4):
    r = min(r, w / 2, h)
    if h <= 0:
        return ""
    return "M%.1f,%.1f V%.1f A%.1f,%.1f 0 0 1 %.1f,%.1f H%.1f A%.1f,%.1f 0 0 1 %.1f,%.1f V%.1f Z" % (
        x, y + h, y + r, r, r, x + r, y, x + w - r, r, r, x + w, y + r, y + h)


def vbars(cats, series, unit, stacked=False, names=None, slots=None):
    """series: list of (name, vals). Single series => plain bars."""
    n, k = len(cats), len(series)
    slots = slots or list(range(k))
    leg, lh = ("", 0)
    if k > 1:
        leg, lh = legend([s[0] for s in series], 4, 18, idx=slots)
    L, R, Tp, B = 50, 12, 34 + (lh if k > 1 else 0), 34
    H = 320 + (lh if k > 1 else 0)
    totals = [sum(s[1][i] for s in series) for i in range(n)]
    hi = max(totals) if stacked else max(v for s in series for v in s[1] if v is not None)
    top = hi * 1.12 if hi > 0 else 1
    if unit_kind(unit) == "pct" and 0 < hi <= 100:
        top = 100  # a share never needs an axis above 100%
    lo, hi, step = nice_range(0, top, 4)
    pw, ph = W - L - R, H - Tp - B

    def yo(v):
        return Tp + ph - (v - lo) / (hi - lo) * ph
    p = [leg if k > 1 else "", unit_title(unit) if k == 1 else T(4, Tp - 10, unit, "ts")]
    yaxis_v(p, lo, hi, step, yo, L, R, unit)
    slotw = pw / n
    bw = slotw * 0.68 if (stacked or k == 1) else slotw * 0.8 / k
    label_all = (n * (1 if stacked or k == 1 else k)) <= 11
    for i in range(n):
        cx = L + slotw * (i + 0.5)
        if stacked or k == 1:
            base = 0.0
            for j, (name, vals) in enumerate(series):
                v = vals[i]
                if v <= 0:
                    continue
                y1, y0 = yo(base + v), yo(base)
                top = j == k - 1
                tip = "%s, %s: %s" % (name, cats[i], fmt_val(v, unit))
                if top:
                    p.append('<path d="%s" class="f%d"><title>%s</title></path>' % (rtop(cx - bw / 2, y1, bw, y0 - y1), sc(slots[j]) if slots[j] >= 0 else 0, esc(tip)))
                else:
                    p.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" class="f%d seg"><title>%s</title></rect>' % (cx - bw / 2, y1, bw, y0 - y1, sc(slots[j]) if slots[j] >= 0 else 0, esc(tip)))
                if k > 1 and slots[j] < 0:
                    p[-1] = p[-1].replace('class="f0', 'class="o')
                base += v
            if label_all or i in (totals.index(max(totals)), n - 1):
                p.append(T(cx, yo(totals[i]) - 7, fmt_val(totals[i], unit), "tv", "middle"))
        else:
            for j, (name, vals) in enumerate(series):
                v = vals[i]
                if v is None:
                    continue
                x = cx - (k * bw) / 2 + j * bw
                y1, y0 = yo(v), yo(0)
                p.append('<path d="%s" class="f%d"><title>%s, %s: %s</title></path>' % (rtop(x + 1, y1, bw - 2, y0 - y1), sc(slots[j]), esc(name), esc(cats[i]), esc(fmt_val(v, unit))))
                if v == 0 and not label_all:  # a zero bar has no height: say so, or it reads as missing
                    p.append('<rect x="%.1f" y="%.1f" width="%.1f" height="3" class="f%d"><title>%s, %s: 0</title></rect>' % (x + 1, y0 - 3, bw - 2, sc(slots[j]), esc(name), esc(cats[i])))
                    p.append(T(x + bw / 2, y0 - 7, "0", "ts", "middle"))
                if label_all:
                    p.append(T(x + bw / 2, y1 - 6, fmt_num(v), "tv", "middle"))
        if i in xticks(cats, 8) or n <= 8:
            p.append(T(cx, H - 10, trunc(cats[i], 11), "ts", "middle"))
    table = ([""] + [s[0] for s in series], [[cats[i]] + [fmt_val(s[1][i], unit) if s[1][i] is not None else "" for s in series] for i in range(n)])
    return Prim("".join(p), H, table)


def hbars(labels, vals, unit, lows=None, highs=None, dot=False, texts=None):
    n = len(labels)
    ls = [trunc(short_model(x), 30) for x in labels]
    L = int(min(210, max(txt_w(x) for x in ls) + 14))
    vt = []
    for i in range(n):
        t = fmt_val(vals[i], unit)
        if lows and highs and lows[i] is not None and highs[i] is not None and highs[i] > lows[i]:
            t += "  (%s–%s)" % (fmt_num(lows[i]), fmt_num(highs[i]))
        vt.append(texts[i] if texts else t)
    R = int(max(txt_w(t, 14) for t in vt) + 12)
    rowh = 38 if dot else 34
    Tp = 30
    H = Tp + rowh * n + 30
    top = max([vals[i] if not highs or highs[i] is None else max(vals[i], highs[i]) for i in range(n)])
    lo, hi, step = nice_range(0, top * 1.02, 4)
    pw = W - L - R

    def xo(v):
        return L + v / hi * pw
    p = [unit_title(unit)]
    v = 0
    while v <= hi + step * 1e-6:
        x = xo(v)
        p.append('<line x1="%.1f" x2="%.1f" y1="%d" y2="%d" class="%s"/>' % (x, x, Tp - 6, H - 26, "axis" if v == 0 else "grid"))
        p.append(T(x, H - 8, fmt_num(v) + ("%" if unit_kind(unit) == "pct" else ""), "ts", "middle"))
        v += step
    for i in range(n):
        yc = Tp + rowh * i + rowh / 2
        p.append(T(L - 8, yc + 5, ls[i], "tx", "end"))
        tip = "%s: %s" % (labels[i], vt[i])
        if dot:
            lw, hg = (lows[i] if lows else None), (highs[i] if highs else None)
            if lw is not None and hg is not None and hg > lw:
                p.append('<line x1="%.1f" x2="%.1f" y1="%.1f" y2="%.1f" class="k1 rng"/>' % (xo(lw), xo(hg), yc, yc))
            p.append('<circle cx="%.1f" cy="%.1f" r="7" class="f1 ring"><title>%s</title></circle>' % (xo(vals[i]), yc, esc(tip)))
            ex = xo(hg if hg is not None else vals[i]) + 12
        else:
            bh = 20
            w = max(xo(vals[i]) - L, 1)
            p.append('<path d="%s" class="f1"><title>%s</title></path>' % (rtop_h(L, yc - bh / 2, w, bh), esc(tip)))
            ex = xo(vals[i]) + 8
        p.append(T(ex, yc + 5, vt[i], "tv"))
    table = (["", unit or "value"], [[labels[i], vt[i]] for i in range(n)])
    return Prim("".join(p), H, table)


def rtop_h(x, y, w, h, r=4):
    r = min(r, h / 2, w)
    return "M%.1f,%.1f H%.1f A%.1f,%.1f 0 0 1 %.1f,%.1f V%.1f A%.1f,%.1f 0 0 1 %.1f,%.1f H%.1f Z" % (
        x, y, x + w - r, r, r, x + w, y + r, y + h - r, r, r, x + w - r, y + h, x)


def hgroup(cats, series, unit, slots=None):
    n, k = len(cats), len(series)
    slots = slots or list(range(k))
    leg, lh = legend([s[0] for s in series], 4, 18, idx=slots)
    ls = [trunc(c, 26) for c in cats]
    L = int(min(190, max(txt_w(x) for x in ls) + 14))
    vts = [[fmt_val(s[1][i], unit) for i in range(n)] for s in series]
    R = int(max(txt_w(t) for row in vts for t in row) + 10)
    bh, gap = 15, 3
    rowh = k * bh + (k - 1) * gap + 16
    Tp = 18 + lh
    H = Tp + rowh * n + 30
    hi = max(v for s in series for v in s[1])
    lo, hi, step = nice_range(0, hi * 1.02, 4)
    pw = W - L - R

    def xo(v):
        return L + v / hi * pw
    p = [leg]
    v = 0
    while v <= hi + step * 1e-6:
        x = xo(v)
        p.append('<line x1="%.1f" x2="%.1f" y1="%d" y2="%d" class="%s"/>' % (x, x, Tp - 4, H - 26, "axis" if v == 0 else "grid"))
        p.append(T(x, H - 8, fmt_num(v) + ("%" if unit_kind(unit) == "pct" else ""), "ts", "middle"))
        v += step
    p.append(T(W - 4, H - 8, unit if unit_kind(unit) == "plain" else "", "ts", "end") if False else "")
    for i in range(n):
        y0 = Tp + rowh * i + 6
        p.append(T(L - 8, y0 + (k * (bh + gap)) / 2 + 3, ls[i], "tx", "end"))
        for j in range(k):
            y = y0 + j * (bh + gap)
            w = max(xo(series[j][1][i]) - L, 1)
            p.append('<path d="%s" class="f%d"><title>%s, %s: %s</title></path>' % (rtop_h(L, y, w, bh, 3), sc(slots[j]), esc(series[j][0]), esc(cats[i]), esc(vts[j][i])))
            p.append(T(xo(series[j][1][i]) + 7, y + bh - 2, vts[j][i], "tv"))
    table = ([""] + [s[0] for s in series], [[cats[i]] + vts_row(vts, i) for i in range(n)])
    return Prim("".join(p), H, table)


def vts_row(vts, i):
    return [row[i] for row in vts]


RAMP = 7


def heat_chart(rows, cols, grid, note=""):
    """grid[r][c] = (frac 0..1, line1, line2, tip) or None."""
    L, Tp, ch = 118, 40, 62
    ls = [trunc(short_model(r), 18) for r in rows]
    L = int(max(L, txt_w(max(ls, key=len)) + 14))
    cw = (W - L - 8) / len(cols)
    H = Tp + ch * len(rows) + (34 if note else 12)
    p = []
    for c, name in enumerate(cols):
        p.append(T(L + cw * (c + 0.5), Tp - 12, name, "tx", "middle", ' font-weight="600"'))
    for r, name in enumerate(ls):
        p.append(T(L - 8, Tp + ch * r + ch / 2 + 5, name, "tx", "end"))
        for c in range(len(cols)):
            cell = grid[r][c]
            x, y = L + cw * c, Tp + ch * r
            if cell is None:
                p.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%d" class="empty"><title>no data</title></rect>' % (x + 1, y + 1, cw - 2, ch - 2))
                p.append(T(x + cw / 2, y + ch / 2 + 5, "–", "tc ts2", "middle"))
                continue
            f, l1, l2, tip = cell
            k = max(0, min(RAMP - 1, int(f * RAMP)))
            p.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%d" rx="4" class="hc%d"><title>%s</title></rect>' % (x + 1, y + 1, cw - 2, ch - 2, k, esc(tip)))
            fit = next((f for f in (17, 15, 13, 12, 11, 10) if txt_w(l1, f) <= cw - 6), 10)  # a long label shrinks to fit its cell
            p.append(T(x + cw / 2, y + ch / 2 - 2, l1, "tc big ht%d" % k, "middle", "" if fit == 17 else ' style="font-size:%dpx"' % fit))
            if l2:
                p.append(T(x + cw / 2, y + ch / 2 + 17, l2, "tc sml ht%d" % k, "middle"))
    if note:
        p.append(T(4, H - 8, note, "ts"))
    table = ([""] + list(cols), [[rows[r]] + [(" · ".join(x for x in (grid[r][c][1], grid[r][c][2]) if x) if grid[r][c] else "") for c in range(len(cols))] for r in range(len(rows))])
    return Prim("".join(p), H, table)


def panel_bars(panels, unit, axis_label):
    """panels: [(title, [(label, frac 0..1, text, tip)])]. Shared 0..100% axis."""
    L, R, rowh = 78, 96, 26
    H = 12
    p = []
    pw = W - L - R
    y = 8
    for title, rows in panels:
        p.append(T(4, y + 14, short_model(title), "tx", "start", ' font-weight="600"'))
        y += 24
        p.append('<line x1="%d" x2="%d" y1="%d" y2="%d" class="axis"/>' % (L, L, y, y + rowh * len(rows)))
        for lab, f, text, tip in rows:
            p.append(T(L - 8, y + 15, lab, "ts", "end"))
            p.append('<path d="%s" class="f1"><title>%s</title></path>' % (rtop_h(L, y + 3, max(f * pw, 1), 16, 3), esc(tip)))
            p.append(T(L + f * pw + 7, y + 16, text, "tv"))
            y += rowh
        y += 12
    p.append(T(4, y + 10, axis_label, "ts"))
    H = y + 22
    table = (["", "pass rate · cost"], [[short_model(t) + " " + lab, text] for t, rows in panels for lab, _, text, _ in rows])
    return Prim("".join(p), H, table)


def scatter(points, xlabel, ylabel, xfmt, yfmt, diag=False, pareto=None, equal=False, ycap=None):
    """points: dicts x,y,label,slot. pareto: list of (x,y) frontier points sorted by x."""
    L, R, Tp, B, H = 56, 20, 34, 52, 340
    xs, ys = [q["x"] for q in points], [q["y"] for q in points]
    if equal:
        top = max(xs + ys) * 1.05
        xlo, xhi, xst = nice_range(0, top, 4)
        ylo, yhi, yst = xlo, xhi, xst
    else:
        xlo, xhi, xst = nice_range(0, max(xs) * 1.1 if max(xs) > 0 else 1, 4)
        ymin, ymax = min(ys), max(ys)
        pad = (ymax - ymin) * 0.15 or 0.1
        ylo, yhi, yst = nice_range(max(0, ymin - pad), ymax + pad, 4)
        if ycap is not None and yhi > ycap:
            yhi = ycap
    pw, ph = W - L - R, H - Tp - B

    def xo(v):
        return L + (v - xlo) / (xhi - xlo) * pw

    def yo(v):
        return Tp + ph - (v - ylo) / (yhi - ylo) * ph
    p = [T(4, 16, ylabel, "ts")]
    v = ylo
    while v <= yhi + yst * 1e-6:
        p.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" class="grid"/>' % (L, W - R, yo(v), yo(v)))
        p.append(T(L - 8, yo(v) + 5, yfmt(v), "ts", "end"))
        v += yst
    v = xlo
    while v <= xhi + xst * 1e-6:
        p.append('<line x1="%.1f" x2="%.1f" y1="%d" y2="%d" class="grid"/>' % (xo(v), xo(v), Tp, Tp + ph))
        p.append(T(xo(v), H - B + 20, xfmt(v), "ts", "middle"))
        v += xst
    p.append('<line x1="%d" x2="%d" y1="%d" y2="%d" class="axis"/>' % (L, W - R, Tp + ph, Tp + ph))
    p.append(T(L + pw / 2, H - 8, xlabel, "ts", "middle"))
    if diag:
        a, b = max(xlo, ylo), min(xhi, yhi)
        p.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" class="diag"/>' % (xo(a), yo(a), xo(b), yo(b)))
        p.append(T(xo(b) - 6, yo(b) + 20, "spot-on estimate", "ts", "end"))
    if pareto:
        d, px, py = [], None, None
        for (x, y) in pareto:
            d.append(("M" if px is None else "L%.1f,%.1f L" % (xo(x), yo(py))) + "%.1f,%.1f" % (xo(x), yo(y)))
            px, py = x, y
        p.append('<path d="%s" fill="none" class="k4 ln dashp"/>' % " ".join(d))
        p.append(T(xo(pareto[-1][0]) - 4, yo(pareto[-1][1]) - 24, "best trade-offs", "ts", "end"))
    lab = []
    for q in points:
        x, y = xo(q["x"]), yo(q["y"])
        p.append('<circle cx="%.1f" cy="%.1f" r="7" class="f%d ring"><title>%s</title></circle>' % (x, y, sc(q.get("slot", 0)), esc(q.get("tip") or q.get("label", ""))))
        lab.append((x, y, q.get("label", "")))
    if len(points) <= 14:
        yl = spread([y + 5 for _, y, _ in lab], 16, Tp + 8, Tp + ph)
        for (x, y, t), yy in zip(lab, yl):
            if not t:
                continue
            right = x + 11 + txt_w(t) < W - 4
            p.append(T(x + 11 if right else x - 11, yy, t, "tx", "start" if right else "end"))
    table = (["", xlabel, ylabel], [[q.get("label", ""), xfmt(q["x"]), yfmt(q["y"])] for q in points])
    return Prim("".join(p), H, table)


def donut(parts, center_big, center_small, unit):
    """parts: [(name, value, slot)]; slot -1 = track grey, -2 = other grey."""
    tot = sum(v for _, v, _ in parts) or 1
    cx, cy, r, th = 120, 150, 98, 34
    rr = r - th / 2
    C = 2 * math.pi * rr
    p = ['<circle cx="%d" cy="%d" r="%.1f" fill="none" class="trk" stroke-width="%d"/>' % (cx, cy, rr, th)]
    off, rows = 0.0, []
    for name, v, slot in parts:
        ln = C * v / tot
        if v > 0:
            d = max(ln - 2, 0.5) if len([1 for _, vv, _ in parts if vv > 0]) > 1 else ln
            cls = "k%d" % sc(slot) if slot >= 0 else "ko"
            p.append('<circle cx="%d" cy="%d" r="%.1f" fill="none" class="%s" stroke-width="%d" stroke-dasharray="%.2f %.2f" '
                     'stroke-dashoffset="%.2f" transform="rotate(-90 %d %d)"><title>%s: %s</title></circle>'
                     % (cx, cy, rr, cls, th, d, C - d, -off, cx, cy, esc(name), esc(fmt_val(v, unit))))
        off += ln
    p.append(T(cx, cy + 4, center_big, "huge", "middle"))
    p.append(T(cx, cy + 28, center_small, "ts", "middle"))
    y = 90
    for name, v, slot in parts:
        cls = "f%d" % sc(slot) if slot >= 0 else ("trkf" if slot == -1 else "o")
        p.append('<rect x="256" y="%d" width="14" height="14" rx="3" class="%s"/>' % (y - 12, cls))
        p.append(T(278, y, name, "tx"))
        p.append(T(278, y + 22, "%s  ·  %s" % (fmt_val(v, unit), fmt_frac(v / tot)), "tv"))
        y += 56
    table = (["", unit or "value", "share"], [[n, fmt_val(v, unit), fmt_frac(v / tot)] for n, v, _ in parts])
    return Prim("".join(p), 300, table)


def squarify(items, x, y, w, h):
    out, items = [], list(items)

    def worst(r, s):
        tot = sum(a for _, a in r)
        return max(s * s * max(a for _, a in r) / (tot * tot), tot * tot / (s * s * min(a for _, a in r)))
    while items:
        short = min(w, h)
        row = [items[0]]
        i = 1
        while i < len(items) and worst(row + [items[i]], short) <= worst(row, short):
            row.append(items[i])
            i += 1
        items = items[i:]
        tot = sum(a for _, a in row)
        if w >= h:
            cw, yy = tot / h, y
            for k, a in row:
                out.append((k, x, yy, cw, a / cw))
                yy += a / cw
            x += cw
            w -= cw
        else:
            rh, xx = tot / w, x
            for k, a in row:
                out.append((k, xx, y, a / rh, rh))
                xx += a / rh
            y += rh
            h -= rh
    return out


def treemap(items, unit):
    items = [(n, v) for n, v in items if v > 0]
    items.sort(key=lambda t: -t[1])
    tot = sum(v for _, v in items)
    H = 340
    area = (W - 8) * (H - 8)
    cells = squarify([((n, v), v / tot * area) for n, v in items], 4, 4, W - 8, H - 8)
    mx = items[0][1]
    p = []
    for (n, v), x, y, w, h in cells:
        k = max(0, min(RAMP - 1, int(math.sqrt(v / mx) * RAMP * 0.999)))
        p.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="3" class="hc%d"><title>%s: %s (%s)</title></rect>'
                 % (x + 1, y + 1, max(w - 2, 0), max(h - 2, 0), k, esc(n), esc(fmt_val(v, unit)), fmt_frac(v / tot)))
        if w > 70 and h > 46:
            p.append(T(x + 9, y + 24, trunc(n, int((w - 14) / 8)), "tc big ht%d" % k))
            p.append(T(x + 9, y + 44, "%s · %s" % (fmt_val(v, unit), fmt_frac(v / tot)), "tc sml ht%d" % k))
        elif w > 40 and h > 24:
            p.append(T(x + 6, y + 18, trunc(n, max(int((w - 8) / 8), 2)), "tc sml ht%d" % k))
    table = (["", unit or "value", "share"], [[n, fmt_val(v, unit), fmt_frac(v / tot)] for n, v in items])
    return Prim("".join(p), H, table)


def bullet(rows, unit):
    """rows: dicts label,value,target,usable(optional)."""
    L, R, rowh, Tp = 12, 14, 112, 10
    H = Tp + rowh * len(rows) + 34
    pw = W - L - R
    p, tbl = [], []
    for i, r in enumerate(rows):
        v, tg = r["value"], r["target"]
        us = r.get("usable", tg)
        top = max(tg, v) * 1.12
        lo, hi, step = nice_range(0, top, 5)
        y = Tp + rowh * i

        def xo(val):
            return L + val / hi * pw
        p.append(T(L, y + 18, short_model(r["label"]), "tx", "start", ' font-weight="600"'))
        by = y + 38
        p.append('<rect x="%.1f" y="%d" width="%.1f" height="26" rx="4" class="band0"/>' % (xo(0), by, xo(us) - xo(0)))
        if tg > us:
            p.append('<rect x="%.1f" y="%d" width="%.1f" height="26" rx="4" class="band1"><title>kept in reserve: %s</title></rect>' % (xo(us), by, xo(tg) - xo(us), esc(fmt_val(tg - us, unit))))
        p.append('<rect x="%.1f" y="%d" width="%.1f" height="12" rx="3" class="f1"><title>used: %s</title></rect>' % (xo(0), by + 7, max(xo(v) - xo(0), 2), esc(fmt_val(v, unit))))
        p.append('<line x1="%.1f" x2="%.1f" y1="%d" y2="%d" class="tgt"/>' % (xo(tg), xo(tg), by - 6, by + 32))
        p.append(T(xo(v), by - 8, "used " + fmt_val(v, unit), "tv", "end" if xo(v) > W * 0.55 else "start") if abs(xo(v) - xo(tg)) > 90 or True else "")
        p.append(T(xo(tg), by + 52, "budget " + fmt_val(tg, unit), "ts", "end" if xo(tg) > W * 0.6 else "middle"))
        if tg > us:
            p.append(T((xo(us) + xo(tg)) / 2, by + 52 + 18, "reserve", "ts", "middle") if False else "")
        ratio = v / us if us else 0
        icon, word, scls = ("✓", "On track", "ok") if ratio <= 0.8 else (("!", "Close to your limit", "warn") if ratio <= 1 else ("✕", "Over your limit", "bad"))
        p.append(T(L, by + 52, "%s %s" % (icon, word), "st " + scls))
        tbl.append([r["label"], fmt_val(v, unit), fmt_val(tg, unit), fmt_val(us, unit), word])
    p.append(T(L, H - 8, "Grey band = spendable, darker band = reserve you keep unspent", "ts") if any(r["target"] > r.get("usable", r["target"]) for r in rows) else "")
    return Prim("".join(p), H, (["", "used", "budget", "spendable", "status"], tbl))


# --------------------------------------------------------------------------- function builders
def model_label(it):
    if it.get("name"):
        return str(it["name"])
    m, e = it.get("model"), it.get("effort")
    if m and e:
        return "%s · %s" % (short_model(m), e)
    return short_model(m or e or "?")


def order_slots(names):
    return {n: i for i, n in enumerate(names)}


def spend_series(data):
    pts = need_list(data, "points", "spend_over_time")
    cats = [str(p.get("label", i + 1)) for i, p in enumerate(pts)]
    models = {}
    for p in pts:
        for m, v in (p.get("by_model") or {}).items():
            models[m] = models.get(m, 0) + num(v, "by_model value")
    totals = []
    for p in pts:
        if p.get("value") is not None:
            totals.append(num(p["value"], "value"))
        elif p.get("by_model"):
            totals.append(sum(num(v) for v in p["by_model"].values()))
        else:
            raise ChartError("each point needs value or by_model")
    return pts, cats, totals, models


def build_spend(chart, data, unit):
    pts, cats, totals, models = spend_series(data)
    if chart == "line":
        return line_chart(cats, [("total", totals, False, 0)], unit)
    if chart == "bars":
        return vbars(cats, [("total", totals)], unit)
    if not models:
        raise ChartError("stacked_area needs by_model on the points")
    ranked = sorted(models, key=lambda m: -models[m])
    keep, rest = ranked[:6], ranked[6:]
    ser = []
    for i, m in enumerate(keep):
        ser.append((m, [num((p.get("by_model") or {}).get(m, 0)) for p in pts], False, i))
    if rest:
        ser.append(("Other", [sum(num((p.get("by_model") or {}).get(m, 0)) for m in rest) for p in pts], False, -1))
    ser = ser[::-1] if False else ser
    return line_chart(cats, ser, unit, mode="stacked")


def take_spend(data, unit):
    pts, cats, totals, models = spend_series(data)
    tot = sum(totals)
    k = max(range(len(totals)), key=lambda i: totals[i])
    s = "You spent %s in total across %d periods; the busiest was %s at %s." % (fmt_val(tot, unit), len(cats), cats[k], fmt_val(totals[k], unit))
    if models:
        m = max(models, key=lambda x: models[x])
        s += " %s made up %s of it." % (short_model(m), fmt_frac(models[m] / (sum(models.values()) or 1)))
    return s


def whatif_items(data, fn):
    its = need_list(data, "items", fn)
    out = []
    for it in its:
        v = num(it.get("value"), "value")
        out.append(dict(it, _label=model_label(it), _v=v,
                        _lo=None if it.get("low") is None else num(it["low"], "low"),
                        _hi=None if it.get("high") is None else num(it["high"], "high")))
    return out


def grouped_by_effort(items, unit, build=True):
    models, efforts = [], []
    for it in items:
        m, e = short_model(it.get("model") or it["_label"]), str(it.get("effort") or "value")
        if m not in models:
            models.append(m)
        if e not in efforts:
            efforts.append(e)
    efforts.sort(key=lambda e: EFFORTS.index(e) if e in EFFORTS else 99)
    if len(efforts) > 5:
        raise ChartError("too many effort levels for grouped bars (max 5)")
    grid = {}
    for it in items:
        grid[(short_model(it.get("model") or it["_label"]), str(it.get("effort") or "value"))] = it["_v"]
    ser = [(e, [grid.get((m, e)) for m in models]) for e in efforts]
    ser = [(e, [0 if v is None else v for v in vals]) for e, vals in ser]
    return models, ser


def build_whatif(chart, data, unit, fn="model_whatif", energy=False):
    items = whatif_items(data, fn)
    if chart in ("hbar_sorted", "hbar", "dot_range", "dot"):
        items = sorted(items, key=lambda i: i["_v"])
        labels = [i["_label"] for i in items]
        vals = [i["_v"] for i in items]
        if chart in ("hbar_sorted", "hbar"):
            return hbars(labels, vals, unit)
        return hbars(labels, vals, unit, [i["_lo"] for i in items], [i["_hi"] for i in items], dot=True)
    models, ser = grouped_by_effort(items, unit)
    if len(ser) == 1 and len(models) == 1:
        return vbars(models, ser, unit)
    return hgroup(models, ser, unit)


def take_whatif(data, unit, fn="model_whatif", noun="cost"):
    items = sorted(whatif_items(data, fn), key=lambda i: i["_v"])
    a, b = items[0], items[-1]
    if len(items) == 1 or b["_v"] <= 0:
        return "%s comes to %s." % (a["_label"], fmt_val(a["_v"], unit))
    ratio = b["_v"] / a["_v"] if a["_v"] > 0 else None
    s = "%s is the lowest %s at %s" % (a["_label"], noun, fmt_val(a["_v"], unit))
    if ratio and ratio >= 1.05:
        s += ", about %s× less than %s (%s)." % (("%.1f" % ratio).rstrip("0").rstrip("."), b["_label"], fmt_val(b["_v"], unit))
    else:
        s += ", and the others are about the same."
    if fn == "energy_comparison":
        s += " Rough estimate, not a measurement."
    return s


def eval_cells(data):
    cells = need_list(data, "cells", "model_effort_eval")
    out = []
    for c in cells:
        pr = num(c.get("pass_rate"), "pass_rate")
        if not 0 <= pr <= 1:
            raise ChartError("pass_rate must be between 0 and 1")
        out.append(dict(c, _p=pr, _c=num(c.get("cost", 0), "cost"), _m=short_model(c["model"]), _e=str(c["effort"])))
    return out


def build_eval(chart, data, unit):
    cells = eval_cells(data)
    models, efforts = [], []
    for c in cells:
        if c["_m"] not in models:
            models.append(c["_m"])
        if c["_e"] not in efforts:
            efforts.append(c["_e"])
    efforts.sort(key=lambda e: EFFORTS.index(e) if e in EFFORTS else 99)
    by = {(c["_m"], c["_e"]): c for c in cells}
    if chart == "heatmap":
        grid = []
        for m in models:
            row = []
            for e in efforts:
                c = by.get((m, e))
                row.append(None if not c else (c["_p"], fmt_frac(c["_p"]), fmt_val(c["_c"], unit) if c["_c"] else "",
                                               "%s · %s: %s passed, cost %s%s" % (m, e, fmt_frac(c["_p"]), fmt_val(c["_c"], unit), (", n=%s" % c["n"]) if c.get("n") else "")))
            grid.append(row)
        return heat_chart(models, efforts, grid, "Each cell: pass rate, then cost per task (%s)" % (unit or "value"))
    if chart == "scatter_pareto":
        pts = [{"x": c["_c"], "y": c["_p"], "label": "%s %s" % (c["_m"].split("-")[0], c["_e"]), "slot": models.index(c["_m"]),
                "tip": "%s · %s: %s passed, cost %s" % (c["_m"], c["_e"], fmt_frac(c["_p"]), fmt_val(c["_c"], unit))} for c in cells]
        front, best = [], -1
        for q in sorted(pts, key=lambda q: (q["x"], -q["y"])):
            if q["y"] > best:
                front.append((q["x"], q["y"]))
                best = q["y"]
        if len(models) > 3 and len(pts) > 12:
            for q in pts:
                q["label"] = ""
        return scatter(pts, "cost per task (%s)" % (unit or "value"), "pass rate", lambda v: fmt_num(v) + ("%" if unit_kind(unit) == "pct" else ""), fmt_frac, pareto=front if len(front) > 1 else None, ycap=1.0)
    panels = []
    for m in models:
        rows = []
        for e in efforts:
            c = by.get((m, e))
            if c:
                text = fmt_frac(c["_p"]) + (" · " + fmt_val(c["_c"], unit) if c["_c"] else "")
                rows.append((e, c["_p"], text, "%s · %s: %s" % (m, e, text)))
        panels.append((m, rows))
    return panel_bars(panels, unit, "Bar length = pass rate (0–100%%); label also shows cost per task (%s)" % (unit or "value"))


def take_eval(data, unit):
    cells = eval_cells(data)
    best = max(cells, key=lambda c: (c["_p"], -c["_c"]))
    near = [c for c in cells if c["_p"] >= best["_p"] - 0.05]
    cheap = min(near, key=lambda c: c["_c"])
    nm = lambda c: "%s · %s" % (c["_m"], c["_e"])
    s = "%s passes the most (%s)" % (nm(best), fmt_frac(best["_p"]))
    if cheap is not best and best["_c"] > cheap["_c"]:
        s += ", but %s gets within %d points for %s" % (nm(cheap), round((best["_p"] - cheap["_p"]) * 100), fmt_val(cheap["_c"], unit))
        s += " instead of %s." % fmt_val(best["_c"], unit)
    else:
        s += " at %s per task." % fmt_val(best["_c"], unit)
    return s


def budget_vals(data):
    b = num(data.get("budget"), "budget")
    r = num(data.get("reserve", 0), "reserve")
    u = num(data.get("used"), "used")
    if b <= 0:
        raise ChartError("budget must be above 0")
    return b, min(r, b), u


def build_budget(chart, data, unit):
    b, r, u = budget_vals(data)
    usable = b - r
    if chart == "bullet":
        return bullet([{"label": data.get("label", "This task"), "value": u, "target": b, "usable": usable}], unit)
    if chart == "donut":
        free = max(usable - u, 0)
        parts = [("Used", min(u, b), 0), ("Reserve (kept)", r, -2), ("Free to spend", free, -1)]
        if u > usable:
            parts[0] = ("Used (over)", u - 0, 0)
            parts = [parts[0], ("Reserve (kept)", max(r - max(u - usable, 0), 0), -2)]
        big = fmt_frac(u / usable) if usable else fmt_frac(0)
        return donut(parts, big, "of spendable used", unit)
    burn = data.get("burn") or []
    if burn:
        cats = [str(x.get("label", i)) for i, x in enumerate(burn)]
        cum = [num(x["used"], "burn used") for x in burn]
    else:
        cats, cum = ["start", "now"], [0, u]
    cats = ["start"] + cats
    left = [usable] + [usable - c for c in cum]
    n = len(cats)
    ideal = [usable * (1 - i / (n - 1)) for i in range(n)]
    return line_chart(cats, [("left", left, False, 0), ("even pace", ideal, True, 7)], unit)


def take_budget(data, unit):
    b, r, u = budget_vals(data)
    us = b - r
    if u > us:
        return "You are %s over your spendable amount (%s of %s used); the reserve is already being touched." % (fmt_val(u - us, unit), fmt_val(u, unit), fmt_val(us, unit))
    return "You have used %s of %s spendable (%s), leaving %s before the %s reserve." % (fmt_val(u, unit), fmt_val(us, unit), fmt_frac(u / us if us else 0), fmt_val(us - u, unit), fmt_val(r, unit))


def est_tasks(data):
    ts = need_list(data, "tasks", "estimate_vs_actual")
    out = []
    for i, t in enumerate(ts):
        e, a = num(t.get("estimate"), "estimate"), num(t.get("actual"), "actual")
        out.append(dict(t, _n=str(t.get("name", "task %d" % (i + 1))), _e=e, _a=a, _err=((a - e) / e * 100 if e else 0)))
    return out


def build_est(chart, data, unit):
    ts = est_tasks(data)
    if chart == "paired_bars":
        return hgroup([t["_n"] for t in ts], [("Estimated", [t["_e"] for t in ts]), ("Actual", [t["_a"] for t in ts])], unit, slots=[0, 1])
    if chart == "scatter_diag":
        pts = [{"x": t["_e"], "y": t["_a"], "label": trunc(t["_n"], 22), "slot": 0, "tip": "%s: estimated %s, actual %s" % (t["_n"], fmt_val(t["_e"], unit), fmt_val(t["_a"], unit))} for t in ts]
        return scatter(pts, "estimated (%s)" % unit, "actual (%s)" % unit, lambda v: fmt_val(v, unit), lambda v: fmt_val(v, unit), diag=True, equal=True)
    ordered = sorted(ts, key=lambda t: str(t.get("when", ""))) if all(t.get("when") for t in ts) else ts
    cats = [str(t.get("when") or t["_n"])[:10] if t.get("when") else trunc(t["_n"], 8) for t in ordered]
    return line_chart(cats, [("error", [t["_err"] for t in ordered], False, 0)], "% error (actual vs estimate)", label_peak=True)


def take_est(data, unit):
    ts = est_tasks(data)
    errs = sorted(abs(t["_err"]) for t in ts)
    med = errs[len(errs) // 2] if len(errs) % 2 else (errs[len(errs) // 2 - 1] + errs[len(errs) // 2]) / 2
    over = sum(1 for t in ts if t["_a"] > t["_e"])
    return "Typical estimate miss is about %s%%; %d of %d tasks used more than estimated." % (fmt_num(med), over, len(ts))


def proj_items(data):
    ps = need_list(data, "projects", "usage_by_project")
    return sorted([dict(p, _n=str(p["name"]), _v=num(p.get("value", sum(num(x) for x in (p.get("weeks") or {}).values())), "value")) for p in ps], key=lambda p: -p["_v"])


def build_proj(chart, data, unit):
    ps = proj_items(data)
    if chart == "hbar":
        top = ps[:10]
        labels, vals = [p["_n"] for p in top], [p["_v"] for p in top]
        if len(ps) > 10:
            labels.append("Other (%d)" % (len(ps) - 10))
            vals.append(sum(p["_v"] for p in ps[10:]))
        return hbars(labels, vals, unit)
    if chart == "treemap":
        return treemap([(p["_n"], p["_v"]) for p in ps], unit)
    weeks = []
    for p in ps:
        for w in (p.get("weeks") or {}):
            if w not in weeks:
                weeks.append(w)
    if not weeks:
        raise ChartError("stacked_weeks needs a 'weeks' object on each project")
    weeks.sort()
    top = ps[:5]
    ser = [(p["_n"], [num((p.get("weeks") or {}).get(w, 0)) for w in weeks]) for p in top]
    slots = list(range(len(top)))
    if len(ps) > 5:
        ser.append(("Other", [sum(num((p.get("weeks") or {}).get(w, 0)) for p in ps[5:]) for w in weeks]))
        slots.append(-1)
    return vbars(weeks, ser, unit, stacked=True, slots=slots)


def take_proj(data, unit):
    ps = proj_items(data)
    tot = sum(p["_v"] for p in ps) or 1
    return "%s used the most, %s (%s of all usage)." % (ps[0]["_n"], fmt_val(ps[0]["_v"], unit), fmt_frac(ps[0]["_v"] / tot))


SPECS = {
    "spend_over_time": (build_spend, take_spend),
    "model_whatif": (lambda c, d, u: build_whatif(c, d, u), take_whatif),
    "model_effort_eval": (build_eval, take_eval),
    "budget_status": (build_budget, take_budget),
    "estimate_vs_actual": (build_est, take_est),
    "usage_by_project": (build_proj, take_proj),
    "energy_comparison": (lambda c, d, u: build_whatif(c, d, u, "energy_comparison"),
                          lambda d, u: take_whatif(d, u, "energy_comparison", "energy use")),
}


# --------------------------------------------------------------------------- custom charts
def custom_rows(spec, data):
    key = spec.get("rows")
    if key:
        rows = data.get(key)
    else:
        rows = data.get("rows")
        if rows is None:
            rows = next((v for v in data.values() if isinstance(v, list)), None)
    if not isinstance(rows, list) or not rows:
        raise ChartError('no rows found: set spec "rows" to the name of the list in the data file')
    return rows


def fld(spec, row, key, required=True):
    f = spec.get(key)
    if f is None:
        if required:
            raise ChartError("spec is missing %r for kind %r" % (key, spec.get("kind")))
        return None
    if f not in row:
        if required:
            raise ChartError("field %r (spec %r) not found in the data rows" % (f, key))
        return None
    return row[f]


# --------------------------------------------------------------------------- line_dot / multi_line
WIDE = 760


def log_bounds(lo, hi):
    """1-2-5 bounds around lo..hi (both > 0) and the ticks to label."""
    seq = lambda k: [m * 10 ** k for m in (1, 2, 5)]
    k0, k1 = math.floor(math.log10(lo)), math.ceil(math.log10(hi))
    cand = [t for k in range(k0 - 1, k1 + 1) for t in seq(k)]
    a = max(t for t in cand if t <= lo * 0.6)  # one step below the lowest value, so it still draws a visible line
    b = min(t for t in cand if t >= hi * 0.9999)
    ticks = [t for t in cand if a * 0.9999 <= t <= b * 1.0001]
    if len(ticks) > 7:
        ticks = [t for t in ticks if abs(t / 10 ** math.floor(math.log10(t) + 1e-9) - 1) < 1e-6] or ticks
    return a, b, ticks


def scale(vals, log, x0, x1):
    """returns (pos function, ticks) for an axis from x0 to x1."""
    vals = [v for v in vals if v is not None]
    if log:
        vals = [v for v in vals if v > 0] or [1]
        a, b, ticks = log_bounds(min(vals), max(vals))
        if b <= a:
            b = a * 10
        la, lb = math.log10(a), math.log10(b)
        return (lambda v: x0 + (math.log10(max(v, a)) - la) / (lb - la) * (x1 - x0)), ticks
    lo, hi, step = nice_range(0, max(vals or [1]) or 1, 4)
    ticks, v = [], lo
    while v <= hi + step * 1e-6:
        ticks.append(v)
        v += step
    return (lambda v: x0 + (v - lo) / (hi - lo) * (x1 - x0)), ticks


def tick_txt(v, unit):
    return fmt_val(v, unit) if unit_kind(unit) != "pct" else fmt_num(v) + "%"


def badsq(x, y, tip, s=11):
    return '<rect x="%.1f" y="%.1f" width="%d" height="%d" class="badsq"><title>%s</title></rect>' % (x - s / 2, y - s / 2, s, s, esc(tip))


def line_dot_chart(rows, unit, unit2, log=False):
    """rows: dicts label, v, v2, text, text2, flag, slot. A line from the axis start to v (scale 1),
    and a dot at v2 on its own scale to the right."""
    n = len(rows)
    ls = [trunc(r["label"], 30) for r in rows]
    L = int(min(220, max(txt_w(x) for x in ls) + 14))
    t1 = [r.get("text") or (fmt_val(r["v"], unit) if r["v"] is not None else "none") for r in rows]
    t2 = [r.get("text2") or (tick_txt(r["v2"], unit2) if r["v2"] is not None else "") for r in rows]
    g1 = int(max(txt_w(t, 14) for t in t1) + 30)
    g2 = int(max([txt_w(t, 14) for t in t2] + [40]) + 16)
    rest = WIDE - L - g1 - g2
    p1 = max(int(rest * 0.55), 280)
    p2 = max(rest - p1, 150)
    Wd = L + p1 + g1 + p2 + g2
    X1a, X1b = L, L + p1
    X2a, X2b = X1b + g1, Wd - g2
    rowh, Tp = 40, 46
    H = Tp + rowh * n + 30
    xo1, tk1 = scale([r["v"] for r in rows] + [r.get("ref") for r in rows], log, X1a, X1b)
    xo2, tk2 = scale([r["v2"] for r in rows] + [r.get("lo2") for r in rows] + [r.get("hi2") for r in rows], log, X2a, X2b)
    has2 = any(r["v2"] is not None for r in rows)
    p = [T(X1a, 16, unit, "ts"), T(X2a, 16, unit2, "ts") if has2 else ""]
    if any(r.get("ref") is not None for r in rows):
        p.append('<circle cx="%.1f" cy="30" r="5" class="refdot"/>' % (X1a + 5))
        p.append(T(X1a + 14, 34, "advertised list price", "ts"))
    for xo, tk, u in ((xo1, tk1, unit), (xo2, tk2, unit2)) if has2 else ((xo1, tk1, unit),):
        last = -1e9
        for v in tk:
            x = xo(v)
            p.append('<line x1="%.1f" x2="%.1f" y1="%d" y2="%d" class="grid"/>' % (x, x, Tp - 8, H - 26))
            w = txt_w(tick_txt(v, u), 13)
            if x - w / 2 > last + 6:
                p.append(T(x, H - 8, tick_txt(v, u), "ts", "middle"))
                last = x + w / 2
    for i, r in enumerate(rows):
        yc = Tp + rowh * i + rowh / 2
        k = sc(r.get("slot", i))
        p.append(T(L - 10, yc + 5, ls[i], "tx", "end"))
        tip = "%s: %s; %s" % (r["label"], t1[i], t2[i])
        if r["v"] is None:
            if r.get("flag"):
                p.append(badsq(X1a + 6, yc, tip))
                p.append(T(X1a + 18, yc + 5, t1[i], "tv tb"))
            else:
                p.append(T(X1a, yc + 5, t1[i], "ts"))
        else:
            x = xo1(r["v"])
            p.append('<line x1="%.1f" x2="%.1f" y1="%.1f" y2="%.1f" class="k%d stem"><title>%s</title></line>' % (X1a, max(x, X1a + 2), yc, yc, k, esc(tip)))
            ex = x + 9
            if r.get("flag"):
                p.append(badsq(x + 12, yc, tip + " (some attempts failed)"))
                ex = x + 22
            if r.get("ref") is not None:
                p.append('<circle cx="%.1f" cy="%.1f" r="6" class="refdot"><title>%s</title></circle>' % (xo1(r["ref"]), yc, esc("%s: advertised list price %s" % (r["label"], fmt_val(r["ref"], unit)))))
                ex = max(ex, xo1(r["ref"]) + 10)
            p.append(T(ex, yc + 5, t1[i], "tv"))
        if r.get("lo2") is not None and r.get("hi2") is not None and r["hi2"] > r["lo2"]:
            p.append('<line x1="%.1f" x2="%.1f" y1="%.1f" y2="%.1f" class="k%d rng"><title>%s</title></line>' % (xo2(r["lo2"]), xo2(r["hi2"]), yc, yc, k, esc(tip)))
        if r["v2"] is not None:
            x2 = xo2(r["v2"])
            p.append('<circle cx="%.1f" cy="%.1f" r="7" class="f%d ring"><title>%s</title></circle>' % (x2, yc, k, esc(tip)))
            p.append(T(max(x2, xo2(r["hi2"]) if r.get("hi2") is not None else x2) + 12, yc + 5, t2[i], "tx"))
        elif t2[i]:
            p.append(T(X2a, yc + 5, t2[i], "ts"))
    if has2 or any(t2):
        table = (["", unit or "value", unit2 or "value 2"], [[r["label"], t1[i] + (" (some failed)" if r.get("flag") else ""), t2[i]] for i, r in enumerate(rows)])
    else:
        table = (["", unit or "value"], [[r["label"], t1[i] + (" (some failed)" if r.get("flag") else "")] for i, r in enumerate(rows)])
    return Prim("".join(p), H, table, Wd)


def multi_line_chart(cats, series, unit, log=False):
    """series: dicts name, vals (None = gap), flags, tips, dash, slot."""
    n = len(cats)
    leg, x, y = [], 4, 18
    for s in series:
        w = 34 + txt_w(s["name"], 14) + 14
        if x + w > WIDE - 8 and x > 4:
            x, y = 4, y + 22
        if s.get("hollow"):
            leg.append('<circle cx="%.1f" cy="%.1f" r="5" class="k%d refdot2"/>' % (x + 12, y - 5, sc(s["slot"])))
        else:
            leg.append('<line x1="%.1f" x2="%.1f" y1="%.1f" y2="%.1f" class="k%d ln%s"/>' % (x, x + 24, y - 5, y - 5, sc(s["slot"]), " dash" if s.get("dash") else ""))
        leg.append(T(x + 30, y, s["name"], "tx"))
        x += w
    leg, lh = "".join(leg), y - 18 + 22
    step = (WIDE - 62 - 20 - 40) / max(n - 1, 1)
    rot = n > 1 and step < max(txt_w(trunc(c, 10), 13) for c in cats) + 6
    B = 34 + (int(max(txt_w(trunc(c, 10), 13) for c in cats) * 0.7) if rot else 0)
    L, R, Tp = 62, 20, 30 + lh
    H = 296 + lh + B
    allv = [v for s in series for v in s["vals"] if v is not None]
    yo_raw, ticks = scale(allv, log, 0, 1)
    ph = H - Tp - B

    def yo(v):
        return Tp + ph - yo_raw(v) * ph

    def xo(i):
        return L + 20 + (0 if n == 1 else i * (WIDE - L - R - 40) / (n - 1))
    p = [leg, T(4, Tp - 12, unit + (" (log scale)" if log else ""), "ts")]
    for v in ticks:
        y = yo(v)
        p.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" class="grid"/>' % (L, WIDE - R, y, y))
        p.append(T(L - 8, y + 5, tick_txt(v, unit), "ts", "end"))
    for i in range(n):
        if rot:
            p.append(T(xo(i) + 4, H - B + 16, trunc(cats[i], 10), "ts", "end", ' transform="rotate(-45 %.1f %.1f)"' % (xo(i) + 4, H - B + 16)))
        else:
            p.append(T(xo(i), H - 10, trunc(cats[i], 10), "ts", "middle"))
    marks = []
    for s in series:
        k = sc(s["slot"])
        seg = []
        for i in range(n + 1):
            v = s["vals"][i] if i < n else None
            if v is not None:
                seg.append("%.1f,%.1f" % (xo(i), yo(v)))
            elif seg:
                if len(seg) > 1 and not s.get("hollow"):
                    p.append('<polyline points="%s" fill="none" class="k%d ln%s"/>' % (" ".join(seg), k, " dash" if s.get("dash") else ""))
                seg = []
        for i, v in enumerate(s["vals"]):
            if v is None:
                continue
            tip = s["tips"][i] or "%s, %s: %s" % (s["name"], cats[i], fmt_val(v, unit))
            if s.get("hollow"):
                p.append('<circle cx="%.1f" cy="%.1f" r="5.5" class="k%d refdot2"><title>%s</title></circle>' % (xo(i), yo(v), k, esc(tip)))
            elif s["flags"][i]:
                marks.append(badsq(xo(i), yo(v), tip + " (not passed)", 10))
            else:
                p.append('<circle cx="%.1f" cy="%.1f" r="4.5" class="f%d ring"><title>%s</title></circle>' % (xo(i), yo(v), k, esc(tip)))
    p += marks
    table = ([""] + [s["name"] for s in series], [[cats[i]] + [("" if s["vals"][i] is None else fmt_val(s["vals"][i], unit) + (" (not passed)" if s["flags"][i] else "")) for s in series] for i in range(n)])
    return Prim("".join(p), H, table, WIDE)


def build_custom(spec, data):
    kind = spec.get("kind")
    if kind not in CUSTOM_KINDS:
        raise ChartError("kind must be one of: " + ", ".join(CUSTOM_KINDS))
    unit = spec.get("unit") or data.get("unit") or ""
    rows = custom_rows(spec, data)
    g = lambda r, k, req=True: fld(spec, r, k, req)
    if kind in ("line", "area", "bar", "grouped_bar", "stacked_bar"):
        cats, ser = [], {}
        for r in rows:
            x = str(g(r, "x"))
            if x not in cats:
                cats.append(x)
        for r in rows:
            s = g(r, "series", kind in ("grouped_bar", "stacked_bar"))
            name = str(s) if s is not None else (spec.get("y") or "value")
            ser.setdefault(name, {})[str(g(r, "x"))] = num(g(r, "y"), spec.get("y"))
        names = list(ser)[:7]
        series = [(n, [ser[n].get(c, 0) for c in cats]) for n in names]
        if kind in ("line", "area"):
            prim = line_chart(cats, [(n, v, False, i) for i, (n, v) in enumerate(series)], unit, mode="area" if kind == "area" and len(series) == 1 else "line")
        elif kind == "bar":
            prim = vbars(cats, series[:1], unit)
        else:
            prim = vbars(cats, series, unit, stacked=kind == "stacked_bar")
        tops = [(sum(v[i] for _, v in series), cats[i]) for i in range(len(cats))]
        t, c = max(tops)
        take = "%s is highest at %s." % (c, fmt_val(t, unit))
    elif kind in ("hbar", "dot"):
        lab = [str(g(r, "label")) for r in rows]
        val = [num(g(r, "value"), spec.get("value")) for r in rows]
        order = sorted(range(len(rows)), key=lambda i: -val[i] if kind == "hbar" else val[i])[:15]
        lo = [None if g(rows[i], "low", False) is None else num(g(rows[i], "low")) for i in order]
        hi = [None if g(rows[i], "high", False) is None else num(g(rows[i], "high")) for i in order]
        prim = hbars([lab[i] for i in order], [val[i] for i in order], unit, lo, hi, dot=kind == "dot")
        take = "%s is highest at %s." % (lab[order[0]] if kind == "hbar" else lab[max(order, key=lambda i: val[i])], fmt_val(max(val), unit))
    elif kind == "line_dot":
        opt = lambda r, k: None if g(r, k, False) is None else num(g(r, k), spec.get(k))
        rs = [{"label": str(g(r, "label")), "v": opt(r, "value"), "v2": opt(r, "value2"),
               "text": g(r, "text", False), "text2": g(r, "text2", False), "flag": bool(g(r, "flag", False)),
               "lo2": opt(r, "low2"), "hi2": opt(r, "high2"), "ref": opt(r, "ref"),
               "slot": int(g(r, "slot", False) or 0) if g(r, "slot", False) is not None else i} for i, r in enumerate(rows)][:40]
        prim = line_dot_chart(rs, unit, spec.get("unit2") or "", bool(spec.get("log")))
        have = [r for r in rs if r["v"] is not None]
        take = ("%s is lowest at %s." % (min(have, key=lambda r: r["v"])["label"], fmt_val(min(r["v"] for r in have), unit))) if have else "No values."
    elif kind == "multi_line":
        cats, ser = [], {}
        for r in rows:
            x = str(g(r, "x"))
            if x not in cats:
                cats.append(x)
        for r in rows:
            name = str(g(r, "series"))
            if name not in ser:
                sl = g(r, "slot", False)
                ser[name] = {"name": name, "pts": {}, "dash": bool(g(r, "dash", False)), "hollow": bool(g(r, "hollow", False)), "slot": len(ser) if sl is None else int(sl)}
            y = g(r, "y", False)
            ser[name]["pts"][str(g(r, "x"))] = (None if y is None else num(y, spec.get("y")), bool(g(r, "flag", False)), g(r, "tip", False))
        series = []
        for s in list(ser.values())[:12]:
            pts = [s["pts"].get(c, (None, False, None)) for c in cats]
            series.append(dict(s, vals=[q[0] for q in pts], flags=[q[1] for q in pts], tips=[q[2] for q in pts]))
        prim = multi_line_chart(cats, series, unit, bool(spec.get("log")))
        allp = [(v, s["name"], cats[i]) for s in series for i, v in enumerate(s["vals"]) if v is not None]
        t = max(allp) if allp else (0, "-", "-")
        take = "Highest: %s at %s, %s." % (t[1], t[2], fmt_val(t[0], unit))
    elif kind == "scatter":
        pts = []
        for r in rows:
            x, y = num(g(r, "x"), "x"), num(g(r, "y"), "y")
            s = g(r, "series", False)
            pts.append({"x": x, "y": y, "label": str(g(r, "label", False) or ""), "slot": 0 if s is None else abs(hash(str(s))) % 3,
                        "tip": "%s (%s, %s)" % (g(r, "label", False) or "", fmt_num(x), fmt_num(y))})
        prim = scatter(pts, spec.get("x"), spec.get("y"), fmt_num, fmt_num)
        take = "%d points plotted; highest %s is %s." % (len(pts), spec.get("y"), fmt_num(max(q["y"] for q in pts)))
    elif kind == "heatmap":
        rs, cs, cell = [], [], {}
        for r in rows:
            a, b = str(g(r, "row")), str(g(r, "col"))
            if a not in rs:
                rs.append(a)
            if b not in cs:
                cs.append(b)
            cell[(a, b)] = num(g(r, "value"), "value")
        mx = max(cell.values()) or 1
        grid = [[(None if (a, b) not in cell else (cell[(a, b)] / mx, fmt_val(cell[(a, b)], unit), "", "%s / %s: %s" % (a, b, fmt_val(cell[(a, b)], unit)))) for b in cs] for a in rs]
        prim = heat_chart(rs, cs, grid, "Darker = higher (%s)" % (unit or "value"))
        k = max(cell, key=lambda k: cell[k])
        take = "Highest is %s / %s at %s." % (k[0], k[1], fmt_val(cell[k], unit))
    elif kind in ("donut", "treemap"):
        items = sorted([(str(g(r, "label")), num(g(r, "value"), "value")) for r in rows], key=lambda t: -t[1])
        tot = sum(v for _, v in items) or 1
        if kind == "treemap":
            prim = treemap(items, unit)
        else:
            parts = [(n, v, i) for i, (n, v) in enumerate(items[:5])]
            if len(items) > 5:
                parts.append(("Other", sum(v for _, v in items[5:]), -2))
            prim = donut(parts, fmt_val(tot, unit), "total", unit)
        take = "%s is the biggest share at %s." % (items[0][0], fmt_frac(items[0][1] / tot))
    else:
        rs = [{"label": str(g(r, "label")), "value": num(g(r, "value"), "value"), "target": num(g(r, "target"), "target")} for r in rows][:4]
        prim = bullet(rs, unit)
        take = "%s is at %s of its %s target." % (rs[0]["label"], fmt_val(rs[0]["value"], unit), fmt_val(rs[0]["target"], unit))
    return prim, spec.get("takeaway") or take, unit


# --------------------------------------------------------------------------- page
CSS = """
:root{color-scheme:light dark;--page:#f9f9f9;--surface:#fff;--ink:#191919;--ink2:#666;--grid:#e7e7e7;--axis:#c2c2c2;--line:rgba(11,11,11,.10);
--s1:#257de0;--s2:#f47230;--s3:#00b894;--s4:#f2a600;--s5:#ee7fac;--s6:#008a17;--s7:#6a4ce2;--s8:#ec4647;--other:#8c8c8c;--track:#e9e9e9;--band1:#cfcfcf;
--q0:#cce3fd;--q1:#9dc8f7;--q2:#6aabf1;--q3:#338ced;--q4:#2370cd;--q5:#1757ac;--q6:#0e3d7e;--qt0:#0b0b0b;--qt1:#0b0b0b;--qt2:#0b0b0b;--qt3:#0b0b0b;--qt4:#fff;--qt5:#fff;--qt6:#fff;
--ok:#006c10;--warn:#8a5a00;--bad:#c42b2c}
@media (prefers-color-scheme:dark){:root{--page:#0b0b0b;--surface:#191919;--ink:#efefef;--ink2:#a8a8a8;--grid:#303030;--axis:#474747;--line:rgba(255,255,255,.10);
--s1:#338ced;--s2:#e76624;--s3:#00a888;--s4:#d28e05;--s5:#e24d8b;--s6:#0aac23;--s7:#9887ef;--s8:#eb6263;--other:#8a8a8a;--track:#2c2c2c;--band1:#3d3d3d;
--q0:#0e3d7e;--q1:#0f4a96;--q2:#1757ac;--q3:#2370cd;--q4:#338ced;--q5:#6aabf1;--q6:#9dc8f7;--qt0:#fff;--qt1:#fff;--qt2:#fff;--qt3:#fff;--qt4:#fff;--qt5:#0b0b0b;--qt6:#0b0b0b;
--ok:#53c556;--warn:#fbb315;--bad:#ff7b7c}}
*{box-sizing:border-box}body{margin:0;background:var(--page);color:var(--ink);font:16px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1500px;margin:0 auto;padding:20px 16px 40px}h1{font-size:24px;margin:0 0 4px}.sub{color:var(--ink2);margin:0 0 18px;font-size:16px}
.grid3{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:16px;align-items:start}
.card{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:14px 14px 10px;min-width:0}
.card h2{font-size:18px;margin:0;display:inline}.badge{font-size:13px;margin-left:8px;padding:2px 8px;border-radius:10px;border:1px solid var(--axis);color:var(--ink2);white-space:nowrap}
.takeaway{font-size:17px;font-weight:600;margin:8px 0 6px}.note{color:var(--ink2);margin:0 0 6px;font-size:14px}.err{color:var(--bad);font-weight:600}
figure{margin:0}svg.chart{width:100%;height:auto;display:block;overflow:visible}
details{margin-top:6px;color:var(--ink2);font-size:14px}details.more{margin:18px 0 0;font-size:16px}details.more>summary{font-weight:600;color:var(--ink);cursor:pointer;padding:8px 0}
table{border-collapse:collapse;width:100%;margin-top:6px;font-size:14px;color:var(--ink)}th,td{text-align:left;padding:4px 6px;border-bottom:1px solid var(--grid)}
svg text{font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.tx{font-size:14px;fill:var(--ink)}.tv{font-size:14px;font-weight:600;fill:var(--ink)}.ts{font-size:13px;fill:var(--ink2)}
.tbl{margin-top:6px}.tbl summary{cursor:pointer}.tx,.tv,.ts{paint-order:stroke;stroke:var(--surface);stroke-width:3px;stroke-linejoin:round}
.tc{stroke:none}.big{font-size:17px;font-weight:700}.sml{font-size:13px;font-weight:500}.huge{font-size:30px;font-weight:700;fill:var(--ink)}
.st{font-size:15px;font-weight:700}.st.ok{fill:var(--ok)}.st.warn{fill:var(--warn)}.st.bad{fill:var(--bad)}
.grid{stroke:var(--grid);stroke-width:1}.axis{stroke:var(--axis);stroke-width:1.5}
.ln{stroke-width:2.5;stroke-linejoin:round;stroke-linecap:round}.dash{stroke-dasharray:6 5}.dashp{stroke-dasharray:6 5;stroke-width:2}.rng{stroke-width:3;opacity:.5;stroke-linecap:round}
.diag{stroke:var(--axis);stroke-width:2;stroke-dasharray:5 5}.tgt{stroke:var(--ink);stroke-width:3}
.ring{stroke:var(--surface);stroke-width:2}.seg{stroke:var(--surface);stroke-width:2}.band{stroke:var(--surface);stroke-width:2}.area{opacity:.18}.hit{fill:transparent}
.f1{fill:var(--s1)}.f2{fill:var(--s2)}.f3{fill:var(--s3)}.f4{fill:var(--s4)}.f5{fill:var(--s5)}.f6{fill:var(--s6)}.f7{fill:var(--s7)}.f8{fill:var(--s8)}.f0,.o{fill:var(--other)}
.k1{stroke:var(--s1)}.k2{stroke:var(--s2)}.k3{stroke:var(--s3)}.k4{stroke:var(--s4)}.k5{stroke:var(--s5)}.k6{stroke:var(--s6)}.k7{stroke:var(--s7)}.k8{stroke:var(--s8)}.ko,.k0{stroke:var(--other)}
.trk{stroke:var(--track)}.trkf{fill:var(--track)}.band0{fill:var(--track)}.band1{fill:var(--band1)}.empty{fill:none;stroke:var(--grid);stroke-dasharray:3 3}
.hc0{fill:var(--q0)}.hc1{fill:var(--q1)}.hc2{fill:var(--q2)}.hc3{fill:var(--q3)}.hc4{fill:var(--q4)}.hc5{fill:var(--q5)}.hc6{fill:var(--q6)}
.ht0{fill:var(--qt0)}.ht1{fill:var(--qt1)}.ht2{fill:var(--qt2)}.ht3{fill:var(--qt3)}.ht4{fill:var(--qt4)}.ht5{fill:var(--qt5)}.ht6{fill:var(--qt6)}.ts2{fill:var(--ink2)}
.tblw{overflow-x:auto;max-width:100%}.badsq{fill:var(--bad)}.refdot{fill:var(--surface);stroke:var(--ink);stroke-width:2}.refdot2{fill:var(--surface);stroke-width:2.5}.stem{stroke-width:5;stroke-linecap:round}.tb{fill:var(--bad)}
@media (forced-colors:active){.f1,.f2,.f3,.f4,.f5,.f6,.f7,.f8{fill:CanvasText}}
@media print{body{background:#fff}}
"""


def table_html(tbl):
    heads, rows = tbl
    h = "<div class=\"tblw\"><table><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>" % (
        "".join("<th>%s</th>" % esc(x) for x in heads),
        "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % esc(c) for c in r) for r in rows))
    if len(rows) * max(len(heads) - 1, 1) > 12:
        return '<details class="tbl"><summary>Plotted values (table)</summary>%s</details>' % h
    return '<div class="tbl"><p class="note">Plotted values</p>%s</div>' % h


def text_table(tbl):
    heads, rows = tbl
    allr = [[str(c) for c in heads]] + [[str(c) for c in r] for r in rows]
    w = [max(len(r[i]) for r in allr) for i in range(len(heads))]
    lines = ["  ".join(c.ljust(w[i]) for i, c in enumerate(r)).rstrip() for r in allr]
    lines.insert(1, "  ".join("-" * x for x in w))
    return "\n".join(lines)


def text_of(name, takeaway, prim):
    return "%s\n%s\n\n%s\n" % (name, takeaway, text_table(prim.table))


def card(chart_id, name, prim, takeaway, title, desc, badge="", note=""):
    return ('<section class="card chart-card" data-chart="%s"><h2>%s</h2>%s<p class="takeaway">%s</p>%s<figure>%s</figure>%s</section>'
            % (esc(chart_id), esc(name), ('<span class="badge">%s</span>' % esc(badge)) if badge else "", esc(takeaway),
               ('<p class="note">%s</p>' % esc(note)) if note else "", wrap_svg(prim, title, desc), table_html(prim.table)))


def err_card(chart_id, name, msg):
    return ('<section class="card chart-card" data-chart="%s"><h2>%s</h2><p class="err">Cannot draw this chart: %s</p></section>'
            % (esc(chart_id), esc(name), esc(msg)))


def page(title, body, sub=""):
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta name="color-scheme" content="light dark"><title>%s</title><style>%s</style></head><body><main><h1>%s</h1>%s%s</main></body></html>'
            % (esc(title), CSS, esc(title), ('<p class="sub">%s</p>' % esc(sub)) if sub else "", body))


def load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        raise ChartError("cannot read JSON file %s: %s" % (path, e))


def write_out(path, text):
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def chart_info(function):
    if function not in CATALOG:
        raise ChartError("unknown function %r; choose one of: %s" % (function, ", ".join(CATALOG)))
    return CATALOG[function]


def make_card(function, chart_id, data, badge="", title=None, custom_spec=None, text=False):
    ftitle, charts = chart_info(function)
    unit = data.get("unit", "")
    build, take = SPECS[function]
    if chart_id.startswith("custom:"):
        spec = custom_spec or load_custom(chart_id[7:])
        prim, tk, cu = build_custom(spec, data)
        name = spec.get("title") or "Custom chart: " + chart_id[7:]
        if text:
            return text_of(name, data.get("takeaway") or tk, prim)
        return card(chart_id, name, prim, data.get("takeaway") or tk, name, tk, badge, data.get("note", ""))
    names = {c[0]: c for c in charts}
    if chart_id not in names:
        raise ChartError("unknown chart %r for %s; choose one of: %s" % (chart_id, function, ", ".join(names)))
    prim = build(chart_id, data, unit)
    tk = data.get("takeaway") or take(data, unit)
    nm = names[chart_id][1]
    if text:
        return text_of(nm, tk, prim)
    return card(chart_id, nm, prim, tk, "%s: %s" % (data.get("title") or title or ftitle, nm), "%s. %s" % (names[chart_id][2], tk), badge, data.get("note", ""))


# --------------------------------------------------------------------------- prefs / storage
def _prefs():
    try:
        import prefs
        return prefs
    except Exception:
        return None


def alltime_dir():
    return os.environ.get("TBR_HOME") or os.environ.get("TBR_DATA_DIR") or os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude"), "token-budget-runner")


def project_dir(cwd=None):
    cwd = os.path.abspath(cwd or os.getcwd())
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=cwd, capture_output=True, text=True, timeout=10)
        if out.returncode == 0 and out.stdout.strip():
            return os.path.abspath(out.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return cwd


def scope_dir(scope, cwd=None):
    s = (scope or "project").lower().replace(" ", "").replace("_", "").replace("-", "")
    if s in ("alltime",):
        return alltime_dir()
    if s in ("project", "thisproject"):
        return os.path.join(project_dir(cwd), ".tbr")
    raise ChartError('scope must be "project" or "alltime"')


def ensure_dir(d):
    os.makedirs(d, exist_ok=True)
    if os.path.basename(d) == ".tbr":
        gi = os.path.join(d, ".gitignore")
        if not os.path.exists(gi):
            with open(gi, "w", encoding="utf-8") as f:
                f.write("*\n")


def pref_get(key):
    p = _prefs()
    if p:
        try:
            return p.get(key)
        except Exception:
            pass
    for d in (os.path.join(project_dir(), ".tbr"), alltime_dir()):
        try:
            with open(os.path.join(d, "prefs.json"), encoding="utf-8") as f:
                v = json.load(f).get(key)
            if v is not None:
                return v
        except (OSError, ValueError, AttributeError):
            pass
    return None


def pref_set(key, value, scope):
    p = _prefs()
    if p:
        return p.set_(key, value, "alltime" if scope == "alltime" else "project")
    d = scope_dir(scope)
    ensure_dir(d)
    path = os.path.join(d, "prefs.json")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    data[key] = value
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)
        f.write("\n")
    return path


def safe_name(n):
    s = "".join(c if c.isalnum() or c in "-_" else "-" for c in str(n).strip()).strip("-")
    if not s:
        raise ChartError("custom chart needs a name")
    return s[:60]


def load_custom(name):
    for d in (os.path.join(project_dir(), ".tbr", "charts"), os.path.join(alltime_dir(), "charts")):
        path = os.path.join(d, safe_name(name) + ".json")
        if os.path.exists(path):
            return load_json(path)
    raise ChartError("saved custom chart %r not found in the project or All Time charts folder" % name)


def default_chart(function):
    v = pref_get("visuals.chart." + function)
    ids = [c[0] for c in chart_info(function)[1]]
    if isinstance(v, str) and (v in ids or v.startswith("custom:")):
        return v
    return ids[0]


# --------------------------------------------------------------------------- samples
def sample(function):
    import random
    rnd = random.Random(7)
    if function == "spend_over_time":
        days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] * 2
        pts = []
        for i, d in enumerate(days):
            base = 6 if d in ("Sat", "Sun") else 14
            o, s, h = base * rnd.uniform(.5, 1.2), base * rnd.uniform(.6, 1.0), base * rnd.uniform(.05, .2)
            pts.append({"label": "%s %d" % (d, i // 7 + 1) if False else d, "by_model": {"claude-opus-5-5": round(o, 1), "claude-sonnet-5-5": round(s, 1), "claude-haiku-5-5": round(h, 1)}})
        for i, p in enumerate(pts):
            p["label"] = "May %d" % (i + 1)
        return {"unit": "% of weekly limit", "points": pts}
    if function in ("model_whatif", "energy_comparison"):
        en = function == "energy_comparison"
        base = {"claude-opus-5-5": 9.0, "claude-sonnet-5-5": 3.0, "claude-haiku-5-5": 0.9}
        mult = {"low": .5, "medium": 1.0, "high": 1.9}
        items = []
        for m, b in base.items():
            for e, k in mult.items():
                v = b * k * (3.0 if en else 1)
                items.append({"model": m, "effort": e, "value": round(v, 2), "low": round(v * .72, 2), "high": round(v * 1.38, 2)})
        return {"unit": "Wh" if en else "% of 5-hour limit", "note": "Rough estimates, not measurements" if en else "", "items": items}
    if function == "model_effort_eval":
        cells = []
        table = {"claude-opus-5-5": (.88, .94, .96, 4.0), "claude-sonnet-5-5": (.74, .86, .91, 1.4), "claude-haiku-5-5": (.52, .66, .72, .4)}
        for m, (a, b, c, cost) in table.items():
            for e, pr, k in (("low", a, .5), ("medium", b, 1.0), ("high", c, 2.2)):
                cells.append({"model": m, "effort": e, "pass_rate": pr, "cost": round(cost * k, 2), "n": 20})
        return {"unit": "% of 5-hour limit", "cells": cells}
    if function == "budget_status":
        return {"unit": "% of 5-hour limit", "budget": 40, "reserve": 4, "used": 23.5,
                "burn": [{"label": "step %d" % (i + 1), "used": u} for i, u in enumerate([3, 8, 11.5, 17, 23.5])]}
    if function == "estimate_vs_actual":
        names = ["Refactor parser", "Add login tests", "Migrate DB", "Fix flaky CI", "Docs rewrite", "Perf pass", "API client", "Cleanup"]
        ts = []
        for i, n in enumerate(names):
            e = rnd.randint(300, 2400) * 1000
            ts.append({"name": n, "estimate": e, "actual": int(e * rnd.uniform(.7, 1.5)), "when": "2026-05-%02d" % (i * 3 + 1)})
        return {"unit": "tokens", "tasks": ts}
    if function == "usage_by_project":
        names = ["token-evaluator", "web-shop", "data-pipeline", "mobile-app", "docs-site", "scratch", "infra", "blog"]
        ps = []
        for i, n in enumerate(names):
            wk = {"2026-W%d" % w: int(4_000_000 / (i + 1.3) * rnd.uniform(.4, 1.3)) for w in range(19, 23)}
            ps.append({"name": n, "value": sum(wk.values()), "weeks": wk})
        return {"unit": "tokens", "projects": ps}
    raise ChartError("unknown function %r" % function)


# --------------------------------------------------------------------------- commands
def cmd_render(a):
    data = load_json(a.data)
    chart = a.chart or default_chart(a.function)
    if a.text:
        print(make_card(a.function, chart, data, title=a.title, text=True))
    c = make_card(a.function, chart, data, title=a.title)
    ftitle = a.title or data.get("title") or chart_info(a.function)[0]
    write_out(a.out, page(ftitle, c))
    return {"out": a.out, "chart": chart}


def gallery_ids(function):
    ftitle, charts = chart_info(function)
    ids = [c[0] for c in charts]
    dflt = default_chart(function)
    order = ids[:]
    if dflt in order:
        order.remove(dflt)
    first = [dflt] + order[:2]
    rest = order[2:]
    if dflt.startswith("custom:"):
        first = [dflt] + ids[:2]
        rest = ids[2:]
    return first, rest, dflt, ids


def gallery_text(function, data):
    first, rest, dflt, ids = gallery_ids(function)
    out = []
    for i in first:
        try:
            out.append(make_card(function, i, data, text=True))
        except (ChartError, KeyError, TypeError, ValueError, ZeroDivisionError) as e:
            out.append("%s\nCannot draw this chart: %s\n" % (i, e))
    return "\n".join(out)


def gallery(function, data, show_all=False, title=None):
    ftitle, charts = chart_info(function)
    first, rest, dflt, ids = gallery_ids(function)
    badge = lambda i: ("Your default" if pref_get("visuals.chart." + function) else "Default") if i == dflt else ("Built-in default" if i == ids[0] else "")

    def one(i):
        try:
            return make_card(function, i, data, badge(i), title)
        except (ChartError, KeyError, TypeError, ValueError, ZeroDivisionError) as e:
            return err_card(i, i, str(e))
    cards = "".join(one(i) for i in first)
    more = ""
    if rest:
        more = '<details class="more"%s><summary>Show more (%d)</summary><div class="grid3">%s</div></details>' % (
            " open" if show_all else "", len(rest), "".join(one(i) for i in rest))
    return page(title or ftitle + ": chart options", '<div class="grid3">%s</div>%s' % (cards, more),
                "Pick the one that reads best. The first is your current default; ask to save a different one.")


def cmd_preview(a):
    data = load_json(a.data)
    if a.text:
        print(gallery_text(a.function, data))
    write_out(a.out, gallery(a.function, data, a.all, a.title))
    return {"out": a.out}


def cmd_custom(a):
    spec, data = load_json(a.spec), load_json(a.data)
    prim, tk, unit = build_custom(spec, data)
    name = a.title or spec.get("title") or "Custom chart"
    c = card("custom:" + safe_name(spec.get("name", "custom")), name, prim, tk, name, tk, "", data.get("note", ""))
    write_out(a.out, page(name, c))
    return {"out": a.out}


def cmd_types(a):
    out = {}
    for f, (title, charts) in CATALOG.items():
        if a.function and f != a.function:
            continue
        out[f] = {"title": title, "default": charts[0][0], "charts": [{"id": c[0], "name": c[1], "about": c[2]} for c in charts]}
    if a.function and not out:
        raise ChartError("unknown function %r" % a.function)
    return out


def types_text(out):
    lines = []
    for f, v in out.items():
        lines.append("%s (%s)" % (f, v["title"]))
        for c in v["charts"]:
            lines.append("  %-16s %s%s - %s" % (c["id"], c["name"], " [default]" if c["id"] == v["default"] else "", c["about"]))
    lines.append("")
    lines.append("Custom chart kinds (charts.py custom): " + ", ".join("%s (%s)" % (k, CUSTOM_DESC[k].lower()) for k in CUSTOM_KINDS))
    return "\n".join(lines)


def cmd_sample(a):
    chart_info(a.function)
    write_out(a.out, json.dumps(sample(a.function), indent=2) + "\n")
    return {"out": a.out}


def cmd_shapes(a):
    doc = __doc__
    start = doc.index("FUNCTIONS (default first)")
    end = doc.index("CUSTOM CHART")
    text = doc[start:end].rstrip()
    if a.function:
        chart_info(a.function)
        blocks, cur = [], []
        for line in text.splitlines()[2:]:
            if line.startswith("  ") and not line.startswith("   ") and ":" in line and line.split(":")[0].strip() in CATALOG:
                if cur:
                    blocks.append(cur)
                cur = []
            cur.append(line)
        blocks.append(cur)
        text = "\n".join(next(b for b in blocks if b[0].strip().startswith(a.function + ":")))
    return {"text": text + "\n\n" + doc[end:].rstrip() if not a.function else text}


def cmd_save_default(a):
    chart_info(a.function)
    scope = a.scope
    if a.spec:
        spec = load_json(a.spec)
        if spec.get("kind") not in CUSTOM_KINDS:
            raise ChartError("spec kind must be one of: " + ", ".join(CUSTOM_KINDS))
        name = safe_name(a.name or spec.get("name") or "custom")
        d = os.path.join(scope_dir(scope), "charts")
        ensure_dir(os.path.dirname(d) if os.path.basename(os.path.dirname(d)) == ".tbr" else d)
        os.makedirs(d, exist_ok=True)
        spec = dict(spec, name=name)
        with open(os.path.join(d, name + ".json"), "w", encoding="utf-8") as f:
            json.dump(spec, f, indent=2)
            f.write("\n")
        chart = "custom:" + name
    else:
        chart = a.chart
        if not chart:
            raise ChartError("give --chart ID or --spec spec.json")
        if chart.startswith("custom:"):
            load_custom(chart[7:])
        elif chart not in [c[0] for c in chart_info(a.function)[1]]:
            raise ChartError("unknown chart %r for %s; choose one of: %s" % (chart, a.function, ", ".join(c[0] for c in chart_info(a.function)[1])))
    path = pref_set("visuals.chart." + a.function, chart, scope)
    return {"function": a.function, "chart": chart, "scope": scope, "prefs_file": path}


def build_parser():
    ap = argparse.ArgumentParser(prog="charts.py", description="Standalone SVG charts for token-budget-runner. Run 'charts.py shapes' for input formats.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--json", action="store_true", help="machine-readable output")
        p.add_argument("--advanced", action="store_true", help="show file paths and technical detail")
        p.add_argument("--text", action="store_true", help="also print a plain-text table + takeaway (terminals, phones)")
    fns = list(CATALOG)
    p = sub.add_parser("render", help="draw one chart to an HTML file")
    p.add_argument("--function", required=True, choices=fns)
    p.add_argument("--chart")
    p.add_argument("--data", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--title")
    common(p)
    p = sub.add_parser("preview", help="gallery of up to 3 charts side by side")
    p.add_argument("--function", required=True, choices=fns)
    p.add_argument("--data", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--title")
    p.add_argument("--all", action="store_true", help="expand the Show more section")
    common(p)
    p = sub.add_parser("types", help="list chart ids with plain descriptions")
    p.add_argument("--function", choices=fns)
    common(p)
    p = sub.add_parser("sample", help="write realistic sample data")
    p.add_argument("--function", required=True, choices=fns)
    p.add_argument("--out", required=True)
    common(p)
    p = sub.add_parser("shapes", help="show the JSON input shapes")
    p.add_argument("--function", choices=fns)
    common(p)
    p = sub.add_parser("custom", help="render a custom chart from a spec")
    p.add_argument("--spec", required=True)
    p.add_argument("--data", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--title")
    common(p)
    p = sub.add_parser("save-default", help="save a chart (or custom spec) as the default for a function")
    p.add_argument("--function", required=True, choices=fns)
    p.add_argument("--chart")
    p.add_argument("--spec")
    p.add_argument("--name")
    p.add_argument("--scope", default="project", choices=["project", "alltime"])
    common(p)
    return ap


def main(argv=None):
    a = build_parser().parse_args(argv)
    try:
        if a.cmd == "types":
            res = cmd_types(a)
            print(json.dumps(res, indent=2) if a.json else types_text(res))
            return 0
        if a.cmd == "shapes":
            res = cmd_shapes(a)
            print(json.dumps(res) if a.json else res["text"])
            return 0
        res = {"render": cmd_render, "preview": cmd_preview, "sample": cmd_sample, "custom": cmd_custom, "save-default": cmd_save_default}[a.cmd](a)
    except ChartError as e:
        print("charts.py: %s" % e, file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(res))
    elif getattr(a, "text", False) and a.cmd in ("render", "preview"):
        pass
    elif a.cmd == "save-default":
        where = "All Time" if a.scope == "alltime" else "this project"
        print("Saved: %s will now show %s by default (%s)." % (a.function, res["chart"], where))
        if a.advanced:
            print("prefs file:", res["prefs_file"])
    else:
        print("Wrote %s" % res["out"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
