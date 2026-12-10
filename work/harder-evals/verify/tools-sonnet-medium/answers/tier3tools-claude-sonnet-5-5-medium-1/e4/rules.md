# Rules for meter exports

## devices.csv

Comma-separated with a header line. Columns: `device`, `site`, `utc_offset` (`+HH:MM` or `-HH:MM`), `clock_skew_s` (an integer, may be negative), `active_from` and `active_to` (UTC instants written `YYYY-MM-DDTHH:MM:SSZ`). This file is correct.

## Export files

Process the export files in name order (plain code-point order of the file names, as Python's `sorted` gives it) and each file from top to bottom; this is the *reading order*. Line numbers start at 1 and count every physical line of the file. Lines end with `\n` or `\r\n`; the line ending is not part of the line. A file may start with a UTF-8 byte order mark, which is not part of the first line. The text is UTF-8.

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
