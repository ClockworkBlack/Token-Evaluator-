#!/usr/bin/env python3
"""Offline tests for prefs.py, units.py, stats.py. Uses a temp $TBR_HOME and temp project dirs."""
import contextlib
import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import prefs, stats, units  # noqa: E402

RESULTS = []


def check(name, cond):
    RESULTS.append(bool(cond))
    if not cond:
        print("FAIL:", name)


def run(mod, *argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        code = mod.main(list(argv))
    return code, buf.getvalue()


def test_prefs(home, proj):
    check("default", prefs.get("display.unit", proj) == "usage_percent")
    prefs.set_("display.unit", "tokens", "All Time", proj)
    check("alltime beats default", prefs.get("display.unit", proj) == "tokens")
    check("no .tbr yet from alltime write", not os.path.exists(os.path.join(proj, ".tbr")))
    prefs.set_("display.unit", "dollars", "this project", proj)
    check("project beats alltime", prefs.get("display.unit", proj) == "dollars")
    gi = os.path.join(proj, ".tbr", ".gitignore")
    check(".gitignore created with *", os.path.exists(gi) and open(gi).read().strip() == "*")
    prefs.reset("display.unit", "project", proj)
    check("reset falls back to alltime", prefs.get("display.unit", proj) == "tokens")
    prefs.set_("make_it_go", "true", "alltime", proj)
    prefs.set_("budget.reserve", "15", "alltime", proj)
    prefs.set_("compare.models", '["a:low"]', "alltime", proj)
    check("parse bool", prefs.get("make_it_go", proj) is True)
    check("parse number", prefs.get("budget.reserve", proj) == 15)
    check("parse list", prefs.get("compare.models", proj) == ["a:low"])
    prefs.set_("visuals.chart.spend", "line", "project", proj)
    prefs.set_("x.note", "hi", "project", proj)
    check("open keys accepted", prefs.get("x.note", proj) == "hi")
    code, out = run(prefs, "--project", proj, "set", "bogus.key", "1")
    check("unknown key rejected with list", code != 0 and "display.unit" in out)
    code, out = run(prefs, "--project", proj, "list")
    check("list shows origin", "All Time" in out and "built-in" in out and "this project" in out)
    sub = os.path.join(proj, "a", "b")
    os.makedirs(sub)
    check("cwd inside project not git: cwd itself", prefs.project_dir(sub) == os.path.abspath(sub))
    os.makedirs(os.path.join(proj, "g", ".git"))
    os.system("cd %s && git init -q 2>/dev/null" % os.path.join(proj, "g"))
    inner = os.path.join(proj, "g", "src")
    os.makedirs(inner)
    check("git root detected", os.path.realpath(prefs.project_dir(inner)) == os.path.realpath(os.path.join(proj, "g")))
    check("home override", prefs.alltime_dir() == home)


def test_units(home):
    u = {"input": 1000, "cacheWrite": 100, "cacheRead": 10000, "output": 200}
    check("effective tokens", abs(units.effective_tokens(u) - (1000 + 200 + 1000 + 1000)) < 1e-6)
    api = {"input_tokens": 1000, "cache_creation_input_tokens": 100, "cache_read_input_tokens": 10000, "output_tokens": 200}
    check("API key names", units.effective_tokens(api) == units.effective_tokens(u))
    c = units.cost_usd({"input": 1e6, "output": 1e6}, "claude-fable-5-2")
    check("cost uses models.json", abs(c - 48) < 1e-6)
    check("null price -> None", units.cost_usd({"input": 1000}, "claude-opus-4-5") is None)
    check("null price uses reported", units.cost_usd({"input": 1000, "total_cost_usd": 0.5}, "claude-opus-4-5") == 0.5)
    pref = {"display.unit": "usage_percent", "display.advanced": False}
    check("no calibration text", "add one /usage reading" in units.show(1.4e6, "tokens", pref))
    check("human", units.human(1.4e6) == "1.4M")
    code, _ = run(units, "calibrate", "--percent", "10", "--window", "5h", "--effective-tokens", "1000000")
    check("calibrate ok", code == 0 and units.usage_ratio()["window"] == "5h")
    check("limit tokens", abs(units.usage_ratio()["limit_tokens"] - 1e7) < 1)
    txt = units.show(1.2e6, "tokens", pref)
    check("percent display", txt == "about 12% of your 5-hour limit (≈ 1.2M tokens)")
    check("advanced adds ratio", "ratio" in units.show(u, "usage", pref, advanced=True))
    check("dollars unit", "$" in units.show(2.5, "usd", {"display.unit": "dollars"}))
    check("credits unit", "credits" in units.show(2.5, "usd", {"display.unit": "credits"}))
    check("null price tokens fallback", "price unknown" in units.show({"input": 5}, "usage", {"display.unit": "credits"}, "claude-opus-4-5"))
    check("credits no plan", units.credits_needed(5.0, 1e7, 0) == 5.0)
    check("credits half covered", abs(units.credits_needed(5.0, 2e7, 100) - 2.5) < 1e-9)
    check("credits fully covered", units.credits_needed(5.0, 1e6, 50) == 0.0)
    code, out = run(units, "credits", "--usd", "3")
    check("credits cli", code == 0 and "3.00 credits" in out and "$3.00" in out)


def test_stats():
    check("fisher 0.002759", abs(stats.fisher_exact([[1, 9], [11, 3]]) - 0.002759) < 1e-5)
    check("fisher equal", abs(stats.fisher_exact([[5, 5], [5, 5]]) - 1.0) < 1e-9)
    lo, hi = stats.wilson(8, 10)
    check("wilson 8/10", abs(lo - 0.4902) < 1e-3 and abs(hi - 0.9433) < 1e-3)
    u, p = stats.mann_whitney([1, 2, 3, 4, 5], [6, 7, 8, 9, 10])  # z=12/sqrt(275/12), p=0.01218
    check("mann-whitney hand-checked", u == 0 and abs(p - 0.01218) < 1e-3)
    check("mann-whitney identical", stats.mann_whitney([1, 1, 1], [1, 1, 1])[1] == 1.0)
    lo, hi = stats.bootstrap_median_ci([1, 2, 3, 4, 5, 6, 7, 8, 9])
    check("bootstrap ci brackets median", lo <= 5 <= hi and stats.bootstrap_median_ci([1, 2, 3]) == stats.bootstrap_median_ci([1, 2, 3]))
    ok, p, msg = stats.significant([1] * 10, [0] * 10, "pass")
    check("significant pass", ok and p < 0.05 and "significant difference" in msg)
    ok, _, msg = stats.significant([1, 1, 1, 1], [0, 0, 0, 0], "pass")
    check("n<5 never significant", not ok and "n=4 vs 4" in msg)
    ok, _, msg = stats.significant([1, 2, 3, 4, 5, 6], [1, 2, 3, 4, 5, 6], "sample")
    check("same samples not significant", not ok and "no significant difference yet" in msg)


def test_prior_percent(home):
    os.environ["TBR_HOME"] = home          # no calibration readings here
    text = units.show(9.0, "usd", pref={"display.unit": "usage_percent"})
    check("units: with no /usage reading, dollars show as a weekly-% range labelled ESTIMATED",
          "ESTIMATED" in text and "weekly limit" in text and "to" in text and "calibrate" in text)
    lo, hi = units.prior_percent_range(9.0)
    check("units prior: $9 is 0.7% to 1.4% of the weekly limit at $12.6 and $6.4 per point", abs(lo - 9 / 12.6) < 1e-6 and abs(hi - 9 / 6.4) < 1e-6)
    units.add_reading(10, "week", 1_000_000)
    check("units: a real reading replaces the prior", "ESTIMATED from" not in units.show(2_000_000, "tokens", pref={"display.unit": "usage_percent"}))


def test_sources(home):
    import subprocess
    cd = os.path.join(home, "claude")
    os.makedirs(os.path.join(cd, "projects", "p1", "sess1", "subagents"))
    for rel in ("projects/p1/a.jsonl", "projects/p1/sess1/subagents/agent-x.jsonl"):
        with open(os.path.join(cd, rel), "w") as f:
            f.write("{}\n")
    env = dict(os.environ, TBR_HOME=home)
    out = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "token_counter.py"),
                          "sources", "--claude-dir", cd, "--codex-dir", os.path.join(home, "nocodex"), "--json"],
                         capture_output=True, text=True, env=env).stdout
    d = json.loads(out)
    by = {f["name"]: f for f in d["found"]}
    check("sources: counts session and helper logs separately",
          by["Claude Code session logs"]["ok"] and by["Subagent logs (model and effort of every helper)"]["ok"]
          and "1 session logs" in by["Claude Code session logs"]["detail"] and "1 helper logs" in by["Subagent logs (model and effort of every helper)"]["detail"])
    check("sources: says Codex is missing and names what it cannot reach",
          not by["Codex session logs"]["ok"] and len(d["not_reachable"]) >= 4
          and any("other computers" in m["name"].lower() for m in d["not_reachable"]))


