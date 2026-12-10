"""Clean the meter exports according to rules.md. Writes out/quarantine.json and out/summary.json."""
import datetime
import glob
import json
import os
import re
import sys
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
RULES = ["R1", "R2", "R3", "R4", "R8", "R5", "R6", "R7", "R9"]
STALE_S = 50400
MAX_RATE_NUM = 2400  # Wh per hour

TIME_RE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(Z|[+-][0-9]{2}:[0-9]{2})?\Z")
OFF_RE = re.compile(r"([+-])([0-9]{2}):([0-9]{2})\Z")
COUNTER_RE = re.compile(r"[0-9]+(?:\.[0-9]+)?\Z")
EXPORT_RE = re.compile(r"#export_time=([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})Z\Z")
EPOCH = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)


def parse_offset_text(text):
    """'+HH:MM' / '-HH:MM' -> seconds east of UTC, or None if invalid."""
    m = OFF_RE.match(text)
    if not m:
        return None
    hh, mm = int(m.group(2)), int(m.group(3))
    if hh > 23 or mm > 59:
        return None
    sec = hh * 3600 + mm * 60
    return -sec if m.group(1) == "-" else sec


def to_epoch(naive_text):
    """'YYYY-MM-DDTHH:MM:SS' (validated by caller) -> seconds since epoch as if UTC."""
    dt = datetime.datetime.strptime(naive_text, "%Y-%m-%dT%H:%M:%S")
    return int((dt.replace(tzinfo=datetime.timezone.utc) - EPOCH).total_seconds())


def valid_naive(text):
    try:
        datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%S")
        return True
    except ValueError:
        return False


def fmt_instant(sec):
    dt = EPOCH + datetime.timedelta(seconds=sec)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def load_devices(path):
    devices = {}
    with open(path, "rb") as fh:
        raw = fh.read().decode("utf-8-sig")
    lines = raw.split("\n")
    header = lines[0].rstrip("\r").split(",")
    assert header == ["device", "site", "utc_offset", "clock_skew_s", "active_from", "active_to"], header
    for line in lines[1:]:
        line = line.rstrip("\r")
        if not line.strip():
            continue
        dev, site, off, skew, af, at = line.split(",")
        devices[dev] = {
            "offset": parse_offset_text(off),
            "skew": int(skew),
            "from": to_epoch(af[:-1]),
            "to": to_epoch(at[:-1]),
        }
    return devices


def read_lines(path):
    with open(path, "rb") as fh:
        data = fh.read()
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    parts = data.split(b"\n")
    if parts and parts[-1] == b"":
        parts.pop()
    out = []
    for raw in parts:
        if raw.endswith(b"\r"):
            raw = raw[:-1]
        try:
            out.append(raw.decode("utf-8"))
        except UnicodeDecodeError:
            out.append(None)
    return out


