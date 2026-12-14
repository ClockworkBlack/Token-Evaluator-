#!/usr/bin/env python3
"""Fresh-session handover for token-budget-runner: move on in a new session when that saves tokens.

  handover.py check [--root R] [--turns T] [--json]     would a fresh session save tokens? Prints SUGGEST or NO
                                                        with the numbers, and the cards to ask when it is SUGGEST
  handover.py start [--root R] [--json]                 the check at every activation of the skill, even the first prompt;
                                                        when a fresh session is worth a look it names the threshold cards
  handover.py auto [--root R] [--force]                 Make It Go, any session (orchestrator, child, sub-agent parent): writes the
                                                        handover with saved answers and prints the create_session call; asks nothing
  handover.py preflight [--root R] [--probe] [--json]   FIRST thing at every skill load, before any card: plan usage % (weekly and
                                                        5-hour) plus context size -> OK, PLAN_TIGHT, FRESH_NOW or WAIT_FOR_RESET, with the action
  handover.py alert [--root R] [--force] [--hook]       one-line ALERT when context is getting large or a fresh session
                                                        would pay (levels WATCH, SUGGEST, URGENT); silent otherwise
  handover.py depth [--set N] [--limit N]               this session's depth (the platform refuses create_session at depth 8); record it from get_session
  handover.py threshold [--percent P] [--tokens N] [--scope session|project|alltime]
                                                        show or set how big a saving triggers SUGGEST (default 15% and 50,000)
  handover.py snooze [--root R]                         "no, continue here": no alert again until context grows 30k more
  handover.py hook --apply|--remove|--status [--user]   run `alert` before every prompt (a UserPromptSubmit hook), so the
                                                        alert shows even when nobody remembers to run `check`
  handover.py cards [--json]                            the cards still to ask (what is not saved yet)
  handover.py write --format document|memory|artifact --where task|project|alltime|memory|PATH
                    [--root R] [--notes FILE|-] [--model M --effort E] [--keep project|alltime] [--json]
                                                        writes the handover, names the new session, prints how to open it
  handover.py link --session-id NEW [--from-session-id OLD] [--root R]
                                                        records the session that was opened and the one you left
  handover.py cleanup [--cards] [--mark-session OLD [--delete-file]]
                                                        old chats with a finished handover: cards to archive them, then record it
  handover.py where [--root R]                          the folders each location means

Saved defaults (prefs.py, this project or All Time): handover.suggest on|off, handover.action ask|open|write|off,
handover.format ask|document|memory|artifact, handover.location ask|task|project|alltime|memory|<folder>.
Everything is written to the user's own folders; nothing is uploaded. Python 3.8+, standard library only.
"""
import argparse
import datetime
import html
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import prefs  # noqa: E402

TBR = os.path.join(HERE, "tbr.py")
COUNTER = os.path.join(HERE, "token_counter.py")
WRITE_WEIGHT, READ_WEIGHT = 2.0, 0.1       # a cache write costs 2x a fresh token, a cache read 0.1x (token_counter)
FRESH_BASE = 22000                          # tool and system prompt of a new session, before the handover is read
DOC_TOKENS = 3000                           # output tokens to write the handover (the one request that writes it)
CACHE_MINUTES = 5                           # a pause this long can cool the prompt cache
WATCH_PCT = 25.0                            # % of the context window filled at which a first, soft alert appears
ALERT_STEP_PCT = 5.0                        # after an alert, say nothing more until the window has filled this many more % (or the level rises)


def alert_step(d):
    """The alert step in tokens, from its % of this session's context window."""
    return int(ALERT_STEP_PCT / 100.0 * float(d.get("context_window") or CTX_DEFAULTS["context_window"]))
MIN_SAVING = 50000                          # weighted tokens; below this a fresh session is not worth the switch

CARDS = [
    {"key": "action", "pref": "handover.action", "header": "Fresh session",
     "question": "Each request re-reads this whole session. Start a fresh session to save tokens?",
     "options": [("Write the handover and open a fresh session (Recommended)", "Saves a handover, opens a new named session at the right model and effort, and continues there.", "open"),
                 ("Write the handover only", "You open the new session yourself; this session tells you its name.", "write"),
                 ("No, continue here", "Keep going in this session.", "no"),
                 ("No, and stop suggesting it", "Turns the suggestion off (handover.suggest off); `prefs.py set handover.suggest on` brings it back.", "off")]},
    {"key": "format", "pref": "handover.format", "header": "Format",
     "question": "What should the handover be?",
     "options": [("Handover document (Recommended)", "A markdown file with the request, decisions, state, next action and a resume prompt.", "document"),
                 ("Memory file", "The same content as a memory note in Claude's memory folder for this project, with an index line.", "memory"),
                 ("Artifact page", "A self-contained HTML page; Claude can publish it privately as an artifact if you want a link.", "artifact")]},
    {"key": "location", "pref": "handover.location", "header": "Location",
     "question": "Where should it be saved? (Other: type any folder)",
     "options": [("This task's handoff folder (Recommended)", "<task>/handoff/handovers/, next to the plan and ledger.", "task"),
                 ("This project's private .tbr folder", "Never committed: .tbr/ writes its own .gitignore.", "project"),
                 ("My All Time folder", "Under your skill data folder, shared by every project.", "alltime"),
                 ("Claude's memory folder for this project", "Where memory notes live; best with the memory format.", "memory")]},
]
KEEP = {"key": "keep", "header": "Keep answers",
        "question": "Keep these answers for later fresh-session handovers?",
        "options": [("Ask me again next time (Recommended)", "Nothing is saved.", "ask"),
                    ("Keep for this project", "Saved as handover.* for this project.", "project"),
                    ("Keep for All Time", "Saved as handover.* everywhere.", "alltime")]}


def die(msg, code=2):
    print(msg, file=sys.stderr)
    sys.exit(code)


def run(cmd, timeout=60):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except (OSError, subprocess.SubprocessError) as e:
        return 99, str(e)


def task_root(a):
    root = os.path.abspath(a.root or os.getcwd())
    if os.path.isfile(os.path.join(root, "handoff", "ROOT")):
        return root
    if not a.root:                       # run from a subfolder of the task: look upward a few levels
        up = root
        for _ in range(6):
            up = os.path.dirname(up)
            if os.path.isfile(os.path.join(up, "handoff", "ROOT")):
                return up
        # run from the repository root (the prompt hook, an alert): the task folder may sit below it
        best = None
        for base, dirs, _files in os.walk(root):
            depth = base[len(root):].count(os.sep)
            dirs[:] = [d for d in dirs if not d.startswith(".git") and d not in ("node_modules", "__pycache__")] if depth < 3 else []
            rp = os.path.join(base, "handoff", "ROOT")
            if os.path.isfile(rp):
                t = os.path.getmtime(rp)
                if best is None or t > best[0]:
                    best = (t, base)
        if best:
            return best[1]
    return None


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def pref(key, cwd=None):
    return str(prefs.sources(cwd)[key][0]) if key in prefs.sources(cwd) else ""


SESSION_CHOICES = "session-choices.json"


def session_choice(root, key):
    """A choice the user gave for this task only ("ask me again next session"): kept in the task folder, never in prefs."""
    try:
        with open(os.path.join(root, "handoff", SESSION_CHOICES), encoding="utf-8") as f:
            return str(json.load(f).get(key) or "")
    except (OSError, ValueError, AttributeError, TypeError):
        return ""


def effective_archive(root):
    """Session answer first, then the saved preference."""
    return (session_choice(root, "handover.auto_archive") if root else "") or pref("handover.auto_archive", root)


def restore_line(root):
    """The setup command a fresh container needs. Every container starts empty, so the prompt must carry the choices."""
    tbr = os.path.join(HERE, "tbr.py")
    parts = ["python3 %s setup --apply --scope project" % tbr]
    for flag, key in (("--budget", "budget.default"), ("--unit", "display.unit"), ("--calibrate", "calibrate.auto"),
                      ("--verbosity", "display.verbosity")):
        v = pref(key, root)
        if v:
            parts.append("%s %s" % (flag, v))
    archive = effective_archive(root)
    if archive in ("on", "off"):
        parts.append("--auto-archive %s" % archive)
    return " ".join(parts)


def saved(key, cwd=None):
    """The saved value, or None while it is still the built-in default (so the card must be asked)."""
    v, src = prefs.sources(cwd)[key]
    return None if src == "built-in" else str(v)


# ------------------------------------------------------------------ is a fresh session worth it?

def cost(context, growth, output, turns, cold, read_weight=READ_WEIGHT, long_prompt=None):
    """Weighted tokens for `turns` requests: each re-reads the context (which grows), plus output; a cold cache
    first writes the whole context once instead of reading it. read_weight is what a cached token costs on the
    session's model (0.1 Haiku 5.5, 0.05 Sonnet 5.5 and Opus 5.5, 0.025 Fable 5.2): a low one makes re-reading a
    long context cheap, so it changes when a fresh session pays. long_prompt is (tokens, multiplier) on a model
    that charges more for a request whose prompt is over that size (Haiku 5.5: 100,000, x5 on every token kind)."""
    total = 0.0
    for i in range(int(turns)):
        prompt = context + growth * (i + 1)                    # what this request sends: the context so far plus the new material
        one = (context + growth * i) * read_weight + growth * WRITE_WEIGHT + output * 5
        if cold and i == 0:
            one += context * (WRITE_WEIGHT - read_weight)
        total += one * (long_prompt[1] if long_prompt and prompt > long_prompt[0] else 1.0)
    return total


def session_numbers():
    rc, out = run([sys.executable, COUNTER, "session", "--json"], 90)
    try:
        s = json.loads(out[out.index("{"):])
    except (ValueError, KeyError):
        return None
    idle = None
    try:
        last = datetime.datetime.fromisoformat(str(s["last"]).replace("Z", "+00:00"))
        idle = (datetime.datetime.now(datetime.timezone.utc) - last).total_seconds() / 60.0
    except (ValueError, KeyError, TypeError):
        pass
    s["idle_minutes"] = idle
    return s


def remaining_turns(root):
    """Requests still to come: the plan's remaining steps at about 6 each, else a default of 15."""
    if not root:
        return 15
    sys.path.insert(0, HERE)
    import orchestrate
    rows = orchestrate.plan_rows(root)
    done = orchestrate.ledger_status(root)
    left = [r for r in rows if done.get(r["n"]) != "done"]
    return max(6 * len(left), 6) if rows else 15


def session_thresholds(sid):
    """The threshold saved for just this session (handover-alerts.json), or {}."""
    if not sid:
        return {}
    return (load_alert_state().get("_thresholds", {}) or {}).get(sid, {})


def thresholds(sid=None):
    """(percent, tokens): a fresh session is suggested when it saves at least this share of the cost of continuing
    AND at least this many weighted tokens. Order: this session only, this project, All Time, built-in 15% and 50,000."""
    own = session_thresholds(sid)
    out = []
    for key, short, default in (("handover.min_percent", "percent", 15.0), ("handover.min_tokens", "tokens", float(MIN_SAVING))):
        try:
            v = float(own[short]) if short in own else float(pref(key))
            out.append(v if v >= 0 else default)
        except (TypeError, ValueError, KeyError):
            out.append(default)
    return out[0], out[1]


CTX_DEFAULTS = {"context_pct": 30.0, "context_window": 1000000.0, "auto_pct": 25.0}


def ctx_settings(sid=None):
    """(fill %, window tokens, auto %): a fresh session is suggested once the context fills fill % of the window; a different
    session opens by itself (Make It Go, or a saved 'open') once it fills auto %. Order: this session, this project, All Time, built-in."""
    own = session_thresholds(sid)
    out = []
    for short, default in CTX_DEFAULTS.items():
        try:
            v = float(own[short]) if short in own else float(pref("handover." + short))
            out.append(v if v > 0 else default)
        except (TypeError, ValueError, KeyError):
            out.append(default)
    return tuple(out)


AUTO_BASES = ("context", "saving")


def auto_basis(sid=None):
    """What opens a different session by itself: 'context' (the window fills auto %) or 'saving' (the saving threshold is met).
    One or the other, never both. Order: this session, this project, All Time, built-in saving."""
    v = str(session_thresholds(sid).get("auto_basis") or pref("handover.auto_basis") or "saving").lower()
    return v if v in AUTO_BASES else "context"


def threshold_source(sid=None):
    if any(k in session_thresholds(sid) for k in ("percent", "context_pct", "context_window", "auto_pct", "auto_basis")):
        return "this session only"
    try:
        v, src = prefs.sources(os.getcwd())["handover.context_pct"]
        if src != "built-in":
            return src
    except (KeyError, OSError):
        pass
    return "the built-in default"


# ------------------------------------------------------------------ session depth: the platform refuses create_session,
# scheduled tasks and reminders from a session opened by a chain of 8 sessions (depth 8). It is a platform rule, not a setting,
# and archiving old sessions does not lower it. A session you start yourself has depth 0.

DEPTH_LIMIT = 8
DEPTH_NEAR = 2            # within this many levels of the limit, stop chaining and fan out from one orchestrator


def depth_limit():
    try:
        v = int(float(pref("handover.depth_limit") or DEPTH_LIMIT))
        return v if v > 0 else DEPTH_LIMIT
    except (TypeError, ValueError):
        return DEPTH_LIMIT


def current_session_id():
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if sid:
        return sid
    try:
        s = session_numbers()
        return (s or {}).get("session")
    except Exception:
        return None


def depth_info(sid=None, a=None):
    """What is known about this session's depth. MEASURED when it was read from get_session (`handover.py depth --set N`) or told to this
    session in its starting prompt; ESTIMATED from the handovers opened so far otherwise; unknown when nothing says.
    mode: chain (plenty of room), fanout (within two levels of the limit: one orchestrator opens every later session itself) or
    manual (at the limit: create_session, scheduled tasks and reminders are refused, so the user starts the next session)."""
    limit = depth_limit()
    sid = sid or current_session_id()
    stored = ((load_alert_state().get("_depth", {}) or {}).get(sid or "", {}) if sid else {})
    depth, source = None, "unknown"
    if isinstance(stored.get("depth"), int):
        depth, source = stored["depth"], "MEASURED (get_session)"
    else:
        try:
            n = 0
            for p in log_paths(a or argparse.Namespace(root=None)):
                n = max(n, len([e for e in load_log(p) if e.get("session_id")]))
            if n:
                depth, source = n, "ESTIMATED (handovers opened from this project)"
        except Exception:
            pass
    info = {"depth": depth, "source": source, "limit": limit, "remaining": None if depth is None else max(limit - depth, 0)}
    if depth is None:
        info["mode"] = "unknown"
    elif depth >= limit:
        info["mode"] = "manual"
    elif limit - depth <= DEPTH_NEAR:
        info["mode"] = "fanout"
    else:
        info["mode"] = "chain"
    return info