def test_import(home):
    import subprocess
    f = os.path.join(home, "export.csv")
    with open(f, "w") as fh:
        fh.write("usage_date_utc,model,workspace,uncached_input_tokens,cache_read_input_tokens,cache_creation_5m_input_tokens,output_tokens\n"
                 "2026-12-01,claude-sonnet-5-5,default,1000000,2000000,100000,200000\n"
                 "2026-12-01,claude-sonnet-5-5,other,1000000,0,0,0\n"
                 "2026-12-02,claude-opus-5-5,default,\"500,000\",0,0,10000\n")
    out = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "token_counter.py"),
                          "import", f, "--json"], capture_output=True, text=True, env=dict(os.environ, TBR_HOME=home)).stdout
    d = json.loads(out)
    by = {t["model"]: t for t in d["totals"]}
    sn = by["claude-sonnet-5-5"]
    check("import: sums rows by model, finds columns by name, reads quoted thousands",
          sn["input"] == 2000000 and sn["cache_read"] == 2000000 and sn["cache_write"] == 100000 and sn["output"] == 200000
          and by["claude-opus-5-5"]["input"] == 500000)
    check("import: list price from the table, cache reads discounted",
          abs(sn["list_price_usd"] - (2000000 + 1.25 * 100000 + 0.05 * 2000000 + 5 * 200000) * 2.0 / 1e6) < 0.01)


