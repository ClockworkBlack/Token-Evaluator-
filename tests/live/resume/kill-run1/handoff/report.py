import csv, collections
from decimal import Decimal as D
reg = collections.defaultdict(D); sku = collections.defaultdict(D); mon = collections.defaultdict(D)
for r in csv.DictReader(open("out/merged.csv")):
    v = D(r["units"]) * D(r["price"])
    reg[r["region"]] += v; sku[r["sku"]] += v; mon[r["date"][:7]] += v
q = lambda x: x.quantize(D("0.01"))
tot = sum(reg.values())
with open("out/summary.md", "w") as f:
    f.write("# Revenue by region\n\n| Region | Revenue |\n|---|---|\n")
    for k in sorted(reg): f.write(f"| {k} | {q(reg[k])} |\n")
    f.write(f"| **Total** | {q(tot)} |\n")
top = sorted(sku.items(), key=lambda x: (-x[1], x[0]))[:10]
with open("out/top_skus.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["sku", "revenue"])
    for k, v in top: w.writerow([k, q(v)])
with open("out/monthly.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["month", "revenue"])
    for k in sorted(mon): w.writerow([k, q(mon[k])])
print(tot, sum(sku.values()), sum(mon.values()))