def unwrap_ccr(obj):
    """The real get_session / list_sessions results nest the record under a top-level "ccr" key ({"ccr": {...}, "lineage": {...}}, or
    {"ccr": {"data": [...]}} for rows). Return the record (keeping "lineage" readable) or the rows list; anything else comes back as it is."""
    if isinstance(obj, dict) and isinstance(obj.get("ccr"), (dict, list)):
        inner = obj["ccr"]
        if isinstance(inner, list):
            return inner
        for k in ("data", "sessions"):
            if isinstance(inner.get(k), list) and not inner.get("id") and not inner.get("session_id"):
                return inner[k]
        out = dict(inner)
        for k, v in obj.items():
            if k != "ccr" and k not in out:
                out[k] = v
        return out
    return obj


def strip_status(v):
    """Lower-case a status or bucket and drop the platform prefix: SESSION_STATUS_RUNNING -> running, SESSION_STATUS_BUCKET_FAILED -> failed."""
    t = str(v or "").strip().lower()
    for pre in ("session_status_bucket_", "session_status_"):
        if t.startswith(pre):
            return t[len(pre):]
    return t


def norm_row(r):
    """A session record (get_session or a list_sessions row) unwrapped from "ccr", with status and status_bucket normalised."""
    r = unwrap_ccr(r)
    if not isinstance(r, dict):
        return r
    r = dict(r)
    r["status"] = strip_status(r.get("session_status") or r.get("status"))
    r["status_bucket"] = strip_status(r.get("status_bucket"))
    return r


def session_rows(data):
    """The list of session rows in a list_sessions result: a bare list, {"sessions": [...]}, {"data": [...]}, or any of them under "ccr"."""
    data = unwrap_ccr(data)
    if isinstance(data, dict):
        data = data.get("sessions") if isinstance(data.get("sessions"), list) else data.get("data")
    return [norm_row(r) for r in data if isinstance(r, dict)] if isinstance(data, list) else []


def depth_from_json(obj, own_id=None):
    """Find a session's depth in whatever get_session (or list_sessions) returned, so a renamed or moved field does not break the skill.
    1. any integer field whose name holds 'depth' (depth, session_depth, spawn_depth, nesting_depth, ...), at any level, the shallowest first;
    2. else the length of the parent chain, following parent_session_id through a list of sessions (list_sessions rows);
    else None (unknown)."""
    obj = unwrap_ccr(obj)
    best = None

    def walk(o, level):
        nonlocal best
        if isinstance(o, dict):
            for k, v in o.items():
                if "depth" in str(k).lower() and isinstance(v, int) and not isinstance(v, bool) and v >= 0:
                    if best is None or level < best[0]:
                        best = (level, v)
            for v in o.values():
                walk(v, level + 1)
        elif isinstance(o, list):
            for v in o:
                walk(v, level + 1)
    walk(obj, 0)
    if best is not None:
        return best[1]
    rows = session_rows(obj) if (isinstance(obj, list) or (isinstance(obj, dict) and isinstance(obj.get("sessions"), list))) else None
    if rows:
        parent = {str(r.get("session_id") or r.get("id")): r.get("parent_session_id") for r in rows if isinstance(r, dict)}
        cur = own_id or (obj.get("session_id") if isinstance(obj, dict) else None)
        if cur and str(cur) in parent:
            n, seen = 0, set()
            while parent.get(str(cur)) and str(cur) not in seen:
                seen.add(str(cur))
                cur = parent[str(cur)]
                n += 1
            return n
    if isinstance(obj, dict) and "parent_session_id" in obj and not obj.get("parent_session_id"):
        return 0        # no parent: started by hand
    return None


def limit_from_json(obj):
    """The platform's real depth limit, as get_session reports it: lineage.limit, else any integer field named like depth_limit / max_depth."""
    obj = unwrap_ccr(obj)
    if isinstance(obj, dict):
        lin = obj.get("lineage")
        if isinstance(lin, dict) and isinstance(lin.get("limit"), int) and not isinstance(lin.get("limit"), bool) and lin["limit"] >= 1:
            return lin["limit"]
        found = []

        def walk(o):
            if isinstance(o, dict):
                for k, v in o.items():
                    kl = str(k).lower()
                    if ("depth_limit" in kl or "max_depth" in kl or "max_session_depth" in kl) and isinstance(v, int) and not isinstance(v, bool) and v >= 1:
                        found.append(v)
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)
        walk(obj)
        return min(found) if found else None
    return None


def save_limit(n, sid, measured):
    """Keep the platform's depth limit: handover.depth_limit All Time (and the project value when one overrides it) and the session's state."""
    prefs.set_("handover.depth_limit", int(n), "alltime", os.getcwd())
    try:      # a project value would win over the All Time one, so keep it in step
        if "project" in str(prefs.sources(os.getcwd())["handover.depth_limit"][1]).lower():
            prefs.set_("handover.depth_limit", int(n), "project", os.getcwd())
    except (KeyError, OSError):
        pass
    if sid:
        st = load_alert_state()
        cur = st.setdefault("_depth", {}).setdefault(sid, {})
        cur["limit"] = int(n)
        cur["limit_source"] = "MEASURED (get_session lineage.limit)" if measured else "learned from a refusal"
        save_alert_state(st)


def trigger_idea():
    """Scheduled tasks that start a fresh session each time might start at depth 0. Untested: only said as an idea until the user's own account shows it."""
    v = str(pref("handover.trigger_fresh") or "unknown")
    if v == "works":
        return (" A scheduled task that starts a fresh session (create_trigger with create_new_session_on_fire) WORKS here: use it, "
                "the session it starts is not nested under this one.")
    if v == "refused":
        return " (A scheduled task that starts a fresh session was tried and is refused here: do not try it.)"
    return (" Untested idea, not a fix: a scheduled task that starts a fresh session (create_trigger with create_new_session_on_fire) might "
            "start at depth 0. It is refused from a deep session, so only try it from a NEW session, then record the result with "
            "`handover.py depth --trigger-result works|refused`.")


def depth_text(info):
    """One plain sentence about the depth, for the preflight line, the handover prompt and the cards."""
    d, lim, mode = info.get("depth"), info["limit"], info["mode"]
    if mode == "unknown":
        return ("Session depth is unknown: read it with `get_session` (no id) and record it with `handover.py depth --set N`. The platform "
                "refuses create_session, scheduled tasks and reminders at depth %d, and archiving old sessions does not lower it." % lim)
    base = "Session depth %d of %d (%s)." % (d, lim, info["source"])
    if mode == "manual":
        return (base + " DEPTH LIMIT: the platform refuses create_session, scheduled tasks and reminders from here (a platform rule, not a setting). "
                "You must start the next session yourself, before any work; a session you start yourself has depth 0." + trigger_idea())
    if mode == "fanout":
        return (base + " Within two levels of the limit: stop chaining. One orchestrator session opens every later session itself, so each "
                "child stays one level below it.")
    return base


START_CAP = 120000                  # a first request larger than this was a resumed session, not a fresh start
HANDOVER_READ_DEFAULT = 15000       # tokens to read a typical sealed handover plus the files it names, when none is on disk


def fresh_start(s):
    """(tokens, source) a new session in this project starts at, before reading the handover. In order: a saved figure
    (handover.start_tokens), the median first request of this project's other sessions on this machine, this session's own
    first request (always measured, and in a cloud container usually the only log there is), else the built-in figure."""
    try:
        v = float(pref("handover.start_tokens") or 0)
        if v > 0:
            return v, "saved handover.start_tokens"
    except ValueError:
        pass
    if s.get("project_start") and s["project_start"] > 0:
        return float(s["project_start"]), "MEASURED: median first request of %d other session(s) here" % s.get("project_start_sessions", 0)
    first, now = s.get("context_first") or 0, s.get("context_now") or 0
    # a resumed or compacted session's first request already carries old history, so it is not a fresh start
    if 0 < first <= START_CAP and (not now or first <= 0.6 * now):
        return float(first), "MEASURED: this session's own first request"
    return float(FRESH_BASE), "built-in ESTIMATE"


def handover_read_tokens(root):
    """(tokens, source) to read the handover in the new session: the sealed HANDOFF.md and the newest handover document, at the
    measured characters per input token (token_counter.py textrate), else the built-in figure."""
    paths = []
    if root:
        paths.append(os.path.join(root, "handoff", "HANDOFF.md"))
        try:
            hd = os.path.join(root, "handoff", "handovers")
            docs = sorted((os.path.join(hd, f) for f in os.listdir(hd)), key=os.path.getmtime)
            if docs:
                paths.append(docs[-1])
        except OSError:
            pass
    size = sum(os.path.getsize(p) for p in paths if os.path.isfile(p))
    if size:
        per = 2.2
        try:
            sys.path.insert(0, HERE)
            import token_counter as tc
            per = tc.input_rate(tc.stored_chars_per_token())[0]
        except Exception:
            pass
        return max(size / per, 2000.0), "MEASURED size of the handover on disk"
    return float(HANDOVER_READ_DEFAULT), "built-in ESTIMATE"


def sealed_current(root):
    """A sealed handover is on disk and no step was logged after it (the task has nothing left to run now)."""
    try:
        sys.path.insert(0, HERE)
        import tbr
        info = tbr.sealed_info(root)
        return bool(info and info[1])
    except Exception:
        return os.path.exists(os.path.join(root, "handoff", "SEALED"))


def waiting_for_reset(root):
    """True when the task is sealed or a plan window is at its stop line: whatever runs next starts after the reset, so a
    session that carries on pays a cold cache exactly like a fresh one, and a fresh session saves nothing on that count."""
    if root and os.path.exists(os.path.join(root, "handoff", "SEALED")):
        return True
    try:
        rows, _read_at, _age = plan_windows(False)
        stop = stop_pct()
        return any(float(w.get("used_pct")) >= stop for w in rows)
    except Exception:
        return False


def check(a):
    root = task_root(a)
    if pref("handover.suggest") == "off":
        return {"decision": "NO", "why": "Fresh-session suggestions are turned off (handover.suggest off).", "cards": []}
    if pref("handover.action") == "off":
        return {"decision": "NO", "why": "Fresh sessions are turned off (handover.action off).", "cards": []}
    s = session_numbers()
    if not s:
        return {"decision": "NO", "why": "No measured session found here, so nothing to compare (ESTIMATED figures need a measured context).", "cards": []}
    turns = a.turns or remaining_turns(root)
    ctx, g, o = s["context_now"], max(s["growth_per_request"], 0), max(s["output_per_request"], 0)
    idle = s.get("idle_minutes")
    reset_wait = waiting_for_reset(root)
    cold = reset_wait or (idle is not None and idle >= CACHE_MINUTES)
    try:
        rw = float(s.get("read_weight") or READ_WEIGHT)       # measured session's model, from the price table
    except (TypeError, ValueError):
        rw = READ_WEIGHT
    lp = s.get("long_prompt") if isinstance(s.get("long_prompt"), (list, tuple)) and len(s.get("long_prompt")) == 2 else None
    keep_going = cost(ctx, g, o, turns, cold, rw, lp)
    ps, start_src = fresh_start(s)
    measured_start = start_src != "built-in"
    read_tok, read_src = handover_read_tokens(root)
    fresh_ctx = ps + read_tok           # a new session starts where this project's sessions start, then reads the handover
    write_it = cost(ctx, 0, DOC_TOKENS / 5.0, 1, cold, rw, lp)  # the one request that writes the handover here
    fresh = write_it + cost(fresh_ctx, g, o, turns, True, rw, lp)   # a new session always starts with a cold cache
    saving = keep_going - fresh
    min_pct, min_tok = thresholds(s.get("session"))
    fill_pct, window, auto_pct = ctx_settings(s.get("session"))
    fill = 100.0 * ctx / window
    by_saving = saving >= min_tok and saving >= (min_pct / 100.0) * keep_going
    by_fill = fill >= fill_pct and saving > 0          # the window is filling and a fresh session would not cost more
    basis = auto_basis(s.get("session"))
    by_auto = (fill >= auto_pct and saving > 0) if basis == "context" else by_saving    # the one basis the user picked
    suggest = by_fill or by_saving or by_auto
    # A sealed, current handover IS the fresh start: the work is written down and nothing is left to run here, so a session opened
    # now would have nothing to do and would only spend plan. Hold whether or not a plan reading shows the reset.
    hold = bool(root and sealed_current(root))
    if hold:
        suggest = by_auto = False
    d = {"decision": "SUGGEST" if suggest else ("HOLD" if hold else "NO"), "context_fill_percent": round(fill, 1), "context_window": int(window),
         "auto_ready": bool(by_auto), "auto_basis": basis, "context_now": int(ctx), "requests_ahead": turns,
         "idle_minutes": None if idle is None else round(idle, 1), "cache_cold": cold, "waiting_for_reset": reset_wait,
         "fresh_start_tokens": int(ps), "fresh_start_measured": measured_start, "fresh_start_source": start_src,
         "handover_read_tokens": int(read_tok), "handover_read_source": read_src,
         "continue_weighted": int(keep_going), "fresh_weighted": int(fresh), "saving_weighted": int(saving),
         "saving_percent": round(100.0 * saving / keep_going, 1) if keep_going else 0.0, "session": s.get("session"),
         "model": s.get("model")}
    d["threshold"] = {"percent": min_pct, "tokens": int(min_tok), "context_pct": fill_pct, "context_window": int(window), "auto_pct": auto_pct, "auto_basis": basis}
    d["depth"] = depth_info(s.get("session"), a)
    d["why"] = ("MEASURED context %s%% of your window (%s tokens) per request now; about %d requests ahead (ESTIMATED). Continuing here ~%s weighted "
                "tokens, a fresh session ~%s%s: %s %s tokens (%.0f%%)." % (
                    format(round(fill, 1), "g"), format(int(ctx), ","), turns, format(int(keep_going), ","), format(int(fresh), ","),
                    (", the work resumes after the plan reset, so the cache is cold either way" if reset_wait else ", after a %d-minute pause the cache is probably cold" % idle) if cold else "",
                    "saves about" if saving >= 0 else "costs about", format(abs(int(saving)), ","), abs(d["saving_percent"]))
                + " Window size %s tokens (your setting)." % format(int(window), ",")
                + " Threshold: suggest at %s%% of the window filled, or a saving of %s%% and %s tokens; a different session opens by itself %s (change: `handover.py threshold`)." % (
                    format(fill_pct, "g"), format(min_pct, "g"), format(int(min_tok), ","),
                    "when the window is %s%% full" % format(auto_pct, "g") if basis == "context"
                    else "when a fresh session saves %s%% and %s tokens" % (format(min_pct, "g"), format(int(min_tok), ","))))
    if hold:
        d["why"] = ("HOLD: the work is sealed and its handover is current, so a fresh session now would have nothing to do and would only spend "
                    "plan; the sealed handover is the fresh start. No alert, no card, nothing to snooze. It clears by itself once a step is "
                    "logged after the seal. (%s)" % d["why"])
    else:
        d["why"] += (" A fresh session is priced at a start of %s tokens (%s) plus %s to read the handover (%s). These are the skill's figures: "
                     "do not recompute them by hand; if one looks wrong, fix the input (`prefs.py set handover.start_tokens N`)." % (
                         format(int(ps), ","), start_src, format(int(read_tok), ","), read_src))
    d["cards"] = cards_to_ask(root) if suggest else []
    return d


