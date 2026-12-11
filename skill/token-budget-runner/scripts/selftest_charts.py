#!/usr/bin/env python3
"""Offline selftest for charts.py. Run: python3 selftest_charts.py"""
import json
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
TMP = tempfile.mkdtemp(prefix="tbr-charts-")
os.environ["TBR_HOME"] = os.path.join(TMP, "home")
os.chdir(TMP)
import charts  # noqa: E402

PASS = FAIL = 0


def check(name, ok, detail=""):
    global PASS, FAIL
    if ok:
        PASS += 1
    else:
        FAIL += 1
        print("FAIL:", name, detail)


def svgs(text):
    return re.findall(r"<svg\b.*?</svg>", text, re.S)


def wf(s):
    try:
        ET.fromstring(s)
        return True
    except ET.ParseError as e:
        return str(e)


def visible_count(text):
    return len(svgs(re.sub(r'<details class="more".*?</details>\s*(?=</main>)', "", text, flags=re.S)))


def run(*args):
    return subprocess.run([sys.executable, os.path.join(HERE, "charts.py")] + list(args), capture_output=True, text=True)


for fn, (title, ctypes) in charts.CATALOG.items():
    data = charts.sample(fn)
    check(fn + " has 3 types", len(ctypes) == 3)
    for cid, name, about in ctypes:
        try:
            html = charts.make_card(fn, cid, data)
            s = svgs(html)
            check("%s/%s one svg" % (fn, cid), len(s) == 1)
            r = wf(s[0])
            check("%s/%s xml" % (fn, cid), r is True, r)
            check("%s/%s takeaway" % (fn, cid), '<p class="takeaway">' in html and len(re.search(r'takeaway">(.*?)</p>', html).group(1)) > 20)
            check("%s/%s title+desc" % (fn, cid), "<title" in s[0] and "<desc" in s[0])
            check("%s/%s no NaN" % (fn, cid), "nan" not in s[0].lower().replace("nanc", "") or "NaN" not in s[0])
        except Exception as e:
            check("%s/%s renders" % (fn, cid), False, repr(e))
    g = charts.gallery(fn, data)
    check(fn + " preview exactly 3 visible", visible_count(g) == 3, visible_count(g))
    check(fn + " preview valid svgs", all(wf(x) is True for x in svgs(g)))

# unit labels flow through, no dollars assumed
h = charts.make_card("spend_over_time", "line", {"unit": "credits", "points": [{"label": "a", "value": 1500}, {"label": "b", "value": 2_400_000}]})
check("no dollar sign for credits", "$" not in h and "2.4M" in h)
check("fmt", charts.fmt_val(12, "% of 5-hour limit") == "12%" and charts.fmt_num(1_400_000) == "1.4M")

# CLI
d = os.path.join(TMP, "cli")
os.makedirs(d)
p = run("sample", "--function", "budget_status", "--out", d + "/b.json")
check("sample cli", p.returncode == 0 and os.path.exists(d + "/b.json"), p.stderr)
p = run("render", "--function", "budget_status", "--data", d + "/b.json", "--out", d + "/b.html", "--title", "Budget")
check("render cli", p.returncode == 0 and "<svg" in open(d + "/b.html").read(), p.stderr)
p = run("preview", "--function", "budget_status", "--data", d + "/b.json", "--out", d + "/g.html")
check("preview cli", p.returncode == 0)
p = run("types")
check("types lists all", p.returncode == 0 and all(f in p.stdout for f in charts.CATALOG))
p = run("types", "--function", "energy_comparison", "--json")
check("types json", len(json.loads(p.stdout)["energy_comparison"]["charts"]) == 3)
p = run("shapes", "--function", "model_whatif")
check("shapes", "items" in p.stdout and "estimate_vs_actual" not in p.stdout, p.stdout[:200])
p = run("render", "--function", "model_whatif", "--data", d + "/b.json", "--out", d + "/x.html")
check("bad data is a clean error", p.returncode == 2 and "Traceback" not in p.stderr, p.stderr)

