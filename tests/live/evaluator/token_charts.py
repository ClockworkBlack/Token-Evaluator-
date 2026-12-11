#!/usr/bin/env python3
"""Charts of tokens per run, by model and task, from a saved bench run.

    python3 tests/live/evaluator/token_charts.py RUNS_JSONL OUT_HTML

RUNS_JSONL is the `runs.jsonl` that bench_report.py writes. OUT_HTML is one self-contained page (no network, no
libraries) with two charts, each with hover, keyboard focus, a table view and a dark mode:

  1. median tokens per run for every model on every task (all efforts and repeats together), log scale;
  2. one small chart per task: median tokens against effort for each model, a hollow marker where at least one of the
     three repeats failed.

Tokens are the session-log totals the bench recorded (fresh input + cache write + cache read + output).
"""
import json
import statistics
import sys

MODELS = [("haiku", "Haiku 5.5"), ("sonnet", "Sonnet 5.5"), ("opus", "Opus 5.5"), ("fable", "Fable 5.2")]
EFFORTS = ["low", "medium", "high", "xhigh", "max"]


def build(rows):
    tasks = sorted(set((r["level"], r["task"]) for r in rows))
    agg, cells = {}, {}
    for _lv, t in tasks:
        agg[t], cells[t] = {}, {}
        for m, _n in MODELS:
            rs = [r for r in rows if r["task"] == t and r["model_asked"] == m]
            toks = [r["tokens"] for r in rs]
            agg[t][m] = {"median": statistics.median(toks), "min": min(toks), "max": max(toks),
                         "passed": sum(1 for r in rs if r["passed"]), "n": len(rs)}
            cells[t][m] = {}
            for e in EFFORTS:
                cs = [r for r in rs if r["effort_asked"] == e]
                fr = {}
                for r in cs:
                    if not r["passed"]:
                        k = r.get("fail_reason") or "wrong answer"
                        fr[k] = fr.get(k, 0) + 1
                cells[t][m][e] = {"median": statistics.median(r["tokens"] for r in cs),
                                  "passed": sum(1 for r in cs if r["passed"]), "n": len(cs), "fails": fr}
    return {"tasks": [{"level": lv, "name": t} for lv, t in tasks],
            "models": [{"key": k, "name": n} for k, n in MODELS], "efforts": EFFORTS, "agg": agg, "cells": cells,
            "runs": len(rows), "run": rows[0].get("run", "")}


PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tokens per run, by model and task</title>
<style>
.viz-root {
  color-scheme: light;
  --page: #f9f9f9; --surface-1: #ffffff; --text-primary: #191919; --text-secondary: #666666;
  --grid: #e7e7e7; --axis: #c2c2c2; --hover: rgba(11,11,11,0.04); --border: rgba(11,11,11,0.10);
  --series-1: #257de0; --series-2: #f47230; --series-3: #00b894; --series-4: #f2a600;
}
@media (prefers-color-scheme: dark) {
  :root:where(:not([data-theme="light"])) .viz-root {
    color-scheme: dark;
    --page: #0b0b0b; --surface-1: #191919; --text-primary: #efefef; --text-secondary: #9c9c9c;
    --grid: #303030; --axis: #474747; --hover: rgba(255,255,255,0.05); --border: rgba(255,255,255,0.10);
    --series-1: #338ced; --series-2: #e76624; --series-3: #00a888; --series-4: #d28e05;
  }
}
:root[data-theme="dark"] .viz-root {
  color-scheme: dark;
  --page: #0b0b0b; --surface-1: #191919; --text-primary: #efefef; --text-secondary: #9c9c9c;
  --grid: #303030; --axis: #474747; --hover: rgba(255,255,255,0.05); --border: rgba(255,255,255,0.10);
  --series-1: #338ced; --series-2: #e76624; --series-3: #00a888; --series-4: #d28e05;
}
* { box-sizing: border-box; }
body { margin: 0; }
.viz-root { background: var(--page); color: var(--text-primary); padding: 24px 16px 48px;
  font: 14px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; }
