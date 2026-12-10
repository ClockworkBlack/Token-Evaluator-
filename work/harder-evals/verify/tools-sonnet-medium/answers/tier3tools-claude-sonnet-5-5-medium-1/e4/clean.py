import csv, json, os, re, sys
from datetime import datetime, timedelta, timezone
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
UTC = timezone.utc


def parse_z(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


devices = {}
with open(os.path.join(HERE, "devices.csv"), encoding="utf-8-sig", newline="") as f:
    for row in csv.DictReader(f):
        sign = 1 if row["utc_offset"][0] == "+" else -1
        h, m = row["utc_offset"][1:].split(":")
        off = sign * (int(h) * 3600 + int(m) * 60)
        devices[row["device"]] = dict(off=off, skew=int(row["clock_skew_s"]),
                                      a=parse_z(row["active_from"]), b=parse_z(row["active_to"]))

TIME = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(Z|[+-][0-9]{2}:[0-9]{2})?\Z")
CNT = re.compile(r"[0-9]+(\.[0-9]+)?\Z")
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def secs(dt):
    return int((dt - EPOCH).total_seconds())


def parse_time(t, dev):
    m = TIME.match(t)
    if not m:
        return None
    try:
        naive = datetime(*[int(x) for x in m.groups()[:6]])
    except ValueError:
        return None
    z = m.group(7)
    base = secs(naive.replace(tzinfo=UTC))
    if z is None:
        off = dev["off"] if dev else None
        if off is None:
            return ("local", base)
        return base - off
    if z == "Z":
        return base
    h, mi = int(z[1:3]), int(z[4:6])
    if h > 23 or mi > 59:
        return None
    return base - (1 if z[0] == "+" else -1) * (h * 3600 + mi * 60)


quar = {}
by_rule = {"R%d" % i: 0 for i in range(1, 10)}


def q(key, rule):
    quar[key] = rule
    by_rule[rule] += 1


recs = []  # dicts in reading order
exdir = os.path.join(HERE, "exports")
for name in sorted(os.listdir(exdir)):
    raw = open(os.path.join(exdir, name), "rb").read()
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    text = raw.decode("utf-8")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    lines = [l[:-1] if l.endswith("\r") else l for l in lines]
    export = None
    unit = None
    for ln, line in enumerate(lines, 1):
        if ln == 1:
            assert line.startswith("#export_time="), (name, line)
            export = secs(parse_z(line[len("#export_time="):]))
            continue
        if line == "#unit=Wh":
            unit = "Wh"; continue
        if line == "#unit=kWh":
            unit = "kWh"; continue
        if line.startswith("#"):
            continue
        if line.strip(" ") == "":
            continue
        key = "%s:%d" % (name, ln)
        r = {"key": key, "export": export, "idx": len(recs)}
        recs.append(r)
        fields = line.split(",")
        r["rule"] = None
        if len(fields) != 3 or unit is None:
            r["rule"] = "R1"; continue
        dev_id = fields[0].strip(" ").upper()
        dev = devices.get(dev_id)
        t = parse_time(fields[1], dev)
        if t is None or not CNT.match(fields[2]):
            r["rule"] = "R1"; continue
        c = Fraction(fields[2]) * (1000 if unit == "kWh" else 1)
        if c.denominator != 1:
            r["rule"] = "R1"; continue
        if dev is None:
            r["rule"] = "R2"; continue
        if isinstance(t, tuple):
            raise SystemExit("unreachable")
        inst = t - dev["skew"]
        r.update(dev=dev_id, inst=inst, wh=int(c))
        if inst < secs(dev["a"]) or inst >= secs(dev["b"]):
            r["rule"] = "R3"; continue
        if inst > export:
            r["rule"] = "R4"; continue
        if export - inst > 50400:
            r["rule"] = "R8"; continue

groups = {}
for r in recs:
    if r["rule"] is None:
        groups.setdefault((r["dev"], r["inst"]), []).append(r)
for g in groups.values():
    if len(g) > 1:
        if len(set(x["wh"] for x in g)) > 1:
            for x in g:
                x["rule"] = "R5"
        else:
            for x in g[1:]:
                x["rule"] = "R6"

bydev = {}
for r in recs:
    if r["rule"] is None:
        bydev.setdefault(r["dev"], []).append(r)
summary_dev = {}
accepted = 0
for d, lst in bydev.items():
    lst.sort(key=lambda x: (x["inst"], x["idx"]))
    last = None
    acc = []
    for r in lst:
        if last is not None:
            if r["wh"] < last["wh"]:
                r["rule"] = "R7"; continue
            if (r["wh"] - last["wh"]) * 3600 > 2400 * (r["inst"] - last["inst"]):
                r["rule"] = "R9"; continue
        last = r
        acc.append(r)
    if acc:
        fmt = lambda s: (EPOCH + timedelta(seconds=s)).strftime("%Y-%m-%dT%H:%M:%SZ")
        summary_dev[d] = {"readings": len(acc), "first": fmt(acc[0]["inst"]), "last": fmt(acc[-1]["inst"]),
                          "used_wh": acc[-1]["wh"] - acc[0]["wh"]}
        accepted += len(acc)

for r in recs:
    if r["rule"] is not None and r["key"] not in quar:
        q(r["key"], r["rule"])

# devices keyed as in devices.csv
out_dev = {}
for d, v in summary_dev.items():
    out_dev[d] = v
os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
json.dump(quar, open(os.path.join(HERE, "out", "quarantine.json"), "w"), indent=1, sort_keys=True)
json.dump({"accepted": accepted, "by_rule": by_rule, "devices": out_dev},
          open(os.path.join(HERE, "out", "summary.json"), "w"), indent=1)
print(accepted, by_rule, len(recs))
print(set(devices), set(summary_dev))
