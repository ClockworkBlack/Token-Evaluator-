"""E4: meter exports with principled anomalies; rules.md states the invariants. Python 3.8-compatible."""
import calendar
import json
import re

E4_README = """# E4. Meter exports

`devices.csv` lists the electricity meters. `exports/` holds the readings that a collector exported, one file per export. `rules.md` defines how to read these files and which lines must be quarantined. The files were exported by systems that were not always right: expect lines that break the rules. Finding them is the task. Every behaviour the hidden checks test follows from `rules.md` and the files.

Write two files (relative to this folder):

1. `out/quarantine.json`: a JSON object with one entry per quarantined data line. The key is `"<file name>:<line number>"` (for example `"export-8.csv:17"`), the value is the id of the rule it breaks (for example `"R3"`).
2. `out/summary.json`: a JSON object with exactly these keys:

       {"accepted": <int>,
        "by_rule": {"R1": <int>, "R2": <int>, "R3": <int>, "R4": <int>, "R5": <int>, "R6": <int>, "R7": <int>, "R8": <int>, "R9": <int>},
        "devices": {"<device id>": {"readings": <int>, "first": "<instant>", "last": "<instant>", "used_wh": <int>}}}

   - `accepted`: the number of accepted data lines.
   - `by_rule`: the number of quarantined data lines per rule (all nine keys, 0 when none).
   - `devices`: one entry per device that has at least one accepted line, keyed by its id as written in `devices.csv`. `readings` is its number of accepted lines; `first` and `last` are the earliest and the latest instant of those lines, written `YYYY-MM-DDTHH:MM:SSZ`; `used_wh` is the counter of the latest accepted line minus the counter of the earliest one, in Wh.

The hidden checks compare `quarantine.json`, `accepted`, `by_rule` and `devices` exactly. Use the standard library only. You may leave your own scripts in this folder.
"""

E4_RULES = """# Rules for meter exports

## devices.csv

Comma-separated with a header line. Columns: `device`, `site`, `utc_offset` (`+HH:MM` or `-HH:MM`), `clock_skew_s` (an integer, may be negative), `active_from` and `active_to` (UTC instants written `YYYY-MM-DDTHH:MM:SSZ`). This file is correct.

## Export files

Process the export files in name order (plain code-point order of the file names, as Python's `sorted` gives it) and each file from top to bottom; this is the *reading order*. Line numbers start at 1 and count every physical line of the file. Lines end with `\\n` or `\\r\\n`; the line ending is not part of the line. A file may start with a UTF-8 byte order mark, which is not part of the first line. The text is UTF-8.

The first line of every file is `#export_time=` followed by a UTC instant written `YYYY-MM-DDTHH:MM:SSZ`: the time of the export.

- A line that is exactly `#unit=Wh` or exactly `#unit=kWh` sets the unit of the data lines below it in the same file, until the next such line.
- Any other line that starts with `#` is a comment.
- A line that is empty or holds only spaces is blank.
- Every other line is a *data line*.

Comment and blank lines are ignored. A data line is split at every comma into fields. There is no quoting and no escaping: a `"` is an ordinary character, and spaces are part of the field they are in.

A valid data line has three fields: `device`, `time`, `counter`.

- The *device id* is the `device` field with spaces removed at both ends, then upper-cased (`str.upper`).
- `time` is `YYYY-MM-DDTHH:MM:SS` (each letter stands for one ASCII digit `0`-`9`; a real date and time, hour 00 to 23) followed by `Z`, by an offset `+HH:MM` or `-HH:MM` (ASCII digits too), or by nothing. With `Z` or an offset it is that UTC time; with nothing it is local time at the device's `utc_offset`.
- The device clock is off by `clock_skew_s` seconds (positive: ahead). The *instant* of the line is the UTC time from `time` minus `clock_skew_s` seconds.
- `counter` is the meter's cumulative counter in the current unit: one or more digits `0`-`9`, optionally followed by a `.` and one or more digits. Its value in Wh is the number itself for `Wh` and the number times 1000 for `kWh`. It must be a whole number of Wh.

## Rules

Each data line is checked against the rules in the order R1, R2, R3, R4, R8, R5, R6, R7, R9; the first rule it breaks is the rule it is quarantined under, and later rules do not look at it. A data line that breaks no rule is *accepted*.

- **R1 malformed**: the line does not have exactly three fields, or `time` or `counter` is not as described above, or no `#unit=` line came before it in its file, or its counter is not a whole number of Wh.
- **R2 unknown device**: its device id is not in `devices.csv`.
- **R3 inactive**: its instant is before the device's `active_from`, or is not before its `active_to`.
- **R4 future**: its instant is after the `export_time` of its file.
- **R8 stale**: its instant is more than 14 hours (50,400 seconds) before the `export_time` of its file. It is checked after R4 and before R5: a stale line takes no part in R5, R6 or R7 and R9.
- **R5 conflict**: among the lines that passed R1 to R4, it has the same device id and the same instant as another such line, and the Wh counters of that group are not all equal. Every line of such a group breaks R5.
- **R6 duplicate**: among the lines that passed R1 to R4, it has the same device id and the same instant as another such line, all of them with equal Wh counters, and it is not the first of them in reading order.
- **R7 backwards**: take the lines of one device that passed R1 to R6 in increasing instant. A line breaks R7 when its Wh counter is less than the counter of the last line before it that was accepted. (Equal counters are fine.)
- **R9 too fast**: a line that does not break R7 and whose Wh counter is more than 2400 Wh per hour above the counter of the last accepted line of the same device, that is `(counter - last counter) * 3600 > 2400 * (instant - last instant)` with both instants in seconds, breaks R9. The first line of a device has nothing to compare with and is accepted.

R7 and R9 are decided line by line in one pass over each device's remaining lines in increasing instant, and the last accepted line is the only one a line is compared with.
"""


