import csv,re
R="/tmp/tbr-e2e-vj9zi3c2/task/"
s=open(R+"out/summary.md").read()
rows=list(csv.DictReader(open(R+"handoff/work/region_totals.csv")))
for r in rows: assert f"| {r['region']} | ${int(r['revenue']):,} |" in s, r
t=sum(int(r["revenue"]) for r in rows); assert f"${t:,}" in s
assert t==sum(int(r["revenue"]) for r in csv.DictReader(open(R+"out/monthly.csv")))
print("summary matches step 2, total",t)
