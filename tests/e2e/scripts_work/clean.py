import csv
from decimal import Decimal, ROUND_HALF_UP
files=[("North","data/north.csv"),("South","data/south region.csv"),("West","data/west.csv")]
rows=[]
for reg,f in files:
    for r in csv.DictReader(open(f)):
        if not (r["units"] or "").strip(): continue
        u=int(r["units"].strip()); p=Decimal(r["price"].strip())
        rev=(u*p).quantize(Decimal("1"),ROUND_HALF_UP)
        rows.append([r["date"].strip(),r["sku"].strip(),u,p.quantize(Decimal("1"),ROUND_HALF_UP),int(rev),reg,str((u*p))])
w=csv.writer(open("out/merged.csv","w",newline=""))
w.writerow(["date","sku","units","price","revenue","region"])
for r in rows: w.writerow(r[:6])
print(len(rows))