def _iso(t):
    return "%04d-%02d-%02dT%02d:%02d:%02dZ" % tuple(__import__("time").gmtime(t)[:6])


def _ts(text):
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)Z\Z", text)
    return calendar.timegm(tuple(int(x) for x in m.groups()) + (0, 0, 0))


DEVICES = [
    # device, site, offset, skew, active_from, active_to
    ("DEV-01", "Harbor", "+01:00", 0, "2026-02-01T00:00:00Z", "2026-06-01T00:00:00Z"),
    ("DEV-02", "Harbor", "+01:00", 0, "2026-02-01T00:00:00Z", "2026-06-01T00:00:00Z"),
    ("DEV-03", "Harbor", "+01:00", 0, "2026-02-01T00:00:00Z", "2026-06-01T00:00:00Z"),
    ("DEV-04", "Mill", "-05:00", 0, "2026-02-01T00:00:00Z", "2026-06-01T00:00:00Z"),
    ("DEV-05", "Mill", "-05:00", 90, "2026-03-01T00:00:00Z", "2026-06-01T00:00:00Z"),
    ("DEV-06", "Mill", "-05:00", -45, "2026-02-01T00:00:00Z", "2026-06-01T00:00:00Z"),
    ("DEV-07", "Ridge", "+05:45", 0, "2026-02-01T00:00:00Z", "2026-03-02T12:00:00Z"),
    ("DEV-08", "Ridge", "+05:45", 0, "2026-03-01T06:00:00Z", "2026-06-01T00:00:00Z"),
    ("DEV-09", "Ridge", "+05:45", 3600, "2026-02-01T00:00:00Z", "2026-06-01T00:00:00Z"),
    ("DEV-10", "Ridge", "+00:00", 0, "2026-02-01T00:00:00Z", "2026-06-01T00:00:00Z"),
]

T0 = _ts("2026-03-01T00:00:00Z")
STEP = 1800
NSTEP = 144  # three days
# six exports of 12 hours each, named so that name order differs from numeric order
FILES = ["export-8.csv", "export-9.csv", "export-10.csv", "export-11.csv", "export-12.csv", "export-13.csv"]
UNITS = {"export-8.csv": "Wh", "export-9.csv": "kWh", "export-10.csv": "Wh", "export-11.csv": "kWh",
         "export-12.csv": "Wh", "export-13.csv": "kWh"}