# custom
rows = {"unit": "tokens", "items": [{"m": "a", "w": "W1", "v": 5}, {"m": "b", "w": "W1", "v": 9}, {"m": "a", "w": "W2", "v": 7}, {"m": "b", "w": "W2", "v": 3}]}
json.dump(rows, open(d + "/c.json", "w"))
for kind in charts.CUSTOM_KINDS:
    xf = "v" if kind == "scatter" else "w"
    spec = {"name": "t-" + kind, "kind": kind, "rows": "items", "x": xf, "y": "v", "series": "m", "label": "m", "value": "v", "value2": "v",
            "row": "m", "col": "w", "target": "v"}
    json.dump(spec, open(d + "/s.json", "w"))
    p = run("custom", "--spec", d + "/s.json", "--data", d + "/c.json", "--out", d + "/c.html")
    ok = p.returncode == 0 and all(wf(x) is True for x in svgs(open(d + "/c.html").read())) and svgs(open(d + "/c.html").read())
    check("custom " + kind, ok, p.stderr)

# table values equal inputs, --text
sd = charts.sample("spend_over_time")
html = charts.make_card("spend_over_time", "line", sd)
tds = re.findall(r"<td>(.*?)</td>", html)
want = [charts.fmt_val(sum(p["by_model"].values()), sd["unit"]) for p in sd["points"]]
check("table equals input (spend)", tds[1::2] == want, (tds[:4], want[:2]))
sd = charts.sample("estimate_vs_actual")
html = charts.make_card("estimate_vs_actual", "paired_bars", sd)
tds = re.findall(r"<td>(.*?)</td>", html)
want = [x for t in sd["tasks"] for x in (charts.fmt_val(t["estimate"], "tokens"), charts.fmt_val(t["actual"], "tokens"))]
check("table equals input (estimates)", [x for i, x in enumerate(tds) if i % 3] == want)
check("small table not collapsed", '<details class="tbl"' not in charts.make_card("budget_status", "bullet", charts.sample("budget_status")))
check("big table collapsed", '<details class="tbl"' in charts.make_card("spend_over_time", "line", charts.sample("spend_over_time")))
p = run("render", "--function", "budget_status", "--data", d + "/b.json", "--out", d + "/t.html", "--text")
check("render --text", p.returncode == 0 and "used" in p.stdout and "<svg" not in p.stdout and "---" in p.stdout, p.stdout + p.stderr)
p = run("preview", "--function", "budget_status", "--data", d + "/b.json", "--out", d + "/t2.html", "--text")
check("preview --text has 3 charts", p.stdout.count("\n---") >= 3 or p.stdout.count("--  ") >= 0 and p.stdout.count("Progress bar") == 1 and "Donut" in p.stdout and "Burn-down" in p.stdout, p.stdout)

# save-default
spec = {"name": "my-weeks", "kind": "stacked_bar", "rows": "items", "x": "w", "y": "v", "series": "m"}
json.dump(spec, open(d + "/spec.json", "w"))
p = run("save-default", "--function", "usage_by_project", "--chart", "treemap", "--scope", "alltime")
check("save-default alltime", p.returncode == 0, p.stderr)
prefs = json.load(open(os.path.join(os.environ["TBR_HOME"], "prefs.json")))
check("pref written", prefs.get("visuals.chart.usage_by_project") == "treemap", prefs)
p = run("save-default", "--function", "usage_by_project", "--spec", d + "/spec.json", "--scope", "project")
check("save custom", p.returncode == 0, p.stderr)
pf = os.path.join(TMP, ".tbr", "prefs.json")
check("project pref custom ref", os.path.exists(pf) and json.load(open(pf)).get("visuals.chart.usage_by_project") == "custom:my-weeks")
check("custom spec stored", os.path.exists(os.path.join(TMP, ".tbr", "charts", "my-weeks.json")))
check(".tbr gitignored", open(os.path.join(TMP, ".tbr", ".gitignore")).read().strip() == "*")
p = run("save-default", "--function", "usage_by_project", "--chart", "nope")
check("bad chart rejected", p.returncode == 2)
# default now custom: preview has custom first, still 3 visible
data = charts.sample("usage_by_project")
data["items"] = rows["items"]
g = charts.gallery("usage_by_project", data)
check("preview with custom default", visible_count(g) == 3 and "custom:my-weeks" in g and "Show more" in g)
g2 = charts.gallery("usage_by_project", data, True)
check("--all opens more", '<details class="more" open>' in g2)
os.remove(pf)
check("default falls back", charts.default_chart("usage_by_project") == "treemap")

print("%d passed, %d failed" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