.wrap { max-width: 1160px; margin: 0 auto; }
h1 { font-size: 22px; font-weight: 600; margin: 0 0 4px; }
.sub { color: var(--text-secondary); margin: 0 0 20px; max-width: 78ch; }
.card { background: var(--surface-1); border: 1px solid var(--border); border-radius: 12px; padding: 20px 20px 16px;
  margin-bottom: 20px; }
.card h2 { font-size: 16px; font-weight: 600; margin: 0 0 2px; }
.card p.cap { color: var(--text-secondary); margin: 0 0 12px; font-size: 13px; max-width: 86ch; }
.legend { display: flex; flex-wrap: wrap; gap: 6px 18px; margin: 0 0 10px; font-size: 13px; color: var(--text-secondary); }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.legend i { display: inline-block; }
.legend i.bar { width: 12px; height: 12px; border-radius: 3px; }
.legend i.line { width: 16px; height: 0; border-top: 2px solid; border-radius: 1px; }
.legend i.dot { width: 8px; height: 8px; border-radius: 50%; border: 2px solid var(--text-secondary); background: var(--surface-1); box-sizing: content-box; }
svg text { font-family: inherit; }
.chart { width: 100%; }
.note { color: var(--text-secondary); font-size: 12px; margin: 8px 0 0; max-width: 100ch; }
details { margin-top: 12px; }
summary { cursor: pointer; color: var(--text-secondary); font-size: 13px; }
.tablewrap { overflow-x: auto; margin-top: 8px; }
table { border-collapse: collapse; font-size: 12.5px; width: 100%; }
th, td { text-align: right; padding: 4px 10px; border-bottom: 1px solid var(--grid); white-space: nowrap; }
th:first-child, td:first-child, th:nth-child(2), td:nth-child(2) { text-align: left; }
th { color: var(--text-secondary); font-weight: 500; }
td.num { font-variant-numeric: tabular-nums; }
.tip { position: fixed; z-index: 10; pointer-events: none; background: var(--surface-1); color: var(--text-primary);
  border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; font-size: 12.5px;
  box-shadow: 0 4px 16px rgba(0,0,0,0.14); display: none; max-width: 340px; }
.tip h3 { margin: 0 0 4px; font-size: 12.5px; font-weight: 600; }
.tip .row { display: grid; grid-template-columns: 14px auto auto; gap: 2px 8px; align-items: baseline; }
.tip .row b { font-weight: 600; text-align: right; font-variant-numeric: tabular-nums; }
.tip .row .k { display: inline-block; width: 12px; border-top: 2px solid; align-self: center; }
.tip .sec { color: var(--text-secondary); }
.tip .extra { grid-column: 2 / 4; color: var(--text-secondary); font-size: 11.5px; margin: -1px 0 2px; }
.tip .row.on { background: var(--hover); }
rect.hit { fill: transparent; }
rect.hit:focus { outline: none; }
rect.hit:focus-visible { stroke: var(--text-secondary); stroke-width: 1.5; }
</style>
</head>
<body>
<div class="viz-root">
<div class="wrap">
  <h1>Tokens per run, by model and task</h1>
  <p class="sub" id="sub"></p>

  <section class="card" id="fig1">
    <h2>Median tokens per run on each task</h2>
    <p class="cap">One bar per model, taken over all 15 runs of that model on the task (5 efforts × 3 repeats). Log scale: every gridline is ten times the one before it, so a bar twice as long is not twice the tokens.</p>
    <div class="legend" id="leg1"></div>
    <div class="chart" id="c1"></div>
    <details><summary>Table view</summary><div class="tablewrap" id="t1"></div></details>
  </section>

  <section class="card" id="fig2">
    <h2>How effort changes tokens, task by task</h2>
    <p class="cap">Median of the 3 repeats at each effort. Every panel has its own log scale, so compare the shape of the lines, not the heights between panels. A hollow marker means at least one of those 3 runs failed.</p>
    <div class="legend" id="leg2"></div>
    <div class="chart" id="c2"></div>
    <p class="note">Runs that timed out (40 minutes) or ran past the model's output limit are counted with the tokens spent up to the stop, so their figures are a floor.</p>
    <details><summary>Table view</summary><div class="tablewrap" id="t2"></div></details>
  </section>
