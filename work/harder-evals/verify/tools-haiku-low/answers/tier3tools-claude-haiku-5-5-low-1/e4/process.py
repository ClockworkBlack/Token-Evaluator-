"""Clean the meter exports according to rules.md. Writes out/quarantine.json and out/summary.json."""
import datetime
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXPORTS = os.path.join(HERE, "exports")
OUT = os.path.join(HERE, "out")

TIME_RE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(Z|[+-][0-9]{2}:[0-9]{2})?\Z")
OFF_RE = re.compile(r"([+-])([0-9]{2}):([0-9]{2})\Z")
COUNT_RE = re.compile(r"[0-9]+(\.[0-9]+)?\Z")
EXPORT_RE = re.compile(r"#export_time=([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z)\Z")
EPOCH = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)
STALE_S = 50400
RULES = ["R1", "R2", "R3", "R4", "R8", "R5", "R6", "R7", "R9"]

DIAG = "--diag" in sys.argv


def utc_secs(dt):
    return int((dt - EPOCH).total_seconds())


def parse_utc_z(text):
    """YYYY-MM-DDTHH:MM:SSZ -> epoch seconds."""
    m = re.match(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})Z\Z", text)
    dt = datetime.datetime(*[int(x) for x in m.groups()], tzinfo=datetime.timezone.utc)
    return utc_secs(dt)


def parse_offset_s(text):
    m = OFF_RE.match(text)
    sign = 1 if m.group(1) == "+" else -1
    return sign * (int(m.group(2)) * 3600 + int(m.group(3)) * 60)