# ------------------------------------------------------------------ cards

def threshold_cards(sid=None):
    """The two cards asked whenever a fresh session is worth a look: the threshold (showing what it is now), then how long to keep it."""
    fp, win, ap = ctx_settings(sid)
    src = threshold_source(sid)

    def pct_opts(cur, choices, what):
        opts = []
        for v in (cur,) + choices:
            if v not in [o[2] for o in opts] and len(opts) < 3:
                if v == cur:
                    opts.append(("Keep %s%% (current, set by %s) (Recommended)" % (format(cur, "g"), src), what, v))
                else:
                    opts.append(("%s%%" % format(v, "g"), "Sooner" if v < cur else "Later", v))
        opts.append(("Custom percentage", "Pick Other and type any percent, for example 35.", None))
        return opts
    first = {"key": "threshold", "header": "Suggest at %",
             "question": "SUGGEST THRESHOLD (a percent, not a size): at what share of the context window should a fresh session be suggested? Now: %s%% of %s tokens, set by %s. (Other: type any percent, 1 to 100.)" % (format(fp, "g"), format(int(win), ","), src),
             "options": pct_opts(fp, (30.0, 20.0, 40.0, 50.0), "Suggest a fresh session once the context fills this much of the window (and a fresh one would not cost more).")}
    def at(v):
        return "%s%% of it is %s tokens; Claude auto-compacts near 80%%." % (format(fp, "g"), format(int(fp * v / 100), ","))
    sizes = (("1,000,000 tokens (1M)", "The 1M window. " + at(1000000.0), 1000000.0),
             ("400,000 tokens (400k)", "The 400k window. " + at(400000.0), 400000.0))
    wopts = [("Keep %s tokens (current) (Recommended)" % format(int(win), ","), "The size the fill %% is measured against: %s%% of it is %s tokens." % (format(fp, "g"), format(int(fp * win / 100), ",")), win)]
    wopts += [(l, d, v) for l, d, v in sizes if v != win]
    window_card = {"key": "context_window", "header": "Window size",
                   "question": "WINDOW SIZE (tokens, not a percent): how big is your context window? Now: %s tokens. (Other: type any custom token count, e.g. 350000.)" % format(int(win), ","),
                   "options": wopts[:3] + [("Custom amount", "Pick Other and type any token count, for example 350000.", None)]}
    basis = auto_basis(sid)
    mp, mt = thresholds(sid)
    saving_card = {"key": "saving_pct", "header": "Saving %",
                   "question": "SAVING THRESHOLD (a percent of the cost of continuing, not a window size): how big a saving should count? Now: %s%% (and at least %s tokens)." % (format(mp, "g"), format(int(mt), ",")),
                   "options": pct_opts(mp, (15.0, 25.0, 30.0, 10.0), "A fresh session counts as worth it once it saves this share of the cost of continuing here (and the token floor).")}
    basis_card = {"key": "auto_basis", "header": "Auto basis",
                  "question": "AUTO-SESSION BASIS (pick one, not both): what should open a different session automatically (Make It Go, or a saved 'open')? Now: %s." % (
                      "the context window filling %s%%" % format(ap, "g") if basis == "context" else "the saving threshold (%s%% and %s tokens)" % (format(mp, "g"), format(int(mt), ","))),
                  "options": [("Context window %", "Opens when the window is %s%% full (%s tokens of %s) and a fresh session would not cost more." % (format(ap, "g"), format(int(ap * win / 100), ","), format(int(win), ",")), "context"),
                              ("Saving threshold (Recommended)", "Opens when a fresh session saves at least %s%% of the cost of continuing and %s tokens, whatever the window fill." % (format(mp, "g"), format(int(mt), ",")), "saving")]}
    if basis == "saving":      # the saved or default basis is listed first and marked
        basis_card["options"].reverse()
    else:
        basis_card["options"][0] = ("Context window % (Recommended)", basis_card["options"][0][1], "context")
        basis_card["options"][1] = ("Saving threshold", basis_card["options"][1][1], "saving")
    auto_card = {"key": "auto_pct", "header": "Auto at %",
                 "question": "AUTO-SESSION THRESHOLD (a percent, not a size; used only when the basis is the context window): at what share of the window should a different session open automatically? Now: %s%%. (Other: type any percent.)" % format(ap, "g"),
                 "options": pct_opts(ap, (25.0, 20.0, 30.0, 50.0), "A new named session opens by itself at this fill, with the handover written.")}
    second = {"key": "threshold_scope", "header": "Keep it for",
              "question": "How long should that threshold last?",
              "options": [("Just this session (Recommended)", "Only this session; the saved defaults stay as they are.", "session"),
                          ("This project, all related sessions", "Every session in this project, including the ones this skill opens: `--scope project`.", "project"),
                          ("All Time", "Every project and session: `--scope alltime`.", "alltime")]}
    return [first, window_card, saving_card, basis_card, auto_card, second]


def is_go(root):
    """Make It Go for this task: its handoff/MODE says so, else the saved make_it_go preference."""
    if root:
        try:
            with open(os.path.join(root, "handoff", "MODE"), encoding="utf-8") as f:
                if f.read().strip().lower() in ("go", "skip"):
                    return True
        except OSError:
            pass
    return str(pref("make_it_go", root)).lower() == "true"


def start_action_card(level, d):
    """The question asked at every activation: what to do about a fresh session. Saved action is listed first and marked."""
    if level in ("suggest", "urgent"):
        c = card_json(CARDS[0])
        saved_act = saved("handover.action")
        if saved_act in ("open", "write"):
            c["options"].sort(key=lambda o: 0 if o["value"] == saved_act else 1)
            c["options"][0]["label"] = c["options"][0]["label"].replace(" (Recommended)", "") + " (your saved default, Recommended)"
        c["question"] = "A fresh session would save tokens now. " + d["why"].split(" Threshold:")[0] + " What do you want to do?"
        c["key"], c["header"] = "start_action", "Fresh session"
        dep = d.get("depth") or {}
        if dep.get("mode") == "manual":      # create_session is refused here: only "write the handover" is possible
            c["options"] = [o for o in c["options"] if o["value"] != "open"]
            c["question"] = depth_text(dep) + " " + c["question"]
            for o in c["options"]:
                if o["value"] == "write":
                    o["label"] = "Write the handover now; I will start the session (Recommended)"
                    o["description"] = "Writes the handover and gives you its name and prompt. Start the session yourself: it will have depth 0."
        elif dep.get("mode") == "fanout":
            c["question"] += " (" + depth_text(dep) + ")"
            for o in c["options"]:
                if o["value"] == "open":
                    o["description"] = "Opens the next session as an ORCHESTRATOR that opens every later session itself instead of chaining."
        return c
    ctx = d.get("context_now")
    return {"key": "start_action", "header": "Fresh session",
            "question": "Fresh-session check: %s. What do you want to do?" % (
                d["why"].split(" Threshold:")[0] if ctx is not None else d["why"]),
            "options": [
                {"label": "Continue here (Recommended)", "description": "Not worth switching now; the check runs again at the next activation.", "value": "no"},
                {"label": "Start a fresh session anyway", "description": "Write a handover and open a new named session now.", "value": "open"},
                {"label": "Change the saving threshold", "description": "Then I ask the threshold cards (this session, this project or All Time).", "value": "threshold"},
                {"label": "Stop asking at every start", "description": "Sets handover.always_card off; the check still prints one line and alerts you when it matters.", "value": "off_card"}]}


def cmd_start(a):
    """Run at every activation of the skill, even the first prompt: the check, and a card about starting a fresh session.
    Make It Go asks nothing: it names `handover.py auto`."""
    root = task_root(a)
    d = check(a)
    level = alert_level(d) if d.get("context_now") is not None else "none"
    sid = d.get("session")
    go = is_go(root)
    out = {"decision": d["decision"], "level": level, "mode": "go" if go else "interactive", "why": d["why"],
           "threshold": d.get("threshold")}
    off = pref("handover.suggest", root) == "off" or pref("handover.action", root) == "off"
    always = str(pref("handover.always_card", root)).lower() != "off"
    todo = "none"
    if go:
        todo = "auto" if d["decision"] == "SUGGEST" and d.get("auto_ready") and not off else "none"
        if todo == "auto" and (d.get("depth") or {}).get("mode") == "manual":
            todo = "manual"
            out["then"] = ("DEPTH LIMIT: " + depth_text(d["depth"]) + " Run `handover.py auto` to write the handover, then tell the user plainly, "
                           "before any other work, its name and that they must start it.")
        if todo == "auto":
            out["then"] = ("MAKE IT GO: ask nothing. Run `handover.py auto` now: it writes the handover with the saved answers and prints "
                           "the create_session call. Open the new session, tell the user its name, stop work here.")
    elif not off and (level in ("suggest", "urgent") or (always and d.get("context_now") is not None)):
        todo = "cards"
        cards = [start_action_card(level, d)]
        if level in ("suggest", "urgent"):
            cards += [card_json(c) for c in threshold_cards(sid)]
        out["cards"] = cards
        out["then"] = ("Ask these in AskUserQuestion calls of up to 4 cards each (never answer for the user). Then: open/write -> `handover.py cards` for "
                       "the format and location questions that are not saved, then `handover.py write`; threshold -> "
                       "`handover.py threshold --context-pct P --window N --auto-pct P --scope session|project|alltime`, then `handover.py start` again; "
                       "off_card -> `prefs.py set handover.always_card off --scope project|alltime` (ask which, as a card); "
                       "no -> carry on.")
    out["todo"] = todo
    if a.json:
        print(json.dumps(out, indent=1, default=str))
        return 0
    print("Fresh-session check: %s (%s). %s" % (d["decision"], level, d["why"]))
    if todo == "cards":
        print("ASK these cards now (one AskUserQuestion call; recommended first):")
        for c in out["cards"]:
            print("  - %s [%s]" % (c["question"], c["header"]))
            for o in c["options"]:
                lab, desc = (o["label"], o["description"]) if isinstance(o, dict) else (o[0], o[1])
                print("       * %s: %s" % (lab, desc))
    if "then" in out:
        print(out["then"])
    return 0


def cmd_auto(a):
    """Make It Go, any session (the orchestrator, a child, or one that runs sub-agents): when the saving is worth it, write the
    handover with saved answers and print the create_session call. Asks nothing."""
    root = task_root(a)
    d = check(a)
    level = alert_level(d) if d.get("context_now") is not None else "none"
    if pref("handover.suggest", root) == "off" or pref("handover.action", root) == "off":
        print("NO: fresh-session suggestions are turned off (handover.suggest or handover.action off).")
        return 0
    if (d["decision"] != "SUGGEST" or not d.get("auto_ready")) and not a.force:
        print("NO: %s" % d["why"])
        return 0
    a.auto = True
    a.format = a.where = a.keep = a.model = a.effort = a.task = a.numbers = None
    a.notes = a.notes or None
    a.ascii = False
    import io
    import contextlib
    buf = io.StringIO()
    a.json = True
    with contextlib.redirect_stdout(buf):
        rc = cmd_write(a)
    try:
        w = json.loads(buf.getvalue())
    except ValueError:
        print(buf.getvalue())
        return rc or 1
    dep = d.get("depth") or depth_info(a=a)
    if dep["mode"] == "manual":       # create_session is refused at the depth limit: no call, the user starts it
        if a.json_out:
            print(json.dumps({"handover": w["path"], "name": w["name"], "call": None, "manual": True, "depth": dep, "level": level}, indent=1))
            return 0
        print("DEPTH LIMIT: %s" % depth_text(dep))
        print("Handover written: %s" % w["path"])
        print("NEW SESSION NAME: %s" % w["name"])
        print("Tell the user now, before any other work: start a new session yourself, named exactly that, and paste this prompt:\n\n%s" % (w["prompt_embedded"] or w["prompt"]))
        print("Do NOT call create_session, set a reminder or schedule a task: the platform refuses all three at this depth.")
        return 0
    call = {"tool": "mcp__claude-code-remote__create_session",
            "arguments": {"title": w["name"], "prompt": w["prompt_embedded"] or w["prompt"], "model": w["model"], "effort": w["effort"],
                          "tags": ["token-budget-runner", "handover"]}}
    branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"], 10)[1].strip()
    if branch and branch != "HEAD":
        call["arguments"]["source_revision"] = branch
        call["arguments"]["outcome_branch"] = branch
        call["note"] = "Push the branch first so the new session's fresh clone has the work (unless it only needs the embedded prompt)."
    if a.json_out:
        print(json.dumps({"handover": w["path"], "name": w["name"], "call": call, "level": level}, indent=1))
        return 0
    print("%s: a fresh session is worth it (%s)." % (level.upper(), d["why"]))
    print("Handover written: %s" % w["path"])
    print("NEW SESSION NAME: %s" % w["name"])
    if dep["mode"] == "fanout":
        print("FAN OUT, do not chain: %s. %s" % (depth_text(dep), FANOUT_ACTION))
    print("Open it now, without asking:")
    print(json.dumps(call, indent=1))
    print("After create_session, run get_session on the new id and `handover.py verify-open --session-id ID --from-json -`; do not stop work here until it prints OPEN.")
    print("Then `mcp__claude-code-remote__get_session` to confirm the model, `handover.py link --session-id NEW --from-session-id THIS`, tell the user the "
          "name, and stop work in this session. Sub-agents cannot open sessions: a sub-agent that sees this returns the handover "
          "path and name in its reply, and its parent or the orchestrator opens the session with this call.")
# ------------------------------------------------------------------ preflight: before the first card or prompt

STALE_HOURS = 6.0       # a plan reading older than this is not used to decide anything
PLAN_WARN_DEFAULT = 75.0


def plan_windows(probe=False):
    """([window rows still open], read_at, age_hours) from the last plan reading; ([], None, None) when there is none."""
    try:
        import token_counter as tc
        if probe:
            try:
                tc.probe(tc.default_claude_dir())
            except SystemExit:
                pass
        lim = tc.read_limits(tc.default_claude_dir(), tc.default_codex_dir())["claude"]
    except Exception:
        return [], None, None
    if not lim:
        return [], None, None
    age = None
    try:
        t = datetime.datetime.fromisoformat(lim["read_at"])
        age = (datetime.datetime.now(t.tzinfo) - t).total_seconds() / 3600.0
    except (TypeError, ValueError, KeyError):
        pass
    rows = [w for w in lim.get("windows", []) if w.get("used_pct") is not None and not w.get("reset_passed")]
    return rows, lim.get("read_at"), age