</div>
<div class="tip" id="tip" role="status"></div>
</div>
<script>
const D = __DATA__;
const NS = "http://www.w3.org/2000/svg";
const root = document.querySelector(".viz-root");
const MODELS = D.models, EFF = D.efforts, TASKS = D.tasks;
const SHORT = {low: "low", medium: "med", high: "high", xhigh: "xhigh", max: "max"};
const colorOf = i => "var(--series-" + (i + 1) + ")";
const fmt = v => v >= 1e6 ? (v / 1e6).toPrecision(3) + "M" : v >= 1e3 ? (v / 1e3).toPrecision(3) + "K" : String(Math.round(v));
const full = v => Math.round(v).toLocaleString("en-US");
const tick = v => v >= 1e6 ? (v / 1e6) + "M" : v >= 1e3 ? (v / 1e3) + "K" : String(v);

function svgEl(tag, attrs, parent, text) {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (text !== undefined) e.textContent = text;
  if (parent) parent.appendChild(e);
  return e;
}
function htmlEl(tag, cls, parent, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  if (parent) parent.appendChild(e);
  return e;
}

document.getElementById("sub").textContent =
  D.runs + " runs (10 tasks × 4 models × 5 efforts × 3 repeats), run " + D.run +
  ". Tokens are the Claude Code session-log totals: fresh input, cache writes, cache reads and output together.";

// ---- legends
function legend(id, kind, hollow) {
  const box = document.getElementById(id);
  MODELS.forEach((m, i) => {
    const s = htmlEl("span", "", box);
    const k = htmlEl("i", kind, s);
    if (kind === "bar") k.style.background = colorOf(i); else k.style.borderTopColor = colorOf(i);
    s.appendChild(document.createTextNode(m.name));
  });
  if (hollow) {
    const s = htmlEl("span", "", box);
    htmlEl("i", "dot", s);
    s.appendChild(document.createTextNode("at least one of 3 runs failed"));
  }
}
legend("leg1", "bar", false);
legend("leg2", "line", true);

// ---- tooltip
const tip = document.getElementById("tip");
function showTip(x, y) {
  tip.style.display = "block";
  const r = tip.getBoundingClientRect();
  let left = x + 14, top = y + 14;
  if (left + r.width > innerWidth - 8) left = x - r.width - 14;
  if (top + r.height > innerHeight - 8) top = y - r.height - 14;
  tip.style.left = Math.max(8, left) + "px";
  tip.style.top = Math.max(8, top) + "px";
}
function hideTip() { tip.style.display = "none"; }
function tipRow(parent, i, name, value, on) {
  const r = htmlEl("div", "row" + (on ? " on" : ""), parent);
  const k = htmlEl("span", "k", r); k.style.borderTopColor = colorOf(i);
  htmlEl("span", "sec", r, name);
  htmlEl("b", "", r, value);
  return r;
}

