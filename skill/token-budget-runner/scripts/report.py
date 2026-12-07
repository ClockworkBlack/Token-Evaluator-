#!/usr/bin/env python3
"""What-if, after-task summary, tips, credits and time estimates for token-budget-runner.

  report.py whatif --usage-json '{...}' --model ID --effort E [--compare id:effort,...] [--evals DIR] [--duration-ms N]
  report.py summary --root <task folder> [--less] [--advanced] [--json]
  report.py tips [--since 7d]
  report.py credits --estimate-tokens N --model ID [--remaining-percent P]
  report.py eta --turns T [--model ID --effort E]
  report.py audit [--since 7d]     usage by project; checks: plan % vs tokens, dropped duplicate rows, odd sessions, model mismatch

All commands: plain English by default, --advanced for technical columns, --json for machine output.
Numbers follow your display.unit preference (prefs.py). Test data comes from evaluate.py runs
(runs.jsonl under $TBR_HOME/evals); without it the what-if falls back to price only and says so.
Python 3.8+, standard library only. Reads logs, never edits them.
"""
import argparse
import datetime
import glob
import json
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import prefs  # noqa: E402
import token_counter as tc  # noqa: E402
import units  # noqa: E402

NO_DATA = "no test data for this model/effort yet"
HIGH_EFFORTS = ("high", "xhigh", "max")


def out(text=""):
    print(text)


# ------------------------------------------------------------------ small helpers

def parse_amount(text):
    m = re.match(r"^\s*\$?\s*([0-9][0-9,_]*(?:\.[0-9]+)?)\s*([kKmMbB]?)\s*$", str(text))
    if not m:
        raise SystemExit("Not a number: %s (use e.g. 120000, 120k, 1.5M)" % text)
    return float(m.group(1).replace(",", "").replace("_", "")) * {"": 1, "k": 1e3, "m": 1e6, "b": 1e9}[m.group(2).lower()]


