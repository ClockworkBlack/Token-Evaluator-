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


TASK_INFO = {
    "sum": ("One addition (4817 + 2365).", "no", "the number",
            "Nothing to trip on: every model passes at every effort."),
    "sort-words": ("Sort ten words alphabetically and reply with the words only.", "no", "the exact order, nothing else",
                   "Format is strict: one Haiku run (xhigh) added a lead-in word and failed."),
    "explain": ("Write a roughly 400-word explanation.", "no", "length between 250 and 650 words",
                "Every run passes, but max effort costs 2.6x to 10x the tokens of low."),
    "definition": ("Work out revenue from a data file, following the data dictionary beside it.", "yes",
                   "the answer must follow the dictionary",
                   "The dictionary has to be read first: Haiku passed only at xhigh and max."),
    "bugfix": ("Fix two bugs in a small module.", "yes", "hidden tests",
               "The hidden tests catch the second bug; every model found both."),
    "csv-merge": ("Merge three seeded CSV files and total them.", "yes", "totals to the cent",
                  "Every run passes; tokens grow 3x to 4x from low to max."),
    "ledger": ("Final balances from 286 ledger rows under seven rules, three of them order-dependent; no tools.", "no",
               "every balance to the cent, and both counts",
               "Sonnet at low passed 1 of 3; Haiku slipped at medium and ran past the reply limit at max."),
    "longest-regex": ("Write a regular-expression engine for a rule book of its own (leftmost, longest, a fixed way to "
                      "divide the match); no library does this.", "yes",
                      "about 700 hidden cases, plus 14 patterns with a time limit",
                      "Every failure is a 40-minute timeout at xhigh or max."),
    "inventory": ("Stock kept in lots, first in first out, over 480 events: partial lots, returns, scrapping, repricing, "
                  "rejected sales, fees; no tools.", "no", "units and value per product, profit and rejections, all exact",
                  "Haiku 0 of 15. The stronger models mostly pass; at max they run out of time or reply length."),
    "sql-engine": ("Write an in-memory SQL engine that gives what SQLite gives (joins, grouping, NULL logic, ordering, "
                   "limits) without using SQLite.", "yes", "520 hidden queries: every row, value and type",
                   "The largest job: 1.2M to 64M tokens a run. Sonnet, Opus and Fable fail at xhigh and max, by timeout."),
}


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
    gloss = []
    for lv, t in tasks:
        rs = [r for r in rows if r["task"] == t]
        info = TASK_INFO[t]
        ended = {"passed": sum(1 for r in rs if r["passed"]),
                 "wrong answer": sum(1 for r in rs if not r["passed"] and not r.get("fail_reason")),
                 "timeout": sum(1 for r in rs if r.get("fail_reason") == "timeout"),
                 "output limit": sum(1 for r in rs if r.get("fail_reason") == "output limit")}
        gloss.append({"level": lv, "name": t, "what": info[0], "tools": info[1], "graded": info[2], "note": info[3],
                      "ended": ended, "n": len(rs),
                      "median": statistics.median(r["tokens"] for r in rs),
                      "lo": min(r["tokens"] for r in rs), "hi": max(r["tokens"] for r in rs)})
    return {"gloss": gloss, "tasks": [{"level": lv, "name": t} for lv, t in tasks],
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
.gtable td, .gtable th { white-space: normal; text-align: left; vertical-align: top; padding: 7px 10px; }
.gtable td.c, .gtable th.c { text-align: center; }
.gtable .lv { color: var(--text-secondary); white-space: nowrap; }
.gtable .nm { font-weight: 600; white-space: nowrap; }
.gtable .sub { color: var(--text-secondary); margin: 0; font-size: 12px; max-width: none; }
.mini { display: flex; flex-direction: column; gap: 3px; min-width: 84px; }
.mini div { display: flex; align-items: center; gap: 6px; }
.mini .tr { flex: 1; height: 8px; background: var(--grid); border-radius: 3px; overflow: hidden; }
.mini .fl { height: 100%; border-radius: 3px; }
.mini span { font-size: 11px; color: var(--text-secondary); width: 34px; font-variant-numeric: tabular-nums; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }
@media (max-width: 820px) { .two { grid-template-columns: 1fr; } }
.src .two { margin-top: 14px; }
.src h3 { font-size: 13.5px; margin: 14px 0 4px; }
.src h3:first-child { margin-top: 0; }
.src ul { margin: 0; padding-left: 18px; font-size: 13px; }
.src li { margin: 0 0 5px; }
.src code { font-size: 12px; background: var(--hover); padding: 1px 4px; border-radius: 4px; }
.scroll { overflow-x: auto; }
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

  <section class="card" id="fig0">
    <h2>What each task is</h2>
    <p class="cap">Ten tasks from a one-line sum to two extreme jobs, run on every model at every effort, 3 times each (60 runs per task). The bars show how many of a model's 15 runs on the task passed; the light bar is the full 15.</p>
    <div class="legend" id="leg0"></div>
    <div class="scroll"><table class="gtable" id="tg"></table></div>
  </section>

  <section class="card" id="fig1">
    <h2>Median tokens per run on each task, and where each model passed</h2>
    <p class="cap">Bars: the median over all 15 runs of that model on the task (5 efforts × 3 repeats), log scale, so a bar twice as long is far more than twice the tokens. Light bars on the right: how many of those 15 runs passed.</p>
    <div class="legend" id="leg1"></div>
    <div class="chart" id="c1"></div>
    <details><summary>Table view</summary><div class="tablewrap" id="t1"></div></details>
  </section>

  <section class="card" id="fig3">
    <h2>Pass map: task × model × effort, with the tokens spent</h2>
    <p class="cap">One cell per setting. Top row of blocks: one block per run, filled when that run passed (3 blocks = 3 runs). Number: median tokens. Light bar under it: the same tokens on a log scale from 1K (empty) to 10M (full).</p>
    <div class="scroll"><div class="chart" id="c3"></div></div>
    <details><summary>Table view</summary><div class="tablewrap" id="t2"></div></details>
  </section>

  <section class="card" id="fig2">
    <h2>How effort changes tokens, task by task</h2>
    <p class="cap">Lines: median of the 3 repeats at each effort; every panel has its own log scale, so compare the shape of the lines, not heights between panels. A hollow marker means at least one of those 3 runs failed. The light bars under each panel repeat the pass blocks of the pass map for each model (same order as the legend).</p>
    <div class="legend" id="leg2"></div>
    <div class="chart" id="c2"></div>
    <p class="note">Runs that timed out (40 minutes) or ran past the model's output limit are counted with the tokens spent up to the stop, so their figures are a floor. All numbers are in the table view under the pass map.</p>
  </section>

  <section class="card src" id="fig4">
    <h2>Sources, related work and what is still open</h2>
    <div class="two">
      <div>
        <h3>Data behind these charts (MEASURED)</h3>
        <ul>
          <li>Run <code>baseline-10x-2026-12</code>: 600 runs, 10 tasks × 4 models × 5 efforts × 3 repeats, 2026-12-10 22:01Z to 2026-12-11 05:37Z. Tokens are the Claude Code session-log totals of each run (fresh input, cache write, cache read, output).</li>
          <li>Per-run rows: <code>tests/live/evaluator/baseline-10x-2026-12/runs.csv</code> and <code>runs.jsonl</code>; tables in <code>summary.md</code>; open items in <code>HANDOFF.md</code>. Branch <code>claude/eager-galileo-9g5zpo</code>.</li>
          <li>Task definitions and graders: <code>skill/token-budget-runner/scripts/bench_suite2.py</code> and <code>evaluator.py</code>; the task table is in <code>skill/token-budget-runner/EVALUATOR.md</code> section 3.</li>
          <li>Limits: one account, 3 repeats per setting, a 40-minute cap per run that shapes the xhigh and max results, prices at list price.</li>
        </ul>
        <h3>Related work in other chats and branches (cited, not merged into these charts)</h3>
        <ul>
          <li><b>Hardest evaluation suites (tier4 ladders)</b>, branch <code>claude/tender-brahmagupta-vrjbk7</code> (last commit c5c0b13; <code>RESULTS.md</code> section 14, <code>tests/tier4-ladder/</code>, <code>tests/tier4-tools/</code>). Ten task families with levels, one instance per level, a 20-minute call limit; it reports the highest level each setting passed. Its scorecard page ranks Fable 5.2 at max first and Haiku 5.5 at low last under that chat's own scoring rule. Different protocol, so not plotted here; not re-checked by me.</li>
          <li><b>tier3 suites</b> (<code>tests/tier3-hard</code>, <code>tests/tier3-tools</code>, section 13 of this branch's <code>RESULTS.md</code>): 14 tasks, only Haiku and Sonnet piloted there; the full model × effort run is not recorded on this branch.</li>
          <li><b>Token count accuracy</b> chat: estimates match 47 samples (JSON about 3%, prose 8 to 11%, code 12 to 15%); live Anthropic counting and special pricing remain unverified.</li>
        </ul>
      </div>
      <div>
        <h3>Open for this baseline</h3>
        <ul>
          <li>Write the baseline's section in <code>RESULTS.md</code>. The tier4 branch already took section 14, so this one should be section 15, and the references to "section 14" in <code>EVALUATOR.md</code> and <code>bench_suite2.py</code> need updating when it is written.</li>
          <li>Rebuild the package (<code>python3 tools/build_dist.py</code>), rerun the selftests, then commit and push.</li>
          <li>Final report to the user (headline table, floors, plan reading).</li>
          <li>The Fable usage window was at 101% (rejected, extra usage active) on 2026-12-11 05:36Z: new live runs need the user's go-ahead.</li>
          <li>Possible follow-up, not agreed: rerun L8 and L10 at xhigh and max with a longer cap, to separate speed from capability.</li>
          <li>Next month: the same command with a new run name, then <code>evaluator.py compare</code>.</li>
        </ul>
        <h3>Open in other chats</h3>
        <ul>
          <li>tier4: whether COUNT, LOGIC, SPEC, INDUCE and UNLOCK should get harder levels; whether UNLOCK and GAME are the two extra categories wanted; keep the warning-only rule for reading <code>/proc/meminfo</code>; whether <code>.claude/settings.json</code> should ever be committed; a budget cap other than $706.67; archiving the resume 1 chat despite unpushed work.</li>
          <li>tier3: close it out as the easy tier or retune it.</li>
        </ul>
        <h3>Not yet measured anywhere (<code>RESULTS.md</code>, "What is still untested")</h3>
        <ul>
          <li>A real plan-limit error mid-step and the 5-hour window; the dollar value of 1% on other plans (Free is unmeasured).</li>
          <li>Tasks of hours, context near the model's limit, long design work and person-judged writing.</li>
          <li>Other Claude Code versions, Windows and macOS; Haiku's separate price for prompts above 100K tokens.</li>
        </ul>
      </div>
    </div>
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
legend("leg0", "bar", false);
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
  const passW = W < 560 ? 40 : 72;
  const M = {l: W < 560 ? 112 : 128, r: (W < 560 ? 52 : 76) + passW + 18, t: 24, b: 40};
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
  svgEl("text", {x: W - 6, y: M.t - 9, "text-anchor": "end", "font-size": 10.5, fill: "var(--text-secondary)"}, svg, W < 560 ? "passed" : "runs passed (of 15)");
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
      const a = D.agg[t.name][m.key], px = W - passW - 6;
      svgEl("rect", {x: px, y: y + 2, width: passW, height: lane - 4, rx: 3, fill: "var(--grid)"}, g);
      if (a.passed) svgEl("rect", {x: px, y: y + 2, width: passW * a.passed / a.n, height: lane - 4, rx: 3, fill: colorOf(mi)}, g);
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
  const pw = (W - (cols - 1) * gapX) / cols, ph = 244, rows = Math.ceil(TASKS.length / cols);
  const H = rows * ph + (rows - 1) * gapY;
  const P = {l: 40, r: 8, t: 26, b: 70};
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
    EFF.forEach((e, k) => svgEl("text", {x: xx(k), y: ph - 6, "text-anchor": "middle", "font-size": 10, fill: "var(--text-secondary)"}, g, SHORT[e]));
    // light bars: one block per run, filled when the run passed
    const sw = (pw - P.l - P.r) / EFF.length, cw = sw - 8, bw = (cw - 3) / 3, sy = ph - P.b + 8;
    MODELS.forEach((m, mi) => {
      svgEl("text", {x: P.l - 6, y: sy + mi * 9 + 6, "text-anchor": "end", "font-size": 8.5, fill: "var(--text-secondary)"}, g, m.name.split(" ")[0].slice(0, 3));
      EFF.forEach((e, k) => {
        const c = D.cells[t.name][m.key][e];
        for (let i = 0; i < 3; i++)
          svgEl("rect", {x: xx(k) - cw / 2 + i * (bw + 1.5), y: sy + mi * 9, width: bw, height: 6, rx: 2,
            fill: i < c.passed ? colorOf(mi) : "var(--grid)"}, g);
      });
    });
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

// ---- pass map: rows are tasks, columns are model x effort; blocks = runs passed, bar = tokens
function chart3() {
  const host = document.getElementById("c3");
  host.textContent = "";
  const W = Math.max(860, host.parentElement.clientWidth);
  const L = 128, gapG = 14, cellH = 40, pitch = 46, top = 58;
  const cw = (W - L - 6 - 3 * gapG) / 20 - 4;
  const H = top + TASKS.length * pitch + 4;
  const svg = svgEl("svg", {width: W, height: H, viewBox: "0 0 " + W + " " + H, role: "group",
    "aria-label": "Runs passed and median tokens for every task, model and effort; the same numbers are in the table view"}, host);
  const gx = mi => L + mi * (5 * (cw + 4) + gapG);
  const cx = (mi, k) => gx(mi) + k * (cw + 4);
  MODELS.forEach((m, mi) => {
    svgEl("rect", {x: gx(mi), y: 4, width: 5 * (cw + 4) - 4, height: 3, rx: 1.5, fill: colorOf(mi)}, svg);
    svgEl("text", {x: gx(mi), y: 24, "font-size": 12.5, "font-weight": 600, fill: "var(--text-primary)"}, svg, m.name);
    EFF.forEach((e, k) => svgEl("text", {x: cx(mi, k) + cw / 2, y: 46, "text-anchor": "middle", "font-size": 10, fill: "var(--text-secondary)"}, svg, SHORT[e]));
  });
  TASKS.forEach((t, ti) => {
    const y0 = top + ti * pitch;
    svgEl("text", {x: L - 10, y: y0 + cellH / 2 + 4, "text-anchor": "end", "font-size": 12.5, fill: "var(--text-primary)"}, svg, "L" + t.level + " " + t.name);
    MODELS.forEach((m, mi) => EFF.forEach((e, k) => {
      const c = D.cells[t.name][m.key][e], x0 = cx(mi, k), bw = (cw - 3) / 3;
      const g = svgEl("g", {}, svg);
      for (let i = 0; i < 3; i++)
        svgEl("rect", {x: x0 + i * (bw + 1.5), y: y0 + 1, width: bw, height: 9, rx: 2, fill: i < c.passed ? colorOf(mi) : "var(--grid)"}, g);
      svgEl("text", {x: x0 + cw / 2, y: y0 + 24, "text-anchor": "middle", "font-size": 9.5, fill: "var(--text-secondary)"}, g, fmt(c.median));
      svgEl("rect", {x: x0, y: y0 + 31, width: cw, height: 4, rx: 2, fill: "var(--grid)"}, g);
      const f = Math.max(0.02, Math.min(1, (Math.log10(c.median) - 3) / 4));
      svgEl("rect", {x: x0, y: y0 + 31, width: cw * f, height: 4, rx: 2, fill: "var(--text-secondary)", opacity: 0.75}, g);
      const hit = svgEl("rect", {x: x0 - 2, y: y0 - 2, width: cw + 4, height: cellH + 4, class: "hit"}, g);
      hit.addEventListener("pointermove", ev => {
        tip.textContent = "";
        htmlEl("h3", "", tip, "L" + t.level + " " + t.name + " · " + m.name + " · " + e);
        tipRow(tip, mi, "median tokens", full(c.median), false);
        const fl = Object.keys(c.fails).map(r => c.fails[r] + " " + r).join(", ");
        htmlEl("div", "extra", tip, "passed " + c.passed + "/" + c.n + (fl ? " · " + fl : ""));
        showTip(ev.clientX, ev.clientY);
      });
      hit.addEventListener("pointerleave", hideTip);
    }));
  });
}

// ---- task glossary
function glossary() {
  const tb = document.getElementById("tg");
  const hd = htmlEl("tr", "", htmlEl("thead", "", tb));
  ["Level", "Task", "What the model does", "Tools", "Graded by", "Runs passed, of 15 each", "How its 60 runs ended", "Tokens per run (median, range)", "What the runs showed"]
    .forEach((h, i) => htmlEl("th", i === 3 ? "c" : "", hd, h));
  const body = htmlEl("tbody", "", tb);
  D.gloss.forEach(t => {
    const r = htmlEl("tr", "", body);
    htmlEl("td", "lv", r, "L" + t.level);
    htmlEl("td", "nm", r, t.name);
    htmlEl("td", "", r, t.what);
    htmlEl("td", "c", r, t.tools);
    htmlEl("td", "", r, t.graded);
    const mc = htmlEl("td", "", r), mini = htmlEl("div", "mini", mc);
    MODELS.forEach((m, mi) => {
      const a = D.agg[t.name][m.key], row = htmlEl("div", "", mini);
      row.title = m.name + ": " + a.passed + " of " + a.n + " runs passed";
      const tr = htmlEl("div", "tr", row), fl = htmlEl("div", "fl", tr);
      fl.style.width = (100 * a.passed / a.n) + "%"; fl.style.background = colorOf(mi);
      htmlEl("span", "", row, a.passed + "/" + a.n);
    });
    const e = t.ended, parts = [e.passed + " passed"];
    if (e["wrong answer"]) parts.push(e["wrong answer"] + " wrong");
    if (e.timeout) parts.push(e.timeout + " timeout");
    if (e["output limit"]) parts.push(e["output limit"] + " over reply limit");
    htmlEl("td", "", r, parts.join(" · "));
    htmlEl("td", "", r, fmt(t.median) + " (" + fmt(t.lo) + " to " + fmt(t.hi) + ")");
    htmlEl("td", "", r, t.note);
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

function draw() { chart1(); chart2(); chart3(); }
glossary();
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
