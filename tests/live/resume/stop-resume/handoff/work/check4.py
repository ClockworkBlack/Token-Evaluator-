import csv, os, sys
R = "/tmp/tbr-e2e-vj9zi3c2/task/out/"
hdr = {"merged.csv": ["region", "date", "sku", "units", "price"],
       "top_skus.csv": ["sku", "revenue"],
       "monthly.csv": ["month", "revenue"]}
ok = True
for f, h in hdr.items():
    p = R + f
    if not os.path.isfile(p) or os.path.getsize(p) == 0:
        print("FAIL missing/empty", f); ok = False; continue
    rows = list(csv.reader(open(p)))
    if rows[0] != h:
        print("FAIL header", f, rows[0]); ok = False
    else:
        print("OK", f, len(rows) - 1, "rows")
p = R + "summary.md"
if not os.path.isfile(p) or os.path.getsize(p) == 0:
    print("FAIL summary.md"); ok = False
else:
    t = open(p).read()
    for w in ("North", "South", "West"):
        if w not in t:
            print("FAIL region", w); ok = False
    print("OK summary.md")
sys.exit(0 if ok else 1)