def fmt_secs(s):
    if s is None:
        return "-"
    s = int(round(s))
    if s < 90:
        return "%ds" % s
    if s < 5400:
        return "%dm" % round(s / 60.0)
    h, m = divmod(round(s / 60.0), 60)
    return "%dh %02dm" % (h, m) if h < 48 else "%dd %dh" % (h // 24, h % 24)


def load_models():
    with open(os.path.join(HERE, "models.json"), encoding="utf-8") as f:
        return json.load(f)


def resolve_model(name, models=None):
    """Canonical model id for an id, alias, label or family word; the input itself when unknown."""
    models = models or load_models()
    m = models["models"]
    if name in m:
        return name
    low = str(name).strip().lower()
    for k, v in m.items():
        if low in ((v.get("alias") or "").lower(), (v.get("label") or "").lower()):
            return k
    for fam, ids in models["families"].items():
        if fam.lower() == low:
            return ids[0]
    return name


def family_of(model, models=None):
    models = models or load_models()
    v = models["models"].get(model)
    if v and v.get("family"):
        return v["family"]
    for fam in models["families"]:
        if fam.lower() in str(model).lower():
            return fam
    return None


def parse_config(text):
    mdl, _, eff = str(text).strip().partition(":")
    return resolve_model(mdl), (eff or "medium")


def pref_value(key, default=None):
    try:
        return prefs.get(key)
    except Exception:
        return default


def pref_configs():
    v = pref_value("compare.models")
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            v = [x for x in v.split(",") if x]
    return list(v or [])


def now_utc():
    return datetime.datetime.now(datetime.timezone.utc)


# ------------------------------------------------------------------ eval data

def evals_root(path=None):
    return path or os.path.join(prefs.alltime_dir(), "evals")


def load_runs(path=None):
    """All usable run records under an evals folder (runs.jsonl in it or any subfolder)."""
    base = evals_root(path)
    files = [base] if os.path.isfile(base) else glob.glob(os.path.join(glob.escape(base), "**", "runs.jsonl"), recursive=True)
    runs = []
    for fp in files:
        try:
            fh = open(fp, encoding="utf-8")
        except OSError:
            continue
        with fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if isinstance(r, dict) and not r.get("error") and r.get("model") and r.get("effort") \
                        and (r.get("usage") or {}).get("output_tokens"):
                    runs.append(r)
    return runs


def config_stats(runs):
    """{(model, effort): {'out': {suite: median output tokens}, 'mspt': median ms per output token, 'n': runs}}"""
    groups = {}
    for r in runs:
        groups.setdefault((resolve_model(r["model"]), r["effort"]), []).append(r)
    res = {}
    for k, rs in groups.items():
        suites = {}
        for r in rs:
            suites.setdefault(r.get("suite") or "", []).append(r["usage"]["output_tokens"])
        mspt = [r["duration_ms"] / float(r["usage"]["output_tokens"]) for r in rs if r.get("duration_ms")]
        res[k] = {"out": {s: statistics.median(v) for s, v in suites.items()},
                  "all_out": statistics.median([r["usage"]["output_tokens"] for r in rs]),
                  "mspt": statistics.median(mspt) if mspt else None, "n": len(rs)}
    return res


def out_ratio(stats, src, tgt):
    """Output-token multiplier from src to tgt config, or None without data for both."""
    a, b = stats.get(src), stats.get(tgt)
    if not a or not b:
        return None
    common = [s for s in a["out"] if s in b["out"] and a["out"][s] > 0]
    if common:
        return statistics.median([b["out"][s] / a["out"][s] for s in common])
    return b["all_out"] / a["all_out"] if a["all_out"] else None


# ------------------------------------------------------------------ what-if

def norm_usage(usage):
    s = units.split(usage)
    return {"input": s["input"], "cache_write_5m": s["cache_write_5m"], "cache_write_1h": s["cache_write_1h"],
            "cacheRead": s["cache_read"], "output": s["output"]}


def usage_from_effective(eff):
    """No breakdown known: assume 60% of effective tokens are input-side and 40% output-weighted."""
    return {"input": 0.6 * eff, "cache_write_5m": 0, "cache_write_1h": 0, "cacheRead": 0, "output": 0.4 * eff / units.W_OUT}


def energy_wh(model, out_tokens, models=None):
    models = models or load_models()
    fam = family_of(model, models)
    per = (models.get("energy", {}).get("wh_per_1k_output_tokens_by_family") or {}).get(fam)
    return None if per is None else per * out_tokens / 1000.0


def project(usage, base, targets, runs, duration_ms=None):
    """Rows for the base config and each target config. base/targets are (model, effort)."""
    u = norm_usage(usage)
    stats = config_stats(runs)
    models = load_models()
    rows = []
    for cfg in [base] + [t for t in targets if t != base]:
        is_base = cfg == base
        ratio = 1.0 if is_base else out_ratio(stats, base, cfg)
        has = ratio is not None
        r = ratio if has else 1.0
        new = dict(u, output=u["output"] * r)
        secs = None
        if is_base:
            secs = duration_ms / 1000.0 if duration_ms else None
        elif has:
            ms_t, ms_s = (stats.get(cfg) or {}).get("mspt"), (stats.get(base) or {}).get("mspt")
            if duration_ms and ms_t and ms_s:
                secs = duration_ms / 1000.0 * r * ms_t / ms_s
            elif ms_t:
                secs = new["output"] * ms_t / 1000.0
        rows.append({"model": cfg[0], "effort": cfg[1], "base": is_base, "has_data": has,
                     "output_ratio": round(r, 3), "output_tokens": round(new["output"]),
                     "effective_tokens": round(units.effective_tokens(new)),
                     "usd": units.cost_usd(new, cfg[0]), "energy_wh": energy_wh(cfg[0], new["output"], models),
                     "seconds": secs, "n_runs": (stats.get(cfg) or {}).get("n", 0),
                     "note": "this run" if is_base else ("" if has else NO_DATA)})
    return rows


def usage_cell(tokens, pref):
    cal = units.usage_ratio()
    if cal and pref.get("display.unit", "usage_percent") in ("usage_percent", "percent"):
        return "%s%%" % units._pct(tokens * cal["ratio"])
    return "-"


def unit_names(pref):
    return pref.get("display.unit", "usage_percent")


ENERGY_NOTE = "energy_wh is a rough estimate (a per-family guess in models.json), not a measurement"


def show_energy(pref, advanced=False):
    """Energy is an optional, advanced column: shown with --advanced, or when display.energy is on."""
    return bool(advanced) or str(pref.get("display.energy", "off")).lower() in ("on", "true", "1", "yes")


def whatif_table(rows, pref, advanced=False):
    unit = unit_names(pref)
    en = show_energy(pref, advanced)
    head = ["config", "tokens"]
    if unit != "tokens":
        head.append("usage" if unit in ("usage_percent", "percent") else unit)
    head += ["credits"] + (["energy (rough)"] if en else []) + ["time", "note"]
    if advanced:
        head[2:2] = ["output"]
    lines = [head]
    for r in rows:
        usd = r["usd"]
        cells = ["%s:%s" % (r["model"].replace("claude-", ""), r["effort"]), units.human(r["effective_tokens"])]
        if advanced:
            cells.append("%s (x%.2f)" % (units.human(r["output_tokens"]), r["output_ratio"]))
        if unit != "tokens":
            if unit in ("usage_percent", "percent"):
                cells.append(usage_cell(r["effective_tokens"], pref))
            else:
                cells.append(units.usd_text(usd) if usd is not None else "n/a")
        cells.append(("%s (%s)" % (("%.0f" % usd) if usd >= 10 else ("%.2f" % usd), units.usd_text(usd))) if usd is not None
                     and unit == "credits" else (units.usd_text(usd) if usd is not None else "price unknown"))
        if en:
            cells.append("~%.2g Wh (rough)" % r["energy_wh"] if r["energy_wh"] is not None else "-")
        cells.append(fmt_secs(r["seconds"]))
        cells.append(r["note"])
        lines.append(cells)
    widths = [max(len(l[i]) for l in lines) for i in range(len(head))]
    text = ["  ".join(c.ljust(widths[i]) for i, c in enumerate(l)).rstrip() for l in lines]
    return "\n".join(text)


def whatif_notes(rows, pref, advanced=False):
    notes = []
    if unit_names(pref) in ("usage_percent", "percent") and not units.usage_ratio():
        notes.append("No usage % yet: add one /usage reading (units.py calibrate) to see this as a % of your limit.")
    if any(not r["has_data"] and not r["base"] for r in rows):
        notes.append("Rows marked '%s' only change the price. Run evaluate.py to measure them." % NO_DATA)
    notes.append("Credits are API list price.")
    if show_energy(pref, advanced):
        notes.append("Energy is a rough estimate from models.json (a per-family guess, not a measurement): good for comparing, "
                     "not for accounting. Turn it off with `prefs.py set display.energy off`.")
    else:
        notes.append("Energy is off. Show it (rough estimate) with --advanced, or `prefs.py set display.energy on`.")
    return notes


def cmd_whatif(a):
    try:
        usage = json.loads(a.usage_json)
    except ValueError:
        raise SystemExit("--usage-json must be JSON, e.g. '{\"input\":1000,\"cacheRead\":50000,\"output\":8000}'")
    if not isinstance(usage, dict):
        raise SystemExit("--usage-json must be a JSON object")
    if "effective_tokens" in usage and not any(k in usage for k in ("input", "input_tokens", "output", "output_tokens", "tokens")):
        usage = usage_from_effective(float(usage["effective_tokens"]))
    base = (resolve_model(a.model), a.effort)
    cfgs = a.compare.split(",") if a.compare else pref_configs()
    targets = [parse_config(c) for c in cfgs if c.strip()]
    dur = a.duration_ms if a.duration_ms is not None else usage.get("duration_ms")
    rows = project(usage, base, targets, load_runs(a.evals), dur)
    pref = prefs.load()
    if a.json:
        print(json.dumps({"rows": rows, "unit": unit_names(pref), "energy_note": ENERGY_NOTE}, indent=2))
        return 0
    out("If this task had run on another setting (same input and requests, output scaled from your test data)")
    out(whatif_table(rows, pref, a.advanced or pref.get("display.advanced")))
    out()
    for n in whatif_notes(rows, pref, a.advanced or pref.get("display.advanced")):
        out(n)
    return 0


# ------------------------------------------------------------------ task folder reading

def read_lines(path):
    try:
        with open(path, encoding="utf-8") as f:
            return [l.rstrip("\n") for l in f]
    except OSError:
        return []


def parse_spend(text):
    m = re.match(r"^(MEASURED|ESTIMATED)\s*(?:\([^)]*\)\s*)?([0-9][0-9,\.]*)\s*([kKmM]?)", text.strip())
    if not m:
        return None, None
    try:
        n = float(m.group(2).replace(",", "")) * {"": 1, "k": 1e3, "m": 1e6}[m.group(3).lower()]
    except ValueError:
        return m.group(1), None
    return m.group(1), n


def read_ledger(root):
    rows = []
    for line in read_lines(os.path.join(root, "handoff", "LEDGER.md"))[1:]:
        parts = [p.strip() for p in line.split(" | ")]
        if len(parts) < 5 or not parts[0].replace(".", "").isdigit():
            continue
        kind, n = parse_spend(parts[2])
        rows.append({"step": parts[0], "status": parts[1], "kind": kind, "spend": n, "files": parts[3],
                     "time": tc.parse_ts(parts[4])})
    return rows


def read_plan(root):
    plan = {"steps": {}, "budget": None}
    for line in read_lines(os.path.join(root, "handoff", "PLAN.md")):
        parts = [p.strip() for p in line.split(" | ")]
        if len(parts) >= 5 and parts[0].isdigit():
            est = None if "request" in parts[4] else (re.sub(r"[^0-9]", "", parts[4]) or None)
            plan["steps"][parts[0]] = {"name": parts[1], "tier": parts[2], "config": parts[3],
                                       "estimate": float(est) if est else None, "check": parts[5] if len(parts) > 5 else ""}
    return plan


def check_first_try(root, step):
    """True when the first recorded check run for the step exited 0, False if not, None without evidence."""
    exits = re.findall(r"\[exit (\d+)\]", "\n".join(read_lines(os.path.join(root, "handoff", "checks", "step-%s.txt" % step))))
    return None if not exits else exits[0] == "0"


def tc_args(claude_dir=None):
    return argparse.Namespace(tool="claude", claude_dir=claude_dir or tc.default_claude_dir(), codex_dir=tc.default_codex_dir())


def load_recs(claude_dir=None):
    try:
        return tc.load(tc_args(claude_dir), tc.new_stats(), {})
    except SystemExit:
        return []


def active_seconds(recs, gap=300):
    ts = sorted(r["ts"] for r in recs)
    return sum(d for d in ((b - a).total_seconds() for a, b in zip(ts, ts[1:])) if d <= gap)


def sum_usage(recs):
    v = [sum(r["v"][i] for r in recs) for i in range(6)]
    return {"input": v[0], "cache_write_5m": v[4], "cache_write_1h": v[5] or (v[1] - v[4] if not v[4] else 0),
            "cacheRead": v[2], "output": v[3]}


def history_path():
    return os.path.join(prefs.alltime_dir(), "history.jsonl")


def read_history():
    out_ = []
    for line in read_lines(history_path()):
        try:
            d = json.loads(line)
            if isinstance(d, dict):
                out_.append(d)
        except ValueError:
            pass
    return out_


def record_history(root, name, started, effective_tokens):
    root = os.path.realpath(root)
    if any(os.path.realpath(h.get("root", "")) == root for h in read_history()):
        return
    try:
        os.makedirs(prefs.alltime_dir(), exist_ok=True)
        with open(history_path(), "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": now_utc().isoformat(timespec="seconds"), "task": name, "root": root,
                                "started": started.isoformat(timespec="seconds") if started else None,
                                "effective": effective_tokens}) + "\n")
    except OSError:
        pass