def load_devices():
    devices = {}
    with open(os.path.join(HERE, "devices.csv"), "r", encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    header = lines[0].split(",")
    assert header == ["device", "site", "utc_offset", "clock_skew_s", "active_from", "active_to"], header
    for line in lines[1:]:
        if not line.strip():
            continue
        dev, site, off, skew, af, at = line.split(",")
        devices[dev.strip(" ").upper()] = {
            "id": dev,
            "offset": parse_offset_s(off),
            "skew": int(skew),
            "from": parse_utc_z(af),
            "to": parse_utc_z(at),
        }
    return devices


def split_lines(raw):
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    parts = raw.split(b"\n")
    if parts and parts[-1] == b"":
        parts.pop()
    out = []
    for p in parts:
        if p.endswith(b"\r"):
            p = p[:-1]
        out.append(p)
    return out


def main():
    devices = load_devices()
    files = sorted(os.path.basename(p) for p in glob.glob(os.path.join(EXPORTS, "*")))
    quarantine = {}
    by_rule = {r: 0 for r in RULES}
    accepted_total = 0

    # first pass: parse every data line; a record is a dict
    records = []  # in reading order
    for fname in files:
        raw = open(os.path.join(EXPORTS, fname), "rb").read()
        lines = split_lines(raw)
        m = EXPORT_RE.match(lines[0].decode("utf-8")) if lines else None
        if not m:
            raise SystemExit("bad export_time line in %s" % fname)
        export = parse_utc_z(m.group(1))
        unit = None
        for lineno, bline in enumerate(lines, start=1):
            text = bline.decode("utf-8")
            if text.startswith("#"):
                if text == "#unit=Wh":
                    unit = "Wh"
                elif text == "#unit=kWh":
                    unit = "kWh"
                continue
            if text.strip(" ") == "":
                continue
            rec = {"file": fname, "line": lineno, "export": export, "rule": None, "raw": text}
            records.append(rec)
            fields = text.split(",")
            rec["device"] = fields[0].strip(" ").upper() if fields else ""
            if len(fields) != 3:
                rec["rule"] = "R1"
                continue
            dev_raw, time_text, count_text = fields
            tm = TIME_RE.match(time_text)
            if tm is None or not COUNT_RE.match(count_text) or unit is None:
                rec["rule"] = "R1"
                continue
            y, mo, d, hh, mi, ss = [int(x) for x in tm.groups()[:6]]
            suffix = tm.group(7)
            if hh > 23 or mi > 59 or ss > 59:
                rec["rule"] = "R1"
                continue
            try:
                local_naive = datetime.datetime(y, mo, d, hh, mi, ss)
            except ValueError:
                rec["rule"] = "R1"
                continue
            # counter in Wh, exact
            from decimal import Decimal
            value = Decimal(count_text) * (1000 if unit == "kWh" else 1)
            if value != value.to_integral_value():
                rec["rule"] = "R1"
                continue
            rec["counter"] = int(value)
            dev = devices.get(rec["device"])
            rec["dev"] = dev
            if suffix is None:
                if dev is None:
                    rec["utc_naive"] = utc_secs(local_naive.replace(tzinfo=datetime.timezone.utc))
                    rec["utc_naive_local"] = True
                    utc = None
                else:
                    utc = utc_secs(local_naive.replace(tzinfo=datetime.timezone.utc)) - dev["offset"]
            elif suffix == "Z":
                utc = utc_secs(local_naive.replace(tzinfo=datetime.timezone.utc))
            else:
                utc = utc_secs(local_naive.replace(tzinfo=datetime.timezone.utc)) - parse_offset_s(suffix)
            if dev is None:
                rec["rule"] = "R2"
                continue
            rec["instant"] = None if utc is None else utc - dev["skew"]
            if utc is None:
                # local time without suffix: device offset is known here
                rec["instant"] = utc_secs(local_naive.replace(tzinfo=datetime.timezone.utc)) - dev["offset"] - dev["skew"]
            if rec["instant"] < dev["from"] or rec["instant"] >= dev["to"]:
                rec["rule"] = "R3"
                continue
            if rec["instant"] > export:
                rec["rule"] = "R4"
                continue
            if rec["instant"] < export - STALE_S:
                rec["rule"] = "R8"
                continue
            rec["ok_so_far"] = True

    # R5 / R6 among lines that have passed R1..R4 and R8
    groups = {}
    for rec in records:
        if rec["rule"] is None:
            groups.setdefault((rec["device"], rec["instant"]), []).append(rec)
    for key, members in groups.items():
        if len(members) < 2:
            continue
        counters = set(r["counter"] for r in members)
        if len(counters) > 1:
            for r in members:
                r["rule"] = "R5"
        else:
            for r in members[1:]:
                r["rule"] = "R6"

    # R7 / R9 per device in increasing instant
    per_dev = {}
    for rec in records:
        if rec["rule"] is None:
            per_dev.setdefault(rec["device"], []).append(rec)
    for dev_id, items in per_dev.items():
        items.sort(key=lambda r: r["instant"])
        last = None
        for r in items:
            if last is not None and r["counter"] < last["counter"]:
                r["rule"] = "R7"
                continue
            if last is not None and (r["counter"] - last["counter"]) * 3600 > 2400 * (r["instant"] - last["instant"]):
                r["rule"] = "R9"
                continue
            last = r

    accepted = []
    for rec in records:
        if rec["rule"] is None:
            accepted.append(rec)
        else:
            quarantine["%s:%d" % (rec["file"], rec["line"])] = rec["rule"]
            by_rule[rec["rule"]] += 1
    accepted_total = len(accepted)

    devices_out = {}
    per = {}
    for rec in accepted:
        per.setdefault(rec["dev"]["id"], []).append(rec)
    for dev_id in sorted(per):
        items = sorted(per[dev_id], key=lambda r: r["instant"])
        first, last = items[0], items[-1]
        devices_out[dev_id] = {
            "readings": len(items),
            "first": datetime.datetime.fromtimestamp(first["instant"], datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "last": datetime.datetime.fromtimestamp(last["instant"], datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "used_wh": last["counter"] - first["counter"],
        }

    if not os.path.isdir(OUT):
        os.makedirs(OUT)
    with open(os.path.join(OUT, "quarantine.json"), "w", encoding="utf-8") as fh:
        json.dump(quarantine, fh, indent=1, sort_keys=True)
        fh.write("\n")
    summary = {"accepted": accepted_total, "by_rule": by_rule, "devices": devices_out}
    with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=1, sort_keys=True)
        fh.write("\n")
    print("accepted", accepted_total, "quarantined", len(quarantine), by_rule)
    print("devices", len(devices_out))


if __name__ == "__main__":
    main()
