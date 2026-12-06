#!/usr/bin/env python3
"""A 100,000-request synthetic Claude Code log, with every fifth response written twice (a streaming duplicate),
spread over 40 sessions and 4 models. The counter's totals must equal the totals the generator kept.

  python3 scale.py        prints the comparison and the time taken; exit 1 on any difference
"""
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
COUNTER = os.path.join(HERE, "..", "..", "skill", "token-budget-runner", "scripts", "token_counter.py")
MODELS = ("claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5-2")
N = 100000


def main():
    rnd = random.Random(7)
    work = tempfile.mkdtemp(prefix="tbr-scale-")
    try:
        want = dict((m, [0, 0, 0, 0, 0]) for m in MODELS)
        files = {}
        for i in range(N):
            sid = "s%02d" % (i % 40)
            model = MODELS[(i // 7) % 4]
            v = [rnd.randrange(1, 50), rnd.randrange(0, 3000), rnd.randrange(0, 90000), rnd.randrange(1, 2000)]
            ts = "2026-11-%02dT%02d:%02d:%02dZ" % (1 + i // 4000, (i // 170) % 24, (i // 3) % 60, i % 60)
            row = {"type": "assistant", "timestamp": ts, "cwd": "/w/p%d" % (i % 5), "sessionId": sid, "requestId": "req%d" % i,
                   "message": {"id": "msg%d" % i, "model": model, "role": "assistant", "usage": {
                       "input_tokens": v[0], "cache_creation_input_tokens": v[1], "cache_read_input_tokens": v[2], "output_tokens": v[3]}}}
            lines = files.setdefault(sid, [])
            if i % 5 == 0:   # the same response logged first with a partial output count
                early = json.loads(json.dumps(row))
                early["message"]["usage"]["output_tokens"] = 1
                lines.append(json.dumps(early))
            lines.append(json.dumps(row))
            for k in range(4):
                want[model][k] += v[k]
            want[model][4] += 1
        for sid, lines in files.items():
            path = os.path.join(work, "projects", "-w-p", sid + ".jsonl")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
        env = dict(os.environ, CLAUDE_CONFIG_DIR=work, CODEX_HOME=os.path.join(work, "none"))
        t0 = time.time()
        r = subprocess.run([sys.executable, COUNTER, "--tool", "claude", "--since", "all", "--span", "30d", "--anchor", "2026-11-01",
                            "--utc", "--by", "model", "--csv"], stdout=subprocess.PIPE, env=env)
        took = time.time() - t0
        got = {}
        head = None
        for line in r.stdout.decode().splitlines():
            cells = line.split(",")
            if head is None:
                head = cells
                continue
            d = dict(zip(head, cells))
            g = got.setdefault(d["model"], [0, 0, 0, 0, 0])
            for k, name in enumerate(("input", "cache_write", "cache_read", "output", "requests")):
                g[k] += int(d[name])
        ok = got == want
        print("%d requests written as %d log rows; counter took %.1f s" % (N, sum(len(x) for x in files.values()), took))
        for m in MODELS:
            print("  %-18s generator %s  counter %s  %s" % (m, want[m], got.get(m), "equal" if got.get(m) == want[m] else "DIFFERENT"))
        print("EXACT" if ok else "MISMATCH")
        return 0 if ok else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