def before_skill(all_recs, first_start):
    """Average effective tokens per session in the 30 days before the first tbr task."""
    if first_start is None:
        return None
    lo = first_start - datetime.timedelta(days=30)
    by = {}
    for r in all_recs:
        if r["tool"] == "claude" and lo <= r["ts"] < first_start:
            by[r["session"]] = by.get(r["session"], 0.0) + tc.effective(r["v"])
    if len(by) < 3:
        return {"sessions": len(by), "average": None}
    return {"sessions": len(by), "average": sum(by.values()) / len(by)}


def find_baselines(root, given=None):
    cands = [given] if given else []
    d = os.path.abspath(root)
    for _ in range(4):
        cands.append(os.path.join(d, "tests", "baselines"))
        d = os.path.dirname(d)
    for c in cands:
        if c and os.path.isdir(c):
            res = []
            for sub in sorted(os.listdir(c)):
                p = os.path.join(c, sub)
                if not os.path.isdir(p):
                    continue
                eff = None
                for fn in ("usage.json", "usage.txt"):
                    fp = os.path.join(p, fn)
                    if os.path.exists(fp):
                        try:
                            txt = open(fp, encoding="utf-8").read()
                            try:
                                d_ = json.loads(txt)
                                eff = units.effective_tokens(d_) if isinstance(d_, dict) and "effective_tokens" not in d_ \
                                    else float(d_["effective_tokens"])
                            except ValueError:
                                eff = float(re.sub(r"[^0-9.]", "", txt) or 0) or None
                        except (OSError, KeyError, TypeError):
                            eff = None
                res.append({"name": sub, "effective": eff})
            return {"dir": c, "runs": res}
    return None


# ------------------------------------------------------------------ summary

