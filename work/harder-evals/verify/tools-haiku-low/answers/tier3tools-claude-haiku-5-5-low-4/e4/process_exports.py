"""Clean the meter exports according to rules.md. Writes out/quarantine.json and out/summary.json."""
import datetime
import json
import os
import re
import sys
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
EXPORTS = os.path.join(HERE, "exports")
OUT = os.path.join(HERE, "out")

UTC = datetime.timezone.utc
STALE_S = 50400
RULES = ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9"]

TIME_RE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(Z|[+-][0-9]{2}:[0-9]{2})?")
COUNTER_RE = re.compile(r"[0-9]+(?:\.[0-9]+)?")
OFFSET_RE = re.compile(r"([+-])([0-9]{2}):([0-9]{2})")
EXPORT_RE = re.compile(r"#export_time=([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z)")


def parse_offset(text):
    m = OFFSET_RE.fullmatch(text)
    if not m:
        raise ValueError("bad offset")
    sign = 1 if m.group(1) == "+" else -1
    hh, mm = int(m.group(2)), int(m.group(3))
    if hh > 23 or mm > 59:
        raise ValueError("bad offset")
    return sign * (hh * 3600 + mm * 60)


def to_epoch_naive(y, mo, d, h, mi, s):
    dt = datetime.datetime(y, mo, d, h, mi, s, tzinfo=UTC)  # validates date and time
    return int(dt.timestamp())


def parse_instant_z(text):
    """YYYY-MM-DDTHH:MM:SSZ (or with no suffix) as UTC epoch seconds."""
    m = TIME_RE.fullmatch(text)
    if not m:
        raise ValueError("bad time")
    return to_epoch_naive(*[int(x) for x in m.groups()[:6]])


def load_devices():
    devs = {}
    path = os.path.join(HERE, "devices.csv")
    with open(path, "rb") as fh:
        lines = fh.read().decode("utf-8").splitlines()
    header = lines[0].split(",")
    assert header == ["device", "site", "utc_offset", "clock_skew_s", "active_from", "active_to"], header
    for line in lines[1:]:
        if not line.strip():
            continue
        f = line.split(",")
        devs[f[0]] = {
            "offset": parse_offset(f[2]),
            "skew": int(f[3]),
            "from": parse_instant_z(f[4]),
            "to": parse_instant_z(f[5]),
        }
    return devs


def read_lines(raw):
    """Physical lines without their line ending. Returns list of (text)."""
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    parts = raw.split(b"\n")
    if parts and parts[-1] == b"":
        parts.pop()
    out = []
    for i, p in enumerate(parts):
        if i < len(parts) - 1 or raw.endswith(b"\n"):
            if p.endswith(b"\r"):
                p = p[:-1]
        out.append(p.decode("utf-8"))
    return out