def stop_pct():
    try:
        import tbr
        return float(tbr.standards()[0].get("stop_at_plan_pct") or 90)
    except Exception:
        return 90.0


FANOUT_ACTION = ("become an orchestrator: `orchestrate.py spawn-plan`, then open every remaining step yourself with `orchestrate.py session-call` "
                 "(children do one step each and open nothing, each recorded in handoff/sessions.json as a child of the orchestrator), so no session is "
                 "opened by a session that is itself near the limit. The best orchestrator is a session the USER started (depth 0): say so. "
                 "Heavy reading goes to subagents (the Agent tool): they are not sessions and add no depth; the lead stays small, agents read and "
                 "propose, each returns a file path plus at most 5 lines")


def preflight(a):
    """Decide before anything else: is this session the right place to start, or should work wait or move?"""
    root = task_root(a)
    if pref("handover.preflight") == "off":
        return {"decision": "OFF", "why": "Preflight is turned off (handover.preflight off).", "windows": []}
    rows, read_at, age = plan_windows(getattr(a, "probe", False))
    fresh_reading = bool(rows) and age is not None and age <= STALE_HOURS
    ctx = check(a)
    level = alert_level(ctx) if ctx.get("context_now") is not None else "none"
    stop = stop_pct()
    try:
        warn = float(pref("handover.plan_warn_pct") or PLAN_WARN_DEFAULT)
    except ValueError:
        warn = PLAN_WARN_DEFAULT
    worst = max(rows, key=lambda w: w["used_pct"]) if fresh_reading else None
    used = [("%s %g%%" % (w["window"], round(w["used_pct"], 1))) for w in rows] if fresh_reading else []
    dep = ctx.get("depth") or depth_info(a=a)
    d = {"windows": rows if fresh_reading else [], "read_at": read_at, "reading_age_hours": None if age is None else round(age, 1),
         "plan_warn_pct": warn, "plan_stop_pct": stop, "context": ctx.get("context_now"), "context_level": level, "depth": dep}
    if dep["mode"] == "manual":
        d["decision"] = "DEPTH_LIMIT"
        d["why"] = depth_text(dep) + " Nothing can be opened or scheduled from this session, so write the handover now and give the user its name and prompt."
        d["action"] = "handover.py write --auto --notes -   then tell the user to start the session themselves (it will have depth 0); do no other work first"
        return d
    if worst and worst["used_pct"] >= stop:
        d["decision"] = "WAIT_FOR_RESET"
        d["resets_at_local"] = worst.get("resets_at_local")
        d["why"] = ("MEASURED plan usage %s is at or above the stop line (%g%%). A new session shares the same plan limit, so it will not "
                    "help: write the handover and resume after the %s window resets (%s)." % (
                        ", ".join(used), stop, worst["window"], worst.get("resets_at_local") or "reset time unknown"))
        d["action"] = ("handover.py write --auto --notes -  then  tbr.py schedule --tool claude --at <reset time>")
    elif level in ("suggest", "urgent"):
        d["decision"] = "FRESH_NOW"
        d["why"] = "Context is large: " + ctx["why"] + (" Plan usage: %s." % ", ".join(used) if used else "")
        d["action"] = "handover.py write --auto --notes -  (new named session, then continue there)"
    elif worst and worst["used_pct"] >= warn:
        d["decision"] = "PLAN_TIGHT"
        d["why"] = ("MEASURED plan usage %s is at or above %g%%. Keep going, but route to cheaper model and effort where the "
                    "step allows, keep batches small, and re-check before every step (stop line %g%%)." % (", ".join(used), warn, stop))
        d["action"] = "continue; lean routing (defaults/routing.json); tbr.py gate before each step"
    elif not fresh_reading:
        d["decision"] = "NO_READING"
        d["why"] = ("No plan reading from the last %g hours%s, so plan usage is unknown. Context: %s. Get one with `handover.py preflight --probe` "
                    "(one small request) or the status line logger, or give a /usage figure to `units.py calibrate` (ask it as a card: `tbr.py cards reading`)." % (
                        STALE_HOURS, "" if read_at is None else " (last was %s)" % read_at,
                        "MEASURED %s tokens per request" % format(int(ctx["context_now"]), ",") if ctx.get("context_now") else "not measured"))
        d["action"] = "continue; when a decision needs a reading, ask for it as a card (`tbr.py cards reading`)"
    else:
        d["decision"] = "OK"
        d["why"] = "MEASURED plan usage %s, under %g%%; context %s tokens per request. Start here." % (
            ", ".join(used), warn, format(int(ctx["context_now"]), ",") if ctx.get("context_now") else "not yet measured")
        d["action"] = "continue here"
    if dep["mode"] != "chain":
        d["why"] += " " + depth_text(dep)
    if dep["mode"] == "fanout":
        d["action"] += "; FAN OUT, do not chain: " + FANOUT_ACTION
    return d


def cmd_preflight(a):
    d = preflight(a)
    if a.json:
        print(json.dumps(d, indent=1, default=str))
        return 0
    print("Preflight: %s. %s" % (d["decision"], d["why"]))
    dec = d["decision"]
    if dec == "DEPTH_LIMIT":
        print("Tell the user plainly, BEFORE any work: this session cannot open or schedule another one. Run: %s." % d["action"])
        return 0
    if d.get("depth", {}).get("mode") == "unknown":
        print("Depth: run `get_session` with no id, read its depth, and record it: `handover.py depth --set N` (a one-time step per session).")
    if dec in ("FRESH_NOW", "WAIT_FOR_RESET"):
        print("Make It Go (or a saved choice): do it now without asking: %s." % d["action"])
        print("Interactive: before the setup cards, ask ONE card: \"%s\" with options: %s (Recommended), Continue here anyway, Continue and "
              "do not ask again this session (`handover.py snooze`). Never answer for the user." % (
                  "Plan usage is high. Pause until the reset?" if dec == "WAIT_FOR_RESET" else "Start a fresh named session now?",
                  "Write the handover and resume after the reset" if dec == "WAIT_FOR_RESET" else "Write the handover and open a fresh session"))
    elif dec == "PLAN_TIGHT":
        print("Tell the user in one line, then carry on with the setup cards; in Make It Go lean routing is applied without asking.")
    return 0


def cards_to_ask(root=None):
    out = []
    for c in CARDS:
        if saved(c["pref"], root) in (None, "ask"):
            out.append(c)
    return out


def card_json(c):
    return dict(c, options=[{"label": o[0], "description": o[1], "value": o[2]} for o in c["options"]])


def cmd_cards(a):
    todo = cards_to_ask(task_root(a))
    if a.json:
        print(json.dumps({"ask": [card_json(c) for c in todo], "keep": card_json(KEEP) if todo else None}, indent=1))
        return 0
    if not todo:
        print("NONE: every handover answer is saved. Use `handover.py write` with the saved defaults.")
        return 0
    print("ASK these as cards (one AskUserQuestion call; the recommended option is first; never answer for the user):\n")
    for i, c in enumerate(todo, 1):
        print("%d. %s [%s]" % (i, c["question"], c["header"]))
        for o in c["options"]:
            print("     - %s: %s" % (o[0], o[1]))
    print("\nThen: %s" % KEEP["question"])
    for o in KEEP["options"]:
        print("     - %s: %s" % (o[0], o[1]))
    print("\nThen run: handover.py write --format F --where W [--keep project|alltime] (add --keep only when they chose to keep answers)")
    return 0


# ------------------------------------------------------------------ locations

def memory_dir(project):
    enc = re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(project))
    base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    return os.path.join(base, "projects", enc, "memory")


def resolve_where(where, root, cwd):
    project = prefs.project_dir(cwd)
    if where == "task":
        return os.path.join(root, "handoff", "handovers") if root else os.path.join(project, ".tbr", "handovers")
    if where == "project":
        return os.path.join(project, ".tbr", "handovers")
    if where == "alltime":
        return os.path.join(prefs.alltime_dir(), "handovers")
    if where == "memory":
        return memory_dir(project)
    return os.path.abspath(os.path.expanduser(where))


def ensure_private(folder):
    """A .tbr folder keeps its own .gitignore; elsewhere say when the folder could be committed."""
    os.makedirs(folder, exist_ok=True)
    parts = os.path.abspath(folder).split(os.sep)
    if ".tbr" in parts:
        tbr_dir = os.sep.join(parts[:parts.index(".tbr") + 1]) or os.sep
        gi = os.path.join(tbr_dir, ".gitignore")
        if not os.path.exists(gi):
            with open(gi, "w") as f:
                f.write("*\n")
        return None
    rc, _ = run(["git", "-C", folder, "rev-parse", "--is-inside-work-tree"], 10)
    if rc == 0:
        rc2, _ = run(["git", "-C", folder, "check-ignore", "-q", folder], 10)
        if rc2 != 0:
            return ("Note: %s is inside a git repository and is not ignored. The handover holds your request and "
                    "decisions: do not commit or push it unless you mean to." % folder)
    return None


def cmd_where(a):
    root, cwd = task_root(a), os.path.abspath(a.root or os.getcwd())
    rows = {k: resolve_where(k, root, cwd) for k in ("task", "project", "alltime", "memory")}
    sv = saved("handover.location", root or cwd)
    if a.json:
        print(json.dumps({"folders": rows, "saved_default": sv}, indent=1))
    else:
        for k, v in rows.items():
            print("%-8s %s" % (k, v))
        print("saved default: %s" % (sv or "none (asked each time)"))
    return 0


# ------------------------------------------------------------------ the handover

def slug(text, n=40):
    return re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower()[:n] or "task"


def make_name(project, n, task, model, effort, ascii_only=False, limit=80):
    sep, ell = (" - ", "...") if ascii_only else (" · ", "…")
    task = " ".join(str(task).split())
    tail = "%s%s/%s" % (sep, model, effort)

    def build(p, t):
        return "%s%sresume %s%s%s" % (p, sep, n, (sep + t) if t else "", tail)
    name = build(project, task)
    if len(name) > limit:
        room = limit - len(build(project, ""))
        task = (task[:max(room - len(sep) - len(ell), 0)].rstrip() + ell) if room > len(sep) + len(ell) + 3 else ""
        name = build(project, task)
    if len(name) > limit:
        room = limit - len(build("", task))
        project = project[:max(room - len(ell), 1)] + ell
        name = build(project, task)
    return name[:limit]


def next_model(root, a):
    """The model and effort the fresh session needs: the highest tier of the remaining steps, else sonnet/medium."""
    if a.model and a.effort:
        return a.model, a.effort
    model, effort, rank = "sonnet", "medium", 0
    if root:
        sys.path.insert(0, HERE)
        import orchestrate
        order = {"haiku": 1, "sonnet": 2, "opus": 3, "fable": 4}
        done = orchestrate.ledger_status(root)
        for r in orchestrate.plan_rows(root):
            if done.get(r["n"]) == "done":
                continue
            fam = next((k for k in order if k in str(r["model"]).lower()), None)
            if fam and order[fam] > rank:
                rank, model, effort = order[fam], str(r["model"]), str(r["effort"])
    return a.model or model, a.effort or effort


def handovers_log(root_or_dir):
    """The handovers log. It lives in <dir>/handovers/ beside a .gitignore of `*` (handover documents are never committed); an older log at
    <dir>/handovers.json is still read, and `write` moves it into the folder."""
    new = os.path.join(root_or_dir, "handovers", "handovers.json")
    old = os.path.join(root_or_dir, "handovers.json")
    return old if (not os.path.exists(new) and os.path.exists(old)) else new


def protect_handovers_dir(path):
    """Make the folder of a log path exist with its own .gitignore of `*` (the way .tbr/ protects itself)."""
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    gi = os.path.join(d, ".gitignore")
    if os.path.basename(d) == "handovers" and not os.path.exists(gi):
        with open(gi, "w") as f:
            f.write("*\n")


def migrate_log(path):
    """If path is an old-style <dir>/handovers.json, return the new path in <dir>/handovers/ and move the old file there."""
    if os.path.basename(os.path.dirname(path)) == "handovers":
        return path
    new = os.path.join(os.path.dirname(path), "handovers", "handovers.json")
    protect_handovers_dir(new)
    if os.path.exists(path) and not os.path.exists(new):
        os.replace(path, new)
    return new


def load_log(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def build_document(root, a, name, model, effort, numbers, task):
    notes = ""
    if a.notes:
        notes = sys.stdin.read().strip() if a.notes == "-" else read(a.notes)
    parts = ["# Handover: %s" % task,
             "Written %s for the session named: %s" % (datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), name),
             "Run the next session as %s / %s." % (model, effort)]
    if numbers:
        parts += ["", "## Why a fresh session", numbers]
    if root:
        parts += ["", "## Original request (verbatim)", read(os.path.join(root, "handoff", "context", "request.md")) or "(none saved)"]
        dec = read(os.path.join(root, "handoff", "context", "decisions.md"))
        if dec:
            parts += ["", "## Decisions (verbatim)", dec]
        rc, out = run([sys.executable, TBR, "--root", root, "status"], 90)
        parts += ["", "## State (from `tbr.py status`: plan against ledger, checkpoint, next step)", "```", out.strip(), "```"]
        hf = read(os.path.join(root, "handoff", "HANDOFF.md"))
        if hf:
            parts += ["", "## Earlier HANDOFF.md", hf]
    parts += ["", "## Notes from the previous session (done, in progress, next action, open questions, things to avoid)",
              notes or "(none given. Read the state above and continue from its next step.)"]
    return "\n".join(parts) + "\n"


def resume_prompt(root, path, name):
    status = ("then run `python3 %s --root %s status` and follow it. " % (TBR, root)) if root else ""
    return ("You are the fresh session '%s', started to save tokens. Say that name to the user first. Read the handover at %s, %s"
            "Do not redo finished work. Continue from the Next action, keep the same budget and mode, and "
            "label every figure MEASURED or ESTIMATED." % (name, path, status))


def render(fmt, task, body, name):
    stamp = datetime.date.today().isoformat()
    if fmt == "memory":
        return ("---\nname: Handover %s\ndescription: Fresh-session handover for %s (%s): request, decisions, state and next action\ntype: project\n---\n\n%s"
                % (stamp, task, name, body))
    if fmt == "artifact":
        esc = html.escape(body)
        return ("<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\"><title>Handover: %s</title>\n"
                "<style>body{font:15px/1.5 system-ui,sans-serif;max-width:860px;margin:2rem auto;padding:0 1rem;color:#1a1a1a}"
                "pre{white-space:pre-wrap;background:#f6f6f6;padding:1rem;border-radius:6px}@media(prefers-color-scheme:dark){"
                "body{background:#161616;color:#eee}pre{background:#222}}</style></head><body>\n<h1>Handover: %s</h1>\n<pre>%s</pre>\n</body></html>\n"
                % (html.escape(task), html.escape(task), esc))
    return body