def build_summary(a):
    root = os.path.abspath(a.root)
    if not os.path.isdir(os.path.join(root, "handoff")):
        raise SystemExit("No handoff/ folder in %s. Pass --root <task folder>." % root)
    models = load_models()
    info = read_lines(os.path.join(root, "handoff", "ROOT"))
    name = info[1] if len(info) > 1 else os.path.basename(root)
    started = tc.parse_ts(info[2]) if len(info) > 2 else None
    ledger, plan = read_ledger(root), read_plan(root)
    done = {}
    for r in ledger:
        if r["status"] == "done":
            done[r["step"]] = r
    steps_done = [s for s in done if s != "0"]
    ledger_total = sum(r["spend"] or 0 for r in done.values())
    complete = read_lines(os.path.join(root, "handoff", "COMPLETE"))
    ended = tc.parse_ts(complete[0]) if complete else (max((r["time"] for r in ledger if r["time"]), default=None))
    if started is None and ledger:
        started = min((r["time"] for r in ledger if r["time"]), default=None)
    elapsed = (ended - started).total_seconds() if started and ended and ended > started else None

    all_recs = load_recs(a.claude_dir)
    rr = os.path.realpath(root)
    mine = [r for r in all_recs if r["tool"] == "claude" and os.path.realpath(str(r["project"])).startswith(rr)]
    if started and ended:
        pad = datetime.timedelta(minutes=10)
        mine = [r for r in mine if started - pad <= r["ts"] <= ended + pad]
    measured = bool(mine)
    if measured:
        usage = sum_usage(mine)
        effective = units.effective_tokens(usage)
        by_model = {}
        for r in mine:
            by_model[r["model"]] = by_model.get(r["model"], 0.0) + tc.effective(r["v"])
        dom_model = max(by_model, key=by_model.get)
        usd = 0.0
        for m in by_model:
            part = sum_usage([r for r in mine if r["model"] == m])
            c = units.cost_usd(part, m)
            usd = None if (usd is None or c is None) else usd + c
        sessions = len({r["session"] for r in mine})
        active = active_seconds(mine)
        requests = len(mine)
    else:
        effective = ledger_total
        usage = usage_from_effective(effective) if effective else {}
        dom_model, usd, sessions, active, requests = None, None, None, None, None
    # model/effort of the base: the plan step that spent the most, else the dominant model
    base_cfg = None
    if plan["steps"]:
        top = max(done.values(), key=lambda r: r["spend"] or 0) if done else None
        step = plan["steps"].get(top["step"]) if top else None
        if step and "/" in step["config"]:
            base_cfg = (resolve_model(step["config"].split("/")[0]), step["config"].split("/")[1])
    if a.model:
        base_cfg = (resolve_model(a.model), a.effort or (base_cfg[1] if base_cfg else "medium"))
    elif dom_model and (not base_cfg or family_of(base_cfg[0], models) != family_of(dom_model, models)):
        base_cfg = (dom_model, a.effort or (base_cfg[1] if base_cfg else "medium"))
    base_cfg = base_cfg or (resolve_model("sonnet"), a.effort or "medium")
    if usd is None and usage:
        usd = units.cost_usd(norm_usage(usage), base_cfg[0])

    # estimate vs actual
    pairs = [(plan["steps"][s]["estimate"], done[s]["spend"], s) for s in steps_done
             if s in plan["steps"] and plan["steps"][s]["estimate"] and done[s]["spend"]]
    est_total, act_total = sum(p[0] for p in pairs), sum(p[1] for p in pairs)
    est_ratio = act_total / est_total if est_total else None

    # what-if
    targets = [parse_config(c) for c in (a.compare.split(",") if a.compare else pref_configs()) if c.strip()]
    runs = load_runs(a.evals)
    rows = project(usage, base_cfg, targets, runs, active * 1000 if active else (elapsed * 1000 if elapsed else None)) if usage else []

    # before skill
    hist = read_history()
    starts = [tc.parse_ts(h.get("started")) for h in hist if tc.parse_ts(h.get("started"))]
    first = min(starts + ([started] if started else [])) if (starts or started) else None
    before = before_skill(all_recs, first)
    per_session = effective / sessions if sessions else None
    baselines = find_baselines(root, a.baselines)

    # tips
    tips = []
    for s in steps_done:
        st = plan["steps"].get(s)
        if not st or "/" not in st["config"]:
            continue
        fam = family_of(resolve_model(st["config"].split("/")[0]), models)
        eff_lvl = st["config"].split("/")[1]
        heavy = fam in ("Opus", "Fable") or eff_lvl in HIGH_EFFORTS
        first_try = check_first_try(root, s)
        if heavy and (st["tier"] == "A" or first_try):
            tips.append("Step %s (%s) ran on %s, but its check passed on the first try. A lighter setting such as sonnet/medium or haiku/low may do it for less." % (
                s, st["name"][:40], st["config"]))
    if est_ratio is not None and est_ratio < 0.6:
        tips.append("Estimates ran high: you used %d%% of the high estimates. The next plan can budget tighter and leave less unused." % round(est_ratio * 100))
    elif est_ratio is not None and est_ratio > 1.1:
        tips.append("Estimates ran low: you used %d%% of the estimates. Keep a bigger reserve for similar tasks." % round(est_ratio * 100))
    rewrites = cache_rewrites(mine) if measured else []
    if rewrites:
        extra = sum(e["extra_effective"] for e in rewrites)
        tips.append("%d requests restarted the prompt cache after a pause, costing about %s extra tokens. Continue within 5 minutes, or hand off and start fresh." % (
            len(rewrites), fmt_tok(extra)))
    if len(tips) < 2 and not units.usage_ratio():
        tips.append("Add one /usage reading (units.py calibrate) so next time spend shows as a % of your limit.")
    if len(tips) < 2 and not runs:
        tips.append("Run evaluate.py once to get test data, so the what-if can predict output size and time instead of price only.")
    tips = tips[:4]
    if pref_value("tips", "on") in ("off", False):
        tips = []

    if a.record:
        record_history(root, name, started, effective)
    return {"task": name, "root": root, "complete": bool(complete), "started": started.isoformat() if started else None,
            "ended": ended.isoformat() if ended else None, "elapsed_seconds": elapsed, "active_seconds": active,
            "steps_done": len(steps_done), "steps_planned": len([s for s in plan["steps"] if s != "0"]),
            "measured": measured, "effective_tokens": effective, "ledger_tokens": ledger_total, "usd": usd,
            "sessions": sessions, "requests": requests, "usage": usage, "base": list(base_cfg),
            "estimate_total": est_total or None, "actual_total": act_total or None, "estimate_ratio": est_ratio,
            "steps": [{"step": s, "name": plan["steps"].get(s, {}).get("name"), "config": plan["steps"].get(s, {}).get("config"),
                       "estimate": plan["steps"].get(s, {}).get("estimate"), "actual": done[s]["spend"]} for s in steps_done],
            "whatif": rows, "energy_note": ENERGY_NOTE, "before_skill": before, "per_session": per_session, "baselines": baselines, "tips": tips}