// ---- chart 1: grouped bars on a log axis
function chart1() {
  const host = document.getElementById("c1");
  host.textContent = "";
  const W = Math.max(300, host.clientWidth);
  const M = {l: W < 560 ? 112 : 128, r: W < 560 ? 52 : 76, t: 6, b: 40};
  const lane = 12, gap = 2, group = 4 * lane + 3 * gap, rowH = 70, padY = (rowH - group) / 2;
  const H = M.t + TASKS.length * rowH + M.b;
  const lo = 3, hi = 7; // log10 of 1K .. 10M
  const x = v => M.l + (Math.log10(v) - lo) / (hi - lo) * (W - M.l - M.r);
  const svg = svgEl("svg", {width: W, height: H, viewBox: "0 0 " + W + " " + H, role: "group",
    "aria-label": "Median tokens per run for each model on each task, log scale"}, host);
  for (let p = lo; p <= hi; p++) {
    const gx = x(Math.pow(10, p));
    svgEl("line", {x1: gx, x2: gx, y1: M.t, y2: H - M.b, stroke: "var(--grid)", "stroke-width": 1}, svg);
    svgEl("text", {x: gx, y: H - M.b + 16, "text-anchor": "middle", "font-size": 11, fill: "var(--text-secondary)"}, svg, tick(Math.pow(10, p)));
  }
  svgEl("line", {x1: M.l, x2: M.l, y1: M.t, y2: H - M.b, stroke: "var(--axis)", "stroke-width": 1}, svg);
  svgEl("text", {x: (M.l + W - M.r) / 2, y: H - 6, "text-anchor": "middle", "font-size": 11, fill: "var(--text-secondary)"}, svg, "tokens per run (log scale)");

  TASKS.forEach((t, ti) => {
    const top = M.t + ti * rowH;
    const g = svgEl("g", {}, svg);
    const hover = svgEl("rect", {x: 0, y: top, width: W, height: rowH, fill: "var(--hover)", opacity: 0}, g);
    svgEl("text", {x: M.l - 10, y: top + rowH / 2 + 4, "text-anchor": "end", "font-size": W < 560 ? 11 : 12.5, fill: "var(--text-primary)"}, g, "L" + t.level + " " + t.name);
    const vals = MODELS.map(m => D.agg[t.name][m.key].median);
    const mx = Math.max(...vals), mn = Math.min(...vals);
    const lanes = [];
    MODELS.forEach((m, mi) => {
      const v = vals[mi], y = top + padY + mi * (lane + gap), x0 = x(1e3), w = x(v) - x0, r = 4;
      const bar = svgEl("path", {d: "M" + x0 + "," + y + "H" + (x0 + w - r) + "a" + r + "," + r + " 0 0 1 " + r + "," + r +
        "V" + (y + lane - r) + "a" + r + "," + r + " 0 0 1 " + (-r) + "," + r + "H" + x0 + "Z", fill: colorOf(mi)}, g);
      lanes.push(bar);
      const first = ti === 0;
      if (first || v === mx || v === mn)
        svgEl("text", {x: x0 + w + 7, y: y + lane / 2 + 3.5, "font-size": 10.5, fill: "var(--text-secondary)"}, g,
          (first ? m.name + " " : "") + fmt(v));
    });
    const hit = svgEl("rect", {x: 0, y: top, width: W, height: rowH, class: "hit", tabindex: 0, role: "img",
      "aria-label": "L" + t.level + " " + t.name + ": " + MODELS.map((m, mi) => m.name + " " + full(vals[mi]) + " tokens").join(", ")}, g);
    function show(cx, cy, laneIdx) {
      hover.setAttribute("opacity", 1);
      lanes.forEach((b, i) => b.setAttribute("opacity", laneIdx === null || laneIdx === i ? 1 : 0.55));
      tip.textContent = "";
      htmlEl("h3", "", tip, "L" + t.level + " " + t.name + " · median of 15 runs");
      MODELS.forEach((m, mi) => {
        const a = D.agg[t.name][m.key];
        tipRow(tip, mi, m.name, full(a.median), laneIdx === mi);
        htmlEl("div", "extra", tip, "range " + fmt(a.min) + " to " + fmt(a.max) + " · passed " + a.passed + "/" + a.n);
      });
      showTip(cx, cy);
    }
    function hide() { hover.setAttribute("opacity", 0); lanes.forEach(b => b.setAttribute("opacity", 1)); hideTip(); }
    hit.addEventListener("pointermove", e => {
      const box = hit.getBoundingClientRect();
      const li = Math.floor((e.clientY - box.top - padY) / (lane + gap));
      show(e.clientX, e.clientY, li >= 0 && li < 4 ? li : null);
    });
    hit.addEventListener("pointerleave", hide);
    hit.addEventListener("focus", () => { const b = hit.getBoundingClientRect(); show(b.left + b.width / 2, b.top + b.height / 2, null); });
    hit.addEventListener("blur", hide);
  });
}

