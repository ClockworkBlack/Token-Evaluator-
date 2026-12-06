import json, sys
sys.path.insert(0, __import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "..", "..", "skill", "token-budget-runner", "scripts"))
import tbr
RUNS = json.load(open(__import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "runs.json")))
print("%-34s %4s %10s %10s %7s %10s %8s  %9s %7s" % ("session", "T", "predicted", "actual", "error", "high", "covered", "eff pred", "error"))
errs = []
for name, (A, B, C) in RUNS.items():
    a, b, c = (tbr.usage_point(json.dumps(x)) for x in (A, B, C))
    ctx, g, o, ratio, _ = tbr.from_usage([a, b])
    T = c["n"] - b["n"]
    if "planned" in name:
        g = 20000 / 3.0 + g   # the skill's rule: bytes the step will read / 3, per request, on top of usual growth
    pred, effp = tbr.estimate_cost(ctx, g, o, T)
    act = (c["ctx"] - b["ctx"]) + (c["out"] - b["out"])
    eff_act = c["eff"] - b["eff"]
    e, ee = pred / act - 1, effp / eff_act - 1
    errs.append((name, e, ee, pred * 1.5 >= act))
    print("%-34s %4d %10s %10s %+6.1f%% %10s %8s  %9s %+6.1f%%" % (name, T, format(round(pred), ","), format(round(act), ","), 100 * e,
          format(round(pred * 1.5), ","), "yes" if pred * 1.5 >= act else "NO", format(round(effp), ","), 100 * ee))
same = [x for x in errs if "changes" not in x[0] or "planned" in x[0]]
print("steady work: mean abs error %.1f%% raw, %.1f%% weighted; high covered %d/%d" % (
    100 * sum(abs(x[1]) for x in same) / len(same), 100 * sum(abs(x[2]) for x in same) / len(same), sum(x[3] for x in same), len(same)))