def before_text(s):
    b = s["before_skill"]
    if not b or b["average"] is None:
        return "Before this skill: not enough history to compare (need 3 or more sessions in the 30 days before your first task)."
    txt = "Before this skill you used about %s tokens per session (%d sessions in the 30 days before your first task)." % (
        units.human(b["average"]), b["sessions"])
    if s["per_session"]:
        diff = s["per_session"] / b["average"]
        txt += " This task averaged %s per session, %s." % (
            units.human(s["per_session"]), "about the same" if 0.9 <= diff <= 1.1 else
            ("%d%% less" % round((1 - diff) * 100) if diff < 1 else "%d%% more" % round((diff - 1) * 100)))
    return txt + " Tasks differ, so treat this as a rough guide."


def baseline_text(s):
    b = s["baselines"]
    if not b:
        return None
    known = [r["effective"] for r in b["runs"] if r["effective"]]
    if not known:
        return "Baselines: %d no-skill runs found in %s, but none recorded token usage, so no token comparison." % (len(b["runs"]), b["dir"])
    med = statistics.median(known)
    return "No-skill baselines: median %s tokens over %d runs. This task used %s (%d%% of that)." % (
        units.human(med), len(known), units.human(s["effective_tokens"]), round(100.0 * s["effective_tokens"] / med))


def render_summary(s, a, pref):
    adv = a.advanced or pref.get("display.advanced")
    spend = units.show(s["effective_tokens"], "tokens", pref, advanced=False)
    cost = (" About %s at API list price." % units.usd_text(s["usd"])) if s["usd"] is not None else ""
    ratio = s["estimate_ratio"]
    est = ("Planned (high estimates) %s, actual %s: %d%% of plan." % (units.human(s["estimate_total"]), units.human(s["actual_total"]),
                                                                       round(ratio * 100))) if ratio is not None else "No estimates to compare."
    time_ = ("%s" % fmt_secs(s["elapsed_seconds"])) if s["elapsed_seconds"] else "unknown"
    steps = "%d of %d steps" % (s["steps_done"], s["steps_planned"]) if s["steps_planned"] else "%d steps" % s["steps_done"]
    if a.less or pref.get("display.verbosity") == "less":
        lines = ["Task '%s': %s done in %s." % (s["task"], steps, time_),
                 "Spent %s.%s" % (spend, cost), est]
        rows = [r for r in s["whatif"] if not r["base"] and r["has_data"] and r["usd"] is not None]
        if rows and s["usd"]:
            best = min(rows, key=lambda r: r["usd"])
            lines.append("Cheapest other setting: %s:%s, about %s." % (best["model"].replace("claude-", ""), best["effort"], units.usd_text(best["usd"])))
        else:
            lines.append(before_text(s).split(" Tasks differ")[0])
        if s["tips"]:
            lines.append("Tip: " + s["tips"][0])
        return "\n".join(lines[:5])
    L = ["Task summary: %s" % s["task"], ""]
    L.append("Spend: %s.%s%s" % (spend, cost, "" if s["measured"] else " (from the ledger; no session log found, so this is not measured per request)"))
    L.append("Time: %s on the clock%s. %s." % (time_, (", about %s actively working" % fmt_secs(s["active_seconds"])) if s["active_seconds"] else "", steps.capitalize()))
    L.append(est)
    if adv:
        L.append("")
        L.append(units.show(s["usage"], "usage", pref, s["base"][0], True).split("\n", 1)[1] if s["usage"] else "")
        L.append("sessions %s, requests %s, base config %s:%s" % (s["sessions"], s["requests"], s["base"][0], s["base"][1]))
        for st in s["steps"]:
            L.append("  step %s %-30s %-14s est %s actual %s" % (st["step"], (st["name"] or "")[:30], st["config"] or "-",
                                                                units.human(st["estimate"]) if st["estimate"] else "-", units.human(st["actual"] or 0)))
    if s["whatif"]:
        L += ["", "What if it had run on another setting?", whatif_table(s["whatif"], pref, adv), ""]
        L += whatif_notes(s["whatif"], pref, adv)
    L += ["", before_text(s)]
    bt = baseline_text(s)
    if bt:
        L.append(bt)
    if s["tips"]:
        L += ["", "Tips"] + ["  %d. %s" % (i, t) for i, t in enumerate(s["tips"], 1)]
    return "\n".join(L)


def cmd_summary(a):
    s = build_summary(a)
    if a.json:
        print(json.dumps(s, indent=2, default=str))
        return 0
    out(render_summary(s, a, prefs.load()))
    return 0


# ------------------------------------------------------------------ tips

def collect_tips(since, claude_dir, evals):
    now = now_utc()
    cutoff = tc.parse_window(since, now, False)
    recs = [r for r in load_recs(claude_dir) if cutoff is None or r["ts"] >= cutoff]
    tips = []
    rewrites = cache_rewrites(recs)
    if rewrites:
        extra = sum(e["extra_effective"] for e in rewrites)
        tips.append({"id": "cache_rewrite", "text": "%d requests came back after a pause and rewrote the prompt cache, about %s extra tokens. If you will be away over 5 minutes, hand off and start fresh." % (
            len(rewrites), fmt_tok(extra))})
    models = load_models()
    by = {}
    for r in recs:
        if r["tool"] == "claude":
            by.setdefault((r["session"], r["model"]), []).append(r["v"][3])
    for (sid, m), outs in by.items():
        if len(outs) >= 10 and family_of(m, models) in ("Opus", "Fable") and statistics.median(outs) < 100:
            tips.append({"id": "tiny_outputs", "text": "Session %s wrote only about %d tokens per request on %s. Big models cost more per token; a lighter model or lower effort may do this work for less." % (
                str(sid)[:8], statistics.median(outs), m)})
            break
    stats = config_stats(load_runs(evals))
    for (m, e), st in sorted(stats.items()):
        if e in HIGH_EFFORTS and st["n"] >= 3 and st["all_out"] < 300:
            tips.append({"id": "high_effort_tiny_output", "text": "In your tests, %s at %s effort answered in about %d output tokens. Try a lower effort: the answers are short, so extra thinking may be wasted." % (
                m, e, st["all_out"])})
            break
    readings = read_statusline(claude_dir or tc.default_claude_dir())
    if readings:
        found, _ = model_mismatches(readings, recs)
        for _c, text, tip in found[:2]:
            tips.append({"id": "model_mismatch", "text": text + " " + tip})
    return tips


