"""Step 9 check: every tools-suite setting has a recorded 24-task score (MEASURED)."""
import json, sys, pathlib
P = pathlib.Path(__file__).resolve().parents[2] / "probes"
runs = ["haiku-low", "haiku-max", "haiku-max-r2", "sonnet-medium", "sonnet-max",
        "opus-high", "opus-high-r2", "opus-max", "fable-high", "fable-max"]
bad = 0
for r in runs:
    f = P / f"p3-tools-{r}" / "runs.jsonl"
    recs = [json.loads(l) for l in f.open() if l.strip()] if f.exists() else []
    if not recs or recs[-1].get("score") is None:
        print("MISSING", r); bad += 1; continue
    x = recs[-1]
    print(f"{r:14s} score {x['score']:>4} /24  cost ${x.get('cost_usd') or 0:.2f}  n={len(recs)}")
sys.exit(1 if bad else 0)