def cmd_write(a):
    root, cwd = task_root(a), os.path.abspath(a.root or os.getcwd())
    fmt = a.format or saved("handover.format", root or cwd)
    where = a.where or saved("handover.location", root or cwd)
    if a.auto:                      # Make It Go: saved answers, else the built-in ones; no cards
        fmt = fmt if fmt not in (None, "ask") else "document"
        where = where if where not in (None, "ask") else "task"
    if fmt in (None, "ask") or where in (None, "ask"):
        die("The format and the location are not chosen yet: ask the cards (`handover.py cards`) or pass --format and --where.")
    if fmt not in ("document", "memory", "artifact"):
        die("Unknown format %r (document, memory or artifact)." % fmt)
    if fmt == "memory" and a.where is None and where != "memory":
        where = "memory"
    project = os.path.basename(prefs.project_dir(cwd).rstrip("/\\")) or "project"
    folder = resolve_where(where, root, cwd)
    warn = ensure_private(folder)
    log_path = handovers_log(os.path.join(root, "handoff")) if root else handovers_log(os.path.join(prefs.project_dir(cwd), ".tbr"))
    log_path = migrate_log(log_path)
    protect_handovers_dir(log_path)
    log = load_log(log_path)
    n = len(log) + 1
    model, effort = next_model(root, a)
    numbers = ""
    if a.numbers:
        numbers = a.numbers
    else:
        c = check(argparse.Namespace(root=a.root, turns=None))
        numbers = c.get("why", "")
    if a.task:
        task_hint = a.task
    elif root:
        task_hint = (read(os.path.join(root, "handoff", "ROOT")).splitlines() + ["", ""])[1]
    else:
        task_hint = project
    name = make_name(project, n, task_hint or project, model, effort, a.ascii)
    body = build_document(root, a, name, model, effort, numbers, task_hint or project)
    task = task_hint or project
    ext = {"document": "md", "memory": "md", "artifact": "html"}[fmt]
    fname = ("handover_%s_%d.%s" % (slug(task), n, ext)) if fmt == "memory" else ("%s-%s-%d.%s" % (datetime.date.today().isoformat(), slug(task), n, ext))
    path = os.path.join(folder, fname)
    with open(path, "w", encoding="utf-8") as f:
        f.write(render(fmt, task, body, name))
    index = None
    if fmt == "memory":
        index = os.path.join(folder, "MEMORY.md")
        line = "- [Handover %s %d](%s) — fresh-session handover for %s\n" % (datetime.date.today().isoformat(), n, fname, task)
        with open(index, "a", encoding="utf-8") as f:
            f.write(line)
    prompt = resume_prompt(root, path, name)
    dep = depth_info(a=a)
    depth_tail = ""
    if dep["depth"] is not None and dep["mode"] != "manual":
        depth_tail = (" Your session depth is %d of %d: record it with `python3 %s depth --set %d`. The platform refuses create_session, scheduled "
                      "tasks and reminders at depth %d, and archiving old sessions does not lower it." % (
                          dep["depth"] + 1, dep["limit"], os.path.join(HERE, "handover.py"), dep["depth"] + 1, dep["limit"]))
    else:
        depth_tail = (" Read your session depth with `get_session` (no id) and record it: `python3 %s depth --set N`. The platform refuses "
                      "create_session, scheduled tasks and reminders at depth %d." % (os.path.join(HERE, "handover.py"), dep["limit"]))
    if dep["mode"] == "fanout":
        depth_tail += (" ORCHESTRATOR: the chain is within two levels of the depth limit, so do not hand over to another chained session. Instead %s." % FANOUT_ACTION)
    prompt += depth_tail
    embedded = ("You are the fresh session '%s', started to save tokens. Say that name to the user first. The handover is below "
                "(its file may not exist on this machine). Do not redo finished work; continue from the Next action; keep the same "
                "budget and mode.\n\n%s" % (name, body + "\n\n" + depth_tail.strip())) if len(body) <= 24000 else None
    entry = {"n": n, "name": name, "path": path, "format": fmt, "model": model, "effort": effort,
             "time": datetime.datetime.now().isoformat(timespec="seconds"), "session_id": None}
    old_id = getattr(a, "from_session_id", None)
    restore = (" First restore the saved setup, because this container starts empty: `%s`." % restore_line(root))
    prompt += restore
    if embedded:
        embedded += "\n\n" + restore.strip()
    if not old_id and effective_archive(root) == "on":
        print("WARNING: auto-archive is on but --from-session-id was not given, so the prompt cannot name the old chat to archive. "
              "Re-run with `--from-session-id <this session's id>` (get_session with no id).", file=sys.stderr)
    if old_id:
        entry["from_session_id"] = old_id
        tail = (" The chat you replace is session %s. Once you are running, run `python3 %s cleanup --auto --old-session %s`; it archives that "
                "old chat only if the user turned on auto-archive in setup. If `handover.py cleanup` is not a command on this machine, it has an older "
                "copy of the skill: tell the user to upload the latest download." % (old_id, os.path.join(HERE, "handover.py"), old_id))
        prompt += tail
        if embedded:
            embedded += "\n\n" + tail.strip()
    log.append(entry)
    with open(log_path, "w", encoding="utf-8") as f:
        json.dump(log, f, indent=2)
        f.write("\n")
    if a.keep:
        sc = prefs.normalize_scope(a.keep)
        for k, v in (("handover.format", fmt), ("handover.location", where)):
            prefs.set_(k, v, sc, cwd)
    out = {"name": name, "path": path, "format": fmt, "where": where, "model": model, "effort": effort,
           "prompt": prompt, "prompt_embedded": embedded, "warning": warn, "memory_index": index, "depth": dep, "can_open": dep["mode"] != "manual",
           "kept": a.keep or None,
           "open": {"title": name, "model": model, "effort": effort, "prompt": prompt},
           "terminal": "claude --model %s --effort %s \"<prompt>\"" % (model, effort)}
    if a.json:
        print(json.dumps(out, indent=1))
        return 0
    print("NEW SESSION NAME: %s" % name)
    print("Handover saved (%s): %s" % (fmt, path))
    if index:
        print("Memory index updated: %s" % index)
    if warn:
        print(warn)
    if a.keep:
        print("Format and location kept for %s (change with `prefs.py set handover.format|handover.location VALUE`)." %
              ("All Time" if prefs.normalize_scope(a.keep) == "alltime" else "this project"))
    if dep["mode"] == "manual":
        print("\nDEPTH LIMIT: %s Do not call create_session or schedule anything." % depth_text(dep))
    elif dep["mode"] == "fanout":
        print("\n%s Then: %s." % (depth_text(dep), FANOUT_ACTION))
    print("\nTell the user the name above. To open it:" if dep["mode"] != "manual" else "\nTell the user the name above and that they must start the session themselves (a session they start has depth 0):")
    print("  - Claude Code on the web or the desktop app with session tools: create_session with title = the name, model %s, effort %s, prompt below." % (model, effort))
    print("    A new cloud session starts from a fresh clone, so the file is not there unless it is pushed: use the embedded prompt (--json: prompt_embedded).")
    print("  - Terminal: `claude --model %s --effort %s \"<prompt>\"` in the project folder; the file is on this machine." % (model, effort))
    print("  - Any app: open a new chat or session named as above, pick the model and effort, paste the prompt.")
    print("After it is open: `handover.py link --session-id ID`. " + "After create_session, run get_session on the new id and `handover.py verify-open --session-id ID --from-json -`; do not stop work here until it prints OPEN.")
    print("\nPrompt:\n" + prompt)
    return 0


def cmd_depth(a):
    """Show or record how deep this session is. `--set N` records what get_session reported (MEASURED); `--limit N` changes the platform limit
    this skill assumes (default 8, saved as handover.depth_limit)."""
    sid = a.session_id or current_session_id()
    if a.limit is not None:
        if a.limit < 1:
            die("--limit must be 1 or more.")
        prefs.set_("handover.depth_limit", int(a.limit), a.scope, os.getcwd())
    if a.trigger_result:
        prefs.set_("handover.trigger_fresh", a.trigger_result, "alltime", os.getcwd())
        print("Recorded: a scheduled task that starts a fresh session %s here (handover.trigger_fresh, All Time)." % a.trigger_result)
    if a.from_json:
        try:
            with open(a.from_json, encoding="utf-8") if a.from_json != "-" else sys.stdin as f:
                obj = json.load(f)
        except (OSError, ValueError) as e:
            die("Could not read the get_session result (%s)." % e)
        found = depth_from_json(obj, sid)
        lim = limit_from_json(obj)
        if lim is not None:
            save_limit(lim, sid, True)
            print("Platform depth limit %d read from get_session (MEASURED); saved as handover.depth_limit." % lim)
        if found is None:
            print("No depth field and no parent chain in that result: depth stays unknown. If it has parent_session_id, pass list_sessions "
                  "rows too (a list), or run `handover.py depth --set N` once you know it.")
        else:
            a.set = found
    if a.refused:
        # create_session was refused at the depth this session is at: the platform's limit is lower than assumed, so learn it
        cur = depth_info(sid, a)
        at = a.set if a.set is not None else cur["depth"]
        if at is None:
            die("Say the depth that was refused: `handover.py depth --refused --set N` (N is this session's depth).")
        save_limit(at, sid, False)
        st = load_alert_state()
        st.setdefault("_depth", {}).setdefault(sid or "", {}).update({"depth": int(at), "time": datetime.datetime.now().isoformat(timespec="seconds"), "refused": True})
        save_alert_state(st)
        print("Learned: the platform refused a new session at depth %d, so the limit is now %d (saved as handover.depth_limit, All Time). "
              "From here this skill treats depth %d as the limit." % (at, at, at))
        a.set = None
    if a.set is not None:
        if a.set < 0:
            die("--set must be 0 or more (a session you start yourself is 0).")
        if not sid:
            die("No session id found here; pass --session-id.")
        st = load_alert_state()
        st.setdefault("_depth", {}).setdefault(sid, {}).update({"depth": int(a.set), "time": datetime.datetime.now().isoformat(timespec="seconds")})
        save_alert_state(st)
    info = depth_info(sid, a)
    if a.json:
        print(json.dumps(info, indent=1))
        return 0
    print(depth_text(info))
    if info["mode"] == "fanout":
        print("FAN OUT: " + FANOUT_ACTION + ".")
    if info["mode"] == "manual":
        print("No automatic way past this depth: start the next session yourself; the handover is a file, so it resumes at depth 0.")
    return 0


def cmd_link(a):
    root, cwd = task_root(a), os.path.abspath(a.root or os.getcwd())
    path = handovers_log(os.path.join(root, "handoff")) if root else handovers_log(os.path.join(prefs.project_dir(cwd), ".tbr"))
    log = load_log(path)
    if not log:
        die("No handover has been written here yet.")
    if not a.session_id and not a.from_session_id:
        die("Give --session-id (the new session) and/or --from-session-id (the session you are leaving).")
    if a.session_id:
        if log[-1].get("session_id") and log[-1].get("session_id") != a.session_id and log[-1].get("opened_status") == "NOT_OPEN":
            log[-1].setdefault("failed_ids", []).append(log[-1]["session_id"])     # a retry: remember the one that never opened
        if log[-1].get("session_id") != a.session_id:
            for k in ("opened_status", "opened_checked_at", "opened_why"):
                log[-1].pop(k, None)
        log[-1]["session_id"] = a.session_id
    if a.from_session_id:
        log[-1]["from_session_id"] = a.from_session_id
    with open(path, "w", encoding="utf-8") as f:
        json.dump(log, f, indent=2)
        f.write("\n")
    print("Linked %s to %s." % (" and ".join(x for x in ("new session " + a.session_id if a.session_id else "",
                                                          "old session " + a.from_session_id if a.from_session_id else "") if x),
                                log[-1]["name"]))
    return 0


# ------------------------------------------------------------------ track sessions and check that they open

OPEN_STATES = ("running", "idle", "completed", "active", "working", "review_ready", "done", "archived")
NOT_OPEN_STATES = ("pending", "failed", "error", "errored", "starting", "queued", "provisioning", "creating", "cancelled", "canceled")
STALE_MIN = 30.0


def session_status(obj):
    """(status, bucket) of one get_session / list_sessions row, whatever the field names. Lower case, '' when absent."""
    obj = unwrap_ccr(obj)
    if not isinstance(obj, dict):
        return "", ""
    st = obj.get("session_status") or obj.get("status") or ""
    bucket = obj.get("status_bucket") or ""
    return strip_status(st), strip_status(bucket)


def judge_open(obj):
    """OPEN, NOT_OPEN or UNKNOWN for a get_session result of a session that was just created. A session that is running, idle or completed
    with no error is open; pending, failed (also status_bucket failed) or an empty / error result is not."""
    obj = unwrap_ccr(obj)
    if not isinstance(obj, dict) or not obj or obj.get("error"):
        return "NOT_OPEN", "no session came back from get_session"
    st, bucket = session_status(obj)
    if bucket == "failed" or st in NOT_OPEN_STATES:
        return "NOT_OPEN", "status %s%s" % (st or "?", " / " + bucket if bucket else "")
    if st in OPEN_STATES or bucket in ("working", "blocked", "review_ready", "completed"):
        return "OPEN", "status %s%s" % (st or "?", " / " + bucket if bucket else "")
    return "UNKNOWN", "status %r is not one this skill knows: treat as not yet open, check again once" % st


def tracked_records(a):
    """Every tracked session as a dict with where it lives: the handovers log entries and the orchestrator's handoff/sessions.json.
    Each is (kind, container_list, index, path, record)."""
    out = []
    for p in log_paths(a):
        lst = load_log(p)
        for i, e in enumerate(lst):
            out.append(("handover", p, i, e))
    root = task_root(a)
    if root:
        sp = os.path.join(root, "handoff", "sessions.json")
        lst = load_log(sp)
        for i, e in enumerate(lst):
            out.append(("child", sp, i, e))
    return out


def save_list(path, lst):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(lst, f, indent=2)
        f.write("\n")


def ladder(failures, dep):
    """What to do after a session did not open, by how many tries have failed and where in the depth we are."""
    mode = dep.get("mode")
    if mode == "manual":
        return ("AT THE DEPTH LIMIT: do not retry create_session. Write the handover (`handover.py write --auto --notes -`) and tell the user "
                "plainly, before any other work, to start the session themselves with that name and prompt (a session they start has depth 0).")
    if failures <= 1:
        return ("RETRY ONCE: call create_session again with the same title and prompt, then `get_session` on the new id and "
                "`handover.py verify-open --session-id NEW --from-json -` again. Link the new id with `handover.py link --session-id NEW`.")
    return ("TWO FAILURES: stop retrying. Fall back: (1) FAN OUT: %s; if that fails too, (2) write the handover and tell the user plainly, "
            "before any other work, to start the session themselves (depth 0). Do the work in this session meanwhile, do not stop." % FANOUT_ACTION)