def cmd_tips(a):
    if pref_value("tips", "on") in ("off", False):
        out("Tips are off. Turn them on with: prefs.py set tips on")
        return 0
    tips = collect_tips(a.since, a.claude_dir, a.evals)
    if a.json:
        print(json.dumps({"since": a.since, "tips": tips}, indent=2))
        return 0
    if not tips:
        out("No tips from the last %s: nothing wasteful stood out." % a.since)
        return 0
    out("Tips from the last %s" % a.since)
    for i, t in enumerate(tips, 1):
        out("  %d. %s" % (i, t["text"]))
    return 0


# ------------------------------------------------------------------ credits and eta

def cmd_credits(a):
    n = parse_amount(a.estimate_tokens)
    model = resolve_model(a.model)
    price = (load_models()["models"].get(model) or {}).get("price_per_mtok") or {}
    if price.get("input") is None:
        raise SystemExit("Price unknown for %s, so credits cannot be worked out." % a.model)
    usd = n * price["input"] / 1e6  # effective tokens are in input-token units
    remaining = a.remaining_percent
    src = "you said so"
    if remaining is None:
        rd = tc.read_limits(a.claude_dir or tc.default_claude_dir(), tc.default_codex_dir())
        w = next((x for x in ((rd.get("claude") or {}).get("windows") or []) if x["window"] == "five_hour"), None)
        remaining = max(0.0, 100.0 - float(w["used_pct"])) if w and w.get("used_pct") is not None and not w.get("reset_passed") else 0.0
        src = "latest status line reading" if w else "no plan reading, so assuming none"
    need = units.credits_needed(usd, n, remaining)
    cal = units.usage_ratio()
    res = {"effective_tokens": n, "model": model, "list_cost_usd": usd, "remaining_percent": remaining,
           "credits_to_buy": need, "calibrated": bool(cal)}
    if a.json:
        print(json.dumps(res, indent=2))
        return 0
    out("Goal: about %s tokens on %s, about %s at API list price." % (units.human(n), model, units.usd_text(usd)))
    if cal and remaining > 0:
        out("Your plan has about %s%% left (%s) which covers part of it." % (units._pct(remaining), src))
    elif not cal:
        out("No usage calibration yet, so nothing is counted as covered by your plan. Add one /usage reading to improve this.")
    else:
        out("Nothing left in your plan window (%s)." % src)
    out("Credits to buy: about %s (≈ %s)." % (units._credits(need), units.usd_text(need)) if need > 0 else "Credits to buy: none. Your plan covers it.")
    return 0


def cmd_eta(a):
    turns = a.turns
    stats = config_stats(load_runs(a.evals))
    source, per = None, None
    if a.model:
        cfg = (resolve_model(a.model), a.effort or "medium")
        runs = [r for r in load_runs(a.evals) if (resolve_model(r["model"]), r["effort"]) == cfg and r.get("duration_ms")]
        if runs:
            per = statistics.median([r["duration_ms"] for r in runs]) / 1000.0
            source = "your test runs of %s:%s (%d runs)" % (cfg[0], cfg[1], len(runs))
    if per is None:
        recs = [r for r in load_recs(a.claude_dir) if r["tool"] == "claude"]
        if recs:
            sid, sel = tc.pick_session(recs, "claude", None)
            ts = sorted(r["ts"] for r in sel)
            gaps = [(y - x).total_seconds() for x, y in zip(ts, ts[1:])]
            gaps = [g for g in gaps if 0 < g <= 300]
            if gaps:
                per = statistics.median(gaps)
                source = "this session's measured gap between requests (%d requests, includes your thinking time)" % len(ts)
    if per is None:
        out("No time data yet. Run evaluate.py for test timings, or try again after a few requests in this session.")
        return 1
    total = per * turns
    if a.json:
        print(json.dumps({"turns": turns, "seconds_per_request": per, "seconds": total, "source": source}))
        return 0
    out("About %s for %d requests (%s per request), from %s." % (fmt_secs(total), turns, fmt_secs(per), source))
    return 0


# ------------------------------------------------------------------ audit (helpers also used by tips/summary)

def fmt_tok(n):
    return units.human(n)


def read_statusline(claude_dir):
    """Readings written by statusline_logger.py, oldest first. [] when there is no log."""
    out_ = []
    base = os.path.join(claude_dir or tc.default_claude_dir(), "token-budget-runner", "statusline.jsonl")
    for path in (base + ".1", base):
        for line in read_lines(path):
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if isinstance(d, dict) and tc.parse_ts(d.get("ts")) is not None:
                d["_ts"] = tc.parse_ts(d.get("ts"))
                out_.append(d)
    return sorted(out_, key=lambda d: d["_ts"])


def _median(xs):
    xs = sorted(xs)
    n = len(xs)
    return None if not n else (xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2.0)


def _mad_outliers(values, k=3.0, floor=0.1):
    med = _median(values)
    mad = max(_median([abs(v - med) for v in values]), floor * abs(med), 1e-12)
    return [i for i, v in enumerate(values) if abs(v - med) > k * mad], med


