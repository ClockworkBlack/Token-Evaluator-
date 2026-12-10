"""Clean the meter exports according to rules.md. Writes out/quarantine.json and out/summary.json."""
import csv
import datetime as dt
import json
import os
import re
from decimal import Decimal, InvalidOperation

HERE = os.path.dirname(os.path.abspath(__file__))
EXPORTS = os.path.join(HERE, "exports")
OUT = os.path.join(HERE, "out")

UTC = dt.timezone.utc
EPOCH = dt.datetime(1970, 1, 1, tzinfo=UTC)
STALE_S = 50400
MAX_RATE_NUM = 2400  # Wh per hour

TS_RE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(Z|[+-][0-9]{2}:[0-9]{2})?\Z")
OFF_RE = re.compile(r"([+-])([0-9]{2}):([0-9]{2})\Z")
CNT_RE = re.compile(r"[0-9]+(\.[0-9]+)?\Z")
EXPORT_RE = re.compile(r"#export_time=(.*)\Z")


def secs(d):
    return (d - EPOCH) // dt.timedelta(seconds=1)


def fmt_instant(s):
    return (EPOCH + dt.timedelta(seconds=s)).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_offset(text):
    m = OFF_RE.match(text)
    if not m:
        return None
    hh, mm = int(m.group(2)), int(m.group(3))
    if hh > 23 or mm > 59:
        return None
    sign = 1 if m.group(1) == "+" else -1
    return sign * (hh * 3600 + mm * 60)


def parse_time(text):
    """Return (utc seconds or None when local, device offset needed) or raise ValueError."""
    m = TS_RE.match(text)
    if not m:
        raise ValueError("format")
    parts = [int(x) for x in m.groups()[:6]]
    try:
        naive = dt.datetime(*parts, tzinfo=UTC)
    except ValueError:
        raise ValueError("date")
    base = secs(naive)
    tz = m.group(7)
    if tz is None:
        return base, True
    if tz == "Z":
        return base, False
    off = parse_offset(tz)
    if off is None:
        raise ValueError("offset")
    return base - off, False


def parse_counter(text, unit):
    if not CNT_RE.match(text):
        raise ValueError("counter")
    v = Decimal(text)
    if unit == "kWh":
        v = v * 1000
    if v != v.to_integral_value():
        raise ValueError("not whole Wh")
    return int(v)


def load_devices():
    devices = {}
    with open(os.path.join(HERE, "devices.csv"), newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            off = parse_offset(row["utc_offset"])
            devices[row["device"]] = {
                "offset": off,
                "skew": int(row["clock_skew_s"]),
                "from": secs(dt.datetime.strptime(row["active_from"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)),
                "to": secs(dt.datetime.strptime(row["active_to"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)),
            }
    return devices


def split_lines(raw_bytes):
    text = raw_bytes.decode("utf-8")
    if text.startswith("﻿"):
        text = text[1:]
    parts = text.split("\n")
    if parts and parts[-1] == "":
        parts.pop()
    return [p[:-1] if p.endswith("\r") else p for p in parts]


def main():
    devices = load_devices()
    names = sorted(n for n in os.listdir(EXPORTS) if n.endswith(".csv"))
    recs = []        # all data lines, in reading order
    quarantine = {}
    diag = []
    order = 0
    for name in names:
        with open(os.path.join(EXPORTS, name), "rb") as f:
            lines = split_lines(f.read())
        m = EXPORT_RE.match(lines[0])
        export = None
        if m:
            try:
                export = parse_time(m.group(1))[0] if m.group(1).endswith("Z") else None
            except ValueError:
                export = None
        if export is None:
            diag.append(("bad export line", name, lines[0]))
        unit = None
        for lineno, raw in enumerate(lines, 1):
            if raw == "#unit=Wh":
                unit = "Wh"
                continue
            if raw == "#unit=kWh":
                unit = "kWh"
                continue
            if raw.startswith("#"):
                continue
            if raw.strip(" ") == "":
                continue
            key = "%s:%d" % (name, lineno)
            order += 1
            rec = {"key": key, "order": order, "file": name, "line": lineno, "raw": raw,
                   "export": export, "rule": None}
            recs.append(rec)
            fields = raw.split(",")
            if len(fields) != 3:
                rec["rule"] = "R1"
                continue
            dev_raw, time_raw, cnt_raw = fields
            dev = dev_raw.strip(" ").upper()
            rec["device"] = dev
            try:
                if unit is None:
                    raise ValueError("unit")
                t_base, local = parse_time(time_raw)
                rec["wh"] = parse_counter(cnt_raw, unit)
            except ValueError as e:
                rec["rule"] = "R1"
                diag.append(("R1", key, str(e), raw))
                continue
            if dev not in devices:
                rec["rule"] = "R2"
                continue
            dv = devices[dev]
            t_utc = t_base - dv["offset"] if local else t_base
            rec["instant"] = t_utc - dv["skew"]
            if rec["instant"] < dv["from"] or rec["instant"] >= dv["to"]:
                rec["rule"] = "R3"
                continue
            if rec["instant"] > export:
                rec["rule"] = "R4"
                continue
            if rec["instant"] < export - STALE_S:
                rec["rule"] = "R8"
                continue

    # R5 / R6 among lines that passed R1-R4 and R8
    groups = {}
    for rec in recs:
        if rec["rule"] is None:
            groups.setdefault((rec["device"], rec["instant"]), []).append(rec)
    for members in groups.values():
        if len(members) < 2:
            continue
        counters = set(r["wh"] for r in members)
        if len(counters) > 1:
            for r in members:
                r["rule"] = "R5"
        else:
            for r in sorted(members, key=lambda r: r["order"])[1:]:
                r["rule"] = "R6"

    # R7 / R9 per device in increasing instant
    per_dev = {}
    for rec in recs:
        if rec["rule"] is None:
            per_dev.setdefault(rec["device"], []).append(rec)
    for dev, items in per_dev.items():
        items.sort(key=lambda r: r["instant"])
        last = None
        for r in items:
            if last is None:
                last = r
                continue
            if r["wh"] < last["wh"]:
                r["rule"] = "R7"
            elif (r["wh"] - last["wh"]) * 3600 > MAX_RATE_NUM * (r["instant"] - last["instant"]):
                r["rule"] = "R9"
            else:
                last = r

    by_rule = {"R%d" % i: 0 for i in range(1, 10)}
    accepted = []
    for rec in recs:
        if rec["rule"] is None:
            accepted.append(rec)
        else:
            quarantine[rec["key"]] = rec["rule"]
            by_rule[rec["rule"]] += 1

    devs = {}
    for rec in accepted:
        d = devs.setdefault(rec["device"], [])
        d.append(rec)
    device_out = {}
    for dev in sorted(devs):
        items = sorted(devs[dev], key=lambda r: r["instant"])
        first, last = items[0], items[-1]
        device_out[dev] = {"readings": len(items), "first": fmt_instant(first["instant"]),
                           "last": fmt_instant(last["instant"]), "used_wh": last["wh"] - first["wh"]}

    summary = {"accepted": len(accepted), "by_rule": by_rule, "devices": device_out}
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "quarantine.json"), "w", encoding="utf-8") as f:
        json.dump(dict(sorted(quarantine.items())), f, indent=1, ensure_ascii=False)
        f.write("\n")
    with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print("accepted", len(accepted), "quarantined", len(quarantine))
    print("by_rule", by_rule)
    for d in diag[:40]:
        print("DIAG", d)
    print("diag count", len(diag))


if __name__ == "__main__":
    main()