def main():
    devs = load_devices()
    files = sorted(f for f in os.listdir(EXPORTS) if f.endswith(".csv"))
    quarantine = {}
    by_rule = {r: 0 for r in RULES}
    # every data line that passed R1..R4 and R8, in reading order
    cands = []
    reading = 0
    notes = []
    for fname in files:
        with open(os.path.join(EXPORTS, fname), "rb") as fh:
            raw = fh.read()
        lines = read_lines(raw)
        m = EXPORT_RE.fullmatch(lines[0]) if lines else None
        if not m:
            notes.append("no export_time: %s" % fname)
            export_time = None
        else:
            export_time = parse_instant_z(m.group(1))
        unit = None
        for lineno, text in enumerate(lines, start=1):
            if text == "#unit=Wh":
                unit = "Wh"
                continue
            if text == "#unit=kWh":
                unit = "kWh"
                continue
            if text.startswith("#"):
                continue
            if text.strip(" ") == "":
                continue
            reading += 1
            key = "%s:%d" % (fname, lineno)
            rec = {"key": key, "order": reading, "file": fname, "line": lineno, "rule": None}
            fields = text.split(",")
            rule = None
            dev = wh = inst = None
            if len(fields) != 3 or unit is None or not COUNTER_RE.fullmatch(fields[2]):
                rule = "R1"
            else:
                dev = fields[0].strip(" ").upper()
                tm = TIME_RE.fullmatch(fields[1])
                if tm is None:
                    rule = "R1"
                else:
                    val = Decimal(fields[2])
                    if unit == "kWh":
                        val = val * 1000
                    if val != val.to_integral_value():
                        rule = "R1"
                    else:
                        wh = int(val)
            if rule is None:
                if dev not in devs:
                    rule = "R2"
                else:
                    d = devs[dev]
                    suffix = tm.group(7)
                    try:
                        local_naive = to_epoch_naive(*[int(x) for x in tm.groups()[:6]])
                        if suffix is None:
                            inst = local_naive - d["offset"]
                        elif suffix == "Z":
                            inst = local_naive
                        else:
                            inst = local_naive - parse_offset(suffix)
                    except ValueError:
                        rule = "R1"
                    if rule is None:
                        inst -= d["skew"]
                        if inst < d["from"] or inst >= d["to"]:
                            rule = "R3"
                        elif export_time is None:
                            rule = "R4"
                        elif inst > export_time:
                            rule = "R4"
                        elif export_time - inst > STALE_S:
                            rule = "R8"
            if rule is not None:
                quarantine[key] = rule
                by_rule[rule] += 1
                continue
            rec.update(dev=dev, wh=wh, inst=inst)
            cands.append(rec)

    # R5 / R6: same device and instant
    groups = {}
    for rec in cands:
        groups.setdefault((rec["dev"], rec["inst"]), []).append(rec)
    survivors = []
    for (dev, inst), group in groups.items():
        if len(group) == 1:
            survivors.append(group[0])
            continue
        if len(set(r["wh"] for r in group)) > 1:
            for r in group:
                quarantine[r["key"]] = "R5"
                by_rule["R5"] += 1
        else:
            group.sort(key=lambda r: r["order"])
            survivors.append(group[0])
            for r in group[1:]:
                quarantine[r["key"]] = "R6"
                by_rule["R6"] += 1
    # R7 / R9, per device in increasing instant, compared with last accepted line
    per_dev = {}
    for rec in survivors:
        per_dev.setdefault(rec["dev"], []).append(rec)
    accepted = []
    for dev, recs in per_dev.items():
        recs.sort(key=lambda r: r["inst"])
        last = None
        for r in recs:
            if last is not None and r["wh"] < last["wh"]:
                quarantine[r["key"]] = "R7"
                by_rule["R7"] += 1
                continue
            if last is not None and (r["wh"] - last["wh"]) * 3600 > 2400 * (r["inst"] - last["inst"]):
                quarantine[r["key"]] = "R9"
                by_rule["R9"] += 1
                continue
            accepted.append(r)
            last = r

    # summary
    summary_dev = {}
    accepted.sort(key=lambda r: (r["inst"], r["order"]))
    for r in accepted:
        e = summary_dev.setdefault(r["dev"], [])
        e.append(r)
    devices_out = {}
    for dev in sorted(summary_dev):
        lst = summary_dev[dev]
        first, last = lst[0], lst[-1]
        devices_out[dev] = {
            "readings": len(lst),
            "first": datetime.datetime.fromtimestamp(first["inst"], UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "last": datetime.datetime.fromtimestamp(last["inst"], UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "used_wh": last["wh"] - first["wh"],
        }
    os.makedirs(OUT, exist_ok=True)
    q_sorted = {}
    for k in sorted(quarantine, key=lambda s: (s.rsplit(":", 1)[0], int(s.rsplit(":", 1)[1]))):
        q_sorted[k] = quarantine[k]
    with open(os.path.join(OUT, "quarantine.json"), "w", encoding="utf-8") as fh:
        json.dump(q_sorted, fh, indent=1)
        fh.write("\n")
    summary = {"accepted": len(accepted), "by_rule": by_rule, "devices": devices_out}
    with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=1)
        fh.write("\n")
    print("files", files)
    print("notes", notes)
    print("accepted", len(accepted), "quarantined", len(quarantine), by_rule)
    for d, v in devices_out.items():
        print(d, v)


if __name__ == "__main__":
    sys.exit(main())