def cmd_verify_open(a):
    """Read the get_session result of a NEW session (--from-json) and say OPEN or NOT_OPEN; record it; print the fallback ladder when it did not open."""
    obj = None
    if a.missing:
        obj = {}
    else:
        try:
            with open(a.from_json, encoding="utf-8") if a.from_json not in (None, "-") else sys.stdin as f:
                raw = f.read()
            obj = json.loads(raw) if raw.strip() else {}
        except (OSError, ValueError) as e:
            obj = {"error": str(e)}
    verdict, why = judge_open(obj)
    if verdict == "UNKNOWN":
        verdict_rec = "UNKNOWN"
    else:
        verdict_rec = verdict
    now = datetime.datetime.now().isoformat(timespec="seconds")
    sid = a.session_id
    recs = [r for r in tracked_records(a) if r[3].get("session_id") == sid or r[3].get("id") == sid]
    failures = 0
    for kind, path, i, e in recs:
        lst = load_log(path)
        rec = lst[i]
        rec["opened_status"], rec["opened_checked_at"], rec["opened_why"] = verdict_rec, now, why
        if verdict_rec == "NOT_OPEN":
            rec["open_failures"] = int(rec.get("open_failures", 0)) + 1
        failures = max(failures, len(rec.get("failed_ids", [])) + (1 if verdict_rec == "NOT_OPEN" else 0))
        if kind == "child":
            rec["status"] = "opened" if verdict_rec == "OPEN" else rec.get("status", "planned")
        save_list(path, lst)
    if a.json:
        print(json.dumps({"session_id": sid, "result": verdict, "why": why, "recorded": len(recs)}, indent=1))
        return 0 if verdict == "OPEN" else 6
    if verdict == "OPEN":
        print("OPEN: session %s is up (%s)%s." % (sid, why, "" if recs else "; not in the handovers log yet, run `handover.py link --session-id %s` first" % sid))
        print("Now it is safe to stop work here; archive the old chat only after a card and the user's yes (`handover.py cleanup`).")
        return 0
    dep = depth_info(a=a)
    print("%s: session %s did not open (%s). Do NOT stop work here." % (verdict, sid, why))
    print(ladder(failures if failures else 1, dep))
    return 6


def row_time(r):
    for k in ("updated_at", "last_event_at", "last_activity_at", "created_at"):
        t = _parse_time(r.get(k))
        if t:
            return t
    return None


def cmd_track(a):
    """Every session this project opened (handovers and orchestrator children), what was recorded for it, and with list_sessions rows what it is now."""
    rows = {}
    if a.from_json:
        try:
            with open(a.from_json, encoding="utf-8") if a.from_json != "-" else sys.stdin as f:
                data = json.load(f)
            rows = {str(r.get("session_id") or r.get("id")): r for r in session_rows(data) if r.get("session_id") or r.get("id")}
        except (OSError, ValueError) as e:
            die("Could not read the list_sessions rows (%s)." % e)
    now = datetime.datetime.now(datetime.timezone.utc)
    items, flags = [], 0
    for kind, path, i, e in tracked_records(a):
        sid = e.get("session_id")
        if not sid:
            if kind == "handover" and not e.get("session_id"):
                items.append({"name": e.get("name"), "session_id": None, "kind": kind, "recorded": "never opened", "flags": ["NOT_OPENED"]})
            continue
        row = rows.get(str(sid))
        cur = session_status(row)[0] if row else ""
        rec = e.get("opened_status") or "unchecked"
        fl = []
        if rec == "NOT_OPEN" or cur in NOT_OPEN_STATES or (row and session_status(row)[1] == "failed"):
            fl.append("NOT_OPEN")
        if row:
            t = row_time(row)
            if t is not None:
                tt = t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)
                if (now - tt).total_seconds() / 60.0 > a.stale_min and cur not in ("completed", "archived"):
                    fl.append("STALE (no activity for %d min)" % ((now - tt).total_seconds() / 60.0))
            if row.get("foreground_active") or session_status(row)[1] == "working":
                fl.append("RUNNING (agents or tasks active: do not archive)")
        elif rows:
            fl.append("NOT_IN_LIST")
        items.append({"name": e.get("name"), "session_id": sid, "kind": kind, "recorded": rec, "current": cur or None, "flags": fl})
    bad = [it for it in items if any(f.startswith("NOT_OPEN") or f == "NOT_OPENED" for f in it["flags"])]
    if a.brief:
        bad = [it for it in bad if it["session_id"]]       # a handover not opened yet is not a failure; one that was opened and is not up is
        if bad:
            print("SESSION NOT OPEN: %s. Run `handover.py track` (with list_sessions rows via --from-json -) and follow its fallback ladder." %
                  "; ".join("%s (%s)" % (b["name"], b["session_id"]) for b in bad[:3]))
        return 0
    if a.json:
        print(json.dumps(items, indent=1))
        return 0
    if not items:
        print("No handover or child session has been recorded here yet.")
        return 0
    for it in items:
        print("%s | %s | recorded %s%s%s" % (it["name"], it["session_id"] or "-", it["recorded"],
                                            " | now %s" % it["current"] if it.get("current") else "",
                                            " | " + "; ".join(it["flags"]) if it["flags"] else ""))
    if bad:
        print("\n%d session(s) not open. After each: `get_session` on it, `handover.py verify-open --session-id ID --from-json -`; the ladder is retry once, "
              "then fan out, then tell the user to start it (depth 0)." % len(bad))
    return 0


# ------------------------------------------------------------------ clutter: archive old chats after a handover

def log_paths(a):
    root, cwd = task_root(a), os.path.abspath(a.root or os.getcwd())
    paths = []
    if root:
        paths.append(handovers_log(os.path.join(root, "handoff")))
    paths.append(handovers_log(os.path.join(prefs.project_dir(cwd), ".tbr")))
    return [p for i, p in enumerate(paths) if p not in paths[:i] and os.path.exists(p)]


def cleanup_candidates(a):
    """Handovers that were opened in a new session and whose old session is known and not yet archived."""
    out = []
    for p in log_paths(a):
        for e in load_log(p):
            if e.get("session_id") and e.get("from_session_id") and not e.get("archived"):
                out.append(dict(e, log=p))
    return out


def cleanup_cards(cands, hours):
    names = "; ".join("%s (old chat %s)" % (c["name"], c["from_session_id"][-8:]) for c in cands[:4])
    return [
        {"key": "cleanup", "header": "Old chats", "question": "%d old chat(s) already have a finished handover and a new session: %s%s. Archive them to cut clutter? (Archiving hides a chat from the active list; it can be unarchived. Deleting a chat is not something this skill can do: use the app for that.)" % (
            len(cands), names, " and more" if len(cands) > 4 else ""),
         "options": [
             {"label": "Archive all of them (Recommended)", "description": "Only chats idle for at least %g hours with no agent, subagent, task, child session or background job running, and never this session; each is checked first." % hours, "value": "all"},
             {"label": "Let me pick which", "description": "I list each old chat as a multi-select card.", "value": "pick"},
             {"label": "Not now", "description": "Ask again at the next load.", "value": "no"},
             {"label": "Never ask about this", "description": "Sets handover.cleanup off (prefs.py set handover.cleanup on brings it back).", "value": "off"}]},
        {"key": "cleanup_files", "header": "Handover files", "question": "Also delete the handover files of the chats you archive?",
         "options": [
             {"label": "Keep the files (Recommended)", "description": "The new session may still read them; they are small.", "value": "keep"},
             {"label": "Delete those files", "description": "Removes only the handover files listed in the log for archived chats.", "value": "delete"}]}]


BUSY_STATUS = ("running", "working", "blocked", "pending", "starting", "queued")
BUSY_KEYS = ("background_tasks", "running_tasks", "pending_tasks", "active_tasks", "active_agents", "running_agents", "subagents", "agents",
             "scheduled_tasks", "pending_wakeups")


def _parse_time(v):
    try:
        t = datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        return None


SUPERSEDED_IDLE_MIN = 60.0     # a blocked or disconnected chat must be quiet this long before it counts as idle
TIME_KEYS = ("updated_at", "last_activity_at", "last_event_at", "last_message_at", "modified_at")


def last_active(r):
    """The latest activity time a session row or get_session result gives, under any of the names the tools use."""
    best = None
    for k in TIME_KEYS:
        for src in (r, r.get("external_metadata") or {}):
            v = src.get(k) if isinstance(src, dict) else None
            t = _parse_time(v) if v else None
            if t and (best is None or t > best[0]):
                best = (t, v)
    return best[1] if best else None


def archive_safe(data, idle_min=10.0, now=None, accept_unpushed=False):
    """(safe, reason): may this chat be archived? Only when nothing is still running in it or under it: the session itself is idle
    (not working, not blocked, no foreground work), it has no task, agent, subagent or background job running, none of its child
    sessions is working, its last turn finished with no tool call left unanswered, and it has been quiet for idle_min minutes.
    data = {"session": get_session result, "children": [session rows whose parent is it], "events": [list_events data],
    "this_session": id of the session asking}. Anything unknown or missing counts as NOT idle."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    s = norm_row(data.get("session") or {})
    sid = s.get("id") or s.get("session_id") or ""
    if not s:
        return False, "no get_session result for it, so it cannot be confirmed idle"
    if data.get("this_session") and data["this_session"] in (sid, s.get("session_id"), s.get("id")):
        return False, "it is the session doing the archiving"
    status = s.get("status") or ""
    bucket = s.get("status_bucket") or ""
    superseded = bool(data.get("superseded"))     # a newer session took over its work from a handover
    t0 = _parse_time(last_active(s))
    quiet0 = None if t0 is None else (now - t0).total_seconds() / 60.0
    long_idle = quiet0 is not None and quiet0 >= max(idle_min, SUPERSEDED_IDLE_MIN)
    blocked = status == "blocked" or bucket == "blocked"
    if blocked and superseded and long_idle:
        pass        # it waits on a prompt nobody will answer: the newer session carries the work, so archiving loses nothing
    elif status in BUSY_STATUS or bucket in ("working", "blocked"):
        return False, "it is still working (status %s, bucket %s)%s" % (
            status or "?", bucket or "?", " (blocked chats are archived once superseded and idle %g minutes)" % SUPERSEDED_IDLE_MIN if blocked else "")
    if s.get("connection_status") == "disconnected" and not long_idle:
        return False, ("it disconnected %s ago, too recently to tell an idle worker that was reclaimed from one lost mid-turn"
                       % ("an unknown time" if quiet0 is None else "%.0f minute(s)" % quiet0))
    if s.get("foreground_active") or (s.get("external_metadata") or {}).get("foreground_active"):
        return False, "a foreground task is still active in it"
    for k in BUSY_KEYS:
        for src in (s, s.get("external_metadata") or {}, s.get("post_turn_summary") or {}):
            v = src.get(k) if isinstance(src, dict) else None
            if v not in (None, False, 0, [], {}, ""):
                return False, "it still has %s running (%s)" % (k.replace("_", " "), str(v)[:60])
    pts = s.get("post_turn_summary") or {}
    if isinstance(pts, dict) and pts.get("needs_action") and not (superseded and long_idle):
        return False, "it is waiting on something (needs_action)"
    me = data.get("this_session")
    for c in session_rows(data.get("children") or []):
        if me and me in (c.get("id"), c.get("session_id")):
            continue      # the session asking is the handover's successor, opened from this chat: its own work does not keep the old chat busy
        cs, cb = c.get("status") or "", c.get("status_bucket") or ""
        if cs in BUSY_STATUS or cb in ("working", "blocked") or c.get("foreground_active"):
            return False, "its child session %s is still working" % str(c.get("id") or c.get("session_id") or "?")[-8:]
    events = data.get("events") or []
    opened, closed = set(), set()
    for e in events:
        d = e.get("data", e) if isinstance(e, dict) else {}
        msg = (d.get("message") or {}) if isinstance(d, dict) else {}
        content = msg.get("content") if isinstance(msg, dict) else None
        for b in content if isinstance(content, list) else []:
            if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("id"):
                opened.add(b["id"])
            elif isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id"):
                closed.add(b["tool_use_id"])
    if opened - closed and not (blocked and superseded and long_idle):
        return False, "%d tool call(s), such as an agent or task, have not returned yet" % len(opened - closed)
    meta = s.get("external_metadata") if isinstance(s.get("external_metadata"), dict) else {}
    unpushed = bool(meta.get("unpushed_work") or s.get("unpushed_work"))
    unpushed_note = ""
    if unpushed:
        if superseded and accept_unpushed:
            unpushed_note = "; it has unpushed work (external_metadata.unpushed_work), archived anyway because it is superseded and --accept-unpushed was given"
        else:
            return False, ("it has unpushed work (external_metadata.unpushed_work is true): archiving could lose it. Push it first; only a "
                           "superseded chat whose unpushed work the user accepts losing may go, with \"superseded\": true and --accept-unpushed")
    t = _parse_time(last_active(s))
    if t is None:
        return False, "no updated_at, so it cannot be confirmed idle"
    quiet = (now - t).total_seconds() / 60.0
    if quiet < idle_min:
        return False, "it was active %.0f minute(s) ago; wait until it has been idle %g minutes" % (quiet, idle_min)
    note = ""
    if blocked:
        note = "; it was blocked on a prompt, but a newer session superseded it"
    elif s.get("connection_status") == "disconnected":
        note = "; its worker was disconnected after going idle"
    return True, "idle for %.0f minutes, nothing running in it or under it%s%s" % (quiet, note, unpushed_note)


def related_sessions(rows, this_id, repo=None):
    """Sessions related to this one, from list_sessions rows: its parent and ancestors, its children and their children,
    its siblings (same parent), and sessions on the same repository. [(row, relation)], this session and archived ones left out."""
    by_id = {}
    rows = session_rows(rows)
    for r in rows:
        rid = r.get("id") or r.get("session_id")
        if rid:
            by_id[rid] = r
    par = lambda r: r.get("parent_session_id") or (r.get("external_metadata") or {}).get("parent_session_id")
    me = by_id.get(this_id) or {}
    rel = {}
    p, seen = par(me), set()
    while p and p not in seen:            # ancestors
        seen.add(p)
        rel.setdefault(p, "parent" if p == par(me) else "ancestor")
        p = par(by_id.get(p) or {})
    frontier = [this_id]
    while frontier:                      # descendants
        nxt = []
        for rid, r in by_id.items():
            if par(r) in frontier and rid not in rel and rid != this_id:
                rel[rid] = "child" if par(r) == this_id else "descendant"
                nxt.append(rid)
        frontier = nxt
    if par(me):                          # siblings
        for rid, r in by_id.items():
            if par(r) == par(me) and rid != this_id:
                rel.setdefault(rid, "sibling")
    if repo:
        rl = repo.lower()
        for rid, r in by_id.items():
            blob = json.dumps({k: r.get(k) for k in ("sources", "repo", "repository", "repos", "session_context", "environment")}).lower()
            if rid != this_id and rl in blob:
                rel.setdefault(rid, "same repository")
    out = []
    for rid, how in rel.items():
        r = by_id.get(rid)
        if not r or rid == this_id or r.get("archived") or str(r.get("status") or "").lower() == "archived":
            continue
        out.append((r, how))
    return out


def related_idle(rows, this_id, repo, idle_min, now=None):
    """(archivable, skipped): related sessions quiet for idle_min minutes and not busy by their list_sessions row. Each one still
    goes through --safe-check (get_session, children, events) before it is archived."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    ok, skip = [], []
    for r, how in related_sessions(rows, this_id, repo):
        rid = r.get("id") or r.get("session_id")
        st, bk = strip_status(r.get("status")), strip_status(r.get("status_bucket"))
        t = _parse_time(last_active(r))
        quiet = None if t is None else (now - t).total_seconds() / 60.0
        sup = how in ("parent", "ancestor")           # the chain this session continues: their work moved here
        item = {"id": rid, "title": r.get("title") or "", "relation": how, "idle_minutes": None if quiet is None else round(quiet),
                "superseded": sup}
        blocked = st == "blocked" or bk == "blocked"
        if blocked and sup and quiet is not None and quiet >= max(idle_min, SUPERSEDED_IDLE_MIN):
            ok.append(dict(item, note="blocked, but superseded by this session"))
        elif st in BUSY_STATUS or bk in ("working", "blocked") or r.get("foreground_active"):
            skip.append(dict(item, why="still working (%s)" % (st or bk)))
        elif quiet is None:
            skip.append(dict(item, why="no activity time in the row (pass list_sessions rows untrimmed, or get_session for it)", no_time=True))
        elif quiet < idle_min:
            skip.append(dict(item, why="active %.0f minute(s) ago" % quiet))
        else:
            ok.append(item)
    return ok, skip


