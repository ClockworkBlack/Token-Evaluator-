#!/usr/bin/env python3
"""Future-proofing the session chain: a simulated platform (create_session refused from a session at depth >= its limit; a session the
user starts has depth 0) runs the skill's own depth policy over long jobs and odd limits, and every job must still finish.
Also checks that depth is read from any reasonable get_session shape and that a refusal teaches the skill the real limit."""
import json
import math
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
H = os.path.join(HERE, "handover.py")
RES = []


def check(name, ok, detail=""):
    RES.append(bool(ok))
    print("%s  %s" % ("ok  " if ok else "FAIL", name) + ("" if ok else "  -> " + str(detail)[:400]))


class World:
    """One clean home and project, and the skill's commands run as a given session."""

    def __init__(self, tmp):
        self.tmp = tmp
        self.proj = os.path.join(tmp, "proj")
        os.makedirs(self.proj)
        subprocess.run(["git", "init", "-q"], cwd=self.proj)
        self.env = dict(os.environ, TBR_HOME=os.path.join(tmp, "home"), HOME=tmp, CLAUDE_CONFIG_DIR=os.path.join(tmp, "claude"))
        os.makedirs(self.env["TBR_HOME"])

    def run(self, sid, *args, stdin=None):
        env = dict(self.env, CLAUDE_CODE_SESSION_ID=sid)
        p = subprocess.run([sys.executable, H] + list(args), capture_output=True, text=True, env=env, cwd=self.proj, input=stdin)
        return p.returncode, p.stdout + p.stderr

    def mode(self, sid):
        return json.loads(self.run(sid, "depth", "--json")[1])


def simulate(real_limit, assumed=None, steps=40, per_session=3, tag=""):
    """The skill's policy against a platform that refuses create_session from depth >= real_limit.
    Returns (finished, refused_calls, manual_starts, sessions_opened, deepest_child)."""
    with tempfile.TemporaryDirectory() as tmp:
        w = World(tmp)
        if assumed is not None:
            w.run("setup", "depth", "--limit", str(assumed), "--scope", "project")
        done, refused, manual, opened, deepest, n = 0, 0, 0, 1, 0, 0
        depth = 0                                   # the job starts in a session the user opened
        guard = 0
        while done < steps and guard < 200:
            guard += 1
            n += 1
            sid = "sim-%s-%d" % (tag, n)
            w.run(sid, "depth", "--set", str(depth))
            info = w.mode(sid)
            done += per_session
            if done >= steps:
                break
            if info["mode"] == "manual":            # the skill says: do not call create_session; the user starts it
                manual += 1
                depth = 0
                opened += 1
                continue
            if info["mode"] == "fanout":            # orchestrator: opens every remaining child itself, children open nothing
                kids = math.ceil((steps - done) / float(per_session))
                if depth >= real_limit:
                    refused += 1
                    w.run(sid, "depth", "--refused", "--set", str(depth))
                    manual += 1
                    depth = 0
                    opened += 1
                    continue
                opened += kids
                deepest = max(deepest, depth + 1)
                done = steps
                break
            # chain: one child
            if depth >= real_limit:                 # the platform refuses; the skill learns the limit and falls back
                refused += 1
                w.run(sid, "depth", "--refused", "--set", str(depth))
                manual += 1
                depth = 0
                opened += 1
                continue
            depth += 1
            opened += 1
            deepest = max(deepest, depth)
        return done >= steps, refused, manual, opened, deepest


def simulate_flaky(pattern, steps=30, per_session=3, tag="f"):
    """create_session may return a session that stays pending or fails. pattern: list of 'open'/'pending'/'failed' per create_session call
    (cycled). The policy: after each create_session run verify-open; NOT_OPEN -> retry once; a second NOT_OPEN -> fall back (fan out, then
    the user starts it by hand). Returns (finished, retries, fallbacks, ladder_texts_ok)."""
    with tempfile.TemporaryDirectory() as tmp:
        w = World(tmp)
        done, calls, retries, fallbacks, ok_text, n, guard = 0, 0, 0, 0, True, 0, 0
        sid = "flaky-%s-0" % tag
        w.run(sid, "depth", "--set", "0")
        while done < steps and guard < 100:
            guard += 1
            done += per_session
            if done >= steps:
                break
            w.run(sid, "auto", "--force", "--json-out")           # writes a handover entry (and the create_session call)
            opened = False
            for attempt in (1, 2):
                new = "flaky-%s-%d" % (tag, calls + 1)
                state = pattern[calls % len(pattern)]
                calls += 1
                w.run(sid, "link", "--session-id", new)
                res = {"session_status": {"open": "idle", "pending": "pending", "failed": "failed"}[state]}
                rc, out = w.run(sid, "verify-open", "--session-id", new, "--from-json", "-", stdin=json.dumps(res))
                if rc == 0:
                    opened = True
                    sid = new
                    w.run(sid, "depth", "--set", "0")
                    break
                if attempt == 1:
                    retries += 1
                    ok_text = ok_text and "RETRY ONCE" in out
                else:
                    ok_text = ok_text and "TWO FAILURES" in out
            if not opened:
                fallbacks += 1            # fan out / the user starts it by hand: depth 0, the job goes on
                sid = "flaky-%s-hand%d" % (tag, fallbacks)
                w.run(sid, "depth", "--set", "0")
        return done >= steps, retries, fallbacks, ok_text


