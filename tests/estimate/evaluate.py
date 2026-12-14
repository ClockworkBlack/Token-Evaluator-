import json, sys
sys.path.insert(0, __import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "..", "..", "skill", "token-budget-runner", "scripts"))
import tbr
RUNS = json.load(open(__import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "runs.json")))
# A cache read costs 0.1 of a fresh input token on Haiku 5.5 and 0.05 on Sonnet 5.5 (scripts/models.json).
READ = lambda name: 0.05 if "(sonnet)" in name else 0.1
print("%-34s %4s %10s %10s %7s %10s %8s  %9s %7s %8s" % ("session", "T", "predicted", "actual", "error", "high", "covered", "eff pred", "error", "covered"))
errs = []
for name, (A, B, C) in RUNS.items():
    a, b, c = (tbr.usage_point(json.dumps(x), READ(name)) for x in (A, B, C))
    ctx, g, o, ratio, _ = tbr.from_usage([a, b])
    T = c["n"] - b["n"]
    if "planned" in name:
        g = 20000 / 3.0 + g   # the skill's rule: bytes the step will read / 3, per request, on top of usual growth
    pred, effp = tbr.estimate_cost(ctx, g, o, T, read_weight=READ(name))
    act = (c["ctx"] - b["ctx"]) + (c["out"] - b["out"])
    eff_act = c["eff"] - b["eff"]
    e, ee = pred / act - 1, effp / eff_act - 1
    errs.append((name, e, ee, pred * 1.5 >= act, effp * 2.0 >= eff_act))
    print("%-34s %4d %10s %10s %+6.1f%% %10s %8s  %9s %+6.1f%% %8s" % (name, T, format(round(pred), ","), format(round(act), ","), 100 * e,
          format(round(pred * 1.5), ","), "yes" if pred * 1.5 >= act else "NO", format(round(effp), ","), 100 * ee,
          "yes" if effp * 2.0 >= eff_act else "NO"))
same = [x for x in errs if "changes" not in x[0] or "planned" in x[0]]
print("steady work: mean abs error %.1f%% raw, %.1f%% weighted (largest %.1f%% and %.1f%%); high covered raw %d/%d, weighted %d/%d" % (
    100 * sum(abs(x[1]) for x in same) / len(same), 100 * sum(abs(x[2]) for x in same) / len(same),
    100 * max(abs(x[1]) for x in same), 100 * max(abs(x[2]) for x in same), sum(x[3] for x in same), len(same),
    sum(x[4] for x in same), len(same)))


# The build conversation: one long, varied conversation, seven usage snapshots, five rolling forecasts (each
# predicts the next stretch from the two snapshots before it). Its model was not recorded, so the weighted
# column is given for each cache-read weight in use: 0.1 (Haiku 5.5), 0.05 (Sonnet 5.5, Opus 5.5), 0.025 (Fable 5.2).
SNAPS = json.load(open(__import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)),
                                                  "conversation_snapshots.json")))["snapshots"]
print()
for rw in (0.1, 0.05, 0.025):
    pts = [tbr.usage_point(json.dumps(x), rw) for x in SNAPS]
    rows = []
    for i in range(1, len(pts) - 1):
        ctx, g, o, _ratio, _n = tbr.from_usage([pts[i - 1], pts[i]])
        T = pts[i + 1]["n"] - pts[i]["n"]
        pred, effp = tbr.estimate_cost(ctx, g, o, T, read_weight=rw)
        act = (pts[i + 1]["ctx"] - pts[i]["ctx"]) + (pts[i + 1]["out"] - pts[i]["out"])
        eff_act = pts[i + 1]["eff"] - pts[i]["eff"]
        rows.append((pred / act - 1, eff_act / effp, pred * 1.5 >= act, effp * 2.0 >= eff_act))
    print("conversation, cache read x%-5g: raw error mean %.0f%%, worst %.0f%%, high covered %d/5; weighted actual/predicted %s, "
          "2x ceiling covered %d/5" % (rw, 100 * sum(abs(r[0]) for r in rows) / 5, 100 * max(abs(r[0]) for r in rows),
                                       sum(r[2] for r in rows), " ".join("%.1f" % r[1] for r in rows), sum(r[3] for r in rows)))
