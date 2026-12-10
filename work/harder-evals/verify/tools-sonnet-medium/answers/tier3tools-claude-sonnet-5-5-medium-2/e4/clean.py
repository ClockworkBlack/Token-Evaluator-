import csv, json, os, re, sys
from datetime import datetime, timedelta, timezone
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
FMT = "%Y-%m-%dT%H:%M:%SZ"
TIME_RE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(Z|[+-][0-9]{2}:[0-9]{2})?")
OFF_RE = re.compile(r"([+-])([0-9]{2}):([0-9]{2})")
CNT_RE = re.compile(r"([0-9]+)(?:\.([0-9]+))?")
EPOCH = datetime(1970, 1, 1)


def parse_instant(s):
    return int((datetime.strptime(s, FMT) - EPOCH).total_seconds())


def offset_secs(text):
    m = OFF_RE.fullmatch(text)
    sign = 1 if m.group(1) == "+" else -1
    return sign * (int(m.group(2)) * 3600 + int(m.group(3)) * 60)


def parse_time(s):
    """Return (naive epoch seconds, offset seconds or None) or None if malformed."""
    m = TIME_RE.fullmatch(s)
    if not m:
        return None
    try:
        dt = datetime(*[int(x) for x in m.groups()[:6]])
    except ValueError:
        return None
    tz = m.group(7)
    secs = int((dt - EPOCH).total_seconds())
    if tz is None:
        return secs, None
    if tz == "Z":
        return secs, 0
    om = OFF_RE.fullmatch(tz)
    if int(om.group(2)) > 23 or int(om.group(3)) > 59:
        return None
    return secs, offset_secs(tz)


devices = {}
with open(os.path.join(HERE, "devices.csv"), newline="", encoding="utf-8") as f:
    for row in csv.DictReader(f):
        devices[row["device"]] = dict(off=offset_secs(row["utc_offset"]), skew=int(row["clock_skew_s"]),
                                      frm=parse_instant(row["active_from"]), to=parse_instant(row["active_to"]))

quarantine = {}
lines = []  # surviving candidates: dict
order = 0
exdir = os.path.join(HERE, "exports")
for fname in sorted(os.listdir(exdir)):
    raw = open(os.path.join(exdir, fname), "rb").read()
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    text = raw.decode("utf-8")
    parts = text.split("\n")
    if parts and parts[-1] == "":
        parts.pop()
    export_time = None
    unit = None
    for ln, line in enumerate(parts, 1):
        if line.endswith("\r"):
            line = line[:-1]
        if ln == 1:
            assert line.startswith("#export_time="), (fname, line)
            export_time = parse_instant(line[len("#export_time="):])
            continue
        if line == "#unit=Wh":
            unit = "Wh"
            continue
        if line == "#unit=kWh":
            unit = "kWh"
            continue
        if line.startswith("#") or line.strip(" ") == "":
            continue
        key = "%s:%d" % (fname, ln)
        fields = line.split(",")
        if len(fields) != 3:
            quarantine[key] = "R1"
            continue
        dev = fields[0].strip(" ").upper()
        pt = parse_time(fields[1])
        cm = CNT_RE.fullmatch(fields[2])
        if pt is None or cm is None or unit is None:
            quarantine[key] = "R1"
            continue
        val = Fraction(int(cm.group(1)))
        if cm.group(2):
            val += Fraction(int(cm.group(2)), 10 ** len(cm.group(2)))
        if unit == "kWh":
            val *= 1000
        if val.denominator != 1:
            quarantine[key] = "R1"
            continue
        wh = int(val)
        d = devices.get(dev)
        if d is None:
            quarantine[key] = "R2"
            continue
        secs, off = pt
        if off is None:
            off = d["off"]
        inst = secs - off - d["skew"]
        if inst < d["frm"] or inst >= d["to"]:
            quarantine[key] = "R3"
            continue
        if inst > export_time:
            quarantine[key] = "R4"
            continue
        if export_time - inst > 50400:
            quarantine[key] = "R8"
            continue
        lines.append(dict(key=key, dev=dev, inst=inst, wh=wh, order=order))
        order += 1

groups = {}
for l in lines:
    groups.setdefault((l["dev"], l["inst"]), []).append(l)
survivors = []
for g in groups.values():
    if len(g) > 1:
        if len(set(x["wh"] for x in g)) > 1:
            for x in g:
                quarantine[x["key"]] = "R5"
        else:
            for x in g[1:]:
                quarantine[x["key"]] = "R6"
            survivors.append(g[0])
    else:
        survivors.append(g[0])

bydev = {}
for l in survivors:
    bydev.setdefault(l["dev"], []).append(l)
accepted = []
for dev, ls in bydev.items():
    ls.sort(key=lambda x: x["inst"])
    last = None
    for l in ls:
        if last is not None:
            if l["wh"] < last["wh"]:
                quarantine[l["key"]] = "R7"
                continue
            if (l["wh"] - last["wh"]) * 3600 > 2400 * (l["inst"] - last["inst"]):
                quarantine[l["key"]] = "R9"
                continue
        last = l
        accepted.append(l)

by_rule = {"R%d" % i: 0 for i in range(1, 10)}
for r in quarantine.values():
    by_rule[r] += 1


def iso(t):
    return (EPOCH + timedelta(seconds=t)).strftime(FMT)


devs = {}
for dev in sorted(devices):
    a = sorted((l for l in accepted if l["dev"] == dev), key=lambda x: x["inst"])
    if a:
        devs[dev] = {"readings": len(a), "first": iso(a[0]["inst"]), "last": iso(a[-1]["inst"]),
                     "used_wh": a[-1]["wh"] - a[0]["wh"]}

os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
with open(os.path.join(HERE, "out", "quarantine.json"), "w") as f:
    json.dump(quarantine, f, indent=1)
with open(os.path.join(HERE, "out", "summary.json"), "w") as f:
    json.dump({"accepted": len(accepted), "by_rule": by_rule, "devices": devs}, f, indent=1)
print(len(accepted), by_rule)