def main():
    for limit in (8, 3, 20, 1):
        ok, refused, manual, opened, deepest = simulate(limit, steps=40, per_session=3, tag="L%d" % limit)
        check("platform limit %d, skill assumes 8: the 40-step job still finishes" % limit, ok, (refused, manual, opened, deepest))
        check("platform limit %d: at most one refused create_session, and the skill learns from it" % limit, refused <= 1, refused)
    ok, refused, manual, opened, deepest = simulate(8, steps=60, per_session=2, tag="long")
    check("a 60-step job at limit 8 finishes with no refused create_session at all", ok and refused == 0, (refused, manual, opened))
    check("fan-out keeps every child within the limit (deepest child depth <= 8)", deepest <= 8, deepest)
    ok, refused, manual, opened, deepest = simulate(8, assumed=5, steps=40, per_session=3, tag="cons")
    check("a limit saved lower than the platform's is respected (conservative) and the job finishes", ok and refused == 0, (refused, manual))
    ok, refused, manual, opened, deepest = simulate(5, assumed=8, steps=40, per_session=3, tag="opt")
    check("the platform later drops the limit to 5: one refusal, then it keeps going by hand", ok and refused <= 1, (refused, manual))

    for label, pat, want_retry, want_fb in (("every create_session opens", ["open"], 0, 0), ("every first try stays pending", ["pending", "open"], True, 0),
                                            ("every session fails", ["failed"], True, True), ("pending, failed, then open", ["pending", "failed", "open"], True, None)):
        ok, retries, fb, okt = simulate_flaky(pat, tag=label[:6].replace(" ", ""))
        check("flaky platform (%s): the job still finishes" % label, ok, (retries, fb))
        check("flaky platform (%s): retries once before falling back, ladder text right" % label,
              okt and (retries > 0) == bool(want_retry) and (want_fb is None or (fb > 0) == bool(want_fb)), (retries, fb, okt))

    # learning from a refusal is remembered by new sessions too
    with tempfile.TemporaryDirectory() as tmp:
        w = World(tmp)
        rc, out = w.run("s1", "depth", "--refused", "--set", "4")
        check("--refused records the refused depth as the limit", rc == 0 and "limit is now 4" in out, out)
        w.run("s2", "depth", "--set", "4")
        check("a different session sees the learned limit: depth 4 is now manual", w.mode("s2")["mode"] == "manual" and w.mode("s2")["limit"] == 4, w.mode("s2"))
        check("--refused without any depth asks for it", w.run("s3", "depth", "--refused")[0] != 0, "")

    # depth is found in any reasonable shape of the get_session result
    shapes = [("depth", {"id": "a", "depth": 4}), ("session_depth", {"session_depth": 4}),
              ("nested spawn_depth", {"session": {"external_metadata": {"spawn_depth": 4}}}),
              ("session_context.nesting_depth", {"session_context": {"nesting_depth": 4}}),
              ("list_sessions parent chain", [{"session_id": "a", "parent_session_id": None}, {"session_id": "b", "parent_session_id": "a"},
                                              {"session_id": "c", "parent_session_id": "b"}, {"session_id": "d", "parent_session_id": "c"},
                                              {"session_id": "e", "parent_session_id": "d"}])]
    with tempfile.TemporaryDirectory() as tmp:
        w = World(tmp)
        for i, (label, obj) in enumerate(shapes):
            sid = "e" if label.startswith("list_sessions") else "x%d" % i
            rc, out = w.run(sid, "depth", "--from-json", "-", stdin=json.dumps(obj))
            check("depth read from %s" % label, rc == 0 and "depth 4 of" in out, out)
        rc, out = w.run("y", "depth", "--from-json", "-", stdin=json.dumps({"id": "z", "status": "idle", "flag": True}))
        check("no depth anywhere: stays unknown and says how to record it", "unknown" in out, out)
        rc, out = w.run("y2", "depth", "--from-json", "-", stdin=json.dumps({"id": "q", "parent_session_id": None}))
        check("a session with no parent is depth 0", "depth 0 of" in out, out)

    n, ok = len(RES), sum(RES)
    print("selftest_depth_sim: %d passed, %d failed" % (ok, n - ok))
    return 0 if ok == n else 1


if __name__ == "__main__":
    sys.exit(main())
