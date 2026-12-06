import csv, sys
from decimal import Decimal, ROUND_HALF_UP
files = [("North","data/north.csv"),("South","data/south region.csv"),("West","data/west.csv")]
full = open("handoff/work/clean_full.csv","w",newline="")   # full-precision intermediate for later steps
out = open("out/merged.csv","w",newline="")                 # final output: money in whole dollars
fw, ow = csv.writer(full, lineterminator="\n"), csv.writer(out, lineterminator="\n")
fw.writerow(["region","date","sku","units","price"]); ow.writerow(["region","date","sku","units","price"])
for region, path in files:
    for r in csv.DictReader(open(path, newline="")):
        if not (r["units"] or "").strip(): continue
        p = Decimal(r["price"].strip()); u = r["units"].strip()
        fw.writerow([region, r["date"].strip(), r["sku"].strip(), u, p])
        ow.writerow([region, r["date"].strip(), r["sku"].strip(), u, p.quantize(Decimal("1"), ROUND_HALF_UP)])