def test_import_map(home):
    import subprocess
    tc = os.path.join(os.path.dirname(os.path.abspath(__file__)), "token_counter.py")
    env = dict(os.environ, TBR_HOME=home)
    ex = subprocess.run([sys.executable, tc, "import", "--example"], capture_output=True, text=True, env=env).stdout
    f = os.path.join(home, "example.csv")
    with open(f, "w") as fh:
        fh.write(ex)
    d = json.loads(subprocess.run([sys.executable, tc, "import", f, "--json"], capture_output=True, text=True, env=env).stdout)
    by = {t["model"]: t for t in d["totals"]}
    check("import --example prints a file the importer reads without any mapping",
          by["claude-sonnet-5-5"]["input"] == 2100000 and by["claude-sonnet-5-5"]["cache_read"] == 14100000 and by["claude-opus-5-5"]["output"] == 90000)
    g = os.path.join(home, "odd.csv")
    with open(g, "w") as fh:
        fh.write("Day,Engine,Prompt volume,Reply volume,Notes\n2026-12-01,claude-haiku-5-5,500,40,x\n")
    r = subprocess.run([sys.executable, tc, "import", g], capture_output=True, text=True, env=env)
    check("import with unrecognised headers: stops, lists the headers it saw and says to use --map",
          r.returncode != 0 and "Engine" in r.stderr + r.stdout and "--map" in r.stderr + r.stdout)
    r = subprocess.run([sys.executable, tc, "import", g, "--map", "model=Engine", "--map", "input=Prompt volume",
                        "--map", "output=Reply volume", "--json"], capture_output=True, text=True, env=env)
    d = json.loads(r.stdout)
    check("import --map names the columns: totals come out right",
          d["totals"][0]["model"] == "claude-haiku-5-5" and d["totals"][0]["input"] == 500 and d["totals"][0]["output"] == 40)


def main():
    with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as proj:
        os.environ["TBR_HOME"] = home
        test_prefs(home, proj)
        test_units(home)
        test_stats()
        test_sources(home)
        test_prior_percent(home)
        test_import(home)
        test_import_map(home)
    n, ok = len(RESULTS), sum(RESULTS)
    print("%d checks, %d passed, %d failed" % (n, ok, n - ok))
    return 0 if ok == n else 1


if __name__ == "__main__":
    sys.exit(main())
