# E4. Meter exports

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
