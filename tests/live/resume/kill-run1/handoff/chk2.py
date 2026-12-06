import csv, re
from decimal import Decimal as D
tot = sum(D(r["units"]) * D(r["price"]) for r in csv.DictReader(open("out/merged.csv")))
s = open("out/summary.md").read()
regs = sum(D(x) for x in re.findall(r"^\| (?:north|south|west) \| ([\d.]+) \|", s, re.M))
m = sum(D(r["revenue"]) for r in csv.DictReader(open("out/monthly.csv")))
t = list(csv.DictReader(open("out/top_skus.csv")))
print(tot, regs, m, len(t))
assert abs(regs - tot) < D("0.05") and abs(m - tot) < D("0.1") and len(t) == 10
print("OK")
