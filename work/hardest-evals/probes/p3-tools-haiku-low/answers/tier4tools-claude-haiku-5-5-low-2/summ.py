import json
for f in ["p1", "p2", "p3", "p4"]:
    for k in range(1, 7):
        d = json.load(open("%s/level%d.json" % (f, k)))
        if f == "p1":
            print(f, k, "n", d["n"], "bits", d["bits"])
        elif f == "p2":
            print(f, k, "box", d["width"], d["height"], "rects", len(d["rects"]))
        elif f == "p3":
            print(f, k, "bits", d["bits"], "digits", len(d["N"]))
        else:
            print(f, k, "n", d["n"])