def count_dropped_rows(claude_dir):
    """Usage rows in Claude Code logs that repeat an earlier message id (streaming updates, replays)."""
    seen, dup = set(), 0
    root = os.path.join(claude_dir or tc.default_claude_dir(), "projects")
    for path in glob.glob(os.path.join(glob.escape(root), "**", "*.jsonl"), recursive=True):
        for line in read_lines(path):
            if '"usage"' not in line:
                continue
            try:
                mid = ((json.loads(line) or {}).get("message") or {}).get("id")
            except (ValueError, AttributeError):
                continue
            if mid:
                if mid in seen:
                    dup += 1
                seen.add(mid)
    return dup


def plan_jump_findings(readings, recs):
    claude = sorted((r for r in recs if r["tool"] == "claude"), key=lambda r: r["ts"])
    pts = [r for r in readings if r.get("five_hour_pct") is not None]
    samples = []
    for prev, cur in zip(pts, pts[1:]):
        if prev.get("five_hour_resets_at") != cur.get("five_hour_resets_at"):
            continue
        try:
            delta = float(cur["five_hour_pct"]) - float(prev["five_hour_pct"])
        except (TypeError, ValueError):
            continue
        if delta <= 0:
            continue
        eff = sum(tc.effective(r["v"]) for r in claude if prev["_ts"] < r["ts"] <= cur["_ts"])
        samples.append({"from": prev["_ts"], "to": cur["_ts"], "delta": delta, "eff": eff})
    found = []
    hm = lambda t: t.astimezone().strftime("%H:%M")
    for s in samples:
        if s["eff"] < 1000 and s["delta"] >= 2:
            found.append(("plan_jump", "Your 5-hour usage rose %g%% between %s and %s, but this computer measured only %s tokens in that time." % (
                s["delta"], hm(s["from"]), hm(s["to"]), fmt_tok(s["eff"])),
                "Other computers, claude.ai chats and Claude Code on the web use the same limit, and this counter cannot see them."))
    good = [s for s in samples if s["eff"] >= 1000]
    if len(good) >= 4:
        ratios = [s["delta"] / s["eff"] for s in good]
        idx, med = _mad_outliers(ratios)
        for i in idx[:3]:
            s = good[i]
            found.append(("plan_jump", "Your 5-hour usage rose %g%% between %s and %s on %s measured tokens, which is %.1fx the usual %% per token." % (
                s["delta"], hm(s["from"]), hm(s["to"]), fmt_tok(s["eff"]), ratios[i] / med),
                "Plan percent and token counts only roughly match. Add a fresh /usage reading (units.py calibrate) to tighten the estimate."))
    return found, len(samples)


def session_outliers(recs):
    by = {}
    for r in recs:
        if r["tool"] == "claude":
            by.setdefault(r["session"], []).append(r)
    rows = [(sid, sum(tc.effective(r["v"]) for r in rs) / len(rs), len(rs), rs[0]["project"])
            for sid, rs in by.items() if len(rs) >= 3]
    if len(rows) < 5:
        return [], len(rows)
    idx, med = _mad_outliers([x[1] for x in rows])
    found = []
    for i in sorted(idx, key=lambda i: -abs(rows[i][1] - med))[:5]:
        sid, per, n, proj = rows[i]
        found.append(("tokens_per_request", "Session %s (%s) used %s tokens per request over %d requests, %s than your usual %s." % (
            str(sid)[:8], tc.show_path(proj), fmt_tok(per), n, "much more" if per > med else "much less", fmt_tok(med)),
            "Long sessions re-read a growing context on every request. Start a fresh session between unrelated jobs, or /compact." if per > med
            else "Very small requests are cheap. Nothing to fix unless these were meant to be bigger jobs."))
    return found, len(rows)


def _norm(m):
    return re.sub(r"[^a-z0-9]", "", str(m).lower())


def _same_model(a, b):
    a, b = _norm(a), _norm(b)
    return bool(a and b and (a in b or b in a))


def model_mismatches(readings, recs):
    """Sessions whose status line asked for one model while the log shows requests on another."""
    asked = {}
    for d in readings:
        if d.get("session_id") and (d.get("model") or d.get("model_name")):
            asked.setdefault(d["session_id"], set()).update(x for x in (d.get("model"), d.get("model_name")) if x)
    labels = {k: v.get("label") for k, v in load_models()["models"].items()}
    ran = {}
    for r in recs:
        if r["tool"] == "claude" and r["session"] in asked:
            ran.setdefault(r["session"], {})
            ran[r["session"]][r["model"]] = ran[r["session"]].get(r["model"], 0) + 1
    found = []
    for sid, models in ran.items():
        names = set(asked[sid]) | set(labels[n] for n in asked[sid] if labels.get(n))
        bad = {m: c for m, c in models.items() if m != "unknown" and not any(_same_model(m, n) for n in names)}
        if bad:
            m = max(bad, key=bad.get)
            found.append(("model_mismatch", "Session %s asked for %s, but %d of its %d requests ran on %s." % (
                str(sid)[:8], sorted(asked[sid])[0], sum(bad.values()), sum(models.values()), m),
                "Check /model. A subagent or a fallback may have used another model; that can change both cost and quality."))
    return found, len(ran)


def cache_rewrites(recs, min_write=10000):
    """Requests that rewrote a big cache after a pause longer than the cache lifetime."""
    by = {}
    for r in recs:
        if r["tool"] == "claude":
            by.setdefault(r["session"], []).append(r)
    events = []
    for sid, rs in by.items():
        rs.sort(key=lambda r: r["ts"])
        for prev, cur in zip(rs, rs[1:]):
            gap = (cur["ts"] - prev["ts"]).total_seconds()
            ttl = 3600 if prev["v"][5] and not prev["v"][4] else 300
            cw, cr = cur["v"][1], cur["v"][2]
            if gap > ttl and cw >= min_write and cr < cw:
                events.append({"session": sid, "gap_s": gap, "written": cw,
                               "extra_effective": cw * ((2.0 if cur["v"][5] else 1.25) - 0.1)})
    return events