def archive_steps(idle_min):
    """The check every archive path (the auto one and the card one) runs for each old chat before archive_session."""
    return ("  1. Gather the facts for the OLD id: `mcp__claude-code-remote__get_session` (old id); `list_sessions` (limit 100, mine true) keeping the rows whose "
            "parent_session_id is the old id (its child sessions); `list_events` (old id, kinds assistant, user, result, limit 100).\n"
            "  2. Pipe them as one JSON object {\"session\": ..., \"children\": [...], \"events\": [...], \"this_session\": THIS_ID} into "
            "`handover.py cleanup --safe-check - --idle-min %g` with a heredoc. Add \"superseded\": true when a newer session carries its work "
            "(an old chat from a handover, or a parent or ancestor from `--related`): a blocked or disconnected chat then counts as idle after "
            "60 quiet minutes. Pass every tool result as returned, never trimmed (no file to write, so no extra permission prompt). "
            "It prints SAFE or SKIP with the reason.\n"
            "  3. SKIP means do not archive now: nothing is running-down, no agent or subagent, no task, no child session and no background job may be "
            "active, and the chat must have been idle for %g minutes. Say why, and try again later (next load, or one `send_later` after the idle time).\n"
            "  4. Only on SAFE: `mcp__claude-code-remote__archive_session` with the old id, then `handover.py cleanup --mark-session OLD_ID`.\n" % (idle_min, idle_min))


