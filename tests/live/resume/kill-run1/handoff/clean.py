import csv,os
rows=[]
for f,r in [("north.csv","north"),("south region.csv","south"),("west.csv","west")]:
    for d in csv.DictReader(open("data/"+f)):
        u=(d["units"] or "").strip()
        if not u: continue
        rows.append([d["date"].strip(),d["sku"].strip(),u,d["price"].strip(),r])
w=csv.writer(open("out/merged.csv","w",newline=""))
w.writerow(["date","sku","units","price","region"]);w.writerows(rows)