class _Rng(object):
    def __init__(self, seed):
        self.s = seed & 0xFFFFFFFFFFFFFFFF

    def below(self, n):
        self.s = (self.s * 6364136223846793005 + 1442695040888963407) & 0xFFFFFFFFFFFFFFFF
        return (self.s >> 33) % n


def _fmt_counter(wh, unit, style):
    if unit == "Wh":
        if style == 1:
            return "%d.0" % wh
        if style == 2:
            return "0%d" % wh
        return "%d" % wh
    s = "%d.%03d" % (wh // 1000, wh % 1000)
    if style == 1:
        s = s.rstrip("0").rstrip(".") if "." in s else s
        if "." not in s:
            s += ".0"
    elif style == 2:
        s += "0"
    return s


def _fmt_time(t_written_utc, dev, style):
    """t_written_utc: the UTC time the device clock shows (instant + skew)."""
    off = dev[2]
    sign = 1 if off[0] == "+" else -1
    offs = sign * (int(off[1:3]) * 3600 + int(off[4:6]) * 60)
    import time as _t
    if style == "Z":
        return "%04d-%02d-%02dT%02d:%02d:%02dZ" % _t.gmtime(t_written_utc)[:6]
    if style == "local":
        return "%04d-%02d-%02dT%02d:%02d:%02d" % _t.gmtime(t_written_utc + offs)[:6]
    # explicit offset (style is "+HH:MM")
    o = style
    os_ = (1 if o[0] == "+" else -1) * (int(o[1:3]) * 3600 + int(o[4:6]) * 60)
    return "%04d-%02d-%02dT%02d:%02d:%02d" % _t.gmtime(t_written_utc + os_)[:6] + o


def generate():
    """Returns (files dict name->bytes, plan) where plan lists (file, line, intended rule or None)."""
    R = _Rng(20261207)
    devs = dict((d[0], d) for d in DEVICES)
    # true counters per device and step
    counters = {}
    for d in DEVICES:
        c = 1000000 + 7919 * int(d[0][-2:]) * 13
        seq = []
        for k in range(NSTEP + 4):
            c += 40 + R.below(900)
            seq.append(c)
        counters[d[0]] = seq
    # rate edges: exactly 2400 Wh/h is fine, one Wh more is too fast; a level shift makes a run of lines too fast
    cc = counters["DEV-05"]
    d = cc[64] + 1200 - cc[65]
    for k in range(65, len(cc)):
        cc[k] += d
    d = cc[67] + 1201 - cc[68]
    for k in range(68, len(cc)):
        cc[k] += d
    cc = counters["DEV-08"]
    for k in range(90, len(cc)):
        cc[k] += 9000
    files = {}
    plan = []
    for fi, fname in enumerate(FILES):
        w0 = fi * 24  # first step of the window
        lo = max(0, w0 - 2)  # two steps of overlap with the previous export (duplicates)
        hi = w0 + 24
        export_time = T0 + hi * STEP + 300 - STEP  # 5 minutes after the last reading of the window
        unit = UNITS[fname]
        lines = []  # (text, intended)
        lines.append(("#export_time=" + _iso(export_time), "dir"))
        # export-12 starts with three data lines before its unit line
        if fname != "export-12.csv":
            lines.append(("#unit=" + unit, "dir"))
        lines.append(("# collector %s, window %s" % ("c%d" % (fi + 1), _iso(T0 + w0 * STEP)), "dir"))
        body = []
        for k in range(lo, hi):
            for d in DEVICES:
                body.append([d[0], k])
        # shuffle a little: swap blocks so that line order is not time order
        for a in range(0, len(body) - 12, 23):
            if R.below(3) == 0:
                body[a], body[a + 11] = body[a + 11], body[a]
        for dev, k in body:
            d = devs[dev]
            written = T0 + k * STEP  # the device clock shows grid times
            inst = written - d[3]
            wh = counters[dev][k]
            want = None
            if inst >= _ts(d[5]) or inst < _ts(d[4]):
                want = "R3"
            tstyle = ["Z", "local", "Z", "+02:00", "Z", "-03:30"][R.below(6)]
            dstyle = R.below(10)
            dtext = dev
            if dstyle == 0:
                dtext = dev.lower()
            elif dstyle == 1:
                dtext = " " + dev + "  "
            cstyle = R.below(8)
            cstyle = cstyle if cstyle <= 2 else 0
            lines.append(("%s,%s,%s" % (dtext, _fmt_time(written, d, tstyle), _fmt_counter(wh, unit, cstyle)),
                          (want, dev, inst, wh, k)))
        files[fname] = lines
    # --------------------------------------------------------------- planted anomalies
    def put(fname, pos, text, want, dev=None, inst=None, wh=None, k=None):
        files[fname].insert(pos, (text, "dir" if want == "dir" else (want, dev, inst, wh, k)))

    def find(fname, dev, k):
        for i, (t, w) in enumerate(files[fname]):
            if isinstance(w, tuple) and w[1] == dev and w[4] == k:
                return i
        raise AssertionError((fname, dev, k))

    def replace(fname, dev, k, text, want, newwh=None):
        i = find(fname, dev, k)
        old = files[fname][i][1]
        assert old[0] is None, (fname, dev, k, old)
        files[fname][i] = (text, (want, old[1], old[2], newwh if newwh is not None else old[3], k))

    def tm(dev, k, style="Z", extra=0):
        return _fmt_time(T0 + k * STEP + extra, devs[dev], style)

    c = counters
    # R1 malformed (export-8, Wh)
    replace("export-8.csv", "DEV-01", 3, "DEV-01,%s,%d,5" % (tm("DEV-01", 3), c["DEV-01"][3]), "R1")
    replace("export-8.csv", "DEV-02", 4, "DEV-02,%s,%d" % (tm("DEV-02", 4).replace("T", " "), c["DEV-02"][4]), "R1")
    replace("export-8.csv", "DEV-03", 5, "DEV-03,%s,%d" % (tm("DEV-03", 5).replace("Z", "z"), c["DEV-03"][5]), "R1")
    replace("export-8.csv", "DEV-04", 6, "DEV-04,%s,%d" % (tm("DEV-04", 6).replace("Z", "+0000"), c["DEV-04"][6]), "R1")
    replace("export-8.csv", "DEV-06", 7, "DEV-06,%s,%d" % (tm("DEV-06", 7).replace("Z", ".000Z"), c["DEV-06"][7]), "R1")
    replace("export-8.csv", "DEV-10", 8, "DEV-10,%s, %d" % (tm("DEV-10", 8), c["DEV-10"][8]), "R1")
    replace("export-8.csv", "DEV-10", 9, "DEV-10,%s,%de0" % (tm("DEV-10", 9), c["DEV-10"][9]), "R1")
    replace("export-8.csv", "DEV-01", 10, "DEV-01,%s,%d.5" % (tm("DEV-01", 10), c["DEV-01"][10]), "R1")
    replace("export-8.csv", "DEV-02", 11, "DEV-02,%s,%d." % (tm("DEV-02", 11), c["DEV-02"][11]), "R1")
    replace("export-8.csv", "DEV-03", 12, "DEV-03,%s,-%d" % (tm("DEV-03", 12), c["DEV-03"][12]), "R1")
    replace("export-8.csv", "DEV-04", 13, "DEV-04,%s," % tm("DEV-04", 13), "R1")
    replace("export-8.csv", "DEV-06", 14, "DEV-06,%s,%d" % (tm("DEV-06", 14 - 1, extra=STEP).replace("T07:00:00", "T24:00:00"), c["DEV-06"][14]), "R1")
    replace("export-8.csv", "DEV-10", 15, "DEV-10,%s,%d" % (tm("DEV-10", 15), c["DEV-10"][15]) + "\u00a0", "R1")
    # R2 unknown device (export-8)
    replace("export-8.csv", "DEV-02", 15, '"DEV-02",%s,%d' % (tm("DEV-02", 15), c["DEV-02"][15]), "R2")
    replace("export-8.csv", "DEV-03", 16, "DEV\u201103,%s,%d" % (tm("DEV-03", 16), c["DEV-03"][16]), "R2")
    replace("export-8.csv", "DEV-04", 17, "DEV-4,%s,%d" % (tm("DEV-04", 17), c["DEV-04"][17]), "R2")
    replace("export-8.csv", "DEV-06", 18, "DEV-O6,%s,%d" % (tm("DEV-06", 18), c["DEV-06"][18]), "R2")
    replace("export-8.csv", "DEV-01", 19, "\tDEV-01,%s,%d" % (tm("DEV-01", 19), c["DEV-01"][19]), "R2")
    put("export-8.csv", 30, "DEV-11,%s,5000" % tm("DEV-10", 18), "R2")
    # export-9 (kWh): comma decimal, a 4-decimal value that is not whole Wh, a 4-decimal value that is whole
    k = 30
    wh = c["DEV-01"][k]
    replace("export-9.csv", "DEV-01", k, "DEV-01,%s,%d,%03d" % (tm("DEV-01", k), wh // 1000, wh % 1000), "R1")
    k = 31
    wh = c["DEV-02"][k]
    replace("export-9.csv", "DEV-02", k, "DEV-02,%s,%d.%03d5" % (tm("DEV-02", k), wh // 1000, wh % 1000), "R1")
    k = 32
    wh = c["DEV-03"][k]
    replace("export-9.csv", "DEV-03", k, "DEV-03,%s,%d.%03d0" % (tm("DEV-03", k), wh // 1000, wh % 1000), None)
    k = 33
    replace("export-9.csv", "DEV-04", k, "DEV-04,2026-02-30T11:30:00-05:00,%s" % _fmt_counter(c["DEV-04"][k], "kWh", 0), "R1")
    k = 34
    replace("export-9.csv", "DEV-10", k, "DEV-10,%s,%s" % (tm("DEV-10", k).replace("2026", "\u0662\u0660\u0662\u0666"), _fmt_counter(c["DEV-10"][k], "kWh", 0)), "R1")
    # a comment that looks like a unit line: the unit stays kWh
    i = find("export-9.csv", "DEV-10", 36)
    put("export-9.csv", i, "# unit=Wh (collector note)", "dir")
    put("export-9.csv", i, "", "dir")
    put("export-9.csv", i, "   ", "dir")
    # conflict (R5) across export-9 and export-10 (export-10 comes first in name order)
    k = 46
    wh = c["DEV-02"][k]
    replace("export-9.csv", "DEV-02", k, "DEV-02,%s,%s" % (tm("DEV-02", k), _fmt_counter(wh + 3, "kWh", 0)), "R5", wh + 3)
    i10 = find("export-10.csv", "DEV-02", k)
    t10, w10 = files["export-10.csv"][i10]
    files["export-10.csv"][i10] = (t10, ("R5",) + w10[1:])
    # same-file conflict in export-11: one instant written two ways, counters differ
    k = 80
    wh = c["DEV-10"][k]
    i = find("export-11.csv", "DEV-10", k)
    files["export-11.csv"][i] = ("DEV-10,%s,%s" % (tm("DEV-10", k), _fmt_counter(wh, "kWh", 0)), ("R5", "DEV-10", T0 + k * STEP, wh, k))
    put("export-11.csv", i + 5, "dev-10,%s,%s" % (tm("DEV-10", k, "+02:00"), _fmt_counter(wh + 1, "kWh", 0)), "R5", "DEV-10", T0 + k * STEP, wh + 1, k)
    # same-file exact duplicate written differently: R6 for the second
    k = 82
    wh = c["DEV-09"][k]
    i = find("export-11.csv", "DEV-09", k)
    put("export-11.csv", i + 7, "DEV-09 ,%s,%s" % (tm("DEV-09", k, "local"), _fmt_counter(wh, "kWh", 1)), "R6", "DEV-09", T0 + k * STEP - 3600, wh, k)
    # R7 (export-12, Wh): a lower counter; later lines are compared with the last accepted line, not with the glitch
    k = 100
    replace("export-12.csv", "DEV-04", k, "DEV-04,%s,%d" % (tm("DEV-04", k, "local"), c["DEV-04"][k] - 5000), "R7", c["DEV-04"][k] - 5000)
    k = 101
    replace("export-12.csv", "DEV-01", k, "DEV-01,%s,0" % tm("DEV-01", k), "R7", 0)
    k = 102
    replace("export-12.csv", "DEV-01", k, "DEV-01,%s,%d" % (tm("DEV-01", k), c["DEV-01"][100] - 1), "R7", c["DEV-01"][100] - 1)
    k = 122
    replace("export-13.csv", "DEV-06", k, "DEV-06,%s,%s" % (tm("DEV-06", k), _fmt_counter(c["DEV-06"][120], "kWh", 0)), "R7", c["DEV-06"][120])
    # export-12 has three data lines before its first unit line: R1
    for j, dev in enumerate(("DEV-01", "DEV-02", "DEV-03")):
        i = find("export-12.csv", dev, 97)
        text, w = files["export-12.csv"].pop(i)
        files["export-12.csv"].insert(2 + j, (text, ("R1",) + w[1:]))
    files["export-12.csv"].insert(5, ("#unit=Wh", "dir"))
    # export-13 switches from kWh to Wh halfway
    lines = files["export-13.csv"]
    half = len(lines) // 2
    lines.insert(half, ("#unit=Wh", "dir"))
    for i in range(half + 1, len(lines)):
        text, w = lines[i]
        if isinstance(w, tuple) and w[0] in (None, "R3"):
            parts = text.split(",")
            parts[2] = "%d" % w[3]
            lines[i] = (",".join(parts), w)
    # R4 future (export-11): after the export time; DEV-05's clock is 90 s ahead, so its line is not in the future
    exp11 = T0 + 95 * STEP + 300
    put("export-11.csv", len(files["export-11.csv"]), "DEV-03,%s,%s" % (_iso(exp11 + 60), _fmt_counter(c["DEV-03"][95] + 10, "kWh", 0)), "R4")
    put("export-11.csv", len(files["export-11.csv"]), "DEV-05,%s,%s" % (_iso(exp11 + 60), _fmt_counter(c["DEV-05"][95] + 7, "kWh", 0)),
        None, "DEV-05", exp11 + 60 - 90, c["DEV-05"][95] + 7, None)
    # R9: a single glitch (next line is fine), the exact-limit edge is a plain line, one Wh above is R9
    k = 60
    replace("export-10.csv", "DEV-02", k, "DEV-02,%s,%d" % (tm("DEV-02", k), c["DEV-02"][k] + 7000), "R9", c["DEV-02"][k] + 7000)
    i = find("export-10.csv", "DEV-05", 68)
    t_, w_ = files["export-10.csv"][i]
    files["export-10.csv"][i] = (t_, ("R9",) + w_[1:])
    # R8 stale: old readings exported again in export-12 (read before export-8 and export-9): not duplicates, not conflicts
    put("export-12.csv", 8, "DEV-03,%s,%d" % (tm("DEV-03", 30), c["DEV-03"][30]), "R8", "DEV-03", T0 + 30 * STEP, c["DEV-03"][30], 30)
    put("export-12.csv", 9, "DEV-04,%s,%d" % (tm("DEV-04", 31), c["DEV-04"][31] + 11), "R8", "DEV-04", T0 + 31 * STEP, c["DEV-04"][31] + 11, 31)
    put("export-12.csv", 10, "DEV-09,%s,%d" % (tm("DEV-09", 35, "local"), c["DEV-09"][35]), "R8", "DEV-09", T0 + 35 * STEP - 3600, c["DEV-09"][35], 35)
    # comment look-alikes: a later export_time, a unit line with a trailing space, a lower-case unit line
    put("export-11.csv", 20, "#export_time=2026-03-09T00:00:00Z", "dir")
    put("export-9.csv", 12, "#unit=Wh ", "dir")
    put("export-9.csv", 14, "#UNIT=Wh", "dir")
    # R1: Arabic-Indic digits in the counter
    k = 20
    replace("export-8.csv", "DEV-03", k, "DEV-03,%s,%s" % (tm("DEV-03", k), "".join(chr(0x660 + int(ch)) for ch in str(c["DEV-03"][k]))), "R1")
    # truncated last line of export-13 (the file has no final newline)
    files["export-13.csv"].append(("DEV-07,2026-03-0", "R1"))
    return files, devs


def render(files):
    """Turn line lists into bytes: export-10 has a BOM, export-12 CRLF line ends, export-13 no final newline."""
    out = {}
    for fname, lines in files.items():
        nl = "\r\n" if fname == "export-12.csv" else "\n"
        text = nl.join(t for t, _w in lines)
        if fname != "export-13.csv":
            text += nl
        b = text.encode("utf-8")
        if fname == "export-10.csv":
            b = b"\xef\xbb\xbf" + b
        out["e4/exports/" + fname] = b
    dev = ["device,site,utc_offset,clock_skew_s,active_from,active_to"]
    for d in DEVICES:
        dev.append("%s,%s,%s,%d,%s,%s" % d)
    out["e4/devices.csv"] = ("\n".join(dev) + "\n").encode("utf-8")
    return out


# ------------------------------------------------------------------ reference engine (follows rules.md literally)
_TIME = re.compile(r"(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)(Z|[+-]\d\d:\d\d)?\Z")
_CNT = re.compile(r"([0-9]+)(?:\.([0-9]+))?\Z")


def _offs(o):
    return (1 if o[0] == "+" else -1) * (int(o[1:3]) * 3600 + int(o[4:6]) * 60)


def _parse_time(text, local_off):
    import datetime
    m = _TIME.match(text)
    if not m or not m.group(0) == text:
        return None
    y, mo, d, h, mi, s = [int(x) for x in m.groups()[:6]]
    try:
        datetime.datetime(y, mo, d, h, mi, s)
    except ValueError:
        return None
    if not all(c in "0123456789" for c in text[:19].replace("-", "").replace("T", "").replace(":", "")):
        return None
    z = m.group(7)
    t = calendar.timegm((y, mo, d, h, mi, s, 0, 0, 0))
    if z is None:
        return t - _offs(local_off)
    if z == "Z":
        return t
    if int(z[1:3]) > 23 or int(z[4:6]) > 59:
        return None
    return t - _offs(z)


def engine(raw_files, devices_csv, variant=None):
    """raw_files: dict name -> bytes. Returns (quarantine dict, summary dict).
    variant 'csvmod': read with the csv module (quotes stripped, fields trimmed of nothing) -- a plausible slip;
    variant 'prevline': R7 compares with the previous line of the device even when that line was quarantined."""
    import csv
    import io
    devs = {}
    for row in list(csv.reader(io.StringIO(devices_csv.decode("utf-8"))))[1:]:
        devs[row[0]] = {"off": row[2], "skew": int(row[3]), "from": _ts(row[4]), "to": _ts(row[5])}
    quarantine = {}
    passed = []  # (order, ref, dev, inst, wh)
    order = 0
    for fname in sorted(raw_files):
        text = raw_files[fname].decode("utf-8")
        if text.startswith("\ufeff"):
            text = text[1:]
        lines = text.split("\n")
        if lines and lines[-1] == "":
            lines.pop()
        lines = [l[:-1] if l.endswith("\r") else l for l in lines]
        export_time = _ts(lines[0][len("#export_time="):])
        unit = None
        for no, line in enumerate(lines, 1):
            if line in ("#unit=Wh", "#unit=kWh"):
                unit = line[6:]
                continue
            if line.startswith("#") or line.strip(" ") == "":
                continue
            ref = "%s:%d" % (fname, no)
            order += 1
            if variant == "csvmod":
                fields = next(csv.reader([line]))
            else:
                fields = line.split(",")
            if len(fields) != 3 or unit is None:
                quarantine[ref] = "R1"
                continue
            dev = fields[0].strip(" ").upper()
            m = _CNT.match(fields[2])
            if not m:
                quarantine[ref] = "R1"
                continue
            ip, fp = m.group(1), m.group(2) or ""
            if unit == "kWh":
                scaled = ip + (fp + "000")[:3]
                rest = fp[3:]
            else:
                scaled, rest = ip, fp
            if rest.strip("0") != "":
                quarantine[ref] = "R1"
                continue
            wh = int(scaled)
            d = devs.get(dev)
            t = _parse_time(fields[1], d["off"] if d else "+00:00")
            if t is None:
                quarantine[ref] = "R1"
                continue
            if d is None:
                quarantine[ref] = "R2"
                continue
            inst = t - d["skew"]
            if inst < d["from"] or inst >= d["to"]:
                quarantine[ref] = "R3"
                continue
            if inst > export_time:
                quarantine[ref] = "R4"
                continue
            if export_time - inst > 50400:
                quarantine[ref] = "R8"
                continue
            passed.append((order, ref, dev, inst, wh))
    groups = {}
    for p in passed:
        groups.setdefault((p[2], p[3]), []).append(p)
    survivors = []
    for key, g in groups.items():
        if len(g) == 1:
            survivors.append(g[0])
            continue
        if len(set(p[4] for p in g)) > 1:
            for p in g:
                quarantine[p[1]] = "R5"
        else:
            g = sorted(g)
            survivors.append(g[0])
            for p in g[1:]:
                quarantine[p[1]] = "R6"
    bydev = {}
    for p in survivors:
        bydev.setdefault(p[2], []).append(p)
    accepted = []
    for dev, ps in bydev.items():
        ps.sort(key=lambda p: p[3])
        last = None
        for p in ps:
            if last is not None and p[4] < last[0]:
                quarantine[p[1]] = "R7"
                if variant == "prevline":
                    last = (p[4], p[3])
                continue
            if last is not None and (p[4] - last[0]) * 3600 > 2400 * (p[3] - last[1]):
                quarantine[p[1]] = "R9"
                continue
            last = (p[4], p[3])
            accepted.append(p)
    by_rule = dict(("R%d" % i, 0) for i in range(1, 10))
    for r in quarantine.values():
        by_rule[r] += 1
    devices = {}
    for dev in sorted(devs):
        ps = sorted((p for p in accepted if p[2] == dev), key=lambda p: p[3])
        if ps:
            devices[dev] = {"readings": len(ps), "first": _iso(ps[0][3]), "last": _iso(ps[-1][3]),
                            "used_wh": ps[-1][4] - ps[0][4]}
    summary = {"accepted": len(accepted), "by_rule": by_rule, "devices": devices}
    return quarantine, summary


def build():
    """Returns (files for given/, key, wrong outputs, plan check failures)."""
    files, devs = generate()
    raw = render(files)
    exports = dict((k.split("/")[-1], v) for k, v in raw.items() if "/exports/" in k)
    q, s = engine(exports, raw["e4/devices.csv"])
    # plan check: every planted line got its planted rule; plain lines that repeat a reading are R6 except the
    # first copy in reading order (export-10 < export-11 < ... < export-8 < export-9 in name order)
    problems = []
    order = sorted(files)
    plain = {}
    for fname in order:
        for no, (text, w) in enumerate(files[fname], 1):
            if isinstance(w, tuple) and w[0] is None:
                plain.setdefault((w[1], w[2]), []).append("%s:%d" % (fname, no))
    expect = {}
    for refs in plain.values():
        expect[refs[0]] = None
        for r in refs[1:]:
            expect[r] = "R6"
    # DEV-08 carries a level shift: its expected outcome comes from a plain loop over its plain lines
    last = None
    dev8 = []
    for fname in order:
        for no, (text, w) in enumerate(files[fname], 1):
            ref = "%s:%d" % (fname, no)
            if isinstance(w, tuple) and w[1] == "DEV-08" and expect.get(ref, 1) is None:
                dev8.append((w[2], w[3], ref))
    dev8.sort()
    for inst, wh, ref in dev8:
        if last is not None and wh < last[0]:
            expect[ref] = "R7"
        elif last is not None and (wh - last[0]) * 3600 > 2400 * (inst - last[1]):
            expect[ref] = "R9"
        else:
            last = (wh, inst)
    for fname, lines in files.items():
        for no, (text, w) in enumerate(lines, 1):
            if w == "dir":
                continue
            ref = "%s:%d" % (fname, no)
            want = w if isinstance(w, str) else (expect[ref] if w[0] is None else w[0])
            if q.get(ref) != want:
                problems.append((ref, want, q.get(ref), text))
    wq1, ws1 = engine(exports, raw["e4/devices.csv"], "csvmod")
    wq2, ws2 = engine(exports, raw["e4/devices.csv"], "prevline")
    return raw, {"quarantine": q, "summary": s}, {"w1": (wq1, ws1), "w2": (wq2, ws2)}, problems