// ---- chart 2: small multiples, effort on x, median tokens (log) on y, one panel per task
function niceTicks(lo, hi) {
  let out = [];
  for (const mults of [[1, 2, 5], [1, 2, 3, 5, 7], [1, 1.5, 2, 3, 4, 5, 7]]) {
    out = [];
    for (let p = Math.floor(Math.log10(lo)) - 1; p <= Math.ceil(Math.log10(hi)); p++)
      for (const m of mults) { const v = m * Math.pow(10, p); if (v >= lo && v <= hi) out.push(v); }
    if (out.length >= 3) break;
  }
  return out;
}
function chart2() {
  const host = document.getElementById("c2");
  host.textContent = "";
  const W = Math.max(320, host.clientWidth);
  const cols = W >= 980 ? 5 : W >= 520 ? 2 : 1, gapX = 16, gapY = 12;
  const pw = (W - (cols - 1) * gapX) / cols, ph = 196, rows = Math.ceil(TASKS.length / cols);
  const H = rows * ph + (rows - 1) * gapY;
  const P = {l: 40, r: 8, t: 26, b: 24};
  const svg = svgEl("svg", {width: W, height: H, viewBox: "0 0 " + W + " " + H, role: "group",
    "aria-label": "Median tokens against effort for each model, one panel per task"}, host);
  TASKS.forEach((t, ti) => {
    const ox = (ti % cols) * (pw + gapX), oy = Math.floor(ti / cols) * (ph + gapY);
    const g = svgEl("g", {transform: "translate(" + ox + "," + oy + ")"}, svg);
    const all = [];
    MODELS.forEach(m => EFF.forEach(e => all.push(D.cells[t.name][m.key][e].median)));
    const lo = Math.min(...all) / 1.35, hi = Math.max(...all) * 1.35;
    const yy = v => P.t + (1 - (Math.log10(v) - Math.log10(lo)) / (Math.log10(hi) - Math.log10(lo))) * (ph - P.t - P.b);
    const xx = k => P.l + (k + 0.5) / EFF.length * (pw - P.l - P.r);
    svgEl("text", {x: 0, y: 14, "font-size": 12.5, "font-weight": 600, fill: "var(--text-primary)"}, g, "L" + t.level + " " + t.name);
    const ticks = niceTicks(lo, hi);
    ticks.forEach(v => {
      svgEl("line", {x1: P.l, x2: pw - P.r, y1: yy(v), y2: yy(v), stroke: "var(--grid)", "stroke-width": 1}, g);
      svgEl("text", {x: P.l - 6, y: yy(v) + 3.5, "text-anchor": "end", "font-size": 10, fill: "var(--text-secondary)"}, g, tick(v));
    });
    svgEl("line", {x1: P.l, x2: pw - P.r, y1: ph - P.b, y2: ph - P.b, stroke: "var(--axis)", "stroke-width": 1}, g);
    EFF.forEach((e, k) => svgEl("text", {x: xx(k), y: ph - 8, "text-anchor": "middle", "font-size": 10, fill: "var(--text-secondary)"}, g, SHORT[e]));
    const cross = svgEl("line", {y1: P.t, y2: ph - P.b, stroke: "var(--axis)", "stroke-width": 1, opacity: 0}, g);
    MODELS.forEach((m, mi) => {
      const pts = EFF.map((e, k) => [xx(k), yy(D.cells[t.name][m.key][e].median), D.cells[t.name][m.key][e]]);
      svgEl("path", {d: pts.map((p, i) => (i ? "L" : "M") + p[0] + "," + p[1]).join(""), fill: "none", stroke: colorOf(mi),
        "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round"}, g);
      pts.forEach(p => {
        const bad = p[2].passed < p[2].n;
        svgEl("circle", {cx: p[0], cy: p[1], r: 4, fill: bad ? "var(--surface-1)" : colorOf(mi), stroke: bad ? colorOf(mi) : "var(--surface-1)",
          "stroke-width": 2}, g);
      });
    });
    const hit = svgEl("rect", {x: P.l, y: 0, width: pw - P.l - P.r, height: ph, class: "hit", tabindex: 0, role: "img",
      "aria-label": "L" + t.level + " " + t.name + ": median tokens at each effort for each model"}, g);
    function show(k, cx, cy) {
      cross.setAttribute("x1", xx(k)); cross.setAttribute("x2", xx(k)); cross.setAttribute("opacity", 1);
      tip.textContent = "";
      htmlEl("h3", "", tip, "L" + t.level + " " + t.name + " · " + EFF[k] + " effort");
      MODELS.forEach((m, mi) => {
        const c = D.cells[t.name][m.key][EFF[k]];
        tipRow(tip, mi, m.name, full(c.median), false);
        const f = Object.keys(c.fails).map(r => c.fails[r] + " " + r).join(", ");
        htmlEl("div", "extra", tip, "passed " + c.passed + "/" + c.n + (f ? " · " + f : ""));
      });
      showTip(cx, cy);
    }
    function nearest(clientX) {
      const b = hit.getBoundingClientRect();
      return Math.max(0, Math.min(EFF.length - 1, Math.floor((clientX - b.left) / b.width * EFF.length)));
    }
    let cur = 0;
    hit.addEventListener("pointermove", e => { cur = nearest(e.clientX); show(cur, e.clientX, e.clientY); });
    hit.addEventListener("pointerleave", () => { cross.setAttribute("opacity", 0); hideTip(); });
    hit.addEventListener("focus", () => { const b = hit.getBoundingClientRect(); show(cur, b.left + b.width / 2, b.top + b.height / 2); });
    hit.addEventListener("blur", () => { cross.setAttribute("opacity", 0); hideTip(); });
    hit.addEventListener("keydown", e => {
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        cur = Math.max(0, Math.min(EFF.length - 1, cur + (e.key === "ArrowRight" ? 1 : -1)));
        const b = hit.getBoundingClientRect(); show(cur, b.left + b.width / 2, b.top + b.height / 2); e.preventDefault();
      }
    });
  });
}