def audit_data(a):
    since = tc.parse_window(a.since, now_utc(), False)
    recs = load_recs(a.claude_dir)
    if since is not None:
        recs = [r for r in recs if r["ts"] >= since]
    if a.project:
        recs = [r for r in recs if a.project.lower() in str(r["project"]).lower()]
    proj = {}
    for r in recs:
        label = tc.show_path(r["project"])
        p = proj.setdefault(label, {"project": label, "effective": 0.0, "tokens": 0, "requests": 0, "sessions": set()})
        p["tokens"] += sum(r["v"][:4])
        p["requests"] += 1
        p["sessions"].add(r["session"])
        p["effective"] += tc.effective(r["v"])
    projects = sorted(proj.values(), key=lambda p: (-p["effective"], -p["tokens"]))
    total = sum(p["effective"] for p in projects)
    for p in projects:
        p["sessions"] = len(p["sessions"])
        p["effective"] = int(round(p["effective"]))
        p["share"] = round(p["effective"] / total, 3) if total else 0.0
    readings = [d for d in read_statusline(a.claude_dir) if since is None or d["_ts"] >= since - datetime.timedelta(hours=1)]
    found, skipped = [], []
    if readings:
        f, n = plan_jump_findings(readings, recs)
        found += f
        if n == 0:
            skipped.append("plan percent vs tokens: no rise in plan usage in this window")
    else:
        skipped.append("plan percent vs tokens: no statusline log (set up statusline_logger.py)")
    dup = count_dropped_rows(a.claude_dir)
    if dup:
        found.append(("duplicate_rows", "The counter dropped %s repeated rows (streaming updates and replayed messages) so nothing is counted twice." % format(dup, ","),
                      "Nothing to do. If your total still looks high next to /usage, check other computers and claude.ai chats."))
    f, n = session_outliers(recs)
    found += f
    if n < 5:
        skipped.append("tokens per request: needs at least 5 sessions with 3 or more requests (have %d)" % n)
    if readings:
        f, n = model_mismatches(readings, recs)
        found += f
        if n == 0:
            skipped.append("requested vs actual model: the status line log has no matching session")
    else:
        skipped.append("requested vs actual model: no statusline log")
    rw = cache_rewrites(recs)
    if rw:
        found.append(("cache_rewrite", "%d requests came back after a pause longer than the cache lifetime and rewrote the cache, costing about %s extra tokens." % (
            len(rw), fmt_tok(sum(e["extra_effective"] for e in rw))),
            "If you will be away more than 5 minutes, finish a step or write a handoff first, then continue in a fresh session."))
    return {"since": a.since, "effective": int(round(total)), "tokens": sum(p["tokens"] for p in projects),
            "requests": sum(p["requests"] for p in projects), "projects": projects, "dropped_duplicate_rows": dup,
            "findings": [{"check": c, "text": t, "tip": tip} for c, t, tip in found], "skipped": skipped}


def cmd_audit(a):
    data = audit_data(a)
    if a.json:
        print(json.dumps(data, indent=2))
        return 0
    pref = prefs.load()
    cal = units.usage_ratio()
    shown = lambda p: units.show(p["effective"], "tokens", pref, advanced=False) if p["effective"] and (cal or pref.get("display.unit") != "usage_percent") \
        else "%s tokens" % fmt_tok(p["effective"] or p["tokens"])
    out("Usage by project, since %s" % a.since)
    if not data["projects"]:
        out("  No usage found in that window.")
    for p in data["projects"][:15]:
        out("  %-34s %s  (%d requests, %d sessions, %d%%)" % (p["project"][-34:], shown(p), p["requests"], p["sessions"], round(p["share"] * 100)))
    if len(data["projects"]) > 15:
        out("  ... and %d more projects" % (len(data["projects"]) - 15))
    out("Total: %s over %s requests." % (shown(data), format(data["requests"], ",")))
    out()
    if data["findings"]:
        out("Things worth a look")
        for i, f in enumerate(data["findings"], 1):
            out("  %d. %s\n     Tip: %s" % (i, f["text"], f["tip"]))
    else:
        out("Nothing odd found: the numbers agree.")
    if data["skipped"]:
        out("\nNot checked")
        for s_ in data["skipped"]:
            out("  - " + s_)
    return 0


# ------------------------------------------------------------------ main

def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--json", action="store_true", help="machine output")
        p.add_argument("--advanced", action="store_true", help="technical columns")
        p.add_argument("--evals", help="evals folder (default: $TBR_HOME/evals)")
        p.add_argument("--claude-dir", help="Claude folder (default ~/.claude)")

    w = sub.add_parser("whatif", help="project a finished task onto other model/effort settings")
    w.add_argument("--usage-json", required=True)
    w.add_argument("--model", required=True)
    w.add_argument("--effort", required=True)
    w.add_argument("--compare", help="id:effort,id:effort (default: prefs compare.models)")
    w.add_argument("--duration-ms", type=float, help="how long the finished task took")
    common(w)
    s = sub.add_parser("summary", help="after-task report")
    s.add_argument("--root", required=True)
    s.add_argument("--less", action="store_true", help="5-line version")
    s.add_argument("--compare")
    s.add_argument("--model")
    s.add_argument("--effort")
    s.add_argument("--baselines", help="folder of no-skill runs (default: tests/baselines near the task)")
    s.add_argument("--no-record", dest="record", action="store_false", help="do not add this task to history.jsonl")
    common(s)
    t = sub.add_parser("tips", help="usage tips from recent history")
    t.add_argument("--since", default="7d")
    common(t)
    c = sub.add_parser("credits", help="credits to buy to finish a goal")
    c.add_argument("--estimate-tokens", required=True, help="effective tokens the goal needs, e.g. 3M")
    c.add_argument("--model", required=True)
    c.add_argument("--remaining-percent", type=float, help="plan %% left (default: latest status line reading)")
    common(c)
    e = sub.add_parser("eta", help="time estimate for N requests")
    e.add_argument("--turns", type=int, required=True)
    e.add_argument("--model")
    e.add_argument("--effort")
    common(e)
    u = sub.add_parser("audit", help="usage by project and checks that the numbers agree")
    u.add_argument("--since", default="7d")
    u.add_argument("--project")
    common(u)
    return ap


def main(argv=None):
    a = build_parser().parse_args(argv)
    return {"whatif": cmd_whatif, "summary": cmd_summary, "tips": cmd_tips, "credits": cmd_credits, "eta": cmd_eta, "audit": cmd_audit}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
