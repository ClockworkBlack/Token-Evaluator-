#!/usr/bin/env python3
"""Recompute the `weighted` figure (and add `usd`) in stored result files from the session logs.

Result files written before token_counter.py weighted cache reads per model carry the old flat 0.1 figure.
Every record that names a session and has a `weighted` field is recomputed from that session's log.

  python3 refresh_weighted.py <result.json> [...]
"""
import json
import sys

import harness as h


def walk(node, recs, changed):
    if isinstance(node, dict):
        sid = node.get("session_id") or node.get("session")
        if isinstance(sid, str) and "weighted" in node:
            c = h.counter(sid, recs)
            if c["requests"]:
                if node["weighted"] != c["effective"]:
                    changed.append((node["weighted"], c["effective"]))
                node["weighted"], node["usd"] = c["effective"], c["usd"]
        for v in node.values():
            walk(v, recs, changed)
    elif isinstance(node, list):
        for v in node:
            walk(v, recs, changed)


if __name__ == "__main__":
    recs = h.all_records()
    for path in sys.argv[1:]:
        data = json.load(open(path, encoding="utf-8"))
        changed = []
        walk(data, recs, changed)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        print("%s: %d weighted figures updated" % (path, len(changed)))