// ---- table views (the same numbers, readable without hover)
function tables() {
  const t1 = document.getElementById("t1"), t2 = document.getElementById("t2");
  const a = htmlEl("table", "", t1), h = htmlEl("tr", "", htmlEl("thead", "", a));
  htmlEl("th", "", h, "Level"); htmlEl("th", "", h, "Task");
  MODELS.forEach(m => htmlEl("th", "", h, m.name + " median (passed)"));
  const tb = htmlEl("tbody", "", a);
  TASKS.forEach(t => {
    const r = htmlEl("tr", "", tb);
    htmlEl("td", "", r, "L" + t.level); htmlEl("td", "", r, t.name);
    MODELS.forEach(m => { const v = D.agg[t.name][m.key]; htmlEl("td", "num", r, full(v.median) + " (" + v.passed + "/" + v.n + ")"); });
  });
  const b = htmlEl("table", "", t2), h2 = htmlEl("tr", "", htmlEl("thead", "", b));
  htmlEl("th", "", h2, "Task"); htmlEl("th", "", h2, "Effort");
  MODELS.forEach(m => htmlEl("th", "", h2, m.name + " median (passed of 3)"));
  const tb2 = htmlEl("tbody", "", b);
  TASKS.forEach(t => EFF.forEach(e => {
    const r = htmlEl("tr", "", tb2);
    htmlEl("td", "", r, "L" + t.level + " " + t.name); htmlEl("td", "", r, e);
    MODELS.forEach(m => { const c = D.cells[t.name][m.key][e]; htmlEl("td", "num", r, full(c.median) + " (" + c.passed + "/" + c.n + ")"); });
  }));
}

function draw() { chart1(); chart2(); }
tables();
draw();
let rt = null;
new ResizeObserver(() => { clearTimeout(rt); rt = setTimeout(draw, 120); }).observe(document.getElementById("fig1"));
</script>
</body>
</html>
"""


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(2)
    src, out = sys.argv[1], sys.argv[2]
    rows = [json.loads(line) for line in open(src, encoding="utf-8") if line.strip()]
    data = json.dumps(build(rows), separators=(",", ":")).replace("</", "<\\/")
    with open(out, "w", encoding="utf-8") as f:
        f.write(PAGE.replace("__DATA__", data))
    print("Wrote %s (%d runs)" % (out, len(rows)))


if __name__ == "__main__":
    main()
