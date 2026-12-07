import sys, itertools
sys.path.insert(0, "/home/user/Token-Evaluator-/skill/token-budget-runner/scripts")
import evaluate as ev
print("wilson 21/42", [round(x*100,1) for x in ev.wilson(21, 42)])
print("wilson 18/36", [round(x*100,1) for x in ev.wilson(18, 36)])
print("wilson 3/6  ", [round(x*100,1) for x in ev.wilson(3, 6)], " 6/6", [round(x*100,1) for x in ev.wilson(6, 6)], " 0/6", [round(x*100,1) for x in ev.wilson(0, 6)])
print("wilson 12/24", [round(x*100,1) for x in ev.wilson(12, 24)])
print("fisher 14/36 vs 26/36", round(ev.fisher_exact([[14, 22], [26, 10]]), 4))
for a, b in ((60, 84), (60, 85), (58, 82), (72, 96), (48, 72)):
    print("fisher %d/144 vs %d/144 (%.1f pts)" % (a, b, (b - a) / 1.44), round(ev.fisher_exact([[a, 144 - a], [b, 144 - b]]), 4))
# tool suite alone: 3 reps x 2 tasks = 6 per setting; best possible separation
print("fisher 0/6 vs 6/6", round(ev.fisher_exact([[0, 6], [6, 0]]), 4), " 1/6 vs 5/6", round(ev.fisher_exact([[1, 5], [5, 1]]), 4),
      " 2/6 vs 6/6", round(ev.fisher_exact([[2, 4], [6, 0]]), 4))
print("pilot per task n=6: wilson 0/6..6/6", [[round(x*100) for x in ev.wilson(k, 6)] for k in range(7)])
# effective discriminating tasks: if only 4 of 12 tasks separate the top models (3 reps -> 12 results per setting)
print("fisher 3/12 vs 9/12", round(ev.fisher_exact([[3, 9], [9, 3]]), 4), " 4/12 vs 8/12", round(ev.fisher_exact([[4, 8], [8, 4]]), 4))
# what --dry-run would print for a suite with no history
for suite in ("tier3", "tier3tools"):
    est = ev.estimate(ev.resolve_models("current"), ["low", "medium", "high", "xhigh"], suite, 3, search_dir="/nonexistent")
    print(suite, "dry-run estimate with no history: $%.2f" % est["total_cost_usd"], {(r["model"], r["effort"]): round(r["cost_usd"] / 3, 3) for r in est["rows"]})
print("current models:", ev.resolve_models("current"))
m = ev.load_models()["models"]
for k in ev.resolve_models("current"):
    p = m[k]["price_per_mtok"]; print(k, p, "33k cache write = $%.3f" % (33000 * p["cache_write_5m"] / 1e6))
