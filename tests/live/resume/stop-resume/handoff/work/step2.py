import csv, collections
R = "/tmp/tbr-e2e-vj9zi3c2/task/"
reg = collections.defaultdict(float); sku = collections.defaultdict(float); mon = collections.defaultdict(float)
for r in csv.DictReader(open(R + "handoff/work/clean_full.csv")):
    v = int(r["units"]) * float(r["price"])
    reg[r["region"]] += v; sku[r["sku"]] += v; mon[r["date"][:7]] += v
top = sorted(sku.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
with open(R + "out/top_skus.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["sku", "revenue"])
    for k, v in top: w.writerow([k, round(v)])
with open(R + "out/monthly.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["month", "revenue"])
    for k in sorted(mon): w.writerow([k, round(mon[k])])
with open(R + "handoff/work/region_totals.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["region", "revenue"])
    for k in ["North", "South", "West"]: w.writerow([k, round(reg[k])])
print("regions", {k: round(v) for k, v in reg.items()}, "total", round(sum(reg.values())), "skus", round(sum(sku.values())), "months", round(sum(mon.values())))
