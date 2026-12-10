import json, os
base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for fam in ("p1", "p2", "p3", "p4"):
    for k in range(1, 7):
        path = os.path.join(base, fam, "level%d.json" % k)
        with open(path) as f:
            d = json.load(f)
        if fam == "p1":
            nums = d["numbers"]
            print(fam, k, "n=", d["n"], "bits=", d["bits"], "target digits=", len(str(d["target"])),
                  "sum digits=", len(str(sum(nums))), "keys=", sorted(d.keys()))
        elif fam == "p2":
            r = d["rects"]
            print(fam, k, "W,H=", d["width"], d["height"], "n=", len(r), "area=", d["width"] * d["height"],
                  "sumarea=", sum(a * b for a, b in r))
        elif fam == "p3":
            print(fam, k, d["bits"], d["N"], "keys=", sorted(d.keys()))
        else:
            g = d["grid"]
            n = d["n"]
            empty = sum(1 for row in g for v in row if v == 0)
            print(fam, k, "n=", n, "empty=", empty, "of", n * n)
