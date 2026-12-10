"""Print the raw lines behind each quarantine reason, for checking by hand."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import process  # noqa: E402

q = json.load(open(os.path.join(HERE, "out", "quarantine.json")))
wanted = sys.argv[1:] or ["R4", "R5", "R7", "R8", "R9"]
raw_lines = {}
for fname in sorted(os.listdir(os.path.join(HERE, "exports"))):
    lines = process.split_lines(open(os.path.join(HERE, "exports", fname), "rb").read())
    for i, b in enumerate(lines, 1):
        raw_lines[("%s:%d" % (fname, i))] = b.decode("utf-8", "replace")
for key in sorted(q):
    if q[key] in wanted:
        print(q[key], key, repr(raw_lines[key]))