def cmd_cleanup(a):
    root = task_root(a)
    hours = 6.0
    if a.safe_check:
        try:
            with open(a.safe_check, encoding="utf-8") if a.safe_check != "-" else sys.stdin as f:
                data = json.load(f)
        except (OSError, ValueError) as e:
            print("SKIP: could not read the facts (%s), so it cannot be confirmed idle." % e)
            return 5
        idle = a.idle_min if a.idle_min is not None else float(pref("handover.auto_archive_idle_min", root) or 10)
        ok, why = archive_safe(data, idle, accept_unpushed=bool(getattr(a, "accept_unpushed", False)))
        print("%s: %s" % ("SAFE" if ok else "SKIP", why))
        return 0 if ok else 5
    try:
        hours = float(pref("handover.cleanup_hours") or 6)
    except ValueError:
        pass
    if a.related:
        try:
            with open(a.related, encoding="utf-8") if a.related != "-" else sys.stdin as f:
                data = json.load(f)
        except (OSError, ValueError) as e:
            print("SKIP: could not read the list_sessions rows (%s)." % e)
            return 5
        rows = session_rows(data)
        data = unwrap_ccr(data)
        this_id = (data.get("this_session") if isinstance(data, dict) else None) or a.this_session or os.environ.get("CLAUDE_CODE_SESSION_ID")
        if not this_id:
            print("SKIP: give this session's id (get_session with no id) as this_session or --this-session.")
            return 5
        auto = effective_archive(root) == "on"
        try:
            idle = a.idle_min if a.idle_min is not None else (float(pref("handover.auto_archive_idle_min", root) or 10) if auto else hours * 60.0)
        except ValueError:
            idle = 10.0 if auto else 360.0
        repo = (data.get("repo") if isinstance(data, dict) else None) or a.repo
        ok, skip = related_idle(rows or [], this_id, repo, idle)
        if a.json:
            print(json.dumps({"archivable": ok, "skipped": skip, "idle_minutes": idle, "auto": auto,
                              "cards": [] if auto or not ok else [{"key": "related", "header": "Idle sessions", "multiSelect": True,
                                  "question": "%d related session(s) have been idle at least %g minutes. Archive which? (Archiving hides a chat; unarchive brings it back.)" % (len(ok), idle),
                                  "options": [{"label": ("%s %s" % (x["relation"], x["title"] or x["id"][-8:]))[:60],
                                               "description": "idle %s min, id %s" % (x["idle_minutes"], x["id"][-8:]), "value": x["id"]} for x in ok[:4]]}]}, indent=1))
            return 0
        if skip and all(x.get("no_time") for x in skip) and not ok:
            print("RETRY: none of the %d related session rows has an activity time (updated_at or similar). The rows were probably trimmed. "
                  "Pipe the list_sessions result exactly as returned, every field, or add each one's get_session result. Do not "
                  "conclude anything from this run." % len(skip))
            return 5
        if not ok:
            print("NONE: no related session is idle enough to archive.%s" % ("" if not skip else " Skipped: " + "; ".join(
                "%s %s (%s)" % (x["relation"], x["id"][-8:], x["why"]) for x in skip[:6])))
            return 0
        print("%s %d related idle session(s):" % ("AUTO-ARCHIVE is on, so without a card archive" if auto else "Ask the user (cleanup --related - --json gives a multi-select card) before archiving", len(ok)))
        for x in ok:
            print("  - %s %s  %s  idle %s min" % (x["relation"], x["id"], x["title"][:50], x["idle_minutes"]))
        for x in skip:
            print("  skip %s %s: %s" % (x["relation"], x["id"][-8:], x["why"]))
        print("\nFor each one archived, the same safety check as old chats (an agent, subagent, task, child session or background job still "
              "running means it is never archived):\n" + archive_steps(idle) + "Never archive this session or one the user is using.")
        return 0
    if a.mark_session:
        n = 0
        for p in log_paths(a):
            log = load_log(p)
            for e in log:
                if e.get("from_session_id") == a.mark_session and not e.get("archived"):
                    e["archived"] = datetime.datetime.now().isoformat(timespec="seconds")
                    n += 1
                    if a.delete_file and e.get("path") and os.path.isfile(e["path"]):
                        os.remove(e["path"])
                        e["file_deleted"] = True
            with open(p, "w", encoding="utf-8") as f:
                json.dump(log, f, indent=2)
                f.write("\n")
        print("Marked %d handover(s) from session %s as archived%s." % (n, a.mark_session, " and deleted their files" if a.delete_file else "")
              if n else "Recorded: session %s archived (it had no handover in the log, e.g. a related idle session)." % a.mark_session)
        return 0
    if a.auto:
        mode = effective_archive(root)
        if mode != "on":
            print("NONE: automatic archiving is not on (handover.auto_archive is %s). Turn it on in the setup cards (Old chats) or "
                  "`prefs.py set handover.auto_archive on --scope project|alltime`; `handover.py cleanup` asks by card instead." % (mode or "ask"))
            return 0
        idle = 10.0
        try:
            idle = float(pref("handover.auto_archive_idle_min", root) or 10)
        except ValueError:
            pass
        # the user chose automatic archiving, so make sure no permission prompt can stop it: allow rules for the skill's scripts,
        # the read-only session tools it uses and archive_session (the safety check below still decides each chat)
        try:
            r = subprocess.run([sys.executable, TBR, "permissions", "--apply", "--sessions", "read", "--archive",
                                "--project", prefs.project_dir(os.path.abspath(a.root or os.getcwd()))],
                               capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
            first = (r.stdout or r.stderr).strip().splitlines()
            print("Permissions for auto-archive: %s" % (first[0] if first else "checked"))
        except (OSError, subprocess.SubprocessError) as e:
            print("Permissions for auto-archive could not be checked (%s); run `tbr.py permissions --apply --sessions read --archive`." % e)
        cands = cleanup_candidates(a)
        print("Every old chat below is superseded by its handover: put \"superseded\": true in its --safe-check facts.")
        if a.old_session:     # a fresh session has no log of its own: the old id comes in its starting prompt
            cands = [c for c in cands if c.get("from_session_id") != a.old_session] + [
                {"from_session_id": a.old_session, "session_id": "this session", "name": "handover to this session"}]
        if not cands:
            print("NONE: no old chat is waiting (the old chat is known only when the handover was written with --from-session-id or linked with it).")
            return 0
        print("AUTO-ARCHIVE is on (the user chose it in setup, so no card). %d old chat(s) to archive, without asking:" % len(cands))
        for c in cands:
            print("  - old %s -> new %s  %s" % (c["from_session_id"], c["session_id"], c["name"]))
        print("\nFirst, `mcp__claude-code-remote__get_session` on the NEW session id: continue only if it is running or has finished a turn "
              "(not pending, not failed). If it is this session, that is fine.\n"
              "Then, for each old chat, in order (a chat with an agent, subagent, task, child session or background job still running is never archived):\n"
              + archive_steps(idle) +
              "Never delete handover files here; deleting files stays a card.\n"
              "Then clear related clutter too: `list_sessions` (limit 100, mine true) and pipe {\"sessions\": rows, \"this_session\": THIS_ID, "
              "\"repo\": \"OWNER/REPO\"} into `handover.py cleanup --related -`; follow it.\n"
              "Report one line to the user: which chats were archived and which were skipped and why. An archive can be undone with unarchive.")
        return 0
    if pref("handover.cleanup", root) == "off":
        if not a.brief:
            print("NONE: old-chat cleanup is turned off (handover.cleanup off).")
        return 0
    cands = cleanup_candidates(a)
    if a.brief:
        if cands and effective_archive(root) == "on":
            print("AUTO-ARCHIVE is on and %d old chat(s) are waiting: run `handover.py cleanup --auto` now and follow it, without asking." % len(cands))
        elif cands:
            print("CLEANUP: %d old chat(s) have a finished handover and a new session. Ask the cleanup cards: `handover.py cleanup --cards --json`." % len(cands))
        return 0
    if a.cards or a.json:
        print(json.dumps({"candidates": [{"old_session": c["from_session_id"], "new_session": c["session_id"], "name": c["name"], "written": c.get("time")} for c in cands],
                          "cards": cleanup_cards(cands, hours) if cands else [], "idle_hours": hours}, indent=1))
        return 0
    if not cands:
        print("NONE: no old chat has a finished handover waiting to be archived. (Handovers opened with `handover.py link --session-id NEW --from-session-id OLD` are tracked.)")
        return 0
    print("%d old chat(s) with a finished handover and a new session:" % len(cands))
    for c in cands:
        print("  - old %s -> new %s  %s  (handover written %s)" % (c["from_session_id"], c["session_id"], c["name"], c.get("time", "?")))
    print("\nAsk the cards (`handover.py cleanup --cards --json`), never archive without the user's yes (an archive is for chats a person has "
          "finished with, in EVERY mode including Make It Go). For each old chat the user agreed to, the same safety check as auto-archive "
          "(a chat with an agent, subagent, task, child session or background job still running is never archived, whatever the user agreed to; "
          "it waits until it is idle). Also skip it if it is THIS session or its updated_at is within %g hours:\n"
          % hours + archive_steps(max(10.0, hours * 60.0)) +
          "Add --delete-file to --mark-session only if they chose to delete the handover files.\n"
          "Deleting a chat itself is not available to this skill; say so if asked.")
    return 0


def cmd_check(a):
    d = check(a)
    if a.json:
        print(json.dumps(d, indent=1, default=str))
        return 0
    print(d["decision"])
    print(d["why"])
    if d["decision"] == "SUGGEST":
        act = saved("handover.action", task_root(a) or os.getcwd())
        if act in ("open", "write"):
            print("Saved choice: %s. Do it without asking: `handover.py write` (then %s)." % (
                act, "open the new session and tell the user its name" if act == "open" else "tell the user its name"))
        else:
            print("Ask the cards: `handover.py cards` (add --json for the data).")
    return 0


# ------------------------------------------------------------------ alerts: when to say it, without nagging

LEVELS = ("none", "watch", "suggest", "urgent")


def alert_level(d):
    """none, watch, suggest or urgent, from check()'s numbers. Urgent: the context is huge, or a fresh session saves 40%+."""
    ctx = d.get("context_now")
    if ctx is None or d.get("decision") == "HOLD":     # HOLD: sealed and waiting for the reset, so no alert
        return "none"
    if d.get("auto_ready") and d["decision"] == "SUGGEST":
        return "urgent"
    if d["decision"] == "SUGGEST" and d.get("saving_percent", 0) >= 40:
        return "urgent"
    if d["decision"] == "SUGGEST":
        return "suggest"
    return "watch" if d.get("context_fill_percent", 0) >= WATCH_PCT else "none"


def alert_state_path():
    return os.path.join(prefs.alltime_dir(), "handover-alerts.json")


def load_alert_state():
    try:
        with open(alert_state_path(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_alert_state(st):
    try:
        os.makedirs(os.path.dirname(alert_state_path()), exist_ok=True)
        with open(alert_state_path(), "w", encoding="utf-8") as f:
            json.dump(st, f)
    except OSError:
        pass


def alert_text(d, level, act):
    head = {"watch": "ALERT (watch)", "suggest": "ALERT (a fresh session would save tokens)",
            "urgent": "ALERT (URGENT: start a fresh session)"}[level]
    if level == "watch":
        return ("%s: %s. Not worth switching yet; you will be told again when it is, or when the window fills %s%% more."
                % (head, d["why"].split(" Continuing")[0].rstrip("."), format(ALERT_STEP_PCT, "g")))
    line = "%s: %s" % (head, d["why"])
    if act in ("open", "write"):
        line += " Saved choice: %s. Run `handover.py write` now%s." % (act, " and open the new session" if act == "open" else "")
    else:
        line += (" Run `handover.py start` and ask its threshold cards (what saving triggers this, for this session, project or All Time), "
                 "then the handover cards at the next step boundary; `handover.py snooze` if the user says continue here.")
    return line


def setup_due_line():
    """The prompt hook also makes sure the setup cards run: prints their reminder while they are due in this session."""
    try:
        r = subprocess.run([sys.executable, TBR, "setup", "--due", "--hook"], capture_output=True, text=True, timeout=20)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def hook_prompt():
    """The user's prompt text from a prompt hook's stdin (JSON with a "prompt" field), or "" when there is none."""
    try:
        import select
        if sys.stdin is None or sys.stdin.isatty():
            return ""
        if not select.select([sys.stdin], [], [], 0.3)[0]:
            return ""
        data = sys.stdin.read()
        if data.strip().startswith("{"):
            return str(json.loads(data).get("prompt") or "")
        return data
    except Exception:
        return ""


def cmd_alert(a):
    if a.hook:
        prompt = hook_prompt()
        if re.search(r"(^|\s)/(token-budget-runner|anthropic-skills:token-budget-runner)\b", prompt):
            print("<skill-invoked>The user called /token-budget-runner in this prompt. Before anything else run `python3 %s begin`, "
                  "ask every card it prints (one AskUserQuestion call at a time, never answer for the user), then do the request. "
                  "Do this on every prompt that calls the skill, not only the first.</skill-invoked>" % TBR)
        line = setup_due_line()
        if line:
            print(line)
    root = task_root(a)
    if pref("handover.suggest") == "off" or pref("handover.action") == "off":
        return 0
    d = check(a)
    level = alert_level(d)
    if level == "none":
        return 0
    sid = d.get("session") or "unknown"
    st = load_alert_state()
    last = st.get(sid, {})
    ctx = d["context_now"]
    rank = LEVELS.index
    quiet = (not a.force and last and rank(level) <= rank(last.get("level", "none"))
             and ctx < last.get("context", 0) + alert_step(d))
    if quiet:
        return 0
    act = saved("handover.action", root or os.getcwd())
    text = alert_text(d, level, act)
    if a.hook:
        print("<handover-alert>%s</handover-alert>" % text)
    else:
        print(text)
    st[sid] = {"level": level, "context": ctx, "time": datetime.datetime.now().isoformat(timespec="seconds")}
    save_alert_state(st)
    return 0


def cmd_threshold(a):
    new = {"percent": a.percent, "tokens": a.tokens, "context_pct": a.context_pct, "context_window": a.window, "auto_pct": a.auto_pct,
           "auto_basis": a.auto_basis}
    s = session_numbers() if a.scope == "session" or all(v is None for v in new.values()) else None
    sid = (s or {}).get("session")
    if all(v is None for v in new.values()):
        p, t = thresholds(sid)
        fp, win, ap = ctx_settings(sid)
        print("A fresh session is suggested once the context fills %s%% of a %s-token window, or when it saves at least %s%% of the cost "
              "of continuing and %s weighted tokens. A different session opens by itself %s (set by %s)." % (
                  format(fp, "g"), format(int(win), ","), format(p, "g"), format(int(t), ","),
                  "when the window is %s%% full" % format(ap, "g") if auto_basis(sid) == "context" else "when the saving threshold is met",
                  threshold_source(sid)))
        print("Change: `handover.py threshold --context-pct 30 --window 1000000 --auto-basis context|saving --auto-pct 25 --scope session|project|alltime`.")
        return 0
    if a.auto_basis not in (None,) + AUTO_BASES:
        die("--auto-basis is context (the window fills --auto-pct) or saving (the saving threshold is met): pick one.")
    for name, val, hi in (("percent", a.percent, 100.0), ("tokens", a.tokens, None), ("context-pct", a.context_pct, 100.0),
                          ("window", a.window, None), ("auto-pct", a.auto_pct, 100.0)):
        if val is not None and (val < 0 or (hi is not None and val > hi)):
            die("%s must be between 0 and %s." % (name, format(hi, "g") if hi else "a large number"))
    if a.scope == "session":
        if not sid:
            die("No measured session found here, so there is nothing to attach a session-only threshold to. Use --scope project.")
        st = load_alert_state()
        mine = st.setdefault("_thresholds", {}).setdefault(sid, {})
        for k, v in new.items():
            if v is not None:
                mine[k] = v
        save_alert_state(st)
    else:
        for key, val in (("handover.min_percent", a.percent), ("handover.min_tokens", a.tokens), ("handover.context_pct", a.context_pct),
                         ("handover.context_window", a.window), ("handover.auto_pct", a.auto_pct), ("handover.auto_basis", a.auto_basis)):
            if val is not None:
                prefs.set_(key, val if isinstance(val, str) else (int(val) if float(val).is_integer() else val), a.scope, os.getcwd())
    if s is None:
        s = session_numbers()
    p, t = thresholds((s or {}).get("session"))
    fp, win, ap = ctx_settings((s or {}).get("session"))
    print("Saved for %s: a fresh session is suggested at %s%% of a %s-token window (or a saving of %s%% and %s tokens); one opens by itself %s." % (
        {"alltime": "All Time", "project": "this project (all related sessions)", "session": "this session only"}[a.scope],
        format(fp, "g"), format(int(win), ","), format(p, "g"), format(int(t), ","),
        "at %s%% of the window" % format(ap, "g") if auto_basis((s or {}).get("session")) == "context" else "when the saving threshold is met"))
    return 0


def cmd_snooze(a):
    d = check(a)
    sid = d.get("session") or "unknown"
    st = load_alert_state()
    st[sid] = {"level": "urgent", "context": d.get("context_now", 0), "time": datetime.datetime.now().isoformat(timespec="seconds")}
    save_alert_state(st)
    print("Snoozed: no alert again for this session until its window fills %s%% more." % format(ALERT_STEP_PCT, "g"))
    return 0


def settings_path(user):
    if user:
        return os.path.join(os.path.expanduser("~"), ".claude", "settings.json")
    return os.path.join(project_root(os.getcwd()), ".claude", "settings.json")


def project_root(path):
    cur = os.path.abspath(path)
    while True:
        if os.path.isdir(os.path.join(cur, ".git")):
            return cur
        nxt = os.path.dirname(cur)
        if nxt == cur:
            return os.path.abspath(path)
        cur = nxt


def hook_command():
    return "python3 %s alert --hook" % os.path.join(HERE, "handover.py")


def hook_entries(cfg):
    out = []
    for grp in (cfg.get("hooks", {}) or {}).get("UserPromptSubmit", []) or []:
        for h in grp.get("hooks", []) or []:
            if "handover.py" in str(h.get("command", "")) and " alert" in str(h.get("command", "")):
                out.append((grp, h))
    return out


def cmd_hook(a):
    path = settings_path(a.user)
    try:
        with open(path, encoding="utf-8") as f:
            cfg = json.load(f)
    except OSError:
        cfg = {}
    except ValueError:
        die("%s is not valid JSON; fix it first, nothing was changed." % path)
    have = hook_entries(cfg)
    if a.status or not (a.apply or a.remove):
        print("INSTALLED in %s" % path if have else "NOT installed in %s" % path)
        return 0
    if a.apply:
        if have:
            print("Already installed in %s" % path)
            return 0
        cfg.setdefault("hooks", {}).setdefault("UserPromptSubmit", []).append(
            {"hooks": [{"type": "command", "command": hook_command(), "timeout": 20}]})
        verb = "Installed"
    else:
        for grp, h in have:
            grp["hooks"] = [x for x in grp["hooks"] if x is not h]
        cfg["hooks"]["UserPromptSubmit"] = [g for g in cfg["hooks"]["UserPromptSubmit"] if g.get("hooks")]
        if not cfg["hooks"]["UserPromptSubmit"]:
            del cfg["hooks"]["UserPromptSubmit"]
        if not cfg["hooks"]:
            del cfg["hooks"]
        verb = "Removed"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
        f.write("\n")
    print("%s the fresh-session alert hook in %s. It prints one line before a prompt only when the context is large or a "
          "fresh session would pay, and stays silent otherwise." % (verb, path))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn):
        p = sub.add_parser(name)
        p.add_argument("--root")
        p.add_argument("--json", action="store_true")
        p.set_defaults(fn=fn)
        return p
    p = add("check", cmd_check)
    p.add_argument("--turns", type=int)
    p = add("start", cmd_start)
    p.add_argument("--turns", type=int)
    p = add("auto", cmd_auto)
    p.add_argument("--turns", type=int)
    p.add_argument("--from-session-id", help="this session's id (get_session with no id), so the new session can archive it")
    p.add_argument("--notes", help="file with notes, or - for stdin (default: the task's own status)")
    p.add_argument("--force", action="store_true", help="write even when the saving is below the threshold")
    p.add_argument("--json-out", action="store_true", help="print the result as JSON")
    p = add("preflight", cmd_preflight)
    p.add_argument("--turns", type=int)
    p.add_argument("--probe", action="store_true", help="take a fresh plan reading first (one small request)")
    p = add("alert", cmd_alert)
    p.add_argument("--force", action="store_true", help="print even if this level was already said")
    p.add_argument("--hook", action="store_true", help="wrap the line for a prompt hook")
    p.add_argument("--turns", type=int, help="requests still ahead (default: from the plan, else 15)")
    p = add("threshold", cmd_threshold)
    p.add_argument("--percent", type=float, help="minimum saving as %% of the cost of continuing (default 25)")
    p.add_argument("--tokens", type=float, help="minimum saving in weighted tokens (default 50000)")
    p.add_argument("--context-pct", type=float, help="suggest a fresh session when the context fills this %% of the window (default 30)")
    p.add_argument("--window", type=float, help="context window size in tokens (default 200000; 1000000 for the [1m] models)")
    p.add_argument("--auto-pct", type=float, help="open a different session automatically at this %% of the window (default 25); used when --auto-basis is context")
    p.add_argument("--auto-basis", choices=AUTO_BASES, help="what opens a different session by itself: context (the window fills --auto-pct) or saving (the saving threshold is met); one, not both")
    p.add_argument("--scope", choices=("session", "project", "alltime"), default="project")
    add("snooze", cmd_snooze).set_defaults(turns=None)
    p = add("hook", cmd_hook)
    p.add_argument("--apply", action="store_true")
    p.add_argument("--remove", action="store_true")
    p.add_argument("--status", action="store_true")
    p.add_argument("--user", action="store_true", help="user-level ~/.claude/settings.json instead of the project's")
    add("cards", cmd_cards)
    add("where", cmd_where)
    p = add("write", cmd_write)
    p.add_argument("--format", choices=("document", "memory", "artifact"))
    p.add_argument("--where", help="task, project, alltime, memory, or a folder")
    p.add_argument("--notes", help="file with the previous session's notes, or - for stdin")
    p.add_argument("--task", help="task name when there is no task folder")
    p.add_argument("--model")
    p.add_argument("--effort")
    p.add_argument("--numbers", help="the saving line to put in the document (default: measured now)")
    p.add_argument("--keep", help="keep format and location for: project or All Time (an answer to the keep card)")
    p.add_argument("--ascii", action="store_true")
    p.add_argument("--from-session-id", help="the session you are leaving (get_session with no id gives it); the new session can archive it")
    p.add_argument("--auto", action="store_true", help="Make It Go: use saved answers, else document in the task folder; ask nothing")
    p = add("depth", cmd_depth)
    p.add_argument("--set", type=int, help="record this session's depth, as read from get_session (MEASURED)")
    p.add_argument("--limit", type=int, help="change the depth limit assumed (default 8)")
    p.add_argument("--from-json", metavar="FILE", help="read the depth out of a get_session result (or list_sessions rows) from FILE or - for stdin; any field with 'depth' in its name, else the parent chain")
    p.add_argument("--trigger-result", choices=("works", "refused"), help="record whether a scheduled task that starts a fresh session was accepted (opt-in experiment, untested until you try it from a new session)")
    p.add_argument("--refused", action="store_true", help="create_session was refused at this depth: learn that as the limit (saved, All Time)")
    p.add_argument("--scope", choices=("project", "alltime"), default="alltime", help="with --limit: where to keep it")
    p.add_argument("--session-id")
    p = add("link", cmd_link)
    p.add_argument("--session-id", help="the new session that was opened")
    p.add_argument("--from-session-id", help="the session you are leaving (its chat can be archived later)")
    p = add("verify-open", cmd_verify_open)
    p.add_argument("--session-id", required=True, help="the NEW session create_session returned")
    p.add_argument("--from-json", metavar="FILE", help="get_session result of the new session, from FILE or - for stdin")
    p.add_argument("--missing", action="store_true", help="get_session found no such session after waiting")
    p = add("track", cmd_track)
    p.add_argument("--from-json", metavar="FILE", help="list_sessions rows (JSON) from FILE or - for stdin: adds the current status")
    p.add_argument("--stale-min", type=float, default=STALE_MIN, help="minutes without activity before a session is flagged stale (default 30)")
    p.add_argument("--brief", action="store_true", help="one line only when a tracked session is NOT_OPEN (used at load)")
    p = add("cleanup", cmd_cleanup)
    p.add_argument("--cards", action="store_true", help="print the cards to ask as JSON")
    p.add_argument("--brief", action="store_true", help="one line only when something is waiting (used at load)")
    p.add_argument("--old-session", help="with --auto: the old chat named in this session's starting prompt")
    p.add_argument("--auto", action="store_true", help="archive without a card when the user turned on handover.auto_archive in setup")
    p.add_argument("--safe-check", metavar="FILE", help="FILE (or - for stdin) holds {session, children, events, this_session}: prints SAFE or SKIP with the reason, exit 5 on SKIP")
    p.add_argument("--accept-unpushed", action="store_true", help="with --safe-check: a chat marked \"superseded\": true may be archived even though it has unpushed work (default: SKIP)")
    p.add_argument("--idle-min", type=float, help="with --safe-check: minutes the chat must have been quiet (default handover.auto_archive_idle_min, 10)")
    p.add_argument("--related", metavar="FILE", help="FILE (or - for stdin) holds list_sessions rows, or {sessions, this_session, repo}: lists related "
                   "idle sessions (parent, ancestors, children, siblings, same repository) to archive, each still behind --safe-check")
    p.add_argument("--this-session", help="with --related: this session's id")
    p.add_argument("--repo", help="with --related: OWNER/REPO, so sessions on the same repository count as related")
    p.add_argument("--mark-session", help="record that this old session was archived")
    p.add_argument("--delete-file", action="store_true", help="with --mark-session: also delete the handover files for it")
    a = ap.parse_args(argv)
    return a.fn(a) or 0


if __name__ == "__main__":
    sys.exit(main())