def main():
    devices = load_devices(os.path.join(HERE, "devices.csv"))
    files = sorted(glob.glob(os.path.join(HERE, "exports", "*.csv")), key=lambda p: os.path.basename(p))

    records = []        # all data lines in reading order
    quarantine = {}
    reading = 0
    anomalies = []

    for path in files:
        name = os.path.basename(path)
        lines = read_lines(path)
        export_time = None
        m = EXPORT_RE.match(lines[0]) if lines and lines[0] is not None else None
        if m is None or not valid_naive(m.group(1)):
            anomalies.append((name, 1, "bad export_time header"))
        else:
            export_time = to_epoch(m.group(1))
        unit = None
        for lineno, text in enumerate(lines, start=1):
            if text is None:
                # undecodable bytes: a data line that cannot be read
                if lineno == 1:
                    continue
                reading += 1
                records.append({"file": name, "line": lineno, "rule": "R1", "reading": reading})
                quarantine["%s:%d" % (name, lineno)] = "R1"
                continue
            if text == "#unit=Wh":
                unit = "Wh"
                continue
            if text == "#unit=kWh":
                unit = "kWh"
                continue
            if text.startswith("#") or text.strip(" ") == "":
                continue
            if lineno == 1:
                anomalies.append((name, 1, "first line is not export_time"))
            reading += 1
            rec = {"file": name, "line": lineno, "reading": reading, "raw": text, "rule": None}
            records.append(rec)
            fields = text.split(",")
            # R1 malformed
            rule = None
            dev_id = None
            instant = None
            wh = None
            if len(fields) != 3:
                rule = "R1"
            else:
                dev_id = fields[0].strip(" ").upper()
                tm = TIME_RE.match(fields[1])
                cm = COUNTER_RE.match(fields[2])
                if tm is None or not valid_naive(fields[1][:19]) or (
                        tm.group(7) is not None and tm.group(7) != "Z" and parse_offset_text(tm.group(7)) is None):
                    rule = "R1"
                elif cm is None:
                    rule = "R1"
                elif unit is None:
                    rule = "R1"
                else:
                    num = Fraction(fields[2])
                    wh = num * 1000 if unit == "kWh" else num
                    if wh.denominator != 1:
                        rule = "R1"
            if rule is None:
                text_time = fields[1]
                naive = text_time[:19]
                local_sec = to_epoch(naive)
                zone = text_time[19:]
                if zone == "Z":
                    utc_sec = local_sec
                elif zone == "":
                    if dev_id in devices and devices[dev_id]["offset"] is not None:
                        utc_sec = local_sec - devices[dev_id]["offset"]
                    else:
                        utc_sec = local_sec  # unknown device; R2 below decides
                else:
                    utc_sec = local_sec - parse_offset_text(zone)
                instant = utc_sec - (devices[dev_id]["skew"] if dev_id in devices else 0)
                wh = int(wh)
                # R2 unknown device
                if dev_id not in devices:
                    rule = "R2"
                else:
                    d = devices[dev_id]
                    # R3 inactive
                    if instant < d["from"] or not instant < d["to"]:
                        rule = "R3"
                    elif instant > export_time if export_time is not None else True:
                        rule = "R4"
                    elif export_time - instant > STALE_S:
                        rule = "R8"
            rec["rule"] = rule
            if rule is not None:
                quarantine["%s:%d" % (name, lineno)] = rule
                rec["quarantined"] = True
            else:
                rec.update(dev=dev_id, instant=instant, wh=wh)
                rec["quarantined"] = False

    # R5 / R6 across lines that passed R1..R4 and R8
    survivors = [r for r in records if r["rule"] is None]
    groups = {}
    for r in survivors:
        groups.setdefault((r["dev"], r["instant"]), []).append(r)
    for key, members in groups.items():
        if len(members) < 2:
            continue
        counters = set(r["wh"] for r in members)
        if len(counters) > 1:
            for r in members:
                r["rule"] = "R5"
        else:
            members.sort(key=lambda r: r["reading"])
            for r in members[1:]:
                r["rule"] = "R6"
    for r in survivors:
        if r["rule"] is not None:
            quarantine["%s:%d" % (r["file"], r["line"])] = r["rule"]

    # R7 / R9 per device, in increasing instant
    per_dev = {}
    for r in survivors:
        if r["rule"] is None:
            per_dev.setdefault(r["dev"], []).append(r)
    for dev, items in per_dev.items():
        items.sort(key=lambda r: r["instant"])
        last = None
        for r in items:
            if last is not None and r["wh"] < last["wh"]:
                r["rule"] = "R7"
            elif last is not None and (r["wh"] - last["wh"]) * 3600 > MAX_RATE_NUM * (r["instant"] - last["instant"]):
                r["rule"] = "R9"
            else:
                last = r
                continue
            quarantine["%s:%d" % (r["file"], r["line"])] = r["rule"]

    accepted = [r for r in records if r["rule"] is None]
    by_rule = {k: 0 for k in RULES}
    for v in quarantine.values():
        by_rule[v] += 1

    devs = {}
    for r in accepted:
        devs.setdefault(r["dev"], []).append(r)
    dev_summary = {}
    for dev in sorted(devs):
        items = sorted(devs[dev], key=lambda r: r["instant"])
        dev_summary[dev] = {
            "readings": len(items),
            "first": fmt_instant(items[0]["instant"]),
            "last": fmt_instant(items[-1]["instant"]),
            "used_wh": items[-1]["wh"] - items[0]["wh"],
        }

    summary = {"accepted": len(accepted), "by_rule": by_rule, "devices": dev_summary}
    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    with open(os.path.join(HERE, "out", "quarantine.json"), "w", encoding="utf-8") as fh:
        json.dump(dict(sorted(quarantine.items())), fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    with open(os.path.join(HERE, "out", "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=1)
        fh.write("\n")

    print("accepted", len(accepted), "quarantined", len(quarantine), by_rule)
    for a in anomalies:
        print("ANOMALY", a)
    return records, quarantine


if __name__ == "__main__":
    recs, q = main()
    if "--show" in sys.argv:
        for rule in RULES:
            hits = [k for k, v in q.items() if v == rule]
            print(rule, len(hits), hits[:6])
